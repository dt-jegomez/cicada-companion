# release-distribution Specification

## Purpose

Turns a version of the companion into a downloadable, verifiable Windows installer that anyone can get from a stable
public URL, built the same way every time.

## Requirements

### Requirement: Release from a version tag
Pushing a git tag of the form `vX.Y.Z` or `vX.Y.Z-<suffix>` SHALL start a release build. A tag with a suffix (for
example `v0.3.0-rc1`) SHALL be published as a prerelease. Pushes without such a tag SHALL NOT publish a release.

#### Scenario: Tag starts a release
- **WHEN** the owner pushes the tag `v0.2.0`
- **THEN** a release build for version `0.2.0` starts without any other manual step

#### Scenario: Ordinary push does not release
- **WHEN** a commit is pushed to `main` without a version tag
- **THEN** no release is created or changed

### Requirement: Tag matches the project version
A release build SHALL fail without publishing anything when the tag's `X.Y.Z` part differs from `version` in
`pyproject.toml`, and its log SHALL name both values. A prerelease suffix is not compared.

#### Scenario: Mismatched tag
- **GIVEN** `pyproject.toml` says `version = "0.2.0"`
- **WHEN** the tag `v0.3.0` is pushed
- **THEN** the build fails, no release `v0.3.0` exists, and the log says the tag is `0.3.0` but the project is `0.2.0`

### Requirement: Tests gate the release
A release build SHALL run the project's test suite first and SHALL NOT publish a release when any test fails.

#### Scenario: Failing test blocks the release
- **WHEN** a version tag is pushed and one test fails
- **THEN** the build stops and no release or asset is published for that tag

### Requirement: Release assets
A published release SHALL carry the installer named exactly `Cicada-Companion-Setup.exe` and a `SHA256SUMS.txt` holding
its SHA-256 in `sha256sum` format. The installer SHALL report the release's version as its own version.

#### Scenario: Assets present and consistent
- **WHEN** release `v0.2.0` is published
- **THEN** it has `Cicada-Companion-Setup.exe` and `SHA256SUMS.txt`, the hash in the file matches the downloaded
  installer, and the installed program shows version `0.2.0` in Windows' installed apps list

### Requirement: Stable latest-download URL
The URL `https://github.com/dt-jegomez/cicada-companion/releases/latest/download/Cicada-Companion-Setup.exe` SHALL
always download the installer of the newest published, non-prerelease release.

#### Scenario: New release replaces the latest download
- **GIVEN** releases `v0.1.0` and then `v0.2.0` are published
- **WHEN** someone opens the latest-download URL
- **THEN** they get the `v0.2.0` installer

#### Scenario: Prerelease does not become latest
- **GIVEN** `v0.2.0` is the newest release
- **WHEN** the tag `v0.3.0-rc1` is published as a prerelease
- **THEN** the latest-download URL still serves `v0.2.0`

### Requirement: Installer downloads are verified
Every file the installer fetches by URL itself (uv, llama.cpp and its CUDA runtime, the notes model, VB-Cable) SHALL be
checked against a SHA-256 pinned in the repository; a mismatch SHALL stop that step, delete the file and tell the user
to run the installer again. Python packages (pip) and Hugging Face models are out of this rule and rely on HTTPS.

#### Scenario: VB-Cable is verified too
- **WHEN** the user picks the VB-Cable option and the downloaded driver pack's SHA-256 differs from the pinned one
- **THEN** the installer deletes the file, does not run it, and reports the checksum error in `install.log`

### Requirement: Verification coverage is stated honestly
The README and `SECURITY.md` SHALL say which downloads are checked against a pinned SHA-256 and which rely only on
HTTPS, and SHALL NOT claim that every download is pinned.

#### Scenario: Reader checks what is verified
- **WHEN** someone reads the installer section of the README or `SECURITY.md`
- **THEN** they learn that uv, llama.cpp, the notes model and VB-Cable are pinned, and that pip packages and Hugging
  Face models are not
