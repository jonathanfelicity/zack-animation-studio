# SFX Vocabulary

Visual event → sound recipe. A recipe lists **layers**: transient (the click or crack that defines the timing), body (the weight) and tail (the space). Pick the layers that serve the shot; one accent event per beat.

## 1. Event → recipe table

| Visual event | Layers | Sync point | gain_db | Notes |
|---|---|---|---|---|
| Heavy object hits soft ground (hammer on lawn) | thud (body) + grass/soil crunch (transient) + tiny debris patter (tail) | first contact frame | −4 | Low-mid body, phone-audible |
| Heavy object hits hard ground | sharp crack + metallic ring or concrete body + short room slap | contact frame | −4 | |
| Light object lands (feather) | almost nothing: soft cloth brush at −20, or silence for comedy | contact frame | −18 | Silence makes the contrast with the hammer |
| Object falls fast past camera | passby whoosh, peak at closest approach | closest-approach frame | −12 | Band-limited air |
| Slow drift / float | very soft airy texture, gentle tonal pad | beat start | −20 | Or music only |
| Character raises or holds objects | cloth rustle + small handling tick | gesture start | −16 | Foley: felt, not noticed |
| Character reaction (eyebrows, look) | none, or a tiny tonal "blip" for comedy timing | expression peak | −20 | Don't overuse |
| Explosion / shockwave | sub drop (−∞ to 40 Hz) + crack + debris tail + distant rumble | flash frame | −3 | Pre-duck: 0.2 s near-silence before it |
| Freezing / frost spreading | crackle granules + rising tonal shimmer | spread start → end | −14 | Length matches the animation |
| Fire / heat | roar bed + crackle transients | onset | −10 | |
| Liquid splash | splash transient + droplets tail | entry frame | −6 | |
| Body internal (Cutaway into tissue) | low muffled heartbeat or pulse + wet movement, high-passed | Cutaway Plane sweep start | −14 | Avoid gore cues; keep it clinical |
| **Cutaway Plane** sweep (house device) | filtered glassy swipe rising in pitch + soft tick at the end | sweep start; tick at sweep end | −14 / −18 | Same sound every time: it becomes the brand |
| **Scale Ladder** zoom (house device) | continuous riser, one tick per scale label | zoom start; tick per label | −14 / −18 | Riser length = zoom length |
| **Ghost Trail** (house device) | three soft "shh" pulses, one per after-image | each after-image appears | −18 | Pitch slightly up each time |
| **Time Ticker** (house device) | house tick each second, or on key jumps only | counter change | −20 | For long ticks: only on beats, not every second |
| **Measure Line** (house device) | thin rising tone while drawing + tick when the value appears | draw start; value frame | −18 / −18 | |
| Camera whip pan | fast whoosh with a strong stereo move | whip centre | −10 | |
| Crane / reveal (slow camera) | music swell or sub swell, no SFX | reveal start | −10 | |
| Text/graphic pop | soft UI tick | appear frame | −20 | |
| Planet / space wide | no airborne sound: score + sub bed (§3) | n/a | n/a | |

## 2. House sound signature (`config/house-style.md §9`)

| Element | Spec |
|---|---|
| Scene-change transition | Soft air whoosh (0.7 s) whose peak lands **on the cut**, plus a small tonal tick (40 ms) exactly at the cut. Whoosh `at_s` = outgoing scene duration − 0.45 s; tick `at_s` = 0 in the incoming scene. Gains −10 / −18 dB. Never louder than the narration |
| Reveal | Low sub swell (1.5 s, 45 Hz + 90 Hz harmonic) into **0.3–0.5 s of near-silence**, then the payoff line |
| Music under voice | −20 dB with ducking, or a full drop-out for the single most dramatic line |
| Smash cut | No whoosh. Hard cut to the new bed at full level for maximum contrast |

### Synthesised house sounds (tested 2026-12-12, ffmpeg 9.1)

Original work, so no licence issues. Register them as `source.name: "original"`, licence `{"name": "original work", "commercial_use": "allowed", "attribution_required": false}`.

