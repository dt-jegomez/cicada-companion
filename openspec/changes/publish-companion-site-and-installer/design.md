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
- A build step for the site (no static-site generator, no npm).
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

### 4. Static page in `site/`, deployed by its own workflow
`site/index.html` + `site/style.css` + `site/img/` (screenshots of Cicada's settings and the installer wizard).
`.github/workflows/pages.yml` runs on pushes to `main` that touch `site/**` (and on manual dispatch) using
`actions/upload-pages-artifact` + `actions/deploy-pages`; Pages source = "GitHub Actions".
**Why:** no build tool to maintain, and the workflow means only `site/` is published, not the whole repo.
**Alternatives:** Jekyll from `/docs` (would mix the page with the project's internal docs and pull README-style pages
into the site); a separate `gh-pages` branch (another branch to keep in sync).

### 5. The page links to the latest-download URL and does not call the GitHub API
The button's `href` is the stable URL. **Why:** works without JavaScript, never hits API rate limits, and nothing to
update per release. Showing the current version number is optional: a small script may fetch
`api.github.com/repos/…/releases/latest` and fill in the version text, but the button must work if that call fails.

### 6. Content: Spanish page, English summary, README stays the manual
Sections, in order: what it solves (the three-problem table), requirements, download + SmartScreen + checksum, first
start (what the installer downloads, ≈ 10 GB, 15–40 min), configure Cicada (the settings table), privacy (all local),
FAQ/troubleshooting links into the README, English summary, footer with unofficial notice, MIT license and repo link.
**Why:** the README already has the full detail; the page is the entry point and should not duplicate it.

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
