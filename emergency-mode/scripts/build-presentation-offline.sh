#!/usr/bin/env bash
# Build final presentation with NO network: vendored theme + npm cache.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
if [ ! -f "$ROOT/emergency-mode/vendor/peacock0803sz-theme-watercolors-1.2.1.tgz" ]; then
  echo "== Packing vendored theme (tarball missing, e.g. fresh git clone) =="
  (cd "$ROOT/emergency-mode/vendor" && npm pack ./theme-watercolors --pack-destination .)
fi
cd "$ROOT/final-presentation"
echo "== Installing from local cache (offline) =="
cp "$ROOT/emergency-mode/presentation-offline/package.json" package.json
cp "$ROOT/emergency-mode/presentation-offline/package-lock.json" package-lock.json
cp "$ROOT/emergency-mode/presentation-offline/.npmrc" .npmrc
npm ci --offline
echo "== Building slides =="
npx slidev build slides.md
echo "== Exporting PDF =="
npx slidev export slides.md --format pdf --output final-presentation.pdf || \
  echo "PDF export failed (needs playwright chromium). The dist/ website build above still works: open dist/index.html or run: npx slidev slides.md"
echo "Done: final-presentation/dist/ and final-presentation/final-presentation.pdf"
