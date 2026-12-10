# Design

## Context

- The repository `dt-jegomez/cicada-companion` is private. Its history was rewritten so that every commit uses the
  owner's GitHub `noreply` address; no personal email remains. Tracked files hold no secrets: `.env`, `voices/*`,
  `glossary.txt` and debug output are ignored.
- The installer exists on the unmerged branch `claude/tareas-pendientes-1c9698`: `installer/cicada-companion.iss`
  (Inno Setup 6, per-user, no admin), `installer/build.ps1` (finds `ISCC.exe`, reads `version` from `pyproject.toml`,
  writes `dist\Cicada-Companion-Setup.exe`, about 2 MB) and `installer/install-deps.ps1` (downloads uv/Python 3.11,
  PyTorch, llama.cpp CUDA, Qwen3.5-4B GGUF and the models). Files it fetches by URL itself (uv, llama.cpp, the GGUF,
  VB-Cable) are checked against a pinned SHA-256 (VB-Cable's pin was empty and is added by this change); pip packages
  and Hugging Face models (Whisper, voice, OPUS-MT) are not pinned and rely on HTTPS. The same commit adds `LLM_ENGINE=llama-server`, which the installer configures by default.
- There is no `.github/` folder yet: no CI of any kind.
- Tests run on CPU and fake `torch` and `chatterbox`; they need `requirements-dev.txt` (which pulls `faster-whisper` and
  the `nvidia-*` wheels, about 1 GB, though no GPU is used).
- GitHub Pages on the free plan only serves public repositories, so the page cannot go live before the visibility switch.

## Goals / Non-Goals

**Goals:**
- A release is one command: `git tag v0.2.0 && git push origin v0.2.0`.
- Nothing in the page needs editing when a new version ships.
- No new tooling for the owner to learn: plain HTML/CSS, the existing `build.ps1`, GitHub's own hosting.

**Non-Goals:**
- Code signing (phase 2, see Risks).
- A static-site generator or npm: the site build is one stdlib Python script.
- Running GPU or end-to-end tests in CI; the release gate is the CPU test suite.

## Decisions

### 1. GitHub Releases host the installer
The `.exe` is attached to a GitHub Release. **Why:** free, no size worry (≈ 2 MB; the limit is 2 GB per file), versioned,
and `releases/latest/download/<name>` gives a permanent URL for free.
**Alternatives:** GitHub Pages serving the `.exe` (no versions, bloats the Pages artifact); an external host or CDN (cost
and one more account); winget/Chocolatey (worth it later, but they also want a signed installer and a stable release
history first).

### 2. One release workflow on `windows-latest`, triggered by `v*` tags
`.github/workflows/release.yml`, `on: push: tags: ['v*']`, `permissions: contents: write`. Steps:
1. Check out; parse the tag (`v0.2.0` or `v0.2.0-rc1`) and compare its `X.Y.Z` with `pyproject.toml`; fail with both
   values in the message on mismatch.
2. `actions/setup-python` 3.11 with pip cache, `pip install -r requirements-dev.txt`, `pytest`.
3. `choco install innosetup -y` (Chocolatey is preinstalled on the runner; faster and more scriptable than winget there),
   then `installer\build.ps1`. `build.ps1` already finds ISCC under `Program Files (x86)`.
4. `Get-FileHash` → `SHA256SUMS.txt` in `sha256sum` format (`<hash>  Cicada-Companion-Setup.exe`, lowercase).
5. `gh release create $tag dist\Cicada-Companion-Setup.exe SHA256SUMS.txt --generate-notes`, adding `--prerelease` when
   the tag has a suffix. `gh` and `GITHUB_TOKEN` avoid a third-party release action.

**Why one job, not build + test jobs:** the suite is short and the Windows runner is the slowest part to start; a second
job would double that startup for no gain. Tests run on Windows because the companion only targets Windows.

### 3. The installer's version comes from the tag check, not from a second source
`build.ps1` already passes `pyproject.toml`'s `version` to ISCC as `AppVersion`. Because step 1 refuses any tag that
does not match it, the installer, the release and the project always agree, with one place (`pyproject.toml`) to bump.

### 4. One template, one strings file per language, built by a stdlib script
`site/template.html` holds the page once, with `{{key}}` placeholders; `site/i18n/<lang>.json` holds the text for `en`,
`es`, `fr`, `pt`, `de` and `zh`; `site/style.css` and `site/img/` are shared. `scripts/build-site.py` (Python stdlib
only) writes `_site/index.html` (English) and `_site/<lang>/index.html`, copies the assets, and fails naming the
language and key when any string is missing or unused. `_site/` is not committed. `.github/workflows/pages.yml` runs the
script on pushes to `main` that touch `site/**` or the script (and on manual dispatch), then
`actions/upload-pages-artifact` + `actions/deploy-pages`; Pages source = "GitHub Actions". A pytest test builds the site
too, so a missing translation also fails the normal test run.
**Why:** six hand-kept copies of the same page drift apart as soon as one section changes; a template keeps the
structure in one place and leaves translators only text. A 60-line script needs no toolchain.
**Alternatives:** six static HTML files (simplest, but every layout edit is six edits); a JavaScript language switch on
one page (one URL per language is lost, and the page needs JS to be readable); Jekyll or Hugo (a toolchain for one
page); Jekyll from `/docs` (would mix the page with the project's internal docs).

### 5. The page links to the latest-download URL and does not call the GitHub API
The button's `href` is the stable URL. **Why:** works without JavaScript, never hits API rate limits, and nothing to
update per release. Showing the current version number is optional: a small script may fetch
`api.github.com/repos/…/releases/latest` and fill in the version text, but the button must work if that call fails.

### 6. Content: English at the root, five more languages, README stays the manual
Sections, in order: what it solves (the problem table), system requirements (Minimum / Recommended table, as games
show it), install (download, checksum, SmartScreen, options, ≈ 10 GB, 15–40 min), configure Cicada (the settings
table), privacy (all local), help links into the README, footer with unofficial notice, MIT license and repo link.
Languages: English at `/`, then `/es/`, `/fr/`, `/pt/` (Brazilian), `/de/`, `/zh/` (Simplified, the language of
Cicada's own community). Each page has a header language menu (`<details>`, no JavaScript) and `hreflang` alternates.
Translations are written for this change, not machine output pasted in; a native speaker's review is welcome later.
Requirements values: the only tested machine is an RTX 4060 Laptop 8 GB / i9-13900HX / 64 GB RAM / Windows 11, and the
README measures VRAM (≈ 7.8 GB peak with everything loaded, the voice ≈ 2 GB of it). Minimum GPU = that 8 GB card;
Recommended (12 GB) and the CPU/RAM/disk rows are estimates, labelled as such on the page. The minimum GPU generation
is RTX 30: the installer sets the voice to bfloat16, which older cards do not run natively.
**Why:** the README already has the full detail; the page is the entry point and should not duplicate it. English
first reaches the most Cicada users; Spanish keeps the audience the project started with; Chinese reaches Cicada's
own users.

### 7. Public-repo readiness is a checklist, not automation
Audit of `docs/`, `SECURITY.md`, description/topics, unofficial notice and the VB-Cable pin are done once by hand before
the switch. Turning the repository public and enabling Pages are done by the owner in GitHub's settings.

## Risks / Trade-offs

- [Unsigned installer triggers SmartScreen; some users will stop there] → The page explains the warning and the checksum
  check. Phase 2: apply to SignPath Foundation (free for OSS) or use Azure Trusted Signing (~USD 10/month), then add a
  signing step between build and hash.
- [The installer depends on the unmerged `llama-server` work] → Merge `claude/tareas-pendientes-1c9698` first, after its
  own review; the release workflow is useless without it.
- [Third-party URLs pinned in `install-deps.ps1` can disappear (Hugging Face, llama.cpp releases, VB-Audio)] → Pins make
  failure loud rather than silent; `install.log` + "Reparar" let users retry after a fix ships as a new release.
- [VB-Cable is fetched from the vendor at install time with no pin] → Pin its SHA-256 before the first public release. The
  driver is downloaded from VB-Audio, never redistributed in the release.
- [pip packages and Hugging Face models are not pinned: a compromised or changed upstream file would be installed] →
  Accepted for now and stated in the README and `SECURITY.md`. A later change can add `pip --require-hashes` with a
  lock file and pin Hugging Face models to a commit `revision`.
- [`requirements-dev.txt` pulls ~1 GB of `nvidia-*` wheels on CI] → pip cache keyed on the requirements files; acceptable
  for a tag-only workflow.
- [Rewritten history: old clones no longer match] → Already done; noted for anyone who had a clone.
- [A bad release becomes "latest" immediately] → Use `-rc` tags (prereleases) to try an installer first; to roll back,
  delete or mark the bad release as prerelease so `latest` falls back to the previous one.

## Migration Plan

1. Merge the installer branch into `main`.
2. Land the readiness fixes, the two workflows and `site/` on `main` while still private (the release workflow can be
   tested there with a `v0.1.0-rc1` tag; Pages waits).
3. Owner switches the repository to public and sets Pages source to GitHub Actions; re-run the Pages workflow.
4. Tag `v0.1.0` (or the version `pyproject.toml` holds then) and check the page's button downloads it.

Rollback: switching the repo back to private takes the page and the downloads offline; deleting a release removes it from
`latest`.

## Open Questions

- Screenshots for the page: real captures from the owner's PC (Cicada settings, installer wizard) are needed; they can
  be added after the first version of the page without changing its structure.
