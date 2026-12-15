"""Répartition d'une FeatureCollection GeoJSON par famille de géométrie.

Une couche QGIS n'a qu'un type de géométrie, alors qu'une couche d'actions
CICADA peut mêler points, lignes et polygones (`GeometryField`).
"""

FAMILLES = {
    'Point': 'Point', 'MultiPoint': 'Point',
    'LineString': 'Ligne', 'MultiLineString': 'Ligne',
    'Polygon': 'Polygone', 'MultiPolygon': 'Polygone',
}
#: Type de couche mémoire QGIS de chaque famille (multi pour tout accueillir).
TYPE_COUCHE = {'Point': 'MultiPoint', 'Ligne': 'MultiLineString', 'Polygone': 'MultiPolygon'}
ORDRE = ('Polygone', 'Ligne', 'Point')


def _familles_de(geometrie):
    if not geometrie:
        return set()
    if geometrie.get('type') == 'GeometryCollection':
        familles = set()
        for partie in geometrie.get('geometries') or ():
            familles |= _familles_de(partie)
        return familles
    famille = FAMILLES.get(geometrie.get('type'))
    return {famille} if famille else set()


def _parties(geometrie, famille):
    """Une collection mixte est éclatée : chaque partie rejoint sa famille."""
    if geometrie.get('type') != 'GeometryCollection':
        return [geometrie]
    parties = []
    for partie in geometrie.get('geometries') or ():
        parties.extend(_parties(partie, famille) if partie.get('type') == 'GeometryCollection'
                       else [partie] if FAMILLES.get(partie.get('type')) == famille else [])
    return parties


def repartir(collection):
    """{famille: [entités]} dans l'ordre d'affichage (polygones dessous) ; entités sans géométrie ignorées."""
    familles = {}
    for entite in (collection or {}).get('features') or ():
        geometrie = entite.get('geometry')
        for famille in _familles_de(geometrie):
            for partie in _parties(geometrie, famille):
                familles.setdefault(famille, []).append({**entite, 'geometry': partie})
    return {f: familles[f] for f in ORDRE if f in familles}


def champs(entites):
    """Noms des attributs, dans l'ordre de première apparition."""
    vus = {}
    for entite in entites:
        for cle in (entite.get('properties') or {}):
            vus.setdefault(cle, None)
    return list(vus)
