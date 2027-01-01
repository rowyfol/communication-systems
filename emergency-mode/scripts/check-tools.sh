#!/usr/bin/env bash
# Check what tools are available for offline building. Changes nothing.
set -u
echo "== Emergency mode tool check =="
for tool in node npm python3 git zip unzip; do
  if command -v "$tool" >/dev/null 2>&1; then
    echo "OK   $tool : $($tool --version 2>&1 | head -1)"
  else
    echo "MISS $tool : not found"
  fi
done
if command -v pdflatex >/dev/null 2>&1; then
  echo "OK   pdflatex (system): $(pdflatex --version | head -1)"
else
  echo "MISS pdflatex (system)"
fi
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
BUNDLED="$(ls "$ROOT"/emergency-mode/bundle/texlive/bin/*/pdflatex 2>/dev/null | head -1)"
if [ -n "$BUNDLED" ]; then echo "OK   pdflatex (bundle): $BUNDLED"; else echo "MISS pdflatex (bundle): no bundle/texlive found"; fi
if command -v tectonic >/dev/null 2>&1; then echo "OK   tectonic: $(tectonic --version 2>&1 | head -1)"; else echo "MISS tectonic"; fi
python3 -c "import numpy, matplotlib; print('OK   python numpy', numpy.__version__, 'matplotlib', matplotlib.__version__)" 2>/dev/null || echo "MISS python numpy/matplotlib (only needed to regenerate report figures)"
echo "Done. Presentation needs node+npm. Report needs pdflatex or tectonic."
