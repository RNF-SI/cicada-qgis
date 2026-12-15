#!/usr/bin/env bash
# Construit l'archive à déposer sur plugins.qgis.org : dist/cicada_qgis-<version>.zip
# (un seul dossier racine, sans caches ni tests, comme l'exige le dépôt officiel).
set -euo pipefail
racine="$(cd "$(dirname "$0")/.." && pwd)"
version="$(sed -n 's/^version=//p' "$racine/cicada_qgis/metadata.txt")"
mkdir -p "$racine/dist"
archive="$racine/dist/cicada_qgis-$version.zip"
rm -f "$archive"
cd "$racine"
cp LICENSE cicada_qgis/LICENSE
trap 'rm -f "$racine/cicada_qgis/LICENSE"' EXIT
zip -qr "$archive" cicada_qgis -x '*/__pycache__/*' '*.pyc'
echo "$archive"
