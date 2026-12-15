"""Transport HTTP par le gestionnaire réseau de QGIS (proxy, certificats, journal réseau)."""
from qgis.core import QgsBlockingNetworkRequest
from qgis.PyQt.QtCore import QByteArray, QUrl
from qgis.PyQt.QtNetwork import QNetworkRequest

DELAI_MS = 120_000


def transport_qgis(methode, url, corps, entetes):
    """(statut HTTP, octets) — statut 0 si le serveur est injoignable."""
    requete = QNetworkRequest(QUrl(url))
    requete.setTransferTimeout(DELAI_MS)
    for nom, valeur in entetes.items():
        requete.setRawHeader(nom.encode(), valeur.encode())
    bloquante = QgsBlockingNetworkRequest()
    if methode == 'GET':
        bloquante.get(requete, forceRefresh=True)
    else:
        bloquante.post(requete, QByteArray(corps or b''))
    reponse = bloquante.reply()
    statut = reponse.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute)
    return int(statut or 0), bytes(reponse.content())
