"""Tests de la logique sans QGIS : `pytest` suffit."""
import base64
import json
import threading
import time
import urllib.request

import pytest

from cicada_qgis.noyau import geometries, jetons, pkce
from cicada_qgis.noyau.boucle_locale import Receveur
from cicada_qgis.noyau.session import (
    ErreurCicada,
    Session,
    SessionExpiree,
    fournisseurs_utilisables,
    normaliser_url,
)


def jwt(exp):
    charge = base64.urlsafe_b64encode(json.dumps({'exp': exp}).encode()).rstrip(b'=').decode()
    return f'e30.{charge}.signature'


# ------------------------------------------------------------------ PKCE / jetons

def test_defi_pkce_rfc7636():
    # Exemple de l'annexe B de la RFC 7636.
    assert pkce.defi('dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk') == 'E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM'
    assert len(pkce.defi(pkce.nouveau_verificateur())) == 43


def test_expiration_des_jetons():
    assert jetons.expiration(jwt(1234)) == 1234
    assert jetons.expiration('illisible') is None
    assert jetons.expire_bientot(jwt(1000), maintenant=990)
    assert not jetons.expire_bientot(jwt(1000), maintenant=900)
    assert jetons.expire_bientot('illisible')


# ------------------------------------------------------------------ géométries

def entite(geometrie, **proprietes):
    return {'type': 'Feature', 'geometry': geometrie, 'properties': proprietes}


def test_repartition_par_famille():
    collection = {'features': [
        entite({'type': 'Point', 'coordinates': [2, 46]}, code='A1'),
        entite({'type': 'MultiPolygon', 'coordinates': []}, code='A2'),
        entite({'type': 'LineString', 'coordinates': []}, code='A3', annee=2025),
        entite(None, code='sans'),
        entite({'type': 'GeometryCollection', 'geometries': [
            {'type': 'Point', 'coordinates': [1, 1]}, {'type': 'Polygon', 'coordinates': []}]}, code='A4'),
    ]}
    familles = geometries.repartir(collection)
    assert list(familles) == ['Polygone', 'Ligne', 'Point']
    assert [e['properties']['code'] for e in familles['Point']] == ['A1', 'A4']
    assert [e['geometry']['type'] for e in familles['Polygone']] == ['MultiPolygon', 'Polygon']
    assert geometries.champs(familles['Ligne'] + familles['Point']) == ['code', 'annee']


def test_collection_vide():
    assert geometries.repartir({'type': 'FeatureCollection', 'features': []}) == {}
    assert geometries.repartir(None) == {}


# ------------------------------------------------------------------ session

class FauxServeur:
    """Transport simulé : `routes[(methode, chemin)] = [(statut, corps), …]` consommées dans l'ordre."""

    def __init__(self, routes):
        self.routes = {k: list(v) for k, v in routes.items()}
        self.appels = []

    def __call__(self, methode, url, corps, entetes):
        chemin = url.split('://', 1)[1].split('/', 1)[1]
        self.appels.append((methode, '/' + chemin, json.loads(corps) if corps else None, entetes))
        statut, reponse = self.routes[(methode, '/' + chemin)].pop(0)
        return statut, json.dumps(reponse).encode()


def connexion(acces_exp=None):
    exp = acces_exp or int(time.time()) + 3600
    return (200, {'access': jwt(exp), 'refresh': 'r1', 'user': {'email': 'a@b.fr'}})


def test_normaliser_url():
    assert normaliser_url(' cicada.exemple.fr/ ') == 'https://cicada.exemple.fr'
    assert normaliser_url('http://localhost:8000') == 'http://localhost:8000'
    assert normaliser_url('localhost:8000') == 'http://localhost:8000'
    assert normaliser_url('127.0.0.1:8000/') == 'http://127.0.0.1:8000'
    with pytest.raises(ErreurCicada, match='locahost'):
        normaliser_url('http://locahost:8000')  # faute de frappe : l'hôte refusé est nommé
    with pytest.raises(ErreurCicada):
        normaliser_url('http://cicada.exemple.fr')  # mot de passe en clair
    with pytest.raises(ErreurCicada):
        normaliser_url('')


def test_connexion_locale_puis_appel():
    serveur = FauxServeur({
        ('POST', '/api/auth/login/'): [connexion()],
        ('GET', '/api/sig/'): [(200, {'version': 1})],
    })
    session = Session('http://localhost:8000', serveur)
    conserve = []
    session.sur_nouveau_rafraichissement = conserve.append
    session.connexion_locale('a@b.fr', 'secret')
    assert serveur.appels[0][2] == {'username': 'a@b.fr', 'password': 'secret'}
    assert session.contrat() == {'version': 1}
    assert serveur.appels[1][3]['Authorization'].startswith('Bearer ')
    assert conserve == ['r1']


