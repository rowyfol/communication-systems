# P006 Final Report (LaTeX)

## Build the PDF yourself

```bash
make pdf        # produces final-report.pdf
make clean      # remove build files
make figures    # regenerate figures/ from results data (needs pandas, matplotlib)
```

The Makefile tries, in order: `latexmk`, `pdflatex` (run twice for the
table of contents), `tectonic`, then `~/workspace/tools/tectonic`.

Manual build with pdflatex:

```bash
pdflatex -interaction=nonstopmode main.tex
pdflatex -interaction=nonstopmode main.tex   # second run: TOC + references
mv main.pdf final-report.pdf
```

No BibTeX step is needed: references are written directly in `main.tex`
(`thebibliography`), so there is no `.bib` file to process.

If you have no TeX installed: install TeX Live / MiKTeX (gives
`pdflatex`), or the single-binary `tectonic`
(https://tectonic-typesetting.github.io/en-US/install.html).

## Before submitting

- Fill in the student number: search `StudentNumber` in `main.tex`
  (title page placeholder is marked in red).
- Figures marked "simulation" in captions are illustrations; results
  figures are measured from `results/summary.csv` in the main repo.
