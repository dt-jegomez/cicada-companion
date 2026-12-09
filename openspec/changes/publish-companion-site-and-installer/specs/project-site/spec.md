# Spec Delta

## Purpose

Gives Cicada users one public page that explains what the companion does, what their PC needs and how to install and
connect it, and leads them to the current installer.

## ADDED Requirements

### Requirement: Published page
The page SHALL be served at `https://dt-jegomez.github.io/cicada-companion/` from the `site/` folder of `main`, and a
change to `site/` merged into `main` SHALL be live without any manual upload.

#### Scenario: Page updates after a merge
- **WHEN** a commit that edits `site/index.html` lands on `main`
- **THEN** the published page shows the edit within a few minutes, with no manual step

### Requirement: Download leads to the newest installer
The page's main download button SHALL link to the stable latest-download URL of the installer, and the page SHALL also
link to the releases list, where `SHA256SUMS.txt` and older versions are.

#### Scenario: Button downloads the newest release
- **GIVEN** `v0.2.0` is the newest release
- **WHEN** a visitor clicks the download button
- **THEN** the browser downloads the `v0.2.0` `Cicada-Companion-Setup.exe`, without the page having been edited for that
  release

### Requirement: Requirements stated before download
Above or next to the download button the page SHALL state what the PC needs: Windows 10 or 11, an NVIDIA GPU whose
driver supports CUDA 12.4 or newer, Cicada for Windows, VB-Cable for interpreting, and the approximate disk space and
download size.

#### Scenario: Visitor without NVIDIA GPU
- **WHEN** a visitor with an AMD or Intel-only PC reads the page before downloading
- **THEN** the page has already told them an NVIDIA GPU is required

### Requirement: Unsigned installer guidance
While the installer is not code-signed, the page SHALL say so, explain the Windows SmartScreen warning and how to
continue, and show how to check the download's SHA-256 against `SHA256SUMS.txt`.

#### Scenario: SmartScreen warning
- **WHEN** a visitor runs the installer and Windows shows "Windows protected your PC"
- **THEN** the page they downloaded it from already explained that warning, how to continue, and how to verify the file

### Requirement: Setup in Cicada
The page SHALL show the settings to enter in Cicada's **Settings › AI Service › Other (OpenAI-compatible)** so it uses
the companion, matching the README's table.

#### Scenario: Connecting Cicada after install
- **WHEN** a user has installed and started the companion
- **THEN** the page gives them the URL, model names and voice field values to type in Cicada

### Requirement: Unofficial and local
The page SHALL say that the companion is an independent, unofficial project for Cicada (linking to Cicada's repository)
and SHALL NOT use Cicada's logo or present itself as Cicada. It SHALL state that audio, text and voice stay on the user's
PC.

#### Scenario: Visitor wonders who made it
- **WHEN** a visitor reads the page header or footer
- **THEN** they see that it is an unofficial companion, not made by Cicada's authors, with a link to Cicada

### Requirement: Languages
The page SHALL be written in Spanish and SHALL include an English summary of what it is, the requirements and the
download link.

#### Scenario: English-speaking visitor
- **WHEN** a visitor who does not read Spanish opens the page
- **THEN** they find an English section with what the companion does, what it needs and the download button