def test_connexion_geonature_et_ticket():
    serveur = FauxServeur({
        ('POST', '/api/auth/login-geonature/'): [connexion()],
        ('POST', '/api/auth/oidc/ticket/'): [connexion()],
    })
    session = Session('http://localhost:8000', serveur)
    session.connexion_geonature('jdupont', 'secret')
    assert serveur.appels[0][2] == {'login': 'jdupont', 'password': 'secret'}
    session.connexion_ticket('T', 'V')
    assert serveur.appels[1][2] == {'ticket': 'T', 'verificateur': 'V'}
    assert 'application=4567' in session.adresse_connexion_fournisseur('kc', 4567, 'D')


def test_jeton_expire_rafraichi_avec_rotation():
    serveur = FauxServeur({
        ('POST', '/api/auth/login/'): [connexion(acces_exp=1)],
        ('POST', '/api/auth/refresh/'): [(200, {'access': jwt(int(time.time()) + 3600), 'refresh': 'r2'})],
        ('GET', '/api/sig/plans/'): [(200, [])],
    })
    session = Session('http://localhost:8000', serveur)
    session.connexion_locale('a', 'b')
    assert session.plans() == []
    assert [a[1] for a in serveur.appels] == ['/api/auth/login/', '/api/auth/refresh/', '/api/sig/plans/']
    assert session.rafraichissement == 'r2'


def test_session_expiree():
    serveur = FauxServeur({
        ('POST', '/api/auth/login/'): [connexion(acces_exp=1)],
        ('POST', '/api/auth/refresh/'): [(401, {'detail': 'Token is blacklisted'})],
    })
    session = Session('http://localhost:8000', serveur)
    session.connexion_locale('a', 'b')
    with pytest.raises(SessionExpiree):
        session.sites()
    assert not session.connectee


def test_erreur_lisible_et_instance_trop_ancienne():
    serveur = FauxServeur({
        ('POST', '/api/auth/login/'): [(401, {'detail': 'Identifiants invalides'}), connexion()],
        ('GET', '/api/sig/'): [(404, {'detail': 'Not found.'})],
    })
    session = Session('http://localhost:8000', serveur)
    with pytest.raises(ErreurCicada, match='Identifiants invalides'):
        session.connexion_locale('a', 'b')
    session.connexion_locale('a', 'b')
    with pytest.raises(ErreurCicada, match='mise à jour'):
        session.contrat()


def test_contrat_d_une_autre_version():
    serveur = FauxServeur({('POST', '/api/auth/login/'): [connexion()], ('GET', '/api/sig/'): [(200, {'version': 2})]})
    session = Session('http://localhost:8000', serveur)
    session.connexion_locale('a', 'b')
    with pytest.raises(ErreurCicada, match='version 2'):
        session.contrat()


# ------------------------------------------------------------------ boucle locale

def test_receveur_ticket():
    receveur = Receveur().demarrer()
    try:
        page = urllib.request.urlopen(f'http://127.0.0.1:{receveur.port}/?ticket=abc', timeout=5).read().decode()
        assert 'Connexion réussie' in page
        assert receveur.attendre(5) and receveur.ticket == 'abc' and receveur.erreur is None
    finally:
        receveur.arreter()


def test_receveur_erreur_et_arret():
    receveur = Receveur().demarrer()
    urllib.request.urlopen(f'http://127.0.0.1:{receveur.port}/?erreur=compte_inconnu', timeout=5).read()
    assert receveur.attendre(5) and receveur.erreur == 'compte_inconnu'
    receveur.arreter()
    # Arrêter sans avoir rien reçu ne bloque pas.
    autre = Receveur().demarrer()
    fil = threading.Thread(target=autre.arreter)
    fil.start()
    fil.join(3)
    assert not fil.is_alive()


def test_deconnexion_locale_meme_si_cicada_est_injoignable(caplog):
    serveur = FauxServeur({('POST', '/api/auth/login/'): [connexion()]})
    session = Session('http://localhost:8000', serveur)
    session.connexion_locale('a', 'b')

    def injoignable(*args):
        raise OSError('réseau coupé')

    session._transport = injoignable
    session.deconnexion()
    assert not session.connectee and session.acces is None
    assert 'jeton non révoqué' in caplog.text


def test_fournisseurs_utilisables_seulement_si_l_instance_l_annonce():
    assert fournisseurs_utilisables({'mode': 'local', 'fournisseurs': [{'code': 'kc'}], 'connexion_application': True})
    # Instance antérieure : elle ferait une connexion web sans jamais répondre à QGIS.
    assert not fournisseurs_utilisables({'mode': 'local', 'fournisseurs': [{'code': 'kc'}]})
    assert not fournisseurs_utilisables(None)
