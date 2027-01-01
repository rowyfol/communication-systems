# Report offline notes

`final-report/main.tex` needs pdflatex with these packages:
geometry, graphicx, xcolor, booktabs, amsmath, amssymb, listings,
caption, float, enumitem, fancyhdr, titlesec, tikz (pgf), hyperref.
All are in TeX Live "basic" + a few tlmgr packages, and all are inside
the bundled TeX Live in the big bundle (`bundle/texlive/`).

Figures: `final-report/figures/*.png` + `title-bg.jpg` (binary files,
included in the big bundle; in the git repo they regenerate with
`make figures`, which needs Python 3 + numpy + matplotlib).

Build offline:

    bash emergency-mode/scripts/build-report-offline.sh

It finds pdflatex in this order: system PATH, then
`emergency-mode/bundle/texlive/bin/*/pdflatex`, then tectonic.
