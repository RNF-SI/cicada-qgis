"""Extension QGIS « CICADA » : charger les sites et les plans de gestion d'une instance CICADA."""


def classFactory(iface):  # noqa: N802 — API QGIS
    from .plugin import ExtensionCicada

    return ExtensionCicada(iface)
