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

## 2. A streamed interpreting voice is cut off 20 s after the request starts

**Where:** `windows/src/Cicada.Core/Ling.cs`, `Speech()`.

```csharp
cts.CancelAfter(TimeSpan.FromSeconds(reference is not null && c.IsLing ? 30 : 20));
```

The same token covers sending the request *and* reading the streamed PCM, so for an Other (OpenAI-compatible)
voice the whole sentence must be generated within 20 s. A local voice that speaks at about real time (Chatterbox on
an 8 GB laptop GPU, ~1.2 s per second of audio) starts playing after 3-5 s but is cut mid-sentence once a
translation runs past ~15 s of speech, and the cut is logged as a timeout, not as a partial success.

**Proposal:** time out on silence instead of on the total, e.g. 20 s to the first audio and then a few seconds
without new bytes, which still catches a stalled service. Logging "Speak first audio" is already there; the
reading loop only needs the cancellation re-armed per chunk.
