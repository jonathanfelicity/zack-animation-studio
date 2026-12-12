# Originality guard

We study references to learn *how* explanation and attention work. We never copy *what* another creator made. The studio's look is defined only by `config/house-style.md`.

## Allowed: principles

- Structure and timing patterns (hook length, payoff position, shot rhythm).
- Generic techniques that belong to the whole medium: cutaways, exploded views, scale transitions, time-lapse, slow motion, push-ins, match cuts.
- Relationships between sound and picture (impacts on the frame of contact, music drop-outs before reveals).
- Narration craft (second person, one idea per sentence, concrete comparisons).

## Not allowed: specific creative expression

- Character designs, mascots, recurring hosts or their silhouettes, proportions, outfits and colour schemes.
- Exact titles, title formulas tied to one channel, catchphrases, intros, outros, logos, sound signatures or music.
- Scripts or sentences, paraphrased line by line.
- A specific video's sequence of shots recreated for the same topic.
- Distinctive art direction (a recognisable palette + lighting + material combination) that viewers associate with one channel.

## How to write it down

- `visual_style_notes` is a **do-not-copy list**: "Recognisable traits: saturated cyan sky, oversized cartoon eyes, glossy plastic skin, bold yellow captions. Our house style must stay visibly different." Never write it as a target.
- Never name a channel or creator as a style goal anywhere in the studio: not in prompts, plans, skills or briefs. Naming a channel as the *source* of an analysis (`channel` field) is fine.
- Lessons must pass the **two-swap test**: the lesson still makes sense if you swap the topic *and* the visual style.

## When a reference is close to our idea

If a reference covers the same question we plan to make:
1. Record it in the topic's `similar_videos`, with what it does.
2. Change at least two of: the question's angle, the payoff, the camera journey, the structure model.
3. Write the difference in `originality_assessment`.
4. If you cannot find a real difference, drop or park the idea.

## Downloaded material

Reference video downloads (`--with-video`) exist only for frame sampling. They stay in the git-ignored `research/references/<id>/` and are deleted after the analysis. No frame, sound or transcript text from a reference may appear in our videos or assets.
