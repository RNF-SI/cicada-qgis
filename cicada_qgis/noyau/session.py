"""Session CICADA : connexion, jetons JWT, appels de l'API.

Le transport HTTP est injecté (`transport(methode, url, corps, entetes) ->
(statut, octets)`) : dans QGIS il passe par le gestionnaire réseau de QGIS
(proxy, certificats), dans les tests par une fonction simulée.

Les trois modes de connexion de CICADA aboutissent aux mêmes jetons :

- `local` : `POST /api/auth/login/` (email ou identifiant) ;
- `geonature` : `POST /api/auth/login-geonature/` (compte UsersHub) ;
- fournisseur d'identité (Keycloak…) : ticket remis à l'application sur la
  boucle locale, échangé avec le vérificateur PKCE (`POST /api/auth/oidc/ticket/`).
"""
import json
import logging
from urllib.parse import urlencode, urlsplit

from . import jetons

journal = logging.getLogger(__name__)

#: Version du contrat `/api/sig/` que cette extension sait lire.
VERSION_CONTRAT = 1


def fournisseurs_utilisables(mode):
    """Vrai si l'instance sait remettre la connexion d'un fournisseur à une application installée.

    Une instance plus ancienne ignore la demande de l'extension et fait une connexion
    web ordinaire : le navigateur reste sur CICADA et l'extension n'est jamais prévenue."""
    return bool((mode or {}).get('connexion_application'))


class ErreurCicada(Exception):
    def __init__(self, message, statut=None, code=None):
        super().__init__(message)
        self.statut = statut
        self.code = code


class SessionExpiree(ErreurCicada):
    """Le jeton de rafraîchissement est refusé : il faut se reconnecter."""


HOTES_LOCAUX = ('localhost', '127.0.0.1', '::1')


def normaliser_url(url):
    url = (url or '').strip().rstrip('/')
    if not url:
        raise ErreurCicada("Indiquez l'adresse de l'instance CICADA.")
    if '://' not in url:
        # Sans protocole : https, sauf pour une instance de développement sur ce poste.
        local = urlsplit('//' + url).hostname in HOTES_LOCAUX
        url = ('http://' if local else 'https://') + url
    parties = urlsplit(url)
    if parties.scheme not in ('http', 'https') or not parties.netloc:
        raise ErreurCicada(f"Adresse invalide : {url}")
    if parties.scheme == 'http' and parties.hostname not in HOTES_LOCAUX:
        raise ErreurCicada(
            f"« {parties.hostname} » n'est pas ce poste : utilisez une adresse en https, les mots de passe "
            f"et jetons ne doivent pas circuler en clair (http n'est accepté que pour localhost ou 127.0.0.1).")
    return url


def _message(corps, defaut):
    if isinstance(corps, dict):
        for cle in ('detail', 'error', 'message'):
            if isinstance(corps.get(cle), str):
                return corps[cle]
        erreurs = corps.get('errors') or corps.get('non_field_errors')
        if erreurs:
            return str(erreurs)
    return defaut


