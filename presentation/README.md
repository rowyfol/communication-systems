# P006 Python source walkthrough (Slidev)

This is a focused presentation about **synthetic IQ generation** in the main Python package. It goes into `src/rf_receiver/synthetic.py`, uses only the necessary bit-to-symbol mapping from `src/rf_receiver/modulation.py`, and shows one test as evidence. It intentionally does not attempt to teach the full receiver, experiment runner, GNU Radio project, or MATLAB/Simulink companion.

## Publish with GitHub Pages

The repository workflow at `.github/workflows/deploy-slides.yml` builds the deck on GitHub Actions and deploys it to Pages. It does not require Slidev or Node.js to be installed on your computer.

1. Push this repository to GitHub on the `main` or `master` branch.
2. In the repository, open **Settings → Pages**. If Pages asks for a source, choose **GitHub Actions**.
3. Open **Actions** and wait for **Deploy Python presentation to GitHub Pages** to finish.
4. Open the Pages URL shown by the deploy job. For a project repository it is normally `https://<account>.github.io/<repository>/`.

The workflow builds with the repository-name base path, uses hash-based slide URLs for reliable refreshes, and excludes Slidev speaker notes from the published site. If this repository is named `<account>.github.io` (a user/organization site), change the build command's `--base` in `.github/workflows/deploy-slides.yml` from `/${{ github.event.repository.name }}/` to `/`.

## Optional local preview

Nothing needs to be installed locally just to publish through GitHub. If you later want to preview/edit the deck on your own computer, from this directory run:

```bash
npm install
npm run dev
```

For a local production build:

```bash
npm run build
npm run preview
```

## Editing the talk

- The slide deck and speaker notes are in `slides.md`.
- Local vector illustrations are in `assets/`; they are original project-specific diagrams and need no external image service.
- The sample Python is excerpted from the source paths and line ranges shown on the slides. If the Python source changes, refresh the excerpts before presenting.
- Replace the cover subtitle or add your name only if you want to. Keep statements about your personal contribution accurate and follow your course's authorship/AI-assistance rules.
- Speaker notes remain in the repository's Markdown source. `--without-notes` removes them from the built Pages artifact, not from a public repository's source files.

## Slidev references

- [Slidev guide: Building and Hosting](https://sli.dev/guide/hosting.html)
- [Visual-structure inspiration: PyCon APAC 2023 Slidev talk](https://github.com/peacock0803sz/slides/blob/7d41aa5e89ad8627cb68ae2cdbfe1681017b0408/talks/pyconapac2023/pyconapac2023.md)

The deck borrows the reference's code-talk rhythm (cover, framing, section breaks, code, summary, references) while using original project content, explanations, and vector artwork.