```bash
# house-whoosh-01: 0.7 s pink noise, swell in, quick tail, band-limited, gentle stereo movement
ffmpeg -y -f lavfi -i "anoisesrc=color=pink:duration=0.7:amplitude=0.9:seed=7" \
  -af "highpass=f=250,lowpass=f=6000,afade=t=in:st=0:d=0.45:curve=exp,afade=t=out:st=0.45:d=0.25:curve=qsin,aformat=channel_layouts=stereo,apulsator=hz=1.4:amount=0.35,alimiter=limit=0.89" \
  -ar 48000 assets/sounds/whooshes/house-whoosh-01.wav

# house-tick-01: 40 ms tonal blip (1760 Hz + octave), fast decay
ffmpeg -y -f lavfi -i "sine=frequency=1760:duration=0.04" -f lavfi -i "sine=frequency=3520:duration=0.04" \
  -filter_complex "[0][1]amix=inputs=2:normalize=0:weights=1 0.35,afade=t=out:st=0.005:d=0.035:curve=exp,aformat=channel_layouts=stereo" \
  -ar 48000 assets/sounds/ui/house-tick-01.wav

# house-subswell-01: 1.5 s, 45 Hz fundamental + 90 Hz harmonic so phones still hear it
ffmpeg -y -f lavfi -i "sine=frequency=45:duration=1.5" -f lavfi -i "sine=frequency=90:duration=1.5" \
  -filter_complex "[0][1]amix=inputs=2:normalize=0:weights=1 0.5,afade=t=in:st=0:d=1.2:curve=exp,afade=t=out:st=1.3:d=0.2,aformat=channel_layouts=stereo,alimiter=limit=0.89" \
  -ar 48000 assets/sounds/designed/house-subswell-01.wav
```

Then peak-normalise each to −1 dBFS (`references/mixing-levels.md` §2). Variations: change `seed` (whoosh texture), the tick frequency by a musical interval (1568, 1976 Hz), or the swell length to match a reveal.

## 3. Vacuum and space: honest sound

There is no airborne sound in a vacuum. The house rule: **never put a normal airborne SFX on an event that happens in vacuum** (a hammer landing on the Moon, an explosion in space seen from outside). Narration and music are non-diegetic, so they are always fine. Honest options, from most to least literal:

| Option | When | How |
|---|---|---|
| **Contact-borne sound** | An object touches something the viewer or character is in contact with (ground under boots, the suit, a spacecraft hull) | Heavily low-passed (≤ 400 Hz), short, dull "felt" thump, −10 to −14 dB |
| **Suit-borne / internal** | POV or near a suited character | Muffled breathing, suit fabric creak, faint fan hum, high-passed at 150 Hz. No radio voices (they imply real people) unless scripted |
| **Sub-bass "felt" layer** | Big silent events (impact seen from orbit) | Sub swell or drop with a 90–200 Hz harmonic, no transient |
| **Score** | Always valid | Music carries the emotion and the hit |
| **Silence** | The strongest choice for one key moment | Drop beds to ≤ −40 dBFS. The narration line lands in the quiet |

Example (`demo-hammer-feather` s03): the Moon drop gets no airborne thud, just a single contact-borne low thump at the landing frame (−12 dB, low-passed), music near silence. The contrast with s02's audible lawn thud *is* the lesson.

## 4. Environments: default beds

| Environment category | Bed | Level |
|---|---|---|
| `nature` / backyard | light wind, distant birds (no species-specific calls that contradict the location), leaves | −8 on a −23 LUFS bed |
| `exterior_urban` | distant traffic wash, no horns or sirens unless they are a beat | −10 |
| `interior` | room tone + faint HVAC | −12 |
| `underwater` | low-passed bubbles, pressure hum | −8 |
| `space`, `planet_surface` without atmosphere | **none** (see §3), or score only | n/a |
| `planet_surface` with atmosphere (Mars, Jupiter layers) | wind bed matched to the stated conditions, low-passed for thin air, roaring for dense | −8 to −4 |
| `body_interior`, `microscopic` | designed tonal pad + soft pulse | −12 |
| `studio` / abstract | music only, or a soft air tone | n/a |

## 5. Transitions (`storyboard.transition_out.type`)

| Type | Sound |
|---|---|
| `cut` | House tick only (no whoosh) |
| `match_cut` | Tick, or a sound that bridges both shots (a hit on A rings into B) |
| `smash_cut` | Nothing: abrupt change of bed is the effect |
| `whip_pan` | Fast whoosh peaking at the whip centre |
| `dissolve` / `zoom_through` / `morph` | House whoosh + tick (§2) |
| `dip_to_black` | Sub swell, or music phrase end; tick on the fade-in |
| `none` | Continuous bed across the boundary (`spans_scenes`) |
