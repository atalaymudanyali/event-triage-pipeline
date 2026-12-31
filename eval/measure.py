"""Run the real pipeline steps on the test tickets, then mark the answers.

    uv run --group eval python eval/measure.py run practice --rpm 12 --max-calls 90
    uv run --group eval python eval/measure.py report practice

`run` calls Gemini and saves every raw answer in eval/results/. When the call limit or the
daily quota is reached it stops, and the same command carries on from there later.
`report` uses no Gemini calls. It compares the saved answers with the answer key: by default
the labels drafted by an AI (Claude) from LABEL_RULES.md, or with `--key human` the ones picked
by hand in label.py.

What is measured: `triage_ticket()` from agent.py, unchanged. Kafka, Postgres and the API are
not part of the measurement.
"""

import argparse
import hashlib
import json
import math
import os
import platform
import re
import statistics
import subprocess
import sys
import time
from collections import Counter
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
os.chdir(HERE.parent)  # the settings read .env from the project folder

from google import genai  # noqa: E402
from google.genai import errors  # noqa: E402

from triage_pipeline import agent  # noqa: E402
from triage_pipeline.config import settings  # noqa: E402
from triage_pipeline.models import (  # noqa: E402
    ClassificationResult,
    DraftResponse,
    SupportTicketEvent,
    TicketCategory,
    Urgency,
    UrgencyAssessment,
)

STEPS = {ClassificationResult: "classify", UrgencyAssessment: "urgency", DraftResponse: "draft"}
TICKET_FIELDS = ("customer_name", "customer_email", "subject", "message")
URGENCIES = [u.value for u in Urgency]
CATEGORIES = [c.value for c in TicketCategory]
LANGUAGES = {"tr": "Turkish", "en": "English"}


def read_json(path: Path, default=None):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


# ---------------------------------------------------------------- run


class StopRun(Exception):
    """Carrying on now would not help: daily quota used up, or the request was refused."""


class CallRecorder:
    """Sits between agent.py and Gemini: spaces the calls out and writes down each one."""

    def __init__(self, rpm: float):
        self.gap = 60 / rpm
        self.last_start = -math.inf
        self.real_call = genai.models.Models.generate_content
        self.total = 0
        self.reset()

    def reset(self):
        self.calls = []
        self.paced = 0.0  # seconds we chose to wait; not the pipeline's time

    def install(self):
        recorder = self

        def generate_content(models, **kwargs):
            return recorder.call(models, kwargs)

        genai.models.Models.generate_content = generate_content

    def call(self, models, kwargs):
        wait = max(0.0, self.last_start + self.gap - time.monotonic())
        time.sleep(wait)
        self.paced += wait
        self.last_start = start = time.monotonic()
        self.total += 1

        schema = kwargs["config"].response_schema
        record = {"step": STEPS[schema]}
        self.calls.append(record)
        try:
            response = self.real_call(models, **kwargs)
        except Exception as e:
            record["seconds"] = round(time.monotonic() - start, 3)
            record["error"] = clean_error(e)
            if isinstance(e, errors.APIError):
                record["code"] = e.code
                if e.code == 429 and "PerDay" in str(e):
                    limit = re.search(r"'quotaValue': '(\d+)'", str(e))
                    detail = f" ({limit[1]} calls a day for this model)" if limit else ""
                    raise StopRun(f"Gemini's daily free quota is used up{detail}") from None
                if e.code in (400, 401, 403, 404):
                    raise StopRun(f"Gemini refused the request: {record['error']}") from None
            raise
        record["seconds"] = round(time.monotonic() - start, 3)
        record["model_version"] = response.model_version
        record["text"] = response.text
        try:
            schema.model_validate(json.loads(response.text))
            record["valid"] = True
        except (ValueError, TypeError) as e:  # not JSON, wrong shape, or empty
            record["valid"] = False
            record["problem"] = clean_error(e)
        return response


def clean_error(error: Exception) -> str:
    text = f"{type(error).__name__}: {error}"
    if settings.gemini_api_key:
        text = text.replace(settings.gemini_api_key, "[key]")
    return text[:500]


