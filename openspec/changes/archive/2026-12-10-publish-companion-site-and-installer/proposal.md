# Proposal

## Why

Today the companion only reaches people who can clone a private repository, install Python 3.11 and run PowerShell
scripts by hand. The Inno Setup installer (`installer/`, on branch `claude/tareas-pendientes-1c9698`) already turns that
into one `Cicada-Companion-Setup.exe`, but there is no public place to download it from, nothing that builds it the same
way every time, and no page that tells a Cicada user what the companion is before they run an unsigned `.exe`. Making
the repository public is the moment to fix all three at once.

## What Changes

- **Release pipeline**: pushing a tag `vX.Y.Z` runs a GitHub Actions workflow on a Windows runner that runs the tests,
  builds `Cicada-Companion-Setup.exe` with `installer\build.ps1`, and publishes a GitHub Release with the installer and a
  `SHA256SUMS.txt`. The tag must match `version` in `pyproject.toml`, or the release is not published.
- **Stable download URL**: the asset keeps the same name in every release, so
  `https://github.com/dt-jegomez/cicada-companion/releases/latest/download/Cicada-Companion-Setup.exe` always points at
  the newest installer.
- **Project page**: one page built from a template in `site/` into six languages, published to GitHub Pages by its own workflow. It explains what the
  companion solves, the requirements (Windows, NVIDIA GPU with CUDA 12.4+ driver, Cicada, VB-Cable), the download button,
  what to expect from SmartScreen with an unsigned installer, how to point Cicada at the companion, and that everything
  runs locally. English by default, with full versions in Spanish, French, Portuguese, German and Chinese.
- **Public-repo readiness**: an explicit checklist done before the visibility switch — audit `docs/` for personal
  details, add `SECURITY.md`, set the repo description and topics, state clearly in the README and the page that this is
  an unofficial companion for Cicada (no Cicada logo or branding), and pin the one download in `install-deps.ps1` that has
  no SHA-256 yet (VB-Cable).
- **Phase 2 (not in this change's tasks)**: code signing of the installer (SignPath for open source, or Azure Trusted
  Signing) so SmartScreen stops warning.

Not in scope: a `irm … | iex` one-line installer (the `.exe` covers non-developers; developers keep `scripts\install.ps1`),
auto-update inside the companion, a custom domain, and any change to how the companion itself runs.

## Capabilities

### New Capabilities
- `release-distribution`: how a version of the companion becomes a downloadable, verifiable installer — tag rules,
  build, release assets, checksums and the stable latest-download URL.
- `project-site`: the public page that presents the companion and leads to the installer — content it must carry,
  where it is published, and how it stays in step with releases.

### Modified Capabilities
<!-- None: the companion's runtime behavior (meeting-notes, translation-glossary) does not change. -->

## Impact

- **Prerequisite**: the installer and the `LLM_ENGINE=llama-server` work it installs live on the unmerged branch
  `claude/tareas-pendientes-1c9698`; it has to be reviewed and merged into `main` before the release workflow can build
  anything.
- New files: `.github/workflows/release.yml`, `.github/workflows/pages.yml`, `site/` (HTML, CSS, images), `SECURITY.md`.
- Touched: `README.md` (download section, unofficial notice, link to the page), `installer/install-deps.ps1` (VB-Cable
  pin), possibly `docs/`.
- GitHub settings done by the owner: repository visibility to public, Pages source = GitHub Actions, description and
  topics. GitHub Pages on the free plan needs the repo to be public first.
- Dependencies: Inno Setup 6 on the CI runner (installed per run). No new runtime dependency for the companion.
