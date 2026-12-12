# Voice Direction

How to get a consistent, human-sounding documentary read from ElevenLabs, and how measured audio becomes the timing lock.

## 1. What the settings do (audibly)

| Setting | Lower | Higher | Studio range |
|---|---|---|---|
| `stability` | More emotion, pitch movement and variety between takes; risk of odd emphasis, sing-song or random whispers | Even, reliable, can turn flat and "reading" | **0.35–0.55** |
| `similarity_boost` | Looser timbre; may drift from the voice's identity | Tighter to the voice. Too high reproduces noise, mouth clicks or room tone in the source | **0.70–0.85** |
| `style` | Neutral delivery | Exaggerated performance, more variance and latency | **0.0–0.35** |
| `use_speaker_boost` | n/a | Slightly crisper identity | **true** |
| `speed` | Slower | Faster. Extreme values sound processed | **0.95–1.08** |

Change **one setting at a time** in steps of 0.05–0.1, and audition the same reference sentence every time.

### Recipes

| Profile / need | stability | similarity | style | speed | Notes |
|---|---|---|---|---|---|
| `narrator_default`: warm, curious explainer | 0.45 | 0.80 | 0.15 | 1.00 | Studio default; safe for 30 s–10 min |
| `narrator_intense`: countdown, danger | 0.35 | 0.80 | 0.30 | 1.05 | More variance: listen for overacting on calm lines |
| Long-form (5–10 min) consistency | 0.55 | 0.80 | 0.10 | 1.00 | Higher stability avoids drift across 20+ segments |
| Whisper / hushed reveal line | Keep the profile; change the *text* (short words, ellipsis-free, a preceding full stop) | | | | Never switch profiles mid-film |
| Voice sounds robotic | stability −0.05, style +0.05 | | | | Then check the script for list-like rhythm |
| Random emphasis or weird pitch jumps | stability +0.1 | | | | Or split the sentence in the script |
| Hiss, clicks or room tone in the take | similarity −0.05 | | | | Or choose a cleaner voice |

## 2. Writing for TTS (text_sent preparation)

`script.json` is the readable original. `text_sent` is what the voice needs. Apply these transformations in order, and log every non-trivial substitution in `narration.json → meta.notes`.

1. **Pronunciation table first.** Apply every `script.json → pronunciations` entry (`term` → `say_as`) as a whole-word replacement: "Io" → "EYE-oh", "Betelgeuse" → "BEETLE-juice", "Celsius" stays.
2. **Numbers.** Years read fine as digits ("1971"). Expand anything ambiguous:
   - `1,000,000` → "a million"; `3.7` → "three point seven"
   - Ranges: "10–20" → "ten to twenty"
   - Ordinals in prose: "1st" → "first"
3. **Units and symbols:** "°C" → "degrees Celsius", "km/h" → "kilometres per hour", "%" → "percent", "×" → "times", "−" (minus) → "minus", "~" → "about", "&" → "and".
4. **Abbreviations:** spell out unless spoken as letters. "NASA" stays (spoken as a word). "ISS" → "I S S" if the voice slurs it. "e.g." → "for example".
5. **Punctuation as direction:**
   - Full stop = the clearest pause (≈0.3–0.5 s). Prefer two short sentences to one comma chain.
   - Comma = a short breath (≈0.1–0.2 s).
   - Em dash `—` = a lift or suspension; use sparingly (models vary).
   - Question mark = rising intonation. Use it for real questions only.
   - Avoid ellipses, ALL CAPS and repeated exclamation marks. Models handle them inconsistently.
   - Do not insert SSML or audio tags unless the chosen model is verified to support them (not yet verified: the studio sends plain text).
6. **Emphasis** (`sentences[].emphasis`): TTS cannot be forced to stress a word reliably. Get it through word order, by putting the stressed word last in the sentence, or a short sentence of its own: "Both landed. At the same instant."
7. **Pauses** (`sentences[].pause_after_s`): do not bake long pauses into the audio. Pauses above ~0.4 s between sentences go into the timeline as gaps, or are created in the edit. Inside a scene, the sentence break gives the natural pause.
8. **No hidden edits.** `text_sent` must say the same words as the script, apart from the documented normalisations. If a line reads badly aloud, send it back to script-writer.

## 3. Per-scene generation and consistency

- **One request per scene (segment).** Retakes are cheap, timing is exact and one bad line never forces a full regeneration.
- **Generate in order with stitching** (`references/elevenlabs-api.md` §Request stitching), so intonation at scene boundaries flows as one read.
- **Freeze the configuration** after the first segment: same `voice_id`, `model_id`, `voice_settings`, `output_format`, and the same `seed` if one is used. Record it in `narration.json → voice`.
- **Consistency listen:** play the last 3 s of segment *N* and the first 3 s of *N+1* back to back. Loudness, pace and energy must match. If they don't, regenerate the outlier with its neighbours' request ids.
- **Retake budget:** up to 3 takes per segment. After that the problem is usually the text: return it to script-writer with a note.
- **Loudness:** do not normalise the per-scene files. The video-editor normalises the full mix (`config/audio.json`). Only flag segments whose level visibly differs (>3 dB) from the others.

## 4. Timing lock: building `plans/timeline.json`

Inputs: measured `duration_s` per segment, `pre_roll_s`/`post_roll_s` from `config/studio.json → defaults` (0.25 / 0.35), unless the storyboard asks for a longer hold, and fps from `project.json → brief.fps`.

For each scene in order:

```
raw_s       = pre_roll_s + audio_duration_s + post_roll_s
frames      = ceil(raw_s * fps - 1e-9)          # never cut audio short
duration_s  = frames / fps                      # exact by construction
post_roll_s = duration_s - pre_roll_s - audio_duration_s   # absorbs rounding (≤ 1 frame extra)
frame_start = previous frame_end + 1            # first scene starts at frame 1
frame_end   = frame_start + frames - 1
audio.offset_s = pre_roll_s
```

Sentence times (scene-local seconds) come from the alignment:

```
sentence.start_s = pre_roll_s + start time of the sentence's first non-space character
sentence.end_s   = pre_roll_s + end time of the sentence's last character
```

Map sentences to character ranges by locating each sentence's `text_sent` substring in the joined segment text, in order.

Worked example (`templates/examples/demo-hammer-feather`, 30 fps):

| Scene | Audio | raw = 0.25 + audio + 0.35 | Frames | Global frames |
|---|---|---|---|---|
| s01 | 5.00 s | 5.60 s | 168 | 1–168 |
| s02 | 5.60 s | 6.20 s | 186 | 169–354 |
| s03 | 9.80 s | 10.40 s | 312 | 355–666 |
| s04 | 6.00 s | 6.60 s | 198 | 667–864 |

Total 864 frames = 28.8 s against a 30 s target.

**Length versus target:** if the programme lands outside ±10 % of `brief.duration_target_s`, do not stretch or speed the audio. Tell the production manager. The fix is in the script (word count) or deliberate holds in the storyboard. Long holds go in `post_roll_s` of the relevant scene and are recorded there.

**After the lock:** the timeline is the contract. Regenerating any segment changes the timeline, and `studio.py status` will then show `shots`, `animation`, `sound` and everything downstream as stale. Rebuild the timeline in the same session and tell the production manager which stages need a re-run.
