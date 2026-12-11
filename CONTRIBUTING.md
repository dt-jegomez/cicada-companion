# Contributing

Thanks for helping. The companion was built and measured on one laptop (RTX 4060 8 GB, Windows 11), so what you see on
your PC is exactly what is missing. Issues and pull requests are welcome in English, Spanish or Chinese.

*Español:* los issues y PRs en español son bienvenidos; las pautas de abajo valen igual.
*中文：* 欢迎用中文提交 issue 和 PR，下面的说明同样适用。

## Ways to help, smallest first

1. **Report what fails.** Open the panel (`http://127.0.0.1:8765/`, double-click the tray icon), go to **Log** and press
   **Copy report** (*Copiar informe*). It contains the versions, devices and settings without secrets, your user folder
   or anything said in a meeting. Paste it into a [bug report](https://github.com/dt-jegomez/cicada-companion/issues/new?template=bug.yml).
2. **Share a measurement from your GPU.** Every table in the README comes from one RTX 4060 Laptop. A
   [GPU report](https://github.com/dt-jegomez/cicada-companion/issues/new?template=gpu-report.yml) with your card,
   video memory and the times you see tells others whether their PC will work.
3. **Translate.** The project page (`site/i18n/<lang>.json`), the panel (`companion/panel/static/i18n/`) and the
   installer (`installer/*.iss`, Spanish only today) all take new languages.
4. **Fix or build something.** Issues labelled
   [`good first issue`](https://github.com/dt-jegomez/cicada-companion/labels/good%20first%20issue) and
   [`help wanted`](https://github.com/dt-jegomez/cicada-companion/labels/help%20wanted) are a good start. Bigger ideas
   (AMD or Intel GPUs, more voice languages, a signed installer) are welcome too: open an issue first so we can agree on
   the approach.

Problems in **Cicada itself** (its settings, wizard or timeouts) belong in
[Cicada's repository](https://github.com/wquguru/cicada/issues); [docs/upstream-issues.md](docs/upstream-issues.md)
lists the ones found so far. Security problems: follow [SECURITY.md](SECURITY.md), never a public issue.

## Development setup

You need Windows 10/11 and Python 3.11. A GPU is only needed to run the real models, not for the tests.

```powershell
powershell -ExecutionPolicy Bypass -File scripts\install.ps1          # add -Voice for the cloned voice
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest
```

The tests use test doubles that send the same messages Cicada sends, so they need no GPU, Whisper or Ollama. To try the
real thing without Cicada, see *End-to-end test* in the [README](README.md#end-to-end-test-without-cicada).

The project page is built with `python scripts/build-site.py` (standard library only); the build fails if a language
is missing a string. `scripts\make-og-image.ps1` redraws the picture shown when the page is shared.

## Pull requests

- **One change per PR**, with a test when the behavior changes. `pytest` must pass; the release workflow refuses to
  publish otherwise.
- **Say what you measured.** For anything that touches latency or video memory, include the GPU, the settings in `.env`
  and the before/after numbers, ideally with one of the `scripts\*-bench.py` scripts.
- **Larger features** are planned with [OpenSpec](https://github.com/Fission-AI/OpenSpec) in `openspec/changes/`:
  a proposal, a design and tasks, reviewed before the code. Small fixes do not need one.
- **Keep it local.** The companion must not send audio, text or voice samples anywhere, and must not add accounts,
  telemetry or keys. Downloads at install time are pinned to a version and, where possible, a SHA-256.
- **Keep it unofficial.** Do not use Cicada's logo or present the companion as part of Cicada.
- **Voice cloning:** never commit voice samples (`voices/` is ignored) and only clone voices you have the right to use.
- Write user-facing text in plain language; when you change the README, change [README.es.md](README.es.md) too (or
  say in the PR that it still needs it), and [README.zh-CN.md](README.zh-CN.md) if the section exists there.

By contributing you agree that your contribution is licensed under the project's [MIT license](LICENSE).
