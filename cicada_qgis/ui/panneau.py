"""Panneau CICADA : connexion, puis site → plan → couches à cocher → chargement."""
from qgis.core import Qgis, QgsCoordinateTransform, QgsMessageLog, QgsProject, QgsRectangle
from qgis.PyQt.QtCore import Qt, QTimer, QUrl
from qgis.PyQt.QtGui import QDesktopServices
from qgis.PyQt.QtWidgets import (
    QApplication,
    QComboBox,
    QDockWidget,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from .. import couches, memoire
from ..noyau.session import ErreurCicada, Session, SessionExpiree
from ..reseau import transport_qgis
from . import charte
from .charte import role
from .connexion import DialogueConnexion

JOURNAL = 'CICADA'
STATUTS = {
    'draft': 'Brouillon', 'valide': 'Validé', 'modifie': 'Modifié', 'mi_parcours': 'Mi-parcours',
    'archive': 'Archivé', 'avis_csrpn': 'Avis CSRPN', 'comite_consultatif': 'Comité consultatif',
    'arrete_pref': 'Arrêté préfectoral',
}
#: Couches qu'un plan peut porter, quand l'instance ne les annonce pas (`GET /api/sig/`).
COUCHES_PAR_DEFAUT = (
    ('sites', "Sites du plan"), ('perimetre', "Périmètre du plan"), ('enjeux', "Enjeux"),
    ('actions', "Actions — emprise prévue"), ('actions_annees', "Actions — emprise prévue par année"),
    ('realisations', "Actions — emprise réalisée"),
)
COCHEES_PAR_DEFAUT = {'sites', 'perimetre', 'enjeux', 'actions'}
ROLE_DONNEE = Qt.ItemDataRole.UserRole


class Occupe:
    """Curseur d'attente le temps d'un appel (les requêtes sont courtes et bloquantes)."""

    def __enter__(self):
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)

    def __exit__(self, *exc):
        QApplication.restoreOverrideCursor()


def _carte(titre, numero=None):
    """Bloc blanc arrondi avec un surtitre (« 1. SITE »)."""
    cadre = role(QFrame(), 'carte')
    colonne = QVBoxLayout(cadre)
    colonne.setContentsMargins(12, 10, 12, 12)
    colonne.setSpacing(6)
    texte = f"{numero}. {titre}" if numero else titre
    colonne.addWidget(role(QLabel(texte.upper()), 'surtitre'))
    return cadre, colonne


