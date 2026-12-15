"""Réglages de l'extension (QgsSettings) et jeton conservé (base d'authentification chiffrée de QGIS)."""
import hashlib

from qgis.core import QgsApplication, QgsSettings

PREFIXE = 'cicada_qgis/'


def lire(cle, defaut=''):
    return QgsSettings().value(PREFIXE + cle, defaut)


def ecrire(cle, valeur):
    QgsSettings().setValue(PREFIXE + cle, valeur)


def _cle_jeton(url):
    return 'cicada_qgis/refresh/' + hashlib.sha256(url.encode()).hexdigest()[:16]


def jeton_conserve(url):
    """Jeton de rafraîchissement gardé pour cette instance, ou ''. Peut demander le mot de passe maître."""
    gestionnaire = QgsApplication.authManager()
    if not gestionnaire.masterPasswordIsSet() and not gestionnaire.masterPasswordHashInDatabase():
        return ''
    return gestionnaire.authSetting(_cle_jeton(url), '', True) or ''


def conserver_jeton(url, jeton):
    """Chiffré par le mot de passe maître de QGIS ; `jeton` vide = oublier. Rend False si impossible."""
    gestionnaire = QgsApplication.authManager()
    cle = _cle_jeton(url)
    if not jeton:
        if gestionnaire.existsAuthSetting(cle):
            gestionnaire.removeAuthSetting(cle)
        return True
    if not gestionnaire.setMasterPassword(True):
        return False
    return bool(gestionnaire.storeAuthSetting(cle, jeton, True))
