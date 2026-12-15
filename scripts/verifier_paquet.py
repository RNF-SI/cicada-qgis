"""Vérifie l'archive à déposer sur plugins.qgis.org, selon ses règles de validation.

    python3 scripts/verifier_paquet.py dist/cicada_qgis-0.1.0.zip [--tag v0.1.0]

Règles reprises de la documentation officielle (PyQGIS cookbook, « Releasing your
plugin » › Validation) et de plugins.qgis.org/docs/migrate-qgis4 :

- un seul dossier racine, nom ASCII (lettres, chiffres, _ et -), ne commençant pas par un chiffre ;
- metadata.txt, __init__.py et LICENSE (sans extension) présents ;
- métadonnées obligatoires renseignées, en UTF-8 ;
- compatibilité QGIS 4 déclarée par qgisMaximumVersion >= 4.0 (supportsQt6 n'est plus lu) ;
- aucun fichier compilé ni cache.
"""
import configparser
import re
import sys
import zipfile

OBLIGATOIRES = ('name', 'qgisMinimumVersion', 'description', 'about', 'version', 'author', 'email',
                'repository', 'tracker', 'homepage', 'category', 'icon')
CATEGORIES = {'Raster', 'Vector', 'Database', 'Mesh', 'Web', 'Plugins'}
INTERDITS = re.compile(r'(__pycache__/|\.pyc$|\.pyo$|\.so$|\.dll$|\.exe$|__MACOSX/|\.DS_Store$)')


def erreurs(chemin, tag=None):
    problemes = []
    with zipfile.ZipFile(chemin) as archive:
        noms = archive.namelist()
        racines = {n.split('/', 1)[0] for n in noms}
        if len(racines) != 1:
            return [f"un seul dossier racine attendu, trouvé : {sorted(racines)}"]
        racine = racines.pop()
        if not re.fullmatch(r'[A-Za-z_-][A-Za-z0-9_-]*', racine):
            problemes.append(f"nom de dossier invalide : {racine!r}")
        for obligatoire in ('metadata.txt', '__init__.py', 'LICENSE'):
            if f'{racine}/{obligatoire}' not in noms:
                problemes.append(f"fichier manquant : {racine}/{obligatoire}")
        problemes += [f"fichier à exclure : {n}" for n in noms if INTERDITS.search(n)]
        if f'{racine}/metadata.txt' not in noms:
            return problemes
        try:
            texte = archive.read(f'{racine}/metadata.txt').decode('utf-8')
        except UnicodeDecodeError:
            return problemes + ["metadata.txt n'est pas en UTF-8"]

    meta = configparser.ConfigParser(interpolation=None)
    meta.optionxform = str
    meta.read_string(texte)
    general = meta['general'] if meta.has_section('general') else {}
    problemes += [f"métadonnée manquante : {cle}" for cle in OBLIGATOIRES if not general.get(cle, '').strip()]
    if general.get('category') and general['category'] not in CATEGORIES:
        problemes.append(f"catégorie inconnue : {general['category']}")
    if general.get('icon') and f"{racine}/{general['icon']}" not in noms:
        problemes.append(f"icône introuvable dans l'archive : {general['icon']}")
    if 'supportsQt6' in general:
        problemes.append("supportsQt6 n'est plus lu par QGIS : le retirer")
    try:
        maximum = float(general.get('qgisMaximumVersion') or general.get('qgisMinimumVersion') or 0)
    except ValueError:
        maximum = 0
    if maximum < 4.0:
        problemes.append("qgisMaximumVersion < 4.0 : l'extension ne serait pas listée pour QGIS 4")
    if '@example.' in general.get('email', ''):
        problemes.append("adresse email de contact provisoire")
    if tag is not None and tag.lstrip('v') != general.get('version'):
        problemes.append(f"le tag {tag} ne correspond pas à version={general.get('version')}")
    return problemes


if __name__ == '__main__':
    arguments = sys.argv[1:]
    tag = None
    if '--tag' in arguments:
        index = arguments.index('--tag')
        tag = arguments[index + 1]
        del arguments[index:index + 2]
    if len(arguments) != 1:
        sys.exit(__doc__)
    trouves = erreurs(arguments[0], tag)
    for probleme in trouves:
        print(f"✗ {probleme}")
    if trouves:
        sys.exit(1)
    print(f"✓ {arguments[0]} conforme aux règles de validation de plugins.qgis.org")
