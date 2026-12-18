"""Fenêtre de connexion : s'adapte au mode de l'instance (local, GeoNature, fournisseurs d'identité)."""
from qgis.PyQt.QtCore import QTimer, QUrl
from qgis.PyQt.QtGui import QDesktopServices, QIcon
from qgis.PyQt.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QFrame,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
)

from ..noyau import pkce
from ..noyau.boucle_locale import Receveur
from ..noyau.session import ErreurCicada, fournisseurs_utilisables
from . import charte
from .charte import role

DELAI_FOURNISSEUR_MS = 5 * 60 * 1000

#: Raisons rendues par CICADA quand la connexion par un fournisseur échoue (mêmes que la page web).
ERREURS_FOURNISSEUR = {
    'fournisseur_inconnu': "Ce mode de connexion n'est plus proposé.",
    'fournisseur_injoignable': "Le service de connexion ne répond pas. Réessayez dans quelques minutes.",
    'configuration_invalide': "Ce mode de connexion est mal configuré. Prévenez l'administrateur de CICADA.",
    'refus_fournisseur': "La connexion a été annulée ou refusée par le service de connexion.",
    'session_expiree': "La connexion a pris trop de temps ou a été interrompue. Recommencez.",
    'echange_refuse': "Le service de connexion a refusé la connexion. Recommencez.",
    'jeton_invalide': "La réponse du service de connexion n'a pas pu être vérifiée.",
    'acces_refuse': "Votre compte ne donne pas accès à CICADA. Demandez cet accès à votre administrateur.",
    'email_absent': "Votre compte n'a pas d'adresse email : CICADA ne peut pas vous reconnaître.",
    'email_non_verifie': "Votre adresse email n'est pas vérifiée auprès du service de connexion.",
    'compte_deja_lie': "Un autre compte est déjà relié à votre compte CICADA. Contactez un administrateur.",
    'compte_inconnu': "Aucun compte CICADA ne correspond à votre compte. Demandez-en un à votre administrateur.",
    'compte_desactive': "Ce compte CICADA est désactivé.",
    'compte_en_attente': "Votre compte CICADA est en attente de validation par un administrateur.",
    'application_invalide': "La demande de connexion de l'extension a été refusée par l'instance.",
}


