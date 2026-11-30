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

## 3. Live notes cannot be turned off

**Where:** `windows/src/Cicada.Core/Notes.cs:10` and `:34-46`, called from `ListenEngine.cs:129`; on the Mac,
`Sources/Cicada/Notes.swift:126` (`static let interval: TimeInterval = 45`).

```csharp
public const double Interval = 45;
...
public void Begin(string id)
{
    ...
    timer = new Timer(_ => Tick(), null, TimeSpan.FromSeconds(5), TimeSpan.FromSeconds(5));
}
```

`ListenEngine` calls `notes.Begin(session.Id)` at the start of every meeting, and `Begin` always starts the timer, so
every 45 s (the first one after 20 s or 3 lines) Cicada asks the AI service for new notes. There is no setting to
turn that off or to change the interval. With a local service on one GPU (Ollama on an 8 GB laptop) each update holds
the model for 7-17 s, competing with what matters during a meeting: hearing, translating and speaking. Someone who
only wants a summary at the end still pays for it all along.

**Proposal:** a notes setting with three values, "notes: live / at the end / off". `live` is today's behavior; `at the
end` keeps `Begin` from starting the timer and lets `Finish()` write the notes once from the whole transcript; `off`
skips both. It is a few lines in `NotesEngine` (`Begin`/`Finish`) plus a settings row. We tested this idea only on
Windows: we have no Mac to build or test `Notes.swift`, and the Mac app is the reference for prompts and behavior, so
this is written as an issue for the maintainers. If upstream declines, a Windows-only patch will live in our fork
(`dt-jegomez/cicada-es-local`). Meanwhile the companion works around it by answering live requests with empty notes
(`NOTES_MODE=final`).

## 4. Final notes from a local service get 90 s per attempt

**Where:** `windows/src/Cicada.Core/Notes.cs:135` (single pass), `:218` (parts and merge) and `:416` (`SplitMinutes`);
on the Mac, `Notes.swift:258`, `:317`, `:340` and `:513`.

```csharp
var raw = await ling.Chat(prompt, $"Update the notes. Write them in {lang}.", Priority.Notes, json: true, maxTokens: 6000, timeout: 90, patient: final);
...
public const double SplitMinutes = 100, PartMinutes = 60;
```

The final notes ask for up to 6000 tokens with a fixed 90 s timeout per attempt, and a meeting is only split into
parts when it lasts more than 100 minutes. `patient: final` retries with growing pauses, but every retry gets the same
90 s. A local 4B model on an 8 GB laptop GPU writes about 62 tokens/s, and the output (about 4300 tokens for 30
minutes) dominates the time. Measured in `docs/notes-device.md` (`qwen3.5:4b`, Whisper and the voice loaded): 15
minutes took 53 s, 30 minutes took 76 s; the CPU did not finish 15 minutes in 120 s. Meetings of more than ~35 minutes
therefore exceed 90 s and fail on every attempt, although the service is working, and below the 100 minute split
nothing makes the work smaller.

**Proposal:** for final notes when the service is local (the same "nearby custom base" check `Ling.CurrentKey()`
uses), use a longer timeout (for example 300 s), or split meetings into smaller parts (for example `SplitMinutes` 30
for local services) so each part, written in parallel, fits in the time. The merge call is small and can keep 90 s.
