# Build the final report PDF.
# Preferred: latexmk/pdflatex if installed; otherwise tectonic.
.PHONY: pdf clean figures
pdf:
	@if command -v latexmk >/dev/null 2>&1; then \
		latexmk -pdf -interaction=nonstopmode main.tex; \
	elif command -v pdflatex >/dev/null 2>&1; then \
		pdflatex -interaction=nonstopmode main.tex; \
		pdflatex -interaction=nonstopmode main.tex; \
	elif command -v tectonic >/dev/null 2>&1; then \
		tectonic main.tex; \
	elif [ -x "$$HOME/workspace/tools/tectonic" ]; then \
		"$$HOME/workspace/tools/tectonic" main.tex; \
	else \
		echo "No TeX found. Install TeX Live (pdflatex) or tectonic:"; \
		echo "  https://tectonic-typesetting.github.io/en-US/install.html"; \
		exit 1; \
	fi
	mv -f main.pdf final-report.pdf
figures:
	python3 make_figures.py
clean:
	rm -f main.aux main.log main.out main.toc main.pdf final-report.pdf
