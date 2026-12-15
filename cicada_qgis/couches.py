"""Couches QGIS à partir des FeatureCollections de l'API SIG de CICADA."""
import json

from qgis.core import (
    QgsCoordinateReferenceSystem,
    QgsFillSymbol,
    QgsJsonUtils,
    QgsLayerTreeGroup,
    QgsLineSymbol,
    QgsMarkerSymbol,
    QgsProject,
    QgsSingleSymbolRenderer,
    QgsVectorLayer,
)

from .noyau.geometries import TYPE_COUCHE, repartir

PROPRIETE = 'cicada'
#: Couleurs du kit UI CICADA (`_variables.scss`) ; #D48F49 est l'ocre du logo officiel.
STYLES = {
    'sites': {'remplissage': '2,83,89,30', 'trait': '#025359', 'epaisseur': '0.6'},
    'perimetre': {'remplissage': '0,0,0,0', 'trait': '#025359', 'epaisseur': '0.8', 'pointilles': True},
    'enjeux': {'remplissage': '192,227,207,140', 'trait': '#04854B', 'epaisseur': '0.4'},
    'actions': {'remplissage': '183,77,93,90', 'trait': '#B74D5D', 'epaisseur': '0.6'},
    'actions_annees': {'remplissage': '254,193,128,110', 'trait': '#D48F49', 'epaisseur': '0.5'},
    'realisations': {'remplissage': '4,133,75,110', 'trait': '#04854B', 'epaisseur': '0.6'},
}
LIBELLE_FAMILLE = {'Polygone': 'polygones', 'Ligne': 'lignes', 'Point': 'points'}
EXPRESSION_AFFICHAGE = 'coalesce("code" || \' — \', \'\') || coalesce("libelle", "nom", \'\')'


def _a_plat(entites):
    """Listes et objets en texte JSON : une couche QGIS n'a que des champs simples."""
    return [{**e, 'properties': {
        k: json.dumps(v, ensure_ascii=False) if isinstance(v, (list, dict)) else v
        for k, v in (e.get('properties') or {}).items()
    }} for e in entites]


def _symbole(famille, style):
    if famille == 'Polygone':
        return QgsFillSymbol.createSimple({
            'color': style['remplissage'], 'outline_color': style['trait'],
            'outline_width': style['epaisseur'], 'outline_style': 'dash' if style.get('pointilles') else 'solid',
        })
    if famille == 'Ligne':
        epaisseur = str(float(style['epaisseur']) * 2)
        return QgsLineSymbol.createSimple({'line_color': style['trait'], 'line_width': epaisseur})
    return QgsMarkerSymbol.createSimple({'color': style['trait'], 'outline_color': '255,255,255', 'size': '3'})


def couche_memoire(nom, famille, entites, cle_style):
    """Couche mémoire d'une seule famille de géométrie, ou None si rien ne se lit."""
    texte = json.dumps({'type': 'FeatureCollection', 'features': _a_plat(entites)})
    champs = QgsJsonUtils.stringToFields(texte)
    couche = QgsVectorLayer(f'{TYPE_COUCHE[famille]}?crs=EPSG:4326', nom, 'memory')
    fournisseur = couche.dataProvider()
    fournisseur.addAttributes(champs.toList())
    couche.updateFields()
    elements = []
    for element in QgsJsonUtils.stringToFeatureList(texte, couche.fields()):
        geometrie = element.geometry()
        if geometrie.isNull():
            continue
        geometrie.convertToMultiType()
        element.setGeometry(geometrie)
        elements.append(element)
    if not elements:
        return None
    fournisseur.addFeatures(elements)
    couche.updateExtents()
    couche.setCrs(QgsCoordinateReferenceSystem('EPSG:4326'))
    couche.setRenderer(QgsSingleSymbolRenderer(_symbole(famille, STYLES.get(cle_style, STYLES['actions']))))
    couche.setDisplayExpression(EXPRESSION_AFFICHAGE)
    couche.setReadOnly(True)
    return couche