class DialogueConnexion(QDialog):
    """`session` : une `Session` dont l'adresse est déjà fixée. Accepté = session ouverte."""

    def __init__(self, session, conserver=False, parent=None):
        super().__init__(parent)
        self.session = session
        self._receveur = None
        self._verificateur = None
        self._minuterie = QTimer(self)
        self._minuterie.setInterval(300)
        self._minuterie.timeout.connect(self._sonder)
        self._echeance = QTimer(self)
        self._echeance.setSingleShot(True)
        self._echeance.timeout.connect(lambda: self._fin_fournisseur(erreur='session_expiree'))

        self.setObjectName('CicadaConnexion')
        self.setWindowTitle("Connexion à CICADA")
        self.setMinimumWidth(420)
        mise_en_page = QVBoxLayout(self)
        mise_en_page.setSpacing(10)
        mise_en_page.addWidget(charte.bandeau())
        mise_en_page.addWidget(role(QLabel("Connexion"), 'titre'))
        mise_en_page.addWidget(role(QLabel(session.url), 'mention'))

        self.message = QLabel()
        self.message.setWordWrap(True)
        role(self.message, 'erreur')
        self.message.hide()

        mode = session.mode()
        self.mode = mode.get('mode')

        utilisables = fournisseurs_utilisables(mode)
        for fournisseur in mode.get('fournisseurs') or ():
            bouton = role(QPushButton(f"Se connecter avec {fournisseur['libelle']}"), 'primaire')
            bouton.clicked.connect(lambda _=False, code=fournisseur['code']: self._par_fournisseur(code))
            bouton.setEnabled(utilisables)
            mise_en_page.addWidget(bouton)
        if mode.get('fournisseurs') and not utilisables:
            alerte = role(QLabel(
                "Cette instance CICADA ne permet pas encore de se connecter par ce service depuis QGIS : "
                "elle doit être mise à jour. Prévenez son administrateur."
                + (" En attendant, utilisez votre identifiant et votre mot de passe."
                   if mode.get('mot_de_passe', True) else "")), 'erreur')
            alerte.setWordWrap(True)
            mise_en_page.addWidget(alerte)

        self.identifiant = self.mot_de_passe = None
        if mode.get('mot_de_passe', True):
            if mode.get('fournisseurs'):
                separateur = QFrame()
                separateur.setFrameShape(QFrame.Shape.HLine)
                mise_en_page.addWidget(separateur)
            formulaire = QFormLayout()
            self.identifiant = QLineEdit()
            self.mot_de_passe = QLineEdit()
            self.mot_de_passe.setEchoMode(QLineEdit.EchoMode.Password)
            if self.mode == 'geonature':
                libelle = mode.get('libelle') or 'GeoNature'
                formulaire.addRow(f"Identifiant {libelle}", self.identifiant)
            else:
                formulaire.addRow("Email ou identifiant", self.identifiant)
            formulaire.addRow("Mot de passe", self.mot_de_passe)
            mise_en_page.addLayout(formulaire)
            bouton = role(QPushButton("Se connecter"), 'secondaire' if mode.get('fournisseurs') else 'primaire')
            bouton.setDefault(True)
            bouton.clicked.connect(self._par_mot_de_passe)
            mise_en_page.addWidget(bouton)

        self.conserver = QCheckBox("Rester connecté")
        self.conserver.setChecked(conserver)
        mise_en_page.addWidget(self.conserver)
        mention = role(QLabel("Jeton chiffré par le mot de passe maître de QGIS ; jamais votre mot de passe."),
                       'mention')
        mention.setWordWrap(True)
        mise_en_page.addWidget(mention)
        mise_en_page.addWidget(self.message)
        boutons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
        annuler = role(boutons.button(QDialogButtonBox.StandardButton.Cancel), 'tertiaire')
        annuler.setText("Annuler")
        annuler.setIcon(QIcon())
        boutons.rejected.connect(self.reject)
        mise_en_page.addWidget(boutons)
        charte.appliquer(self)

    def _role_message(self, valeur):
        role(self.message, valeur)
        self.message.style().unpolish(self.message)
        self.message.style().polish(self.message)

    def _erreur(self, texte):
        self.message.setText(texte)
        self.message.show()

    # ----------------------------------------------------- mot de passe

    def _par_mot_de_passe(self):
        identifiant, mot_de_passe = self.identifiant.text().strip(), self.mot_de_passe.text()
        if not identifiant or not mot_de_passe:
            self._erreur("L'identifiant et le mot de passe sont requis.")
            return
        try:
            if self.mode == 'geonature':
                self.session.connexion_geonature(identifiant, mot_de_passe)
            else:
                self.session.connexion_locale(identifiant, mot_de_passe)
        except ErreurCicada as exc:
            self._erreur(str(exc))
            return
        finally:
            self.mot_de_passe.clear()
        self.accept()

    # ---------------------------------------- fournisseur d'identité

    def _par_fournisseur(self, code):
        self._arreter_receveur()
        self._verificateur = pkce.nouveau_verificateur()
        self._receveur = Receveur().demarrer()
        adresse = self.session.adresse_connexion_fournisseur(code, self._receveur.port, pkce.defi(self._verificateur))
        if not QDesktopServices.openUrl(QUrl(adresse)):
            self._arreter_receveur()
            self._erreur("Impossible d'ouvrir le navigateur.")
            return
        self._role_message('info')
        self._erreur("Terminez la connexion dans votre navigateur…")
        self._minuterie.start()
        self._echeance.start(DELAI_FOURNISSEUR_MS)

    def _sonder(self):
        if self._receveur is not None and self._receveur.termine:
            self._fin_fournisseur(self._receveur.ticket, self._receveur.erreur)

    def _fin_fournisseur(self, ticket=None, erreur=None):
        self._arreter_receveur()
        self._role_message('erreur')
        if erreur or not ticket:
            self._erreur(ERREURS_FOURNISSEUR.get(erreur, "La connexion n'a pas abouti. Recommencez."))
            return
        try:
            self.session.connexion_ticket(ticket, self._verificateur)
        except ErreurCicada as exc:
            self._erreur(str(exc))
            return
        self.raise_()
        self.activateWindow()
        self.accept()

    def _arreter_receveur(self):
        self._minuterie.stop()
        self._echeance.stop()
        if self._receveur is not None:
            self._receveur.arreter()
            self._receveur = None

    def done(self, resultat):
        self._arreter_receveur()
        super().done(resultat)