class PanneauCicada(QDockWidget):
    def __init__(self, iface, parent=None):
        super().__init__("CICADA", parent)
        self.setObjectName('CicadaPanneau')
        self.iface = iface
        self.session = None
        self.contrat = None
        self._plans = []
        self._plan_charge = None   # réponse de /api/sig/plans/<id>/ du plan choisi

        corps = QWidget()
        corps.setObjectName('CicadaCorps')
        mise_en_page = QVBoxLayout(corps)
        mise_en_page.setContentsMargins(12, 10, 12, 12)
        mise_en_page.setSpacing(10)
        mise_en_page.addWidget(charte.bandeau())

        # --- Instance et connexion
        carte, colonne = _carte("Instance")
        self.url = QLineEdit(memoire.lire('url', ''))
        self.url.setPlaceholderText("https://cicada.exemple.fr")
        colonne.addWidget(self.url)
        self.etat = QLabel()
        self.etat.setWordWrap(True)
        colonne.addWidget(self.etat)
        boutons = QHBoxLayout()
        self.bouton_connexion = role(QPushButton("Se connecter"), 'primaire')
        self.bouton_connexion.clicked.connect(self.se_connecter)
        self.bouton_deconnexion = role(QPushButton("Se déconnecter"), 'tertiaire')
        self.bouton_deconnexion.clicked.connect(self.se_deconnecter)
        boutons.addWidget(self.bouton_connexion)
        boutons.addWidget(self.bouton_deconnexion)
        boutons.addStretch(1)
        colonne.addLayout(boutons)
        mise_en_page.addWidget(carte)

        # --- 1. Site
        self.carte_site, colonne = _carte("Site", 1)
        self.filtre_site = QComboBox()
        # Le libellé long d'un site ne doit pas élargir le panneau.
        self.filtre_site.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.filtre_site.setMinimumContentsLength(12)
        self.filtre_site.currentIndexChanged.connect(self._site_choisi)
        colonne.addWidget(self.filtre_site)
        actions = QHBoxLayout()
        self.bouton_sites = role(QPushButton("Charger le contour"), 'tertiaire')
        self.bouton_sites.setToolTip("Le site choisi — ou tous vos sites — dans une couche.")
        self.bouton_sites.clicked.connect(self.charger_sites)
        actions.addWidget(self.bouton_sites)
        actions.addStretch(1)
        colonne.addLayout(actions)
        mise_en_page.addWidget(self.carte_site)

        # --- 2. Plan de gestion
        self.carte_plan, colonne = _carte("Plan de gestion", 2)
        self.recherche = QLineEdit()
        self.recherche.setPlaceholderText("Rechercher un plan…")
        self.recherche.setClearButtonEnabled(True)
        self.recherche.textChanged.connect(self._afficher_plans)
        colonne.addWidget(self.recherche)
        self.liste = QListWidget()
        self.liste.setWordWrap(True)
        self.liste.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.liste.setMinimumHeight(140)
        self.liste.currentItemChanged.connect(lambda *_: self._plan_choisi_change())
        colonne.addWidget(self.liste, 1)
        self.vide_plans = role(QLabel(), 'mention')
        self.vide_plans.setWordWrap(True)
        colonne.addWidget(self.vide_plans)
        mise_en_page.addWidget(self.carte_plan, 1)

        # --- 3. Couches
        self.carte_couches, colonne = _carte("Couches", 3)
        self.aide_couches = role(QLabel("Choisissez un plan pour voir ses couches."), 'mention')
        self.aide_couches.setWordWrap(True)
        colonne.addWidget(self.aide_couches)
        self.liste_couches = QListWidget()
        self.liste_couches.setWordWrap(True)
        self.liste_couches.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.liste_couches.setMinimumHeight(250)
        self.liste_couches.itemChanged.connect(lambda *_: self._maj_boutons())
        colonne.addWidget(self.liste_couches)
        cocher = QHBoxLayout()
        self.bouton_tout = role(QPushButton("Tout cocher"), 'tertiaire')
        self.bouton_tout.clicked.connect(lambda: self._cocher_tout(True))
        self.bouton_rien = role(QPushButton("Tout décocher"), 'tertiaire')
        self.bouton_rien.clicked.connect(lambda: self._cocher_tout(False))
        cocher.addWidget(self.bouton_tout)
        cocher.addWidget(self.bouton_rien)
        cocher.addStretch(1)
        colonne.addLayout(cocher)
        # L'un sous l'autre : le panneau reste utilisable étroit.
        self.bouton_plan = role(QPushButton("Charger la sélection"), 'primaire')
        self.bouton_plan.clicked.connect(self.charger_plan)
        self.bouton_ouvrir = role(QPushButton("Ouvrir dans CICADA"), 'secondaire')
        self.bouton_ouvrir.clicked.connect(self.ouvrir_plan)
        colonne.addWidget(self.bouton_plan)
        colonne.addWidget(self.bouton_ouvrir)
        mise_en_page.addWidget(self.carte_couches)

        defilement = QScrollArea()
        defilement.setWidgetResizable(True)
        defilement.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        defilement.setWidget(corps)
        self.setWidget(defilement)
        charte.appliquer(defilement)  # la barre de défilement du panneau est hors de `corps`
        self._maj_etat()

    # ------------------------------------------------------------ messages

    def _info(self, texte, niveau=Qgis.MessageLevel.Info):
        self.iface.messageBar().pushMessage("CICADA", texte, level=niveau, duration=6)
        QgsMessageLog.logMessage(texte, JOURNAL, niveau)

    def _echec(self, exc):
        if isinstance(exc, SessionExpiree):
            self.session = None
            self._maj_etat()
        self._info(str(exc), Qgis.MessageLevel.Warning)

    # ------------------------------------------------------------ connexion

    def _nouvelle_session(self):
        session = Session(self.url.text(), transport_qgis)
        url = session.url

        def conserver(jeton):
            if memoire.lire('conserver', False) in (True, 'true'):
                memoire.conserver_jeton(url, jeton or '')

        session.sur_nouveau_rafraichissement = conserver
        return session

    def reprendre(self):
        """Au démarrage : reprend la session conservée, sans rien demander si elle n'existe pas."""
        if not self.url.text() or memoire.lire('conserver', False) not in (True, 'true'):
            return
        try:
            session = self._nouvelle_session()
            jeton = memoire.jeton_conserve(session.url)
            if not jeton:
                return
            with Occupe():
                session.reprendre(jeton)
            self._ouvert(session)
        except ErreurCicada as exc:
            QgsMessageLog.logMessage(f"Session non reprise : {exc}", JOURNAL, Qgis.MessageLevel.Info)

    def se_connecter(self):
        try:
            session = self._nouvelle_session()
            with Occupe():
                dialogue = DialogueConnexion(session, memoire.lire('conserver', False) in (True, 'true'), self)
        except ErreurCicada as exc:
            self._echec(exc)
            return
        if not dialogue.exec():
            return
        memoire.ecrire('url', session.url)
        self.url.setText(session.url)
        memoire.ecrire('conserver', dialogue.conserver.isChecked())
        if dialogue.conserver.isChecked():
            if not memoire.conserver_jeton(session.url, session.rafraichissement):
                self._info("Le jeton n'a pas pu être conservé (mot de passe maître de QGIS non saisi).",
                           Qgis.MessageLevel.Warning)
        else:
            memoire.conserver_jeton(session.url, '')
        self._ouvert(session)

    def _ouvert(self, session):
        self.session = session
        try:
            with Occupe():
                self.contrat = session.contrat()
                self._charger_listes()
        except ErreurCicada as exc:
            self._echec(exc)
        self._maj_etat()

    def se_deconnecter(self):
        if self.session is not None:
            with Occupe():
                self.session.deconnexion()
            memoire.conserver_jeton(self.session.url, '')
        self.session = self.contrat = self._plan_charge = None
        self._plans = []
        self.liste.clear()
        self.liste_couches.clear()
        self.filtre_site.clear()
        self._maj_etat()

    def _maj_etat(self):
        connecte = self.session is not None and self.session.connectee
        pret = connecte and self.contrat is not None
        self.bouton_connexion.setVisible(not connecte)
        self.bouton_deconnexion.setVisible(connecte)
        self.url.setVisible(not connecte)
        for carte in (self.carte_site, self.carte_plan, self.carte_couches):
            carte.setEnabled(pret)
        if connecte:
            u = self.session.utilisateur or {}
            nom = ' '.join(p for p in (u.get('prenom_role') or u.get('first_name'),
                                       u.get('nom_role') or u.get('last_name')) if p) or u.get('email') or ''
            instance = (self.contrat or {}).get('instance') or self.session.url
            self.etat.setText(f"Connecté : <b>{nom}</b><br><span style='color:{charte.GRIS_FONCE}'>"
                              f"{instance} — {self.session.url}</span>")
        else:
            self.etat.setText(f"<span style='color:{charte.GRIS_FONCE}'>Adresse de l'instance CICADA, puis "
                              f"connexion avec votre compte.</span>")
        self._maj_boutons()

    def _maj_boutons(self):
        plan = self._plan_choisi() is not None
        self.bouton_ouvrir.setEnabled(plan)
        cochees = len(self._cles_cochees())
        self.bouton_plan.setEnabled(cochees > 0)
        self.bouton_plan.setText(f"Charger la sélection ({cochees})" if cochees else "Charger la sélection")
        coch = self._cochables()
        self.bouton_tout.setEnabled(bool(coch))
        self.bouton_rien.setEnabled(bool(coch))
        site = self.filtre_site.currentData()
        self.bouton_sites.setText("Charger le contour du site" if site is not None else "Charger tous mes sites")

    # ------------------------------------------------------------ 1. site, 2. plan

    def _charger_listes(self):
        self._sites = self.session.sites()
        self._plans = self.session.plans()
        self.filtre_site.blockSignals(True)
        self.filtre_site.clear()
        self.filtre_site.addItem(f"Tous mes sites ({len(self._sites.get('features') or ())})", None)
        for entite in self._sites.get('features') or ():
            p = entite['properties']
            nombre = sum(1 for plan in self._plans if p['id_site'] in {s['id_site'] for s in plan['sites']})
            self.filtre_site.addItem(f"{p['nom']} — {nombre} plan{'s' if nombre > 1 else ''}", p['id_site'])
        self.filtre_site.blockSignals(False)
        self._afficher_plans()

    def _site_choisi(self):
        self._afficher_plans()

    def _afficher_plans(self):
        site = self.filtre_site.currentData()
        texte = self.recherche.text().strip().lower()
        choisi = (self._plan_choisi() or {}).get('id_pg')
        self.liste.blockSignals(True)
        self.liste.clear()
        for plan in self._plans:
            if site is not None and site not in {s['id_site'] for s in plan['sites']}:
                continue
            if texte and texte not in plan['nom'].lower():
                continue
            periode = f"{plan.get('annee_debut') or '?'}–{plan.get('annee_fin') or '?'}"
            element = QListWidgetItem(f"{plan['nom']}\n{STATUTS.get(plan['statut'], plan['statut'])} · {periode}")
            element.setToolTip(', '.join(s['nom'] for s in plan['sites']))
            element.setData(ROLE_DONNEE, plan)
            self.liste.addItem(element)
            if plan['id_pg'] == choisi:
                self.liste.setCurrentItem(element)
        self.liste.blockSignals(False)
        if self.liste.count():
            self.vide_plans.hide()
        else:
            self.vide_plans.setText("Aucun plan ne correspond." if texte else "Aucun plan de gestion sur ce site.")
            self.vide_plans.setVisible(bool(self._plans) or bool(texte))
        if (self._plan_choisi() or {}).get('id_pg') != choisi:
            self._plan_choisi_change()
        self._maj_boutons()

    def _plan_choisi(self):
        element = self.liste.currentItem()
        return element.data(ROLE_DONNEE) if element else None

    # ------------------------------------------------------------ 3. couches

    def _plan_choisi_change(self):
        plan = self._plan_choisi()
        self._plan_charge = None
        self.liste_couches.clear()
        if plan is None:
            self.aide_couches.setText("Choisissez un plan pour voir ses couches.")
            self._maj_boutons()
            return
        try:
            with Occupe():
                self._plan_charge = self.session.plan(plan['id_pg'])
        except ErreurCicada as exc:
            self.aide_couches.setText(str(exc))
            self._echec(exc)
            self._maj_boutons()
            return
        self._afficher_couches(plan)

    def _afficher_couches(self, plan):
        servies = {c['id']: c for c in self._plan_charge['couches']}
        deja = couches.couches_chargees(self._marque(plan))
        annoncees = [(c['id'], c['titre']) for c in (self.contrat or {}).get('couches') or ()] or COUCHES_PAR_DEFAUT
        self.liste_couches.blockSignals(True)
        for cle, titre in annoncees:
            element = QListWidgetItem()
            couche = servies.get(cle)
            nombre = sum(1 for e in couche['entites']['features'] if e.get('geometry')) if couche else 0
            if couche is None:
                element.setText(f"{titre}\n— réservée aux personnes liées au suivi du plan")
                element.setFlags(Qt.ItemFlag.NoItemFlags)
            elif not nombre:
                element.setText(f"{titre}\n— aucune emprise saisie")
                element.setFlags(Qt.ItemFlag.NoItemFlags)
            else:
                suffixe = " · déjà chargée" if cle in deja else ''
                element.setText(f"{couche['titre']}\n{nombre} entité{'s' if nombre > 1 else ''}{suffixe}")
                element.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable)
                element.setCheckState(Qt.CheckState.Checked if cle in COCHEES_PAR_DEFAUT and cle not in deja
                                      else Qt.CheckState.Unchecked)
            element.setData(ROLE_DONNEE, cle)
            self.liste_couches.addItem(element)
        self.liste_couches.blockSignals(False)
        disponibles = len(self._cochables())
        self.aide_couches.setText(
            f"{disponibles} couche{'s' if disponibles > 1 else ''} avec des emprises. Cochez celles à charger : "
            f"une couche déjà chargée est remplacée, les autres restent."
            if disponibles else "Ce plan n'a aucune emprise cartographiée.")
        self._maj_boutons()

    def _cochables(self):
        return [self.liste_couches.item(i) for i in range(self.liste_couches.count())
                if self.liste_couches.item(i).flags() & Qt.ItemFlag.ItemIsUserCheckable]

    def _cles_cochees(self):
        return [e.data(ROLE_DONNEE) for e in self._cochables() if e.checkState() == Qt.CheckState.Checked]

    def _cocher_tout(self, coche):
        self.liste_couches.blockSignals(True)
        for element in self._cochables():
            element.setCheckState(Qt.CheckState.Checked if coche else Qt.CheckState.Unchecked)
        self.liste_couches.blockSignals(False)
        self._maj_boutons()

    # ------------------------------------------------------------ chargement

    def _marque(self, plan):
        return f"{self.session.url}|plan-{plan['id_pg']}"

    def _zoomer(self, ajoutees):
        etendue = QgsRectangle()
        for couche in ajoutees:
            etendue.combineExtentWith(couche.extent())
        if etendue.isNull():
            return
        # Différé : dans un projet vide, QGIS recadre lui-même sur la première
        # couche ajoutée au tour suivant de la boucle d'événements. L'emprise est
        # lue avant : la couche peut avoir été remplacée entre-temps.
        crs = ajoutees[0].crs()
        QTimer.singleShot(0, lambda: self._cadrer(etendue, crs))

    def _cadrer(self, etendue, crs):
        canevas = self.iface.mapCanvas()
        transformation = QgsCoordinateTransform(crs, canevas.mapSettings().destinationCrs(),
                                                QgsProject.instance())
        cadre = transformation.transformBoundingBox(etendue)
        # Un point seul a une emprise nulle : on garde une marge visible.
        cadre.grow(max(cadre.width(), cadre.height()) * 0.1 or 500)
        canevas.setExtent(cadre)
        canevas.refresh()

    def charger_sites(self):
        site = self.filtre_site.currentData()
        try:
            with Occupe():
                sites = self.session.sites()
        except ErreurCicada as exc:
            self._echec(exc)
            return
        instance = (self.contrat or {}).get('instance') or self.session.url
        if site is None:
            nom, marque, titre = f"CICADA — mes sites ({instance})", f'{self.session.url}|sites', "Sites"
        else:
            sites = {**sites, 'features': [f for f in sites['features'] if f['properties']['id_site'] == site]}
            libelle = sites['features'][0]['properties']['nom'] if sites['features'] else str(site)
            nom, marque, titre = f"CICADA — {libelle}", f'{self.session.url}|site-{site}', "Contour du site"
        ajoutees = couches.charger(nom, marque, [(titre, sites, 'sites')])
        if not ajoutees:
            self._info("Aucun contour de site cartographié.")
            return
        self._zoomer(ajoutees)
        self._info(f"{len(sites['features'])} site(s) chargé(s).", Qgis.MessageLevel.Success)

    def charger_plan(self):
        plan = self._plan_choisi()
        cles = self._cles_cochees()
        if plan is None or self._plan_charge is None or not cles:
            return
        a_charger = [(c['titre'], c['entites'], c['id']) for c in self._plan_charge['couches'] if c['id'] in cles]
        ajoutees = couches.charger(f"CICADA — {plan['nom']}", self._marque(plan), a_charger)
        if not ajoutees:
            self._info(f"Les couches choisies de « {plan['nom']} » n'ont aucune emprise.")
            return
        self._zoomer(ajoutees)
        self._info(f"« {plan['nom']} » : {len(ajoutees)} couche(s) chargée(s).", Qgis.MessageLevel.Success)
        self._afficher_couches_apres_chargement(plan)

    def _afficher_couches_apres_chargement(self, plan):
        self.liste_couches.clear()
        self._afficher_couches(plan)

    def ouvrir_plan(self):
        plan = self._plan_choisi()
        if plan is not None and self.session is not None:
            QDesktopServices.openUrl(QUrl(self.session.url + plan['chemin']))