class Session:
    def __init__(self, url, transport):
        self.url = normaliser_url(url)
        self._transport = transport
        self.acces = None
        self.rafraichissement = None
        self.utilisateur = None
        self.fournisseur = None
        #: Appelée avec le nouveau jeton de rafraîchissement (rotation) pour le conserver.
        self.sur_nouveau_rafraichissement = None

    # ------------------------------------------------------------------ HTTP

    def _appel(self, methode, chemin, corps=None, authentifie=True):
        entetes = {'Accept': 'application/json'}
        if corps is not None:
            entetes['Content-Type'] = 'application/json'
        if authentifie and self.acces:
            entetes['Authorization'] = f'Bearer {self.acces}'
        statut, octets = self._transport(
            methode, self.url + chemin, json.dumps(corps).encode() if corps is not None else None, entetes)
        try:
            contenu = json.loads(octets.decode('utf-8')) if octets else None
        except (UnicodeDecodeError, ValueError):
            contenu = None
        return statut, contenu

    def _verifier(self, statut, contenu, defaut):
        if statut == 0:
            raise ErreurCicada(f"Instance injoignable ({self.url}).", statut)
        if not 200 <= statut < 300:
            code = contenu.get('code') if isinstance(contenu, dict) else None
            raise ErreurCicada(_message(contenu, f"{defaut} (HTTP {statut})."), statut, code)
        return contenu

    # -------------------------------------------------------------- connexion

    def mode(self):
        """`{'mode': 'local'|'geonature', 'libelle'?, 'mot_de_passe', 'fournisseurs': [{code, libelle}]}`."""
        statut, contenu = self._appel('GET', '/api/auth/mode/', authentifie=False)
        contenu = self._verifier(statut, contenu, "L'instance ne répond pas comme une instance CICADA")
        if not isinstance(contenu, dict) or 'mode' not in contenu:
            raise ErreurCicada("Cette adresse n'est pas celle d'une instance CICADA.")
        return contenu

    def _ouvrir(self, chemin, corps):
        statut, contenu = self._appel('POST', chemin, corps, authentifie=False)
        contenu = self._verifier(statut, contenu, "Connexion refusée")
        self.acces = contenu['access']
        self._nouveau_rafraichissement(contenu['refresh'])
        self.utilisateur = contenu.get('user') or {}
        self.fournisseur = contenu.get('fournisseur')
        return self.utilisateur

    def connexion_locale(self, identifiant, mot_de_passe):
        return self._ouvrir('/api/auth/login/', {'username': identifiant, 'password': mot_de_passe})

    def connexion_geonature(self, identifiant, mot_de_passe):
        return self._ouvrir('/api/auth/login-geonature/', {'login': identifiant, 'password': mot_de_passe})

    def adresse_connexion_fournisseur(self, code, port, defi):
        return (f'{self.url}/api/auth/oidc/{code}/connexion/?'
                + urlencode({'application': port, 'defi': defi}))

    def connexion_ticket(self, ticket, verificateur):
        return self._ouvrir('/api/auth/oidc/ticket/', {'ticket': ticket, 'verificateur': verificateur})

    def reprendre(self, rafraichissement):
        """Reprend une session conservée : rafraîchit puis lit le profil."""
        self.rafraichissement = rafraichissement
        self.rafraichir()
        statut, contenu = self._appel('GET', '/api/auth/me/')
        self.utilisateur = self._verifier(statut, contenu, "Profil illisible")
        return self.utilisateur

    def _nouveau_rafraichissement(self, valeur):
        self.rafraichissement = valeur
        if self.sur_nouveau_rafraichissement:
            self.sur_nouveau_rafraichissement(valeur)

    def rafraichir(self):
        if not self.rafraichissement:
            raise SessionExpiree("Connectez-vous à CICADA.")
        statut, contenu = self._appel('POST', '/api/auth/refresh/', {'refresh': self.rafraichissement},
                                      authentifie=False)
        if statut in (400, 401, 403):
            self.acces = None
            self._nouveau_rafraichissement(None)
            raise SessionExpiree("Votre session CICADA a expiré : reconnectez-vous.", statut)
        contenu = self._verifier(statut, contenu, "Rafraîchissement de la session impossible")
        self.acces = contenu['access']
        if contenu.get('refresh'):
            self._nouveau_rafraichissement(contenu['refresh'])

    def deconnexion(self):
        """Révoque le jeton chez CICADA si possible ; on se déconnecte localement quoi qu'il arrive."""
        if self.rafraichissement:
            try:
                statut, _contenu = self._appel('POST', '/api/auth/logout/', {'refresh': self.rafraichissement})
                if not 200 <= statut < 300:
                    journal.warning("Déconnexion : CICADA n'a pas révoqué le jeton (HTTP %s).", statut)
            except (ErreurCicada, OSError, RuntimeError, ValueError) as exc:
                journal.warning("Déconnexion : CICADA injoignable, jeton non révoqué (%s).", exc)
        self.acces = self.utilisateur = self.fournisseur = None
        self._nouveau_rafraichissement(None)

    @property
    def connectee(self):
        return bool(self.rafraichissement)

    # ------------------------------------------------------------------- API

    def get(self, chemin):
        if not self.acces or jetons.expire_bientot(self.acces):
            self.rafraichir()
        statut, contenu = self._appel('GET', chemin)
        if statut == 401:  # jeton révoqué entre-temps : un seul nouvel essai
            self.rafraichir()
            statut, contenu = self._appel('GET', chemin)
        return self._verifier(statut, contenu, "Requête refusée")

    def contrat(self):
        try:
            contrat = self.get('/api/sig/')
        except ErreurCicada as exc:
            if exc.statut == 404:
                raise ErreurCicada("Cette instance CICADA ne propose pas encore l'API SIG : elle doit être mise "
                                   "à jour.", 404) from exc
            raise
        if contrat.get('version') != VERSION_CONTRAT:
            raise ErreurCicada(
                f"L'instance sert la version {contrat.get('version')} de l'API SIG ; cette extension lit la "
                f"version {VERSION_CONTRAT}. Mettez à jour l'extension.")
        return contrat

    def sites(self):
        return self.get('/api/sig/sites/')

    def plans(self, site=None):
        return self.get('/api/sig/plans/' + (f'?site={int(site)}' if site is not None else ''))

    def plan(self, id_pg):
        try:
            return self.get(f'/api/sig/plans/{int(id_pg)}/')
        except ErreurCicada as exc:
            if exc.statut == 404:
                raise ErreurCicada("Ce plan n'existe plus ou ne vous est plus accessible.", 404) from exc
            raise
