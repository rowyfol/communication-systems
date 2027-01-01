#!/usr/bin/env bash
# Regenerate emergency-mode-bundle.zip (run while ONLINE, from repo root
# that contains final-presentation/, final-report/, emergency-mode/).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"
mkdir -p emergency-mode/bundle/npm-cache
echo "== Populating npm cache with a real install =="
cd final-presentation
cp ../emergency-mode/presentation-offline/package.json package.json
cp ../emergency-mode/presentation-offline/package-lock.json package-lock.json
npm ci --cache ../emergency-mode/bundle/npm-cache
cd "$ROOT"
if [ -d "$HOME/workspace/tools/texlive" ] && [ ! -d emergency-mode/bundle/texlive ]; then
  echo "== Copying TeX Live into bundle =="
  cp -r "$HOME/workspace/tools/texlive" emergency-mode/bundle/texlive
fi
echo "== Zipping =="
rm -f emergency-mode-bundle.zip
zip -qr emergency-mode-bundle.zip emergency-mode final-presentation final-report \
  -x "final-presentation/node_modules/*" "final-presentation/dist/*"
ls -lh emergency-mode-bundle.zip
echo "Upload emergency-mode-bundle.zip to Google Drive as the offline backup."
