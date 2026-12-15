"""Vérificateur et défi PKCE (RFC 7636, méthode S256)."""
import base64
import hashlib
import secrets


def nouveau_verificateur():
    """64 caractères URL-safe (la RFC en demande 43 à 128)."""
    return secrets.token_urlsafe(48)


def defi(verificateur):
    empreinte = hashlib.sha256(verificateur.encode('ascii')).digest()
    return base64.urlsafe_b64encode(empreinte).rstrip(b'=').decode('ascii')
