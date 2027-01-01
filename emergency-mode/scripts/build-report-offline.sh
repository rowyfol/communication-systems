#!/usr/bin/env bash
# Build final report PDF with NO network.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT/final-report"
BUNDLE_TL="$(ls -d "$ROOT"/emergency-mode/bundle/texlive/bin/*/ 2>/dev/null | head -1 || true)"
if command -v pdflatex >/dev/null 2>&1 && [ -z "${FORCE_BUNDLE_TEX:-}" ]; then
  PDFLATEX="pdflatex"
elif [ -n "$BUNDLE_TL" ] && [ -x "${BUNDLE_TL}pdflatex" ]; then
  # Use bundled TeX Live. Its basic install lacks most hyphenation
  # languages, so keep English only and build the format file once.
  export PATH="${BUNDLE_TL}:$PATH"
  export TEXMFVAR="$ROOT/emergency-mode/bundle/texmf-var"
  export TEXMFCONFIG="$ROOT/emergency-mode/bundle/texmf-config"
  mkdir -p "$TEXMFVAR" "$TEXMFCONFIG"
  LANG_DAT="$ROOT/emergency-mode/bundle/texlive/texmf-dist/tex/generic/config/language.dat"
  if [ -f "$LANG_DAT" ] && grep -q '^german' "$LANG_DAT"; then
    python3 - "$LANG_DAT" <<'PY'
import pathlib, sys
p = pathlib.Path(sys.argv[1])
keep = ('english','usenglish','USenglish','=english','dumylang','nohyphenation','zerohyph')
out = []
for line in p.read_text().splitlines():
    s = line.strip()
    out.append(line if (not s or s.startswith('%') or s.startswith(keep)) else '%' + line)
p.write_text('\n'.join(out) + '\n')
PY
  fi
  if ! find "$TEXMFVAR" -name 'pdflatex.fmt' | grep -q .; then
    echo "== First run: building pdflatex format (offline) =="
    fmtutil-user --byfmt pdflatex >/dev/null
  fi
  PDFLATEX="${BUNDLE_TL}pdflatex"
else
  PDFLATEX=""
fi
if [ -n "$PDFLATEX" ]; then
  echo "== Using $PDFLATEX =="
  "$PDFLATEX" -interaction=nonstopmode main.tex >/dev/null
  "$PDFLATEX" -interaction=nonstopmode main.tex >/dev/null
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
