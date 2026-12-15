"""Lecture de l'expiration d'un jeton JWT, sans vérifier sa signature.

La vérification est l'affaire du serveur ; le client lit seulement `exp` pour
rafraîchir le jeton d'accès avant qu'il soit refusé.
"""
import base64
import json
import time

MARGE = 60  # secondes : on rafraîchit un peu avant l'échéance


def expiration(jeton):
    """Horodatage `exp` du jeton, ou None s'il est illisible."""
    try:
        charge = jeton.split('.')[1]
        charge += '=' * (-len(charge) % 4)
        return int(json.loads(base64.urlsafe_b64decode(charge))['exp'])
    except (AttributeError, IndexError, KeyError, TypeError, ValueError):
        return None


def expire_bientot(jeton, maintenant=None):
    exp = expiration(jeton)
    if exp is None:
        return True
    return exp - MARGE <= (maintenant if maintenant is not None else time.time())
