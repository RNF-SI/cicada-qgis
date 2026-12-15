"""Point d'entrée de l'extension : menu, barre d'outils et panneau."""
import os

from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtGui import QIcon
from qgis.PyQt.QtWidgets import QAction

from .ui.panneau import PanneauCicada


class ExtensionCicada:
    def __init__(self, iface):
        self.iface = iface
        self.action = None
        self.panneau = None

    def initGui(self):  # noqa: N802 — API QGIS
        icone = QIcon(os.path.join(os.path.dirname(__file__), 'icon.svg'))
        self.action = QAction(icone, "CICADA — plans de gestion", self.iface.mainWindow())
        self.action.setCheckable(True)
        self.action.toggled.connect(self._basculer)
        self.iface.addToolBarIcon(self.action)
        self.iface.addPluginToWebMenu("CICADA", self.action)

        self.panneau = PanneauCicada(self.iface, self.iface.mainWindow())
        self.panneau.visibilityChanged.connect(self.action.setChecked)
        self.iface.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.panneau)
        self.panneau.hide()

    def _basculer(self, visible):
        if visible:
            self.panneau.show()
            self.panneau.raise_()
            if self.panneau.session is None:
                self.panneau.reprendre()
        else:
            self.panneau.hide()

    def unload(self):
        self.iface.removePluginWebMenu("CICADA", self.action)
        self.iface.removeToolBarIcon(self.action)
        if self.panneau is not None:
            self.iface.removeDockWidget(self.panneau)
            self.panneau.deleteLater()
            self.panneau = None
        self.action = None
