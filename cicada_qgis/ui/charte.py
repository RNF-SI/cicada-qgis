"""Charte graphique de CICADA (kit UI 11/2025) appliquée aux widgets Qt de l'extension.

Les valeurs reprennent les jetons de `frontend/src/assets/scss/_variables.scss` et
les règles de `docs/guides/DESIGN_SYSTEM.md` du dépôt CICADA : ne pas inventer de
couleur ici, et ne combiner texte et fond que selon le tableau WCAG AA de la charte.

Rôles de bouton (propriété Qt `role`) :
- `primaire`   : fond bleu-vert, texte blanc (`mat-flat-button color="primary"`) ;
- `secondaire` : bordure et texte bleu-vert, plein au survol (`mat-stroked-button`) ;
- `tertiaire`  : texte bleu-vert seul (`mat-button`).
"""
import os

from qgis.PyQt.QtCore import QSize, Qt
from qgis.PyQt.QtGui import QFontDatabase, QIcon
from qgis.PyQt.QtWidgets import QHBoxLayout, QLabel, QWidget

PRIMAIRE = '#025359'
PRIMAIRE_FONCE = '#013A3E'
JAUNE = '#FEC180'
SAUMON = '#F5B399'
TERRA_COTTA = '#B74D5D'
VERT_PALE = '#C0E3CF'
SUCCES = '#04854B'
ERREUR = '#E12329'
NOIR = '#343433'
GRIS_FONCE = '#746F6E'
GRIS = '#C6C6C6'
GRIS_CLAIR = '#E4E4E4'
BEIGE = '#F8F5F1'
BLANC = '#FFFFFF'

RAYON_SM = 4      # champs
RAYON_PILL = 22   # boutons

DOSSIER = os.path.dirname(os.path.dirname(__file__))
LOGO = os.path.join(DOSSIER, 'images', 'logo-cicada.svg')


_POLICES_CHARGEES = []


def charger_police():
    """Nunito, embarquée dans `fonts/` (Regular et Bold, licence OFL) ; une seule fois par session QGIS.

    Des fichiers à graisse fixe et non la police variable de Google Fonts : Qt n'en lit pas
    l'axe de graisse et retombe sur sa graisse la plus fine."""
    if _POLICES_CHARGEES:
        return
    dossier = os.path.join(DOSSIER, 'fonts')
    if os.path.isdir(dossier):
        for nom in sorted(os.listdir(dossier)):
            if nom.lower().endswith(('.ttf', '.otf')):
                _POLICES_CHARGEES.append(QFontDatabase.addApplicationFont(os.path.join(dossier, nom)))


