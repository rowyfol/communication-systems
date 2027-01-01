# Presentation offline overlay

Copy `package.json`, `package-lock.json` and `.npmrc` from this folder
into `final-presentation/` (replace its package.json), then run:

    cd final-presentation
    npm ci --offline
    npx slidev build slides.md
    npx slidev export slides.md --format pdf --output final-presentation.pdf

The theme comes from a local tarball packed from
`../emergency-mode/vendor/theme-watercolors` (no download). If the
.tgz is missing (fresh git clone), first run:
`cd ../emergency-mode/vendor && npm pack ./theme-watercolors --pack-destination .` All other packages come from the npm
cache in `../emergency-mode/bundle/npm-cache` (only in the big bundle).
Without the bundle, `npm ci --offline` works only if your normal npm
cache already has the packages from an earlier online install.
