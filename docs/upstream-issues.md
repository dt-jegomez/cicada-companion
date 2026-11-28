# Upstream issues (wquguru/cicada)

Things found while building the companion that would be better fixed in Cicada itself. Each one is meant to become an
issue or a pull request on https://github.com/wquguru/cicada. File references are to the Windows client at commit
`dc4985a`.

## 1. The first-run wizard only offers cloud services

**Where:** `windows/src/Cicada/Onboarding.cs`, step 0 (`OtherStep`, around line 257).

```csharp
static readonly string[] Others = ["openrouter", "zenmux"];
```

When the user picks "Can't use Ling?" (用不了 Ling？), the wizard switches to OpenRouter and only offers OpenRouter or
ZenMux, each needing a paid key. There is no way to choose **Other (OpenAI-compatible)** there, although Settings
supports it fully, including keyless local services (`Ling.CurrentKey()` returns `""` for a nearby custom base).
Someone who only wants a local setup (Ollama, LM Studio, a local companion) has to put in a cloud key to finish the
wizard, or quit it and find the setting by hand.

**Proposal:** add `custom` to the wizard's choices with a URL field (prefilled `http://127.0.0.1:11434/v1`) and an
optional key, and run the same check as Settings' "Save and check". The Mac client has the same flow
(`OnboardingKey.swift › otherEntry`), so it probably needs the same change.