def triage_once(ticket: dict, recorder: CallRecorder) -> dict:
    """Give the ticket up to MAX_RETRIES tries, the limit the consumer is meant to apply.

    A bad answer uses up a try. An outage (no answer at all) does not say anything about the
    pipeline's quality, so the ticket is put aside and done again in a later run.
    """
    event = SupportTicketEvent(event_id=ticket["id"], **{f: ticket[f] for f in TICKET_FIELDS})
    recorder.reset()
    row = {"type": "ticket", "id": ticket["id"], "attempts": []}
    start = time.monotonic()
    for _ in range(settings.max_retries):
        first_call = len(recorder.calls)
        try:
            result = agent.triage_ticket(event)
        except StopRun:
            raise
        except Exception as e:
            calls = recorder.calls[first_call:]
            row["attempts"].append({"ok": False, "error": clean_error(e), "calls": calls})
            if not calls or "error" in calls[-1]:
                row["type"] = "interrupted"
                break
        else:
            row["attempts"].append({"ok": True, "calls": recorder.calls[first_call:]})
            row["result"] = result.model_dump(mode="json")
            break
    row["seconds"] = round(time.monotonic() - start - recorder.paced, 3)
    row["finished_at"] = now()
    return row


def load_key(name: str, human: dict) -> dict:
    if name == "human":
        return human
    drafts = read_json(HERE / "labels" / "draft.json")
    return {i: {f: d[f] for f in ("category", "urgency")} | {"done": True}
            for i, d in drafts.items()}  # fmt: skip


def prompt_fingerprint() -> str:
    prompts = agent.CLASSIFY_PROMPT + agent.URGENCY_PROMPT + agent.DRAFT_PROMPT
    return hashlib.sha256(prompts.encode()).hexdigest()[:12]


def labels_fingerprint(labels: dict, tickets: list[dict]) -> str:
    key = [
        (t["id"], labels[t["id"]]["category"], labels[t["id"]]["urgency"])
        for t in tickets
        if t["id"] in labels
    ]
    return hashlib.sha256(json.dumps(key).encode()).hexdigest()[:12]


def machine() -> str:
    chip = platform.processor() or platform.machine()
    if sys.platform == "darwin":
        command = ["sysctl", "-n", "machdep.cpu.brand_string"]
        chip = subprocess.run(command, capture_output=True, text=True).stdout.strip() or chip
    return f"{chip}, {platform.system()}, Python {platform.python_version()}"


def load_run(path: Path) -> tuple[dict, list[dict]]:
    info, *rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    return info, rows


def finished_ids(rows: list[dict]) -> set[str]:
    return {r["id"] for r in rows if r["type"] == "ticket"}


