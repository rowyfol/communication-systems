#!/usr/bin/env bash
# Build final report PDF with NO network.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT/final-report"
PDFLATEX=""
if command -v pdflatex >/dev/null 2>&1; then PDFLATEX="pdflatex";
else PDFLATEX="$(ls "$ROOT"/emergency-mode/bundle/texlive/bin/*/pdflatex 2>/dev/null | head -1)"; fi
if [ -n "$PDFLATEX" ]; then
  echo "== Using $PDFLATEX =="
  "$PDFLATEX" -interaction=nonstopmode main.tex
  "$PDFLATEX" -interaction=nonstopmode main.tex
  mv -f main.pdf final-report.pdf
elif command -v tectonic >/dev/null 2>&1; then
  echo "== Using tectonic (note: first run may want network for packages) =="
  tectonic main.tex
  mv -f main.pdf final-report.pdf
else
  echo "ERROR: no pdflatex and no tectonic found."
  echo "Use the big bundle (contains TeX Live) or install TeX Live / tectonic while online."
  exit 1
fi
echo "Done: final-report/final-report.pdf"
