# Emergency mode — no international connectivity

Goal: edit and rebuild the final presentation and final report with
**no internet at all**. No npm downloads, no theme download, no TeX
package downloads.

## What's inside

- `vendor/theme-watercolors/` — the Slidev watercolors theme, copied
  into the repo. Background images are the optimized small versions
  (140–250 KB each instead of 2–10 MB). Google Fonts imports are
  disabled, so nothing is fetched; system fonts are used instead.
- `vendor/peacock0803sz-theme-watercolors-1.2.1.tgz` — same theme
  packed as a tarball (npm installs this). If missing, recreate it:
  `cd emergency-mode/vendor && npm pack ./theme-watercolors --pack-destination .`
- `presentation-offline/` — package.json + package-lock.json + .npmrc
  that use the vendored theme and the local npm cache.
- `report-offline/` — TeX package list and notes for the report.
- `scripts/` — check-tools, build-presentation-offline,
  build-report-offline, make-bundle.
- `ci/` — GitHub Actions and GitLab CI configs (online backup builds).
- `bundle/` — **only in the big zip**: npm cache (all presentation
  packages) + TeX Live (for the report). Not in git (too big/binary).

## Scenario A — only the git repo, no bundle

You fetched/cloned the repo before the outage, but not the big zip.

Works offline:
- Editing `final-presentation/slides.md` and `final-report/main.tex`
  (plain text, any editor).
- Presentation build **if** your npm cache already has the packages
  from an earlier online `npm install` on this machine, and Node.js
  is installed. The theme itself is vendored, so that part is safe.
- Report build **if** TeX Live / MiKTeX / tectonic is already
  installed with the packages in `report-offline/tex-packages.txt`,
  and `final-report/figures/` exists (regenerate with
  `make figures`, needs Python + numpy + matplotlib).
- The ready-made PDFs already in the repo/Drive.

May still need internet in scenario A: first-time npm packages,
first-time TeX packages, Node/TeX installation itself.

## Scenario B — big bundle zip downloaded before the outage

Download `emergency-mode-bundle.zip` from Google Drive while online
and keep it on your laptop/USB. It contains `emergency-mode/`
(including `bundle/npm-cache` + `bundle/texlive`),
`final-presentation/` and `final-report/` complete with figures
and PDFs.

Then **nothing needs internet**, except installing Node.js itself
if your machine has none (keep a Node installer on the USB too).
TeX is inside the bundle, theme and all npm packages are inside.

## Rebuild the presentation offline

```bash
bash emergency-mode/scripts/check-tools.sh
bash emergency-mode/scripts/build-presentation-offline.sh
```

That installs from the local cache (`npm ci --offline`), builds
`final-presentation/dist/` and exports `final-presentation.pdf`.
Edit `final-presentation/slides.md`, re-run the script. For live
preview with speaker notes: `cd final-presentation && npx slidev slides.md`,
then press P. (Dev server is local; no network needed.)

## Rebuild the report offline

```bash
bash emergency-mode/scripts/build-report-offline.sh
```

Uses system pdflatex if present, else the bundled TeX Live, else
tectonic. Edit `final-report/main.tex` (fill in `\StudentNumber`),
re-run. Figures already exist in `final-report/figures/`; only
regenerate them (`make figures`) if you change results, which needs
Python + numpy + matplotlib.

## CI backup (when internet works but your machine doesn't)

- GitHub: copy `ci/github-actions.yml` to `.github/workflows/build.yml`.
- GitLab: copy `ci/.gitlab-ci.yml` to `.gitlab-ci.yml` in repo root.
  (GitLab's version of GitHub Actions is called GitLab CI/CD.)
Both build both PDFs and save them as downloadable artifacts on
every push to the presentation/report folders, or on manual run.

## Troubleshooting

- `npm ci --offline` says a package is not in cache: you are in
  scenario A without a warm cache. Use the bundle, or build online/CI.
- Theme tarball missing: pack it (command above), it is pure local.
- Slidev PDF export fails but build works: playwright chromium is
  missing; present from `dist/` or the dev server, PDF already exists.
- pdflatex not found: use the bundle, or tectonic, or CI.
- Fonts look slightly different offline: expected, Google Fonts are
  disabled in the vendored theme; layout and colors are unchanged.
- Wrong folder: scripts expect repo layout with `final-presentation/`,
  `final-report/`, `emergency-mode/` side by side.

## Sizes (approx.)

- emergency-mode in git (text): ~2 MB
- npm cache in bundle: ~460 MB · TeX Live in bundle: ~150 MB
- emergency-mode-bundle.zip: see Drive file size (several hundred MB)

## Regenerate the bundle (while online)

```bash
bash emergency-mode/scripts/make-bundle.sh
```

Then upload the new `emergency-mode-bundle.zip` to Google Drive.
