# project-site Specification

## Purpose

Gives Cicada users one public page that explains what the companion does, what their PC needs and how to install and
connect it, and leads them to the current installer.

## Requirements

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
Next to the download button the page SHALL name the essentials (Windows 10/11, NVIDIA GPU, download size). Before the
installation steps it SHALL show a system requirements table with **Minimum** and **Recommended** columns, as games do,
covering OS, GPU and video memory, driver (CUDA 12.4+), CPU, RAM and disk, plus Cicada and VB-Cable. It SHALL say which
configuration was actually tested and mark the values that are estimates.

#### Scenario: Visitor without NVIDIA GPU
- **WHEN** a visitor with an AMD or Intel-only PC reads the page before downloading
- **THEN** the page has already told them an NVIDIA GPU is required

#### Scenario: Visitor compares their PC
- **WHEN** a visitor with an 8 GB NVIDIA card reads the requirements table
- **THEN** they can tell that it meets the minimum, what the recommended configuration adds, and which values were
  measured rather than estimated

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
- **THEN** they see that it is a separate, unofficial companion that is not part of Cicada or its official releases, with a link to Cicada

### Requirement: Languages
The page at the site's root SHALL be in English. Complete versions with the same content SHALL be served at `/es/`
(Spanish), `/fr/` (French), `/pt/` (Brazilian Portuguese), `/de/` (German) and `/zh/` (Simplified Chinese). Every
version SHALL offer a language menu in its header reaching all the others, and declare them as alternate languages.

#### Scenario: Default language
- **WHEN** a visitor opens `https://dt-jegomez.github.io/cicada-companion/`
- **THEN** the page is in English

#### Scenario: Switching language
- **WHEN** a visitor on the English page picks "Deutsch" in the language menu
- **THEN** they reach `/de/` with the same sections, requirements, settings and download button in German

### Requirement: No missing translations
A version SHALL NOT be published with any text missing from its language; the site build SHALL fail instead and name
the language and the missing text.

#### Scenario: Missing string
- **WHEN** a new text is added to the English page but not to the French one
- **THEN** the site build fails and says which key `fr` lacks
