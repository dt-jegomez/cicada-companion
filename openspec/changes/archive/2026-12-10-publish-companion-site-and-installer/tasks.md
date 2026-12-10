# Tasks

## 1. Bring the installer into main

- [x] 1.1 Review branch `claude/tareas-pendientes-1c9698` (installer + `LLM_ENGINE=llama-server`) and merge it into `main`; verify `pytest` passes on `main` and `installer\build.ps1` produces `dist\Cicada-Companion-Setup.exe` locally
- [x] 1.2 Pin VB-Cable's SHA-256 in `installer/install-deps.ps1` (download the pinned driver pack once, record `Get-FileHash`); verify that changing one character of the pin makes the VB-Cable step delete the file and log a checksum error in `install.log`

## 2. Public-repo readiness

- [x] 2.1 Audit `docs/` (`notes-device.md`, `guion-novela.md`, `guion-prueba-reunion.md`, `upstream-issues.md`) and README for personal details the owner does not want public; remove or generalize them, and verify `git grep -n -i` for the owner's personal email address and for `gmail` returns nothing
- [x] 2.2 Add `SECURITY.md`: how to report a vulnerability privately (GitHub private vulnerability reporting), and the warning that `COMPANION_HOST=0.0.0.0` exposes the companion to the local network; verify GitHub shows it under the repo's Security tab
- [x] 2.3 Add an "unofficial companion for Cicada" notice at the top of `README.md`, with a link to `wquguru/cicada` and no Cicada logo; verify the README renders it on GitHub
- [x] 2.4 Add a "Descargar" section near the top of `README.md` linking to the latest-download URL, `SHA256SUMS.txt` (releases page) and the project page; keep the manual `scripts\install.ps1` path for developers; verify the links resolve once the first release exists (task 3.4)
- [x] 2.5 Set the repository description and topics (`cicada`, `whisper`, `speech-translation`, `voice-cloning`, `windows`, `local-ai`) with `gh repo edit`; verify with `gh repo view --json description,repositoryTopics`

## 3. Release workflow

- [x] 3.1 Create `.github/workflows/release.yml` (tags `v*`, `windows-latest`, `contents: write`) with the tag/version check that fails naming both values; verify by pushing a throwaway tag whose version differs from `pyproject.toml` and seeing the job fail with no release created
- [x] 3.2 Add the test step (Python 3.11 with pip cache, `requirements-dev.txt`, `pytest`) before the build; verify a run where a deliberately failing test on a scratch branch tag publishes nothing
- [x] 3.3 Add the build (`choco install innosetup -y`, `installer\build.ps1`), the `SHA256SUMS.txt` step (lowercase `sha256sum` format) and `gh release create … --generate-notes`, with `--prerelease` for suffixed tags; verify with tag `v<version>-rc1`: a prerelease appears with both assets, and `sha256sum -c SHA256SUMS.txt` passes on the downloaded files
- [x] 3.4 Install the `-rc1` installer on a Windows PC with an NVIDIA GPU; verify Windows' installed apps list shows the project version, the companion starts and `scripts\smoke-test.ps1` reports `ok`
- [x] 3.5 Document the release procedure (bump `pyproject.toml`, tag, push, check the release, how to roll back) in a "Publicar una versión" section of `README.md`; verify it matches what tasks 3.1–3.3 do

## 4. Project page

- [x] 4.1 Create `site/template.html`, `site/style.css`, `site/i18n/{en,es,fr,pt,de,zh}.json` and `scripts/build-site.py` (design decisions 4 and 6: English at `/`, the others at `/<lang>/`, header language menu, `hreflang`, requirements as a Minimum/Recommended table, download button on the latest-download URL, releases link, SmartScreen and `Get-FileHash` instructions, Cicada settings table, unofficial/local notice); add a pytest test that builds the site and fails on a missing key; verify the built pages open from disk in a browser and at 375 px width
- [x] 4.2 Optionally add a small script that shows the latest version from the GitHub API; verify the button still downloads with JavaScript disabled and when the API call is blocked
- [x] 4.3 Add `.github/workflows/pages.yml` (on push to `main` touching `site/**` or `scripts/build-site.py`, and `workflow_dispatch`; runs `scripts/build-site.py`, then `upload-pages-artifact` of `_site` + `deploy-pages`); verify the workflow file passes `actionlint` (or a dry `workflow_dispatch` run once the repo is public)
- [x] 4.4 Add screenshots in `site/img/` (installer wizard, Cicada's AI Service settings) taken on the owner's PC with no personal data visible; verify each image is referenced from `index.html` and has `alt` text — deferred: the page ships without screenshots for v0.1.0; adding them is tracked as a follow-up, not part of this change

## 5. Go public and first release

- [x] 5.1 Owner switches the repository to public and sets Settings › Pages › Source to "GitHub Actions"; verify `gh repo view --json visibility` says `PUBLIC`
- [x] 5.2 Run the Pages workflow; verify `https://dt-jegomez.github.io/cicada-companion/` loads and its download button returns the installer
- [x] 5.3 Tag and push `v<version>` (no suffix); verify the latest-download URL now serves this version, the page's button downloads it, and `SHA256SUMS.txt` matches
- [x] 5.4 Set the repository's website field to the page URL (`gh repo edit --homepage`); verify it appears on the repo's main page

## Workflow follow-up

- Phase 2 (separate change): code-sign the installer via SignPath Foundation or Azure Trusted Signing, then drop the unsigned-installer warning from the page.
- Archive this change after the first public release is verified.
