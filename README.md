# Extension QGIS « CICADA »

Charge dans QGIS, en lecture seule, les données géographiques d'une instance
[CICADA](https://github.com/RNF-SI/Cicada) (plans de gestion des espaces naturels
protégés), **avec les droits de l'utilisateur connecté** : ce qu'il ne voit pas dans
l'application ne sort pas vers QGIS.

Le panneau suit trois étapes :

1. **Site** — un de vos sites, ou tous ; « Charger le contour » met le(s) site(s) dans une couche.
2. **Plan de gestion** — les plans du site choisi, avec recherche.
3. **Couches** — les couches du plan, avec leur nombre d'entités : sites du plan, périmètre,
   enjeux, emprises prévues des actions (globales et par année), emprises réalisées (seulement
   pour qui peut lire les suivis du plan). On coche celles à charger.

Les couches d'un plan vont dans un même groupe, rangées du détail (réalisations) au contexte
(sites). Recharger une couche la remplace ; les autres couches du groupe restent. Les emprises
d'action peuvent mêler points, lignes et polygones : l'extension crée une couche par type.

L'interface suit la charte de CICADA (kit UI : couleurs, boutons primaire / secondaire /
tertiaire, logo officiel, police Nunito) — `cicada_qgis/ui/charte.py`.

La police Nunito est embarquée dans `cicada_qgis/fonts/` sous licence SIL OFL 1.1 (`OFL.txt`,
© The Nunito Project Authors). Les fichiers `Nunito-Regular.ttf` et `Nunito-Bold.ttf` sont des
instances à graisse fixe (400 et 700) de la police variable de Google Fonts
(`ofl/nunito/Nunito[wght].ttf`), produites par `fontTools.varLib.instancer` : Qt n'exploite pas
l'axe de graisse de la police variable et l'afficherait en ExtraLight.

QGIS **4** (Qt 6) minimum. Requiert une instance CICADA qui sert l'API `/api/sig/`
(contrat version 1).

## Connexion

L'extension interroge `GET /api/auth/mode/` et propose ce que l'instance accepte :

| Mode de l'instance | Ce que fait l'extension |
|---|---|
| Comptes CICADA | email ou identifiant + mot de passe (`/api/auth/login/`) |
| Comptes GeoNature / UsersHub | identifiant UsersHub + mot de passe (`/api/auth/login-geonature/`) |
| Fournisseur d'identité (Keycloak…) | ouvre le navigateur du poste ; le ticket revient sur `http://127.0.0.1:<port>/` et s'échange avec un vérificateur PKCE (RFC 8252) |

Rien n'est à déclarer de plus chez le fournisseur d'identité : il renvoie toujours vers
CICADA, qui seul redirige vers la boucle locale.

« Rester connecté » conserve le jeton de rafraîchissement dans la base
d'authentification de QGIS, **chiffré par le mot de passe maître**. Sans cette case,
rien n'est écrit sur le disque. Les mots de passe ne sont jamais conservés.

Une adresse `http://` n'est acceptée que pour `localhost` (développement).

## Développement

```bash
# Tests de la logique (sans QGIS)
uvx pytest

# Installer l'extension dans le profil QGIS 4 par un lien
ln -s "$PWD/cicada_qgis" ~/.local/share/QGIS/QGIS4/profiles/default/python/plugins/cicada_qgis
```

Le code est découpé en deux :

- `cicada_qgis/noyau/` — sans QGIS : session et jetons, PKCE, réception du ticket,
  répartition des géométries. Testé par `tests/`.
- `cicada_qgis/` (reste) — QGIS : transport réseau (`QgsBlockingNetworkRequest`, qui
  respecte le proxy et les certificats de QGIS), couches mémoire, panneau, connexion.

## Publication sur plugins.qgis.org

```bash
scripts/package.sh   # → dist/cicada_qgis-<version>.zip
```

Avant le premier dépôt : renseigner `email` dans `metadata.txt` (adresse de contact
réelle, exigée par le dépôt officiel), vérifier `homepage` / `tracker` / `repository`
(dépôt public), puis déposer l'archive sur https://plugins.qgis.org/plugins/add/ avec
un compte OSGeo. La version passe en `experimental=False` une fois l'extension éprouvée.

## Licence

GPL-3.0, comme CICADA.