def couches_de(titre, collection, cle_style):
    """[(famille, couche)] : une couche par famille de géométrie présente ; suffixe seulement s'il en faut plusieurs."""
    familles = repartir(collection)
    couches = []
    for famille, entites in familles.items():
        nom = titre if len(familles) == 1 else f'{titre} ({LIBELLE_FAMILLE[famille]})'
        couche = couche_memoire(nom, famille, entites, cle_style)
        if couche is not None:
            couches.append((famille, couche))
    return couches


#: Ordre dans la légende, du haut vers le bas : le détail au-dessus du contexte.
ORDRE_COUCHES = ('realisations', 'actions_annees', 'actions', 'enjeux', 'perimetre', 'sites')
ORDRE_FAMILLES = ('Point', 'Ligne', 'Polygone')


def _groupe(racine, nom, marque):
    """Le groupe de `marque` (un plan, ou « mes sites »), créé en tête s'il n'existe pas."""
    for enfant in racine.children():
        if isinstance(enfant, QgsLayerTreeGroup) and enfant.customProperty(PROPRIETE) == marque:
            enfant.setName(nom)
            return enfant
    groupe = racine.insertGroup(0, nom)
    groupe.setCustomProperty(PROPRIETE, marque)
    return groupe


def _rang_de(propriete):
    cle, _, famille = (propriete or '').rpartition('/')[2].rpartition('#')
    return (ORDRE_COUCHES.index(cle) if cle in ORDRE_COUCHES else len(ORDRE_COUCHES),
            ORDRE_FAMILLES.index(famille) if famille in ORDRE_FAMILLES else len(ORDRE_FAMILLES))


def _position(groupe, rang):
    """Index où insérer une couche de `rang` : avant la première de rang supérieur.

    On insère au bon endroit plutôt que de trier ensuite : retirer un nœud de l'arbre
    retire aussi sa couche du projet dès qu'aucun autre nœud ne la montre."""
    for index, enfant in enumerate(groupe.children()):
        couche = enfant.layer() if hasattr(enfant, 'layer') else None
        if couche is not None and _rang_de(couche.customProperty(PROPRIETE)) > rang:
            return index
    return len(groupe.children())


def charger(nom_groupe, marque, couches_api):
    """Ajoute au groupe de `marque` les couches demandées ; `couches_api` = [(titre, FeatureCollection, cle)].

    Une couche déjà chargée pour la même `marque` et la même `cle` est remplacée ; les
    autres couches du groupe restent. Rend les couches ajoutées (vide si aucune géométrie)."""
    ajoutees = []
    for titre, collection, cle in couches_api:
        for famille, couche in couches_de(titre, collection, cle):
            ajoutees.append((cle, famille, couche))
    if not ajoutees:
        return []
    projet = QgsProject.instance()
    groupe = _groupe(projet.layerTreeRoot(), nom_groupe, marque)
    remplacees = {cle for cle, _, _ in ajoutees}
    anciennes = [n.layerId() for n in groupe.findLayers()
                 if n.layer() and (n.layer().customProperty(PROPRIETE) or '').rpartition('#')[0]
                 in {f'{marque}/{c}' for c in remplacees}]
    if anciennes:
        projet.removeMapLayers(anciennes)
    for cle, famille, couche in ajoutees:
        propriete = f'{marque}/{cle}#{famille}'
        couche.setCustomProperty(PROPRIETE, propriete)
        projet.addMapLayer(couche, False)
        groupe.insertLayer(_position(groupe, _rang_de(propriete)), couche)
    groupe.setExpanded(True)
    return [couche for _, _, couche in ajoutees]


def couches_chargees(marque):
    """Clés des couches de `marque` présentes dans le projet."""
    cles = set()
    for couche in QgsProject.instance().mapLayers().values():
        propriete = couche.customProperty(PROPRIETE) or ''
        if propriete.startswith(marque + '/'):
            cles.add(propriete[len(marque) + 1:].rpartition('#')[0])
    return cles