def append(path: Path, row: dict):
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def run(args, tickets: list[dict], labels: dict):
    if settings.gemini_api_key in ("", "your-api-key-here"):
        sys.exit("No Gemini key found. Put GEMINI_API_KEY in the .env file yourself.")
    missing = [t["id"] for t in tickets if not labels.get(t["id"], {}).get("done")]
    if args.set == "final" and missing:
        sys.exit(
            f"{len(missing)} final tickets have no label yet. The answer key must be "
            "finished before the exam starts: python3 eval/label.py"
        )

    fingerprint = prompt_fingerprint()
    path = None
    for old in sorted(args.results.glob(f"{args.set}_*.jsonl")):
        info, rows = load_run(old)
        same = info["model"] == settings.gemini_model and info["prompts"] == fingerprint
        if same and len(finished_ids(rows)) < info["tickets"]:
            path = old
    if path:
        print(f"Carrying on with {path.name}")
    else:
        args.results.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y-%m-%d_%H%M%S")
        path = args.results / f"{args.set}_{settings.gemini_model}_{stamp}.jsonl"
        info = {
            "type": "run",
            "set": args.set,
            "model": settings.gemini_model,
            "started_at": now(),
            "tickets": len(tickets),
            "max_tries": settings.max_retries,
            "machine": machine(),
            "google_genai": genai.__version__,
            "prompts": fingerprint,
            "key": args.key,
            "labels": labels_fingerprint(labels, tickets),
        }
        append(path, info)
        print(f"New run: {path.name}")

    done = finished_ids(load_run(path)[1])
    recorder = CallRecorder(args.rpm)
    recorder.install()
    outages = 0
    for ticket in tickets:
        if ticket["id"] in done:
            continue
        if recorder.total + len(STEPS) > args.max_calls:
            print(f"Stopped at the limit of {args.max_calls} calls.")
            break
        try:
            row = triage_once(ticket, recorder)
        except StopRun as e:
            interrupted = {"type": "interrupted", "id": ticket["id"], "finished_at": now()}
            append(path, interrupted | {"error": str(e)})
            print(f"Stopped: {e}.")
            break
        append(path, row)
        if row["type"] == "ticket":
            done.add(ticket["id"])
            outages = 0
            state = "ok" if "result" in row else "FAILED"
        else:
            outages += 1
            state = "put aside, Gemini did not answer"
        print(f"{ticket['id']} {state} ({row['seconds']:.1f} s)", flush=True)
        if outages == 3:
            print("Stopped: Gemini did not answer for three tickets in a row.")
            break
    print(f"{len(done)} of {len(tickets)} tickets done, {recorder.total} calls made this time.")
    if len(done) < len(tickets):
        print("Run the same command again later to carry on.")


# ---------------------------------------------------------------- report


def share(hits: int, total: int) -> str:
    """Hits, percentage and 95% range (Wilson): where the true value plausibly lies."""
    if not total:
        return "no data"
    z, p = 1.96, hits / total
    middle = (p + z * z / (2 * total)) / (1 + z * z / total)
    half = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total**2)) / (1 + z * z / total)
    low, high = max(0.0, middle - half), min(1.0, middle + half)
    return f"{hits}/{total} = {100 * p:.1f}% (95% range {100 * low:.0f}–{100 * high:.0f}%)"


def percentile(values: list[float], percent: float) -> float:
    """Nearest rank: always a time that was really measured."""
    return sorted(values)[max(0, math.ceil(percent / 100 * len(values)) - 1)]


def table(header: list[str], rows: list[list]) -> list[str]:
    def line(cells):
        clean = (str(c).replace("|", "\\|").replace("\n", " ") for c in cells)
        return "| " + " | ".join(clean) + " |"

    return [line(header), "|" + "---|" * len(header), *map(line, rows), ""]


