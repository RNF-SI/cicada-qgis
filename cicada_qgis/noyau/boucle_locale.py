"""Réception du ticket de connexion sur http://127.0.0.1:<port>/ (RFC 8252).

Après la connexion chez le fournisseur d'identité, CICADA redirige le
navigateur du poste vers cette adresse avec `?ticket=…` (ou `?erreur=…`).
Le serveur n'écoute que la boucle locale, ne répond qu'une fois, puis s'arrête.
"""
import html
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlsplit

PAGE = """<!doctype html><html lang="fr"><head><meta charset="utf-8"><title>CICADA</title>
<style>body{{font-family:Nunito,system-ui,sans-serif;color:#343433;max-width:36rem;margin:4rem auto;padding:0 1rem}}
h1{{color:#025359;font-size:1.4rem}}</style></head>
<body><h1>{titre}</h1><p>{texte}</p></body></html>"""


class Receveur:
    def __init__(self):
        self.ticket = None
        self.erreur = None
        self._recu = threading.Event()
        receveur = self

        class Gestionnaire(BaseHTTPRequestHandler):
            def do_GET(self):  # noqa: N802 — API de http.server
                adresse = urlsplit(self.path)
                if adresse.path != '/':
                    self.send_error(404)
                    return
                params = {k: v[0] for k, v in parse_qs(adresse.query).items()}
                if params.get('ticket'):
                    receveur.ticket = params['ticket']
                    titre, texte = "Connexion réussie", "Vous pouvez fermer cet onglet et revenir dans QGIS."
                else:
                    receveur.erreur = params.get('erreur') or 'inconnue'
                    titre, texte = "Connexion refusée", "Revenez dans QGIS pour en connaître la raison."
                corps = PAGE.format(titre=html.escape(titre), texte=html.escape(texte)).encode('utf-8')
                self.send_response(200)
                self.send_header('Content-Type', 'text/html; charset=utf-8')
                self.send_header('Content-Length', str(len(corps)))
                self.send_header('Cache-Control', 'no-store')
                self.end_headers()
                self.wfile.write(corps)
                receveur._recu.set()

            def log_message(self, *args):  # silence : rien à écrire sur la console de QGIS
                pass

        self._serveur = HTTPServer(('127.0.0.1', 0), Gestionnaire)
        self._serveur.timeout = 0.5
        self.port = self._serveur.server_address[1]
        self._fil = threading.Thread(target=self._servir, daemon=True)

    def _servir(self):
        while not self._recu.is_set():
            serveur = self._serveur
            if serveur is None:
                return
            try:
                serveur.handle_request()
            except (OSError, ValueError):  # socket fermée par `arreter()`
                return

    def demarrer(self):
        self._fil.start()
        return self

    @property
    def termine(self):
        return self._recu.is_set()

    def attendre(self, delai):
        return self._recu.wait(delai)

    def arreter(self):
        self._recu.set()
        serveur, self._serveur = self._serveur, None
        if serveur is not None:
            serveur.server_close()
