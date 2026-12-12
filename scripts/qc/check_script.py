#!/usr/bin/env python3
"""Automated script checker (script-quality-checker skill).

Reads projects/<slug>/script/script.json (and research/claims.json when present), computes the
metrics block and rule flags of schemas/script_quality.schema.json, and writes or merges
script/quality_report.json. Deterministic: the same script and rules always give the same flags.

    uv run scripts/qc/check_script.py <slug|project-dir>                  # write/merge the report
    uv run scripts/qc/check_script.py <slug> --dry-run                    # print the report, write nothing
    uv run scripts/qc/check_script.py <slug> --auto-verdict               # verdict from flags only
    uv run scripts/qc/check_script.py <slug> --script script/variants/v2.json   # check a variant (prints only)

Merging keeps what a reviewer wrote: rubric, variants, scored_by, and flags for rules the checker does
not automate (abstract_no_visual from review, jargon_unexplained, duplicate_idea). Flags for automated
rules are recomputed on every run. A blocker flag always forces verdict "fail". Otherwise the verdict
stays the reviewer's, except that it resets to "fail" when the script changed since the last review.

Exit codes: 0 no blocker flags, 2 blocker flags present (report still written), 1 error.
Rules and phrase lists: config/script_rules.json.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pipeline"))

from studio_core import schemas  # noqa: E402
from studio_core.jsonio import load_json, now_iso, sha256_file, write_json_atomic  # noqa: E402
from studio_core.paths import CONFIG_DIR, StudioError, rel_to_root, resolve_project  # noqa: E402

RULES_PATH = CONFIG_DIR / "script_rules.json"
REPORT_REL = "script/quality_report.json"
SCRIPT_REL = "script/script.json"
LEDGER_REL = "research/claims.json"
SEVERITY_ORDER = {"blocker": 0, "major": 1, "minor": 2}
# Rules this checker computes. Existing flags with other rules were written by a reviewer and are kept.
AUTOMATED_RULES = frozenset(
    {
        "too_long", "banned_phrase", "filler", "repeated_transition", "greeting_or_cta", "unhedged_low_confidence",
        "claim_not_in_ledger", "claim_unverified", "number_not_tts_friendly", "passive_unclear_subject",
    }
)
AUTO_VISUAL_PREFIX = "No visual_hint"
# Words ending in -ed that are not past participles, to keep the passive heuristic quiet.
NOT_PARTICIPLES = frozenset(
    "indeed speed need seed feed bleed breed greed weed hundred naked wicked sacred rugged jagged ragged beloved aged learned".split()
)
AUTO_SUMMARY_PREFIX = "Automated check:"
PLACEHOLDER_RUBRIC = {
    k: 1
    for k in ("hook_strength", "clarity", "curiosity", "story_progression", "visualizability", "factual_accuracy", "payoff", "natural_narration")
}


# ----- text helpers ---------------------------------------------------------

def normalise(text: str) -> str:
    return re.sub(r"\s+", " ", text.replace("’", "'").replace("‘", "'").lower()).strip()


def phrase_re(phrase: str) -> re.Pattern[str]:
    return re.compile(r"(?<![\w'])" + re.escape(phrase.lower()) + r"(?![\w'])")


def find_phrases(text: str, phrases: list[str]) -> list[str]:
    norm = normalise(text)
    return [p for p in phrases if phrase_re(p).search(norm)]


def starts_with(text: str, phrases: list[str]) -> str | None:
    norm = normalise(text)
    for p in sorted(phrases, key=len, reverse=True):
        p = p.lower()
        if p.endswith(","):
            if norm.startswith(p):
                return p
        elif re.match(re.escape(p) + r"(?![\w'])", norm):
            return p
    return None


def words(text: str) -> int:
    return len(text.split())


def syllables(word: str) -> int:
    w = re.sub(r"[^a-z]", "", word.lower())
    if not w:
        return 0
    if len(w) <= 3:
        return 1
    w = re.sub(r"(?:[^laeiouy]es|[^laeiouy]ed|[^laeiouy]e)$", lambda m: m.group(0)[0], w)
    w = re.sub(r"^y", "", w)
    return max(1, len(re.findall(r"[aeiouy]+", w)))


def fk_grade(texts: list[str]) -> float:
    tokens = [t for text in texts for t in text.split() if re.search(r"[A-Za-z]", t)]
    if not tokens or not texts:
        return 0.0
    syl = sum(syllables(t) for t in tokens)
    return round(0.39 * (len(tokens) / len(texts)) + 11.8 * (syl / len(tokens)) - 15.59, 1)


# ----- checks -----------------------------------------------------------------

class Checker:
    def __init__(self, script: dict[str, Any], ledger: dict[str, Any] | None, rules: dict[str, Any], defaults: dict[str, Any]):
        self.script = script
        self.ledger = ledger
        self.rules = rules
        self.sev = rules["severity"]
        self.defaults = defaults
        self.sentences = [s for seg in script["segments"] for s in seg["sentences"]]
        self.flags: list[dict[str, Any]] = []
        self.notes: list[str] = []

    def flag(self, sentence_id: str, rule: str, sev_key: str, detail: str, suggestion: str | None = None) -> None:
        item = {"sentence_id": sentence_id, "rule": rule, "severity": self.sev[sev_key], "detail": detail}
        if suggestion:
            item["suggestion"] = suggestion
        self.flags.append(item)

    def run(self) -> None:
        self.check_wording()
        self.check_transitions()
        self.check_numbers()
        self.check_claims()
        self.check_visual_hints()

    def check_wording(self) -> None:
        r = self.rules
        lim = r["sentence_words"]
        for index, s in enumerate(self.sentences):
            sid, text = s["id"], s["text"]
            n = words(text)
            if index == 0 and n > lim["hook_max"]:
                self.flag(sid, "too_long", "hook_too_long", f"Hook sentence has {n} words (max {lim['hook_max']}).", "Cut to the image and the question; move detail to the next sentence.")
            elif n > lim["major_over"]:
                self.flag(sid, "too_long", "too_long_major", f"{n} words (house limit {lim['major_over']}).", "Split into two sentences at the second idea.")
            elif n > lim["minor_over"]:
                self.flag(sid, "too_long", "too_long_minor", f"{n} words (aim for {lim['minor_over']} or fewer).", "Check it is one breath and one idea; split if not.")
            hits = find_phrases(text, r["greetings_and_ctas"])
            if hits:
                self.flag(sid, "greeting_or_cta", "greeting_or_cta", f"Greeting or call to action: {', '.join(repr(h) for h in hits)}.", "Delete it. The video starts on the hook and ends on the payoff.")
            hits = find_phrases(text, r["banned_phrases"])
            opener = starts_with(text, r["banned_openers"])
            if opener:
                hits.append(opener)
            if hits:
                key = "banned_phrase" if find_phrases(text, r["banned_phrases"]) else "banned_opener"
                self.flag(sid, "banned_phrase", key, f"Banned phrasing: {', '.join(repr(h) for h in hits)}.", "Rewrite with a concrete verb and noun (voice-and-style.md §3–4).")
            fillers = find_phrases(text, r["filler"])
            filler_open = starts_with(text, r["filler_openers"])
            if filler_open:
                fillers.insert(0, filler_open)
            if fillers:
                self.flag(sid, "filler", "filler", f"Filler: {', '.join(repr(h) for h in fillers)}.", "Delete; the sentence works without it.")
            self.check_passive(sid, text)

    def check_passive(self, sid: str, text: str) -> None:
        norm = normalise(text)
        participles = "|".join(re.escape(p) for p in self.rules["irregular_participles"] if " " not in p)
        pattern = re.compile(r"\b(?:is|are|was|were|be|been|being|gets|got)\s+(?:\w+ly\s+)?(\w{3,}ed|" + participles + r")\b")
        match = next((m for m in pattern.finditer(norm) if m.group(1) not in NOT_PARTICIPLES), None)
        if match and not re.search(r"\bby\b", norm[match.end():]):
            self.flag(sid, "passive_unclear_subject", "passive_unclear_subject", f"Passive '{match.group(0)}' without an agent.", "Name who or what does it and put them first.")

    def check_transitions(self) -> None:
        transitions = sorted(self.rules["transitions"], key=len, reverse=True)
        counts: dict[str, int] = {}
        previous: str | None = None
        for s in self.sentences:
            opener = starts_with(s["text"], transitions)
            if opener:
                counts[opener] = counts.get(opener, 0) + 1
                if opener == previous:
                    self.flag(s["id"], "repeated_transition", "repeated_transition", f"Starts with '{opener}' like the previous sentence.", "Vary the opening or drop the connective.")
                elif counts[opener] == 3:
                    self.flag(s["id"], "repeated_transition", "repeated_transition", f"Third sentence starting with '{opener}'.", "Vary the openings; let the picture carry the link.")
            previous = opener
        seen: dict[str, str] = {}
        for s in self.sentences:
            for phrase in find_phrases(s["text"], self.rules["once_per_video"]):
                if phrase in seen:
                    self.flag(s["id"], "repeated_transition", "once_per_video_repeat", f"'{phrase}' already used in {seen[phrase]}; allowed once per video.", "Keep only the stronger one.")
                else:
                    seen[phrase] = s["id"]

    def check_numbers(self) -> None:
        resolved = {normalise(p["term"]) for p in self.script.get("pronunciations", [])}
        units = "|".join(re.escape(u) for u in sorted(self.rules["units_after_number"], key=len, reverse=True))
        unit_re = re.compile(r"\d\s?(?:" + units + r")\b", re.IGNORECASE)
        year_re = re.compile(r"(?<![\d.,])(1[0-9]{3}|20[0-9]{2})(?!\d)(?![.,]\d)")
        for s in self.sentences:
            sid, text = s["id"], s["text"]
            problems: list[str] = []
            major = False
            numeric = False
            stripped = text
            years = [y for y in year_re.findall(text) if normalise(y) not in resolved]
            stripped = year_re.sub(" ", stripped)
            if re.search(r"\d+\.\d+", stripped):
                problems.append("decimal number")
            if re.search(r"\d{1,3}(?:,\d{3})+", stripped):
                problems.append("digits with thousands separators")
            digits = re.findall(r"\d+", re.sub(r"\d+\.\d+|\d{1,3}(?:,\d{3})+", " ", stripped))
            if digits:
                problems.append(f"digits {', '.join(digits)}")
            if unit_re.search(text):
                problems.append("abbreviated unit")
            numeric = major = bool(problems)
            symbols = sorted(set(re.findall(r"[%°×/&~+−=<>]", text)))
            if symbols:
                problems.append(f"symbols {' '.join(symbols)}"); major = True
            abbrevs = [a for a in self.rules["written_abbreviations"] if a in text.lower()]
            if major:
                self.flag(sid, "number_not_tts_friendly", "number_digits" if numeric else "symbol",
                          "Not TTS-safe: " + "; ".join(problems) + ".", "Write the spoken form ('about three and a half thousand kilometres', 'percent', 'degrees').")
            elif years:
                self.flag(sid, "number_not_tts_friendly", "number_year",
                          f"Year {', '.join(years)}: years stay as digits (voice-and-style.md §5), but check the voice reads it as a year.",
                          "If the take misreads it, add a pronunciations entry (e.g. 'nineteen seventy-one').")
            if abbrevs:
                self.flag(sid, "number_not_tts_friendly", "written_abbreviation", f"Written abbreviation {', '.join(abbrevs)} cannot be spoken.", "Say it in words ('for example', 'and so on', 'versus').")

    def check_claims(self) -> None:
        claims = self.script.get("claims", [])
        by_id = {s["id"]: s for s in self.sentences}
        entries = {c["id"]: c for c in self.ledger["claims"]} if self.ledger else None
        covered: set[str] = set()
        hedges = self.rules["hedges"]
        for claim in claims:
            sids = [sid for sid in claim["sentence_ids"] if sid in by_id]
            covered.update(sids)
            anchor = sids[0] if sids else claim["sentence_ids"][0]
            if anchor not in by_id:
                continue
            hedged = bool(claim.get("hedged"))
            wording_hedged = any(find_phrases(by_id[sid]["text"], hedges) for sid in sids)
            entry = None
            if entries is None:
                if len(claims) and claim is claims[0]:
                    self.flag(anchor, "claim_not_in_ledger", "claims_without_ledger_file", f"The script makes {len(claims)} claim(s) but {LEDGER_REL} does not exist.", "Run the research stage (fact-checking-researcher) and link each claim with ledger_id.")
            elif not claim.get("ledger_id"):
                self.flag(anchor, "claim_not_in_ledger", "claim_without_ledger_id", f"Claim {claim['id']} has no ledger_id.", f"Link it to the matching entry in {LEDGER_REL}, or add one there.")
            else:
                entry = entries.get(claim["ledger_id"])
                if entry is None:
                    self.flag(anchor, "claim_not_in_ledger", "claim_unknown_ledger_id", f"Claim {claim['id']} points to {claim['ledger_id']}, which is not in the ledger.", "Fix the ledger_id or add the entry with its sources.")
                elif entry["needs_verification"]:
                    self.flag(anchor, "claim_unverified", "claim_ledger_unverified", f"Claim {claim['id']} uses {entry['id']}, which still needs verification.", "Verify it (fact-checker) or cut the sentence.")
            confidence = entry["confidence"] if entry else claim["confidence"]
            if confidence == "low" and not hedged:
                self.flag(anchor, "unhedged_low_confidence", "unhedged_low_confidence", f"Claim {claim['id']} is low confidence and stated plainly.", "Hedge it ('scientists think…', 'one estimate…') and set hedged: true, or cut it.")
            if entry and entry["kind"] in ("speculation", "model_estimate") and not hedged:
                self.flag(anchor, "unhedged_low_confidence", "unhedged_speculation", f"Claim {claim['id']} rests on {entry['kind'].replace('_', ' ')} {entry['id']} but is stated as fact.", "Frame it as a model or a hypothetical and set hedged: true.")
            if entry and entry["disputed"] and not hedged:
                self.flag(anchor, "unhedged_low_confidence", "unhedged_disputed", f"Claim {claim['id']} uses disputed {entry['id']} without hedging.", "Say that sources disagree, or use the safe_wording from the ledger.")
            if hedged and not wording_hedged:
                self.flag(anchor, "unhedged_low_confidence", "hedge_not_in_wording", f"Claim {claim['id']} is marked hedged but its sentences contain no hedge word.", "Add the hedge to the spoken text, not only to the JSON.")
        hypotheticals = self.rules["hypothetical_markers"]
        marker_words = self.rules["fact_markers"]["words"] + self.rules["fact_markers"]["superlatives"]
        self.unsupported = 0
        for s in self.sentences:
            if s["id"] in covered or find_phrases(s["text"], hypotheticals):
                continue
            markers = find_phrases(s["text"], marker_words)
            if re.search(r"\d", s["text"]):
                markers.insert(0, "a number")
            if markers:
                self.unsupported += 1
                self.flag(s["id"], "claim_not_in_ledger", "uncovered_fact_sentence", f"States a fact or quantity ({', '.join(markers)}) that no script claim covers.", "Add a claim with ledger_id, frame it as hypothetical, or cut it.")

    def check_visual_hints(self) -> None:
        for s in self.sentences:
            if not s.get("visual_hint", "").strip():
                self.flag(s["id"], "abstract_no_visual", "missing_visual_hint", f"{AUTO_VISUAL_PREFIX}: nothing is planned on screen for this sentence.", "Add a visual_hint (subject + motion) or rewrite the sentence as an event.")

    # ----- metrics -------------------------------------------------------
    def metrics(self) -> dict[str, Any]:
        script = self.script
        wpm = script["words_per_minute"]
        counts = [words(s["text"]) for s in self.sentences]
        roll = self.defaults.get("pre_roll_s", 0.25) + self.defaults.get("post_roll_s", 0.35)
        est = 0.0
        for seg in script["segments"]:
            seg_words = sum(words(s["text"]) for s in seg["sentences"])
            est += round(seg_words / wpm * 60 + sum(s.get("pause_after_s", 0) for s in seg["sentences"]), 2)
        est = round(est + len(script["segments"]) * roll, 2)
        if abs(est - script["estimated_duration_s"]) > 0.1:
            self.notes.append(f"script.json says estimated_duration_s {script['estimated_duration_s']} but the formula gives {est}; update the script.")
        total_words = sum(counts)
        if total_words != script["word_count"]:
            self.notes.append(f"script.json word_count is {script['word_count']} but the sentences contain {total_words} words.")
        return {
            "words": total_words,
            "sentences": len(counts),
            "avg_sentence_words": round(total_words / len(counts), 2) if counts else 0,
            "max_sentence_words": max(counts) if counts else 0,
            "first_sentence_words": counts[0] if counts else 0,
            "first_sentence_s": round(counts[0] / wpm * 60, 2) if counts else 0,
            "estimated_duration_s": est,
            "words_per_second": round(wpm / 60, 2),
            "readability_grade": fk_grade([s["text"] for s in self.sentences]),
            "unsupported_claim_sentences": self.unsupported,
        }


def sort_flags(flags: list[dict[str, Any]], order: dict[str, int]) -> list[dict[str, Any]]:
    return sorted(flags, key=lambda f: (order.get(f["sentence_id"], 10_000), SEVERITY_ORDER[f["severity"]], f["rule"]))


def is_reviewer_flag(flag: dict[str, Any]) -> bool:
    if flag.get("rule") in AUTOMATED_RULES:
        return False
    return not (flag.get("rule") == "abstract_no_visual" and str(flag.get("detail", "")).startswith(AUTO_VISUAL_PREFIX))


def build_report(project_dir: Path, script_path: Path, existing: dict[str, Any] | None, auto_verdict: bool) -> tuple[dict[str, Any], list[str]]:
    script = load_json(script_path)
    errors = schemas.validate(script, "script")
    if errors:
        raise StudioError(f"{rel_to_root(script_path)} is not a valid script:\n  " + "\n  ".join(errors[:20]))
    ledger_path = project_dir / LEDGER_REL
    ledger = load_json(ledger_path) if ledger_path.is_file() else None
    if ledger is not None and schemas.validate(ledger, "claims"):
        raise StudioError(f"{LEDGER_REL} is not schema-valid; fix it first (studio.py validate <slug> --stage research)")
    rules = load_json(RULES_PATH)
    defaults = load_json(CONFIG_DIR / "studio.json").get("defaults", {})
    checker = Checker(script, ledger, rules, defaults)
    checker.run()
    metrics = checker.metrics()
    notes = list(checker.notes)

    script_hash = sha256_file(script_path)
    order = {s["id"]: i for i, s in enumerate(checker.sentences)}
    kept: list[dict[str, Any]] = []
    same_script = bool(existing) and existing.get("script_hash") == script_hash
    if existing:
        for f in existing.get("flags", []):
            if is_reviewer_flag(f):
                if f.get("sentence_id") in order:
                    kept.append(f)
                else:
                    notes.append(f"Dropped reviewer flag {f.get('rule')} on {f.get('sentence_id')}: that sentence no longer exists.")
    flags = sort_flags(checker.flags + kept, order)
    blockers = sum(1 for f in flags if f["severity"] == "blocker")
    majors = sum(1 for f in flags if f["severity"] == "major")
    minors = sum(1 for f in flags if f["severity"] == "minor")

    now = now_iso()
    slug = script.get("meta", {}).get("project") or project_dir.name
    if (project_dir / "project.json").is_file():
        slug = load_json(project_dir / "project.json").get("slug", slug)
    if existing and isinstance(existing.get("meta"), dict):
        meta = dict(existing["meta"])
        meta.update({"schema": "script_quality", "project": slug, "created_by": "script-quality-checker", "updated_at": now,
                     "revision": int(meta.get("revision", 1)) + 1})
    else:
        meta = {"schema": "script_quality", "version": 1, "project": slug, "created_by": "script-quality-checker", "created_at": now, "updated_at": now, "revision": 1}

    rubric = existing.get("rubric") if existing and isinstance(existing.get("rubric"), dict) else dict(PLACEHOLDER_RUBRIC)
    scored_by = existing.get("scored_by", "checker_only") if existing else "checker_only"
    rubric_scored = scored_by != "checker_only"
    if existing and not same_script and rubric_scored:
        notes.append("The rubric was scored for an earlier version of the script; re-score it before setting the verdict.")

    if blockers:
        verdict = "fail"
    elif auto_verdict:
        verdict = "pass_with_warnings" if flags else "pass"
    elif same_script and existing.get("verdict") in ("pass", "pass_with_warnings", "fail"):
        verdict = existing["verdict"]
    else:
        verdict = "fail"
        notes.append("Verdict set to 'fail' until a reviewer scores the rubric and sets it (or rerun with --auto-verdict).")

    auto_summary = (
        f"{AUTO_SUMMARY_PREFIX} {blockers} blocker, {majors} major, {minors} minor flag(s); "
        f"est. {metrics['estimated_duration_s']} s, {metrics['words']} words, grade {metrics['readability_grade']}. "
        + ("Rubric scored." if rubric_scored and same_script else "Rubric not scored for this version yet.")
    )
    summary = existing.get("summary") if existing and same_script and existing.get("summary") and not str(existing["summary"]).startswith(AUTO_SUMMARY_PREFIX) else auto_summary
    if summary is not auto_summary:
        def key(f: dict[str, Any]) -> tuple[str, str, str]:
            return (f.get("sentence_id", ""), f.get("rule", ""), f.get("severity", ""))
        if sorted(map(key, existing.get("flags", []))) != sorted(map(key, flags)):
            notes.append("Flags differ from the ones the reviewer's summary was written for; update the summary.")

    report: dict[str, Any] = {
        "meta": meta,
        "script_hash": script_hash,
        "metrics": metrics,
        "flags": flags,
        "rubric": rubric,
    }
    if existing and existing.get("variants"):
        report["variants"] = existing["variants"]
    report["scored_by"] = scored_by
    report["verdict"] = verdict
    report["summary"] = summary
    problems = schemas.validate(report, "script_quality")
    if problems:
        raise StudioError("Generated report is not schema-valid (bug or bad existing report):\n  " + "\n  ".join(problems[:20]))
    return report, notes


def print_human(report: dict[str, Any], notes: list[str], target: str) -> None:
    m = report["metrics"]
    print(f"{target}: verdict {report['verdict']} · {m['words']} words · {m['sentences']} sentences · est. {m['estimated_duration_s']} s · "
          f"first sentence {m['first_sentence_words']} words ({m['first_sentence_s']} s) · grade {m['readability_grade']}")
    for f in report["flags"]:
        print(f"  [{f['severity']:<7}] {f['sentence_id']:<7} {f['rule']:<24} {f['detail']}")
    for note in notes:
        print(f"  note: {note}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="check_script.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("project", help="project slug or path to a project folder")
    parser.add_argument("--dry-run", action="store_true", help="print the report JSON and write nothing")
    parser.add_argument("--auto-verdict", action="store_true", help="set the verdict from flags alone (fail / pass_with_warnings / pass)")
    parser.add_argument("--script", help="check another script file in the project (e.g. script/variants/v2.json); prints only")
    args = parser.parse_args(argv)
    try:
        project_dir = resolve_project(args.project)
        script_path = (project_dir / args.script) if args.script else project_dir / SCRIPT_REL
        if not script_path.is_file():
            raise StudioError(f"No script at {rel_to_root(script_path)}")
        is_main = script_path.resolve() == (project_dir / SCRIPT_REL).resolve()
        report_path = project_dir / REPORT_REL
        existing = load_json(report_path) if is_main and report_path.is_file() else None
        report, notes = build_report(project_dir, script_path, existing, args.auto_verdict)
        if args.dry_run or not is_main:
            if args.dry_run:
                print(json.dumps(report, indent=2, ensure_ascii=False))
                for note in notes:
                    print(f"note: {note}", file=sys.stderr)
            else:
                print_human(report, notes, rel_to_root(script_path))
        else:
            write_json_atomic(report_path, report)
            print_human(report, notes, rel_to_root(report_path))
        return 2 if any(f["severity"] == "blocker" for f in report["flags"]) else 0
    except StudioError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