def check_replies(rows: list[dict], by_id: dict, path: Path) -> dict:
    """Detect each reply's language offline. Doubtful ones go to a file for a human answer."""
    from lingua import Language, LanguageDetectorBuilder

    codes = {
        Language.TURKISH: "tr",
        Language.ENGLISH: "en",
        Language.GERMAN: "de",
        Language.FRENCH: "fr",
        Language.SPANISH: "es",
    }
    detector = LanguageDetectorBuilder.from_languages(*codes).build()
    checks = read_json(path, {})
    for row in rows:
        ticket, reply = by_id[row["id"]], row["result"]["draft_response"]
        best = detector.compute_language_confidence_values(reply)[0]
        found, sure = codes[best.language], best.value >= 0.9
        # Also look at each sentence, to notice a reply that mixes two languages.
        sentences = [s for s in re.split(r"(?<=[.!?])\s+|\n+", reply) if len(s.split()) >= 4]
        mixed = any(
            codes.get(detector.detect_language_of(s)) != ticket["language"] for s in sentences
        )
        doubtful = found != ticket["language"] or not sure or mixed
        old = checks.get(row["id"], {})
        checks[row["id"]] = {
            "ticket_language": ticket["language"],
            "detected": found,
            "confidence": round(best.value, 3),
            "needs_human": doubtful,
            "human_says_ok": old.get("human_says_ok") if old.get("reply") == reply else None,
            "reply": reply,
        }
    path.write_text(json.dumps(checks, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return checks


def report(args, tickets: list[dict], labels: dict, human: dict):
    if args.file:
        path = args.file
    else:
        found = sorted(args.results.glob(f"{args.set}_*.jsonl"), key=lambda p: p.stat().st_mtime)
        if not found:
            sys.exit("Nothing to report yet. Do a `run` first.")
        path = found[-1]
    info, rows = load_run(path)
    by_id = {t["id"]: t for t in tickets}
    drafts = read_json(HERE / "labels" / "draft.json")
    done = [r for r in rows if r["type"] == "ticket"]
    marked = [r for r in done if labels.get(r["id"], {}).get("done")]
    answered = [r for r in done if "result" in r]
    if not done:
        sys.exit("No finished tickets in this run yet.")

    # A ticket that never got a valid answer counts as wrong, not as missing.
    def right(row, field):
        return "result" in row and row["result"][field] == labels[row["id"]][field]

    def distance(row):
        """Levels away from the label: +1 is one level too urgent."""
        if "result" not in row:
            return None
        said, correct = row["result"]["urgency"], labels[row["id"]]["urgency"]
        return URGENCIES.index(said) - URGENCIES.index(correct)

    n = len(marked)
    out = [f"# {info['set'].capitalize()} run, {info['model']}", ""]
    out += [
        f"- Run: {info['started_at'][:10]} to {done[-1]['finished_at'][:10]}, `{path.name}`",
        f"- Tickets: {len(done)} of {info['tickets']} done, {n} of them marked. "
        "All tickets are made up.",
        f"- Machine: {info['machine']}. Gemini itself runs on Google's servers.",
        f"- google-genai {info['google_genai']}, prompts `{info['prompts']}`, one run only: "
        "a second run can give slightly different answers.",
    ]
    if len(done) < info["tickets"]:
        out.append("- **Not finished: do not quote these numbers.**")
    if info["labels"] != labels_fingerprint(labels, tickets):
        out.append("- **The labels were changed after this run started.**")
    out.append("")

    if marked:
        exact = sum(right(r, "urgency") for r in marked)
        near = sum(distance(r) is not None and abs(distance(r)) <= 1 for r in marked)
        both = sum(right(r, "category") and right(r, "urgency") for r in marked)
        top_c = Counter(labels[r["id"]]["category"] for r in marked).most_common(1)[0]
        top_u = Counter(labels[r["id"]]["urgency"] for r in marked).most_common(1)[0]
        out += ["## Accuracy", ""]
        out += table(
            ["Measure", "Result", "Always giving the most common answer"],
            [
                ["Category", share(sum(right(r, "category") for r in marked), n),
                 f"{100 * top_c[1] / n:.1f}% (`{top_c[0]}`)"],
                ["Urgency, exact", share(exact, n), f"{100 * top_u[1] / n:.1f}% (`{top_u[0]}`)"],
                ["Urgency, exact or one level off", share(near, n), ""],
                ["Category and urgency both right", share(both, n), ""],
            ],
        )  # fmt: skip

        def group(name, test):
            some = [r for r in marked if test(r["id"])]
            if not some:
                return []
            hits = [sum(right(r, field) for r in some) for field in ("category", "urgency")]
            return [[name, *(f"{h}/{len(some)}" for h in hits)]]

        parts = []
        for code, name in LANGUAGES.items():
            parts += group(name, lambda i, c=code: by_id[i]["language"] == c)
        for level in ("clear", "unclear", "difficult"):
            parts += group(level.capitalize(), lambda i, v=level: by_id[i]["difficulty"] == v)
        parts += group("Settled by the prompt alone", lambda i: not drafts[i]["open_rules"])
        parts += group("Needs a rule the prompt lacks", lambda i: bool(drafts[i]["open_rules"]))
        out += ["### By group", "", *table(["Tickets", "Category", "Urgency"], parts)]

        mixups = Counter(
            (labels[r["id"]]["category"], r["result"]["category"])
            for r in marked
            if "result" in r and not right(r, "category")
        )
        out += ["## Common mistakes", "", "### Category", ""]
        if mixups:
            pairs = [[f"`{a}`", f"`{b}`", c] for (a, b), c in mixups.most_common()]
            out += table(["Correct", "Pipeline said", "Times"], pairs)
        else:
            out += ["None.", ""]
        grid = Counter(
            (labels[r["id"]]["urgency"], r["result"]["urgency"]) for r in marked if "result" in r
        )
        cells = [[f"**{a}**", *(grid[a, b] for b in URGENCIES)] for a in URGENCIES]
        steps = [distance(r) for r in marked if "result" in r]
        out += ["### Urgency (rows: correct, columns: pipeline said)", ""]
        out += table(["", *URGENCIES], cells)
        out += [
            f"Too urgent: {sum(s > 0 for s in steps)}. "
            f"Not urgent enough: {sum(s < 0 for s in steps)}.",
            "",
        ]
        wrong = [r for r in marked if not (right(r, "category") and right(r, "urgency"))]
        out += ["### Every wrong ticket", ""]
        listed = []
        for r in wrong:
            label, said = labels[r["id"]], r.get("result")
            listed.append([
                r["id"], by_id[r["id"]]["subject"], f"{label['category']}, {label['urgency']}",
                f"{said['category']}, {said['urgency']}" if said else "no valid answer",
                ", ".join(drafts[r["id"]]["open_rules"]) or "–",
                said["reasoning"] if said else r["attempts"][-1]["error"],
            ])  # fmt: skip
        head = ["ID", "Subject", "Correct", "Pipeline said", "Rule the prompt lacks", "Its reason"]
        out += table(head, listed) if listed else ["None.", ""]

        fields = ("category", "urgency")
        picks = {
            t["id"]: human[t["id"]]["first_pick"]
            for t in tickets
            if human.get(t["id"], {}).get("done")
        }
        same = [sum(p[f] == drafts[i][f] for i, p in picks.items()) for f in fields]
        source = {
            "drafts": "drafted by an AI (Claude) from the written rules, not labelled by a person",
            "human": "chosen by a person, who saw an AI-written draft after a first pick",
        }[args.key]
        out.append(f"Answer key: {source}.")
        if picks:
            out[-1] += (
                f" A person labelled {len(picks)} tickets of this set; the first picks, made "
                f"before seeing the draft, matched it on category for {same[0]} and on urgency "
                f"for {same[1]}."
            )
        out.append("")

    first = [c for r in done for c in r["attempts"][0]["calls"] if "text" in c]
    out += ["## Valid output (matches the Pydantic schema)", ""]
    out += table(
        ["Measure", "Result"],
        [
            ["Single step outputs, first try", share(sum(c["valid"] for c in first), len(first))],
            ["Tickets with all 3 steps valid, first try",
             share(sum(r["attempts"][0]["ok"] for r in done), len(done))],
            [f"Tickets valid within {info['max_tries']} tries", share(len(answered), len(done))],
        ],
    )  # fmt: skip
    out += [
        "Gemini is given the schema with every call, so a high share is expected. "
        "It says nothing about whether the answer is right.",
        "",
    ]

    out += ["## Reply language", ""]
    if answered:
        checks_path = path.with_name(path.stem + "_replies.json")
        checks = check_replies(answered, by_id, checks_path)
        waiting = [i for i, c in checks.items() if c["needs_human"] and c["human_says_ok"] is None]
        good = sum(not c["needs_human"] or c["human_says_ok"] is True for c in checks.values())
        if waiting:
            out.append(
                f"**Not final:** {len(waiting)} doubtful replies need a human answer in "
                f"`{checks_path.name}` (`human_says_ok`: true or false): {', '.join(waiting)}."
            )
        else:
            by_hand = sum(c["needs_human"] for c in checks.values())
            out.append(
                f"Reply in the ticket's language: {share(good, len(checks))}. "
                f"Checked with an offline detector, {by_hand} doubtful ones by hand."
            )
        named = sum(
            r["result"]["language"].lower()[:2] == by_id[r["id"]]["language"] for r in answered
        )
        out += ["", f"Language named correctly in step 1: {share(named, len(answered))}.", ""]

    out += ["## Reply quality", ""]
    by_person = read_json(path.with_name(path.stem + "_review.json"), {})
    by_ai = read_json(path.with_name(path.stem + "_review_ai.json"), {})
    quality = []
    for code, name in LANGUAGES.items():
        group_ = [r["id"] for r in answered if by_id[r["id"]]["language"] == code]
        for who, review in (("a person", by_person), ("an AI (Claude)", by_ai)):
            if group_ and all(i in review for i in group_):
                clean = sum(review[i]["clean_language"] for i in group_)
                claims = sum(review[i]["unbacked_claim"] for i in group_)
                quality.append([name, who, share(clean, len(group_)), share(claims, len(group_))])
                break
        else:
            quality.append([name, "not finished", "", ""])
    head = ["Replies", "Checked by", "Clean language", "Claims something it can't back up"]
    out += table(head, quality)
    out.append("Lower is better in the last column. Rules: `eval/REPLY_RULES.md`.")
    both_ = [i for i in by_person if i in by_ai]
    if both_:
        fields = ("clean_language", "unbacked_claim")
        same = [sum(by_person[i][f] == by_ai[i][f] for i in both_) for f in fields]
        out[-1] += (
            f" A person and the AI both checked {len(both_)} replies, without the AI seeing the "
            f"person's answers: they agreed on language for {same[0]} and on claims for {same[1]}."
        )
    out.append("")

    out += ["## Time per ticket", ""]
    times = [r["seconds"] for r in done]
    rows_ = [["Whole ticket (3 steps)", f"{statistics.median(times):.1f} s",
              f"{percentile(times, 95):.1f} s"]]  # fmt: skip
    for step in STEPS.values():
        one = [
            c["seconds"]
            for r in done
            for a in r["attempts"]
            for c in a["calls"]
            if c["step"] == step and "text" in c
        ]
        if one:
            cells = [f"{statistics.median(one):.1f} s", f"{percentile(one, 95):.1f} s"]
            rows_.append([f"Step: {step}", *cells])
    out += table(["What", "Median", "p95"], rows_)
    calls = [c for r in rows for a in r.get("attempts", []) for c in a["calls"]]
    failed = Counter(str(c.get("code", "network")) for c in calls if "error" in c)
    waited = sum(any("error" in c for a in r["attempts"] for c in a["calls"]) for r in done)
    aside = sum(r["type"] == "interrupted" for r in rows)
    out += [
        "Tickets were sent one at a time. Our own pauses between calls are left out; waits "
        f"after a failed call are included ({waited} of {len(done)} tickets had one).",
        "",
        f"Calls Gemini did not answer: {sum(failed.values())}"
        + (f" ({', '.join(f'{k}: {v}' for k, v in failed.items())})" if failed else "")
        + f". Tickets put aside and done again later: {aside}.",
    ]

    target = path.with_suffix(".md")
    target.write_text("\n".join(out) + "\n", encoding="utf-8")
    print("\n".join(out))
    print(f"\nSaved in {target}")


def main():
    parser = argparse.ArgumentParser(description="Measure the triage pipeline.")
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("run", "report"):
        sub = commands.add_parser(name)
        sub.add_argument("set", choices=["practice", "final"])
        sub.add_argument("--key", choices=["drafts", "human"], default="drafts")
        sub.add_argument("--labels", type=Path, default=HERE / "labels" / "human.json")
        sub.add_argument("--results", type=Path, default=HERE / "results")
        if name == "run":
            sub.add_argument("--rpm", type=float, required=True, help="calls per minute")
            sub.add_argument("--max-calls", type=int, required=True, help="stop after this many")
        else:
            sub.add_argument("--file", type=Path, help="a run file; the newest one by default")
    args = parser.parse_args()
    if args.command == "run" and args.rpm <= 0:
        parser.error("--rpm must be more than 0")
    tickets = read_json(HERE / f"tickets_{args.set}.json")
    human = read_json(args.labels, {})
    labels = load_key(args.key, human)
    if args.command == "run":
        run(args, tickets, labels)
    else:
        report(args, tickets, labels, human)


if __name__ == "__main__":
    main()