FEUILLE = f"""
QWidget {{
    /* Qt ne transmet pas la police d'une feuille de style aux enfants : on la pose sur
       chaque widget. La feuille n'est appliquée qu'aux widgets de l'extension. */
    font-family: "Nunito", "Noto Sans", "Segoe UI", sans-serif;
    font-size: 10pt;
}}
QWidget#CicadaCorps, QDialog#CicadaConnexion {{
    background: {BEIGE};
    color: {NOIR};
}}
QLabel {{ color: {NOIR}; background: transparent; }}
QLabel[role="titre"] {{ color: {PRIMAIRE}; font-weight: 700; font-size: 11pt; }}
QLabel[role="surtitre"] {{
    color: {PRIMAIRE}; font-weight: 700; font-size: 8pt; letter-spacing: 1.5px;
}}
QLabel[role="mention"] {{ color: {GRIS_FONCE}; font-size: 9pt; }}
QLabel[role="erreur"] {{ color: {ERREUR}; }}
QLabel[role="info"] {{ color: {PRIMAIRE}; }}

QFrame[role="carte"] {{
    background: {BLANC};
    border: 1px solid {GRIS_CLAIR};
    border-radius: 14px;
}}

QPushButton {{
    font-family: "Nunito", "Noto Sans", "Segoe UI", sans-serif;
    font-weight: 700;
    border-radius: {RAYON_PILL // 2}px;
    padding: 6px 16px;
    min-height: 20px;
}}
QPushButton[role="primaire"] {{ background: {PRIMAIRE}; color: {BLANC}; border: 2px solid {PRIMAIRE}; }}
QPushButton[role="primaire"]:hover {{ background: {PRIMAIRE_FONCE}; border-color: {PRIMAIRE_FONCE}; }}
QPushButton[role="primaire"]:disabled {{ background: {GRIS}; color: {GRIS_FONCE}; border-color: {GRIS}; }}
QPushButton[role="secondaire"] {{ background: {BLANC}; color: {PRIMAIRE}; border: 2px solid {PRIMAIRE}; }}
QPushButton[role="secondaire"]:hover {{ background: {PRIMAIRE}; color: {BLANC}; }}
QPushButton[role="secondaire"]:disabled {{ background: {BLANC}; color: {GRIS}; border-color: {GRIS}; }}
QPushButton[role="tertiaire"] {{
    background: transparent; color: {PRIMAIRE}; border: none; padding: 4px 6px; text-decoration: underline;
}}
QPushButton[role="tertiaire"]:hover {{ background: {VERT_PALE}; }}
QPushButton[role="tertiaire"]:disabled {{ color: {GRIS}; }}

QLineEdit, QComboBox {{
    background: {BLANC};
    color: {NOIR};
    border: 1px solid {GRIS};
    border-radius: {RAYON_SM}px;
    padding: 5px 8px;
    selection-background-color: {VERT_PALE};
    selection-color: {NOIR};
}}
QLineEdit:focus, QComboBox:focus {{ border: 2px solid {PRIMAIRE}; }}
QLineEdit:disabled {{ color: {GRIS_FONCE}; background: {GRIS_CLAIR}; }}
QComboBox QAbstractItemView {{
    background: {BLANC}; color: {NOIR};
    selection-background-color: {VERT_PALE}; selection-color: {NOIR};
}}

QListWidget {{
    background: {BLANC};
    color: {NOIR};
    border: 1px solid {GRIS_CLAIR};
    border-radius: {RAYON_SM}px;
    outline: none;
}}
QListWidget::item {{ padding: 6px 4px; border-bottom: 1px solid {GRIS_CLAIR}; }}
QListWidget::item:selected {{ background: {VERT_PALE}; color: {NOIR}; }}
QListWidget::item:hover {{ background: {BEIGE}; }}
QListWidget::item:disabled {{ color: {GRIS_FONCE}; }}

QCheckBox {{ color: {NOIR}; spacing: 8px; }}
QListWidget::indicator, QCheckBox::indicator {{
    width: 14px; height: 14px; border: 2px solid {PRIMAIRE}; border-radius: 3px; background: {BLANC};
}}
QListWidget::indicator:checked, QCheckBox::indicator:checked {{ background: {PRIMAIRE}; }}
QListWidget::indicator:disabled {{ border-color: {GRIS}; background: {GRIS_CLAIR}; }}

QScrollArea {{ border: none; background: {BEIGE}; }}
QScrollBar:vertical {{ background: {BEIGE}; width: 10px; margin: 0; }}
QScrollBar::handle:vertical {{ background: {GRIS}; border-radius: 4px; min-height: 24px; }}
QScrollBar::handle:vertical:hover {{ background: {GRIS_FONCE}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: none; }}
"""


def appliquer(widget):
    charger_police()
    widget.setStyleSheet(FEUILLE)


def role(widget, valeur):
    widget.setProperty('role', valeur)
    return widget


def bandeau():
    """En-tête : logo officiel CICADA (`logo-cicada-2026.svg` du frontend)."""
    cadre = QWidget()
    ligne = QHBoxLayout(cadre)
    ligne.setContentsMargins(0, 0, 0, 4)
    logo = QLabel()
    logo.setPixmap(QIcon(LOGO).pixmap(QSize(132, 60)))
    logo.setToolTip("CICADA")
    ligne.addWidget(logo, 0, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
    ligne.addStretch(1)
    return cadre
