"""Measure the LLM labelling against what a person says, instead of trusting it.

Two sets, two questions:

- `tests/fixtures/theme_signals.json` (a couple of dozen signals, themes written by hand):
  does the model give the themes a person expects, better than the heuristics do?
- A set of pains that a person labels by hand with what each one asks for (`pain_kind`):
  does the model read the kind right where the issue labels say nothing?

The pains come from the database: `export` writes ~100 of them, balanced by source and by
the kind their issue labels gave (the unclassified ones are a group of their own, and the
one the model is for), to a CSV whose `label_pain_kind` column is empty. **The ground truth
is yours: nothing here asks a model to fill it.** `score-pains` and `score-themes` then ask
the configured model (a paid call, a handful of requests) and print how it did next to the
heuristics.

    python -m collector.label_eval export --size 100 --out /tmp/pains_to_label.csv
    python -m collector.label_eval score-pains --labels pains_labeled.csv
    python -m collector.label_eval score-themes
    # --no-llm prints only the heuristics' score, for free
"""
import argparse
import csv
import io
import json
import random
import re
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterable, Optional, Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session

from ai.llm import LLMClient, LLMError, build_llm_client
from collector.signal_labeling import PAIN_KINDS, Label, LabelItem, merge_themes, request_labels
from collector.signals.theme_matching import ThemeMatcher
from collector.signals.themes import extract_themes
from db.models import SignalRecord

KIND_CHOICES = [*PAIN_KINDS, "none"]
UNCLASSIFIED = "unclassified"
DEFAULT_FIXTURE = Path(__file__).resolve().parent.parent / "tests" / "fixtures" / "theme_signals.json"
TAGGED_SOURCES = {"github", "devto", "stackoverflow"}  # the others are read from the title

COLUMNS = [
    "signal_id", "source", "kind_from_labels", "title", "url", "tags", "themes_heuristic",
    "label_pain_kind", "label_themes", "note",
]
REQUIRED_COLUMNS = ("signal_id", "title", "label_pain_kind")


# --- the set to label ---------------------------------------------------------------

def stratum(record) -> tuple[str, str]:
    return (record.source, record.pain_kind or UNCLASSIFIED)


def select_balanced(items: Iterable, size: int, *, key: Callable, seed: int = 0) -> list:
    """Up to `size` items, taking one from each group in turn: groups as even as they allow.

    A group with fewer items than its share gives all it has and the others fill the rest.
    The same items and seed always give the same selection (the caller orders the items).
    """
    rng = random.Random(seed)
    groups: dict = defaultdict(list)
    for item in items:
        groups[key(item)].append(item)
    queues = []
    for name in sorted(groups):
        rng.shuffle(groups[name])
        queues.append(groups[name])
    picked: list = []
    while len(picked) < size and any(queues):
        for queue in queues:
            if queue and len(picked) < size:
                picked.append(queue.pop())
    rng.shuffle(picked)  # so the person labelling doesn't meet the kinds in blocks
    return picked


def pains_to_label(db: Session, size: int, seed: int = 0) -> list[dict]:
    """CSV rows (see COLUMNS) for `size` pains, label columns empty."""
    pains = db.scalars(
        select(SignalRecord).where(SignalRecord.signal_type == "pain").order_by(SignalRecord.id)
    ).all()
    return [
        {
            "signal_id": p.id,
            "source": p.source,
            "kind_from_labels": p.pain_kind or "",
            "title": " ".join(p.title.split()),
            "url": p.url,
            "tags": ", ".join(str(t) for t in (p.tags or [])),
            "themes_heuristic": ", ".join(str(t) for t in (p.themes or [])),
            "label_pain_kind": "",
            "label_themes": "",
            "note": "",
        }
        for p in select_balanced(pains, size, key=stratum, seed=seed)
    ]


def write_csv(path: Path, rows: Sequence[dict], *, overwrite: bool = False) -> None:
    """Refuses to replace a file: it may be one you already spent an afternoon labelling."""
    if path.exists() and not overwrite:
        raise FileExistsError(f"{path} already exists (pass --force to replace it)")
    # utf-8 with a BOM is what Excel needs to show the accents right
    with path.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(rows)


# --- the set labelled by a person -----------------------------------------------------

@dataclass(frozen=True)
class EvalRow:
    signal_id: int
    source: str
    title: str
    tags: tuple[str, ...]
    themes: tuple[str, ...]  # the heuristics'
    kind_from_labels: str  # "" = the issue labels didn't say
    label_pain_kind: str  # the person's answer, one of KIND_CHOICES
    label_themes: tuple[str, ...]  # the person's themes; empty = not given


def _split(value: str) -> list[str]:
    return [part.strip() for part in re.split(r"[,;|]", value or "") if part.strip()]


def read_labeled(path: Path) -> tuple[list[EvalRow], int]:
    """(the labelled rows, how many rows are still without a `label_pain_kind`).

    Takes the comma or the semicolon an Excel in pt-BR saves with. A value that is not a
    kind is an error that names its line, so a typo can't quietly lower the score.
    """
    text = path.read_text(encoding="utf-8-sig")
    header = text.splitlines()[0] if text.strip() else ""
    delimiter = max(",;\t", key=header.count)
    reader = csv.DictReader(io.StringIO(text), delimiter=delimiter)
    missing = [c for c in REQUIRED_COLUMNS if c not in (reader.fieldnames or [])]
    if missing:
        raise ValueError(f"{path} has no column {', '.join(missing)}")

    rows: list[EvalRow] = []
    pending = 0
    for line, raw in enumerate(reader, start=2):
        kind = (raw.get("label_pain_kind") or "").strip().lower()
        if not kind:
            pending += 1
            continue
        if kind not in KIND_CHOICES:
            raise ValueError(
                f"line {line}: label_pain_kind {kind!r} is not one of {', '.join(KIND_CHOICES)}"
            )
        try:
            signal_id = int(raw["signal_id"])
        except (KeyError, ValueError):
            raise ValueError(f"line {line}: signal_id is not a number") from None
        rows.append(
            EvalRow(
                signal_id=signal_id,
                source=(raw.get("source") or "").strip(),
                title=(raw.get("title") or "").strip(),
                tags=tuple(_split(raw.get("tags", ""))),
                themes=tuple(_split(raw.get("themes_heuristic", ""))),
                kind_from_labels=(raw.get("kind_from_labels") or "").strip().lower(),
                label_pain_kind=kind,
                label_themes=extract_themes(_split(raw.get("label_themes", ""))),
            )
        )
    return rows, pending


# --- scores ---------------------------------------------------------------------------

@dataclass
class ThemeScore:
    n: int = 0
    precision: float = 0.0
    recall: float = 0.0
    f1: float = 0.0
    exact: int = 0  # signals whose themes are exactly the expected ones


def score_themes(pairs: Iterable[tuple[Iterable[str], Iterable[str]]]) -> ThemeScore:
    """Micro precision, recall and F1 of (predicted, expected) theme sets, and the exact matches."""
    n = exact = hit = predicted_total = expected_total = 0
    for predicted, expected in pairs:
        predicted, expected = set(predicted), set(expected)
        n += 1
        exact += predicted == expected
        hit += len(predicted & expected)
        predicted_total += len(predicted)
        expected_total += len(expected)
    precision = hit / predicted_total if predicted_total else 0.0
    recall = hit / expected_total if expected_total else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return ThemeScore(n=n, precision=precision, recall=recall, f1=f1, exact=exact)


@dataclass
class PainScore:
    labelled: int = 0
    pending: int = 0  # rows of the CSV the person has not labelled yet
    # heuristic: the kind the issue labels gave
    classified: int = 0
    classified_correct: int = 0
    # model: its reading of every labelled pain
    llm_correct: Optional[int] = None
    llm_missing: int = 0  # pains the answer left out
    confusion: Counter = field(default_factory=Counter)  # (person, model) -> count
    # what the pipeline ends with: the labels' kind when there is one, else the model's
    combined_correct: Optional[int] = None
    # themes, on the pains where the person wrote them
    themes_heuristic: ThemeScore = field(default_factory=ThemeScore)
    themes_model: Optional[ThemeScore] = None


def score_pains(
    rows: Sequence[EvalRow], predictions: Optional[dict[int, Label]], pending: int = 0
) -> PainScore:
    score = PainScore(labelled=len(rows), pending=pending)
    if predictions is not None:
        score.llm_correct = score.combined_correct = 0
    for row in rows:
        truth = row.label_pain_kind
        if row.kind_from_labels:
            score.classified += 1
            score.classified_correct += row.kind_from_labels == truth
        if predictions is None:
            continue
        label = predictions.get(row.signal_id)
        if label is None:
            seen = "missing"
            score.llm_missing += 1
        else:
            seen = label.pain_kind.value if label.pain_kind else "none"
        score.confusion[(truth, seen)] += 1
        score.llm_correct += seen == truth
        score.combined_correct += (row.kind_from_labels or seen) == truth

    with_themes = [r for r in rows if r.label_themes]
    score.themes_heuristic = score_themes((r.themes, r.label_themes) for r in with_themes)
    if predictions is not None:
        score.themes_model = score_themes(
            (_themes_after(r.source, predictions.get(r.signal_id), r.themes), r.label_themes)
            for r in with_themes
        )
    return score


def _themes_after(source: str, label: Optional[Label], heuristic: Sequence[str]) -> Sequence[str]:
    """The themes a signal ends with once the labelling is applied (`merge_themes`)."""
    return merge_themes(source, heuristic, label.themes if label is not None else ())


# --- running the model ----------------------------------------------------------------

def label_in_batches(
    llm: LLMClient, items: Sequence[LabelItem], vocabulary: Sequence[str], batch_size: int
) -> dict[int, Label]:
    """The model's labels for all `items`. Raises LLMError at the first failed call."""
    labels: dict[int, Label] = {}
    for start in range(0, len(items), batch_size):
        labels.update(request_labels(llm, items[start : start + batch_size], vocabulary))
    return labels


def _vocabulary(theme_lists: Iterable[Sequence[str]], size: int = 200) -> list[str]:
    counts = Counter(t for themes in theme_lists for t in set(themes))
    return [t for t, _ in sorted(counts.items(), key=lambda pair: (-pair[1], pair[0]))[:size]]


def evaluate_pains(
    rows: Sequence[EvalRow], llm: Optional[LLMClient], *, pending: int = 0, batch_size: int = 20
) -> PainScore:
    predictions = None
    if llm is not None:
        items = [
            LabelItem(r.signal_id, r.source, "pain", r.title, r.tags, r.themes) for r in rows
        ]
        # The themes the heuristics gave, never the person's: that would hand over the answer.
        vocabulary = _vocabulary(r.themes for r in rows)
        predictions = label_in_batches(llm, items, vocabulary, batch_size)
    return score_pains(rows, predictions, pending)


@dataclass
class FixtureScore:
    heuristic: ThemeScore
    model: Optional[ThemeScore]
    differences: list[str] = field(default_factory=list)  # what the model got wrong, to read
    # source -> (heuristics, after the model): the model is expected to help where there are no tags
    by_source: dict = field(default_factory=dict)


def heuristic_themes(signal: dict, matcher: ThemeMatcher) -> tuple[str, ...]:
    """The themes the collector would give this signal (as tests/unit/test_theme_regression.py)."""
    if signal["source"] in TAGGED_SOURCES:
        return extract_themes(signal["tags"])
    return matcher.match(signal["title"])


def evaluate_fixture(
    fixture: dict, llm: Optional[LLMClient], *, batch_size: int = 20
) -> FixtureScore:
    signals = fixture["signals"]
    matcher = ThemeMatcher(fixture["vocabulary"])
    heuristic = {s["id"]: heuristic_themes(s, matcher) for s in signals}
    expected = {s["id"]: set(s["expected_themes"]) for s in signals}
    base = score_themes((heuristic[i], expected[i]) for i in expected)
    sources = sorted({s["source"] for s in signals})
    if llm is None:
        by_source = {
            name: (score_themes((heuristic[s["id"]], expected[s["id"]]) for s in signals if s["source"] == name), None)
            for name in sources
        }
        return FixtureScore(base, None, by_source=by_source)

    ids = {s["id"]: n for n, s in enumerate(signals, start=1)}  # the labelling wants integers
    items = [
        LabelItem(
            ids[s["id"]], s["source"], "question" if s["source"] == "stackoverflow" else "trend",
            s["title"], tuple(s.get("tags", ())), heuristic[s["id"]],
        )
        for s in signals
    ]
    labels = label_in_batches(llm, items, fixture["vocabulary"], batch_size)
    after = {
        s["id"]: _themes_after(s["source"], labels.get(ids[s["id"]]), heuristic[s["id"]])
        for s in signals
    }
    differences = []
    for s in signals:
        got, want = set(after[s["id"]]), expected[s["id"]]
        if got != want:
            differences.append(
                f"{s['title'][:70]!r}: missing {sorted(want - got)}, extra {sorted(got - want)}"
            )
    by_source = {
        name: tuple(
            score_themes((themes[s["id"]], expected[s["id"]]) for s in signals if s["source"] == name)
            for themes in (heuristic, after)
        )
        for name in sources
    }
    model = score_themes((after[i], expected[i]) for i in expected)
    return FixtureScore(base, model, differences, by_source)


# --- reports --------------------------------------------------------------------------

def _pct(part: int, whole: int) -> str:
    return f"{100 * part / whole:.0f}%" if whole else "-"


def _themes_line(name: str, score: ThemeScore) -> str:
    return (
        f"  {name:<22} precision {score.precision:.2f}  recall {score.recall:.2f}  "
        f"F1 {score.f1:.2f}  exact {score.exact}/{score.n}"
    )


def format_pain_report(score: PainScore) -> str:
    lines = [f"Pains labelled by a person: {score.labelled} ({score.pending} still without a label)"]
    if not score.labelled:
        return "\n".join(lines)
    lines.append(
        f"  issue labels:  classify {_pct(score.classified, score.labelled)} of them, "
        f"right on {_pct(score.classified_correct, score.classified)} of those"
    )
    if score.llm_correct is None:
        lines.append("  model: not run (--no-llm)")
    else:
        lines.append(f"  model:         right on {_pct(score.llm_correct, score.labelled)} of all of them"
                     + (f" ({score.llm_missing} left out of its answer)" if score.llm_missing else ""))
        lines.append(f"  pipeline:      right on {_pct(score.combined_correct, score.labelled)} "
                     "(the issue labels' kind when there is one, else the model's)")
        lines.append("  person -> model:")
        for (truth, seen), count in sorted(score.confusion.items(), key=lambda kv: (-kv[1], kv[0])):
            lines.append(f"    {truth:<13} -> {seen:<13} {count}")
    if score.themes_heuristic.n:
        lines.append(f"Themes, on the {score.themes_heuristic.n} pains where you wrote them:")
        lines.append(_themes_line("heuristics", score.themes_heuristic))
        if score.themes_model is not None:
            lines.append(_themes_line("after the model", score.themes_model))
    return "\n".join(lines)


def format_fixture_report(score: FixtureScore) -> str:
    lines = [f"Themes on tests/fixtures/theme_signals.json ({score.heuristic.n} signals):"]
    lines.append(_themes_line("heuristics", score.heuristic))
    if score.model is None:
        lines.append("  model: not run (--no-llm)")
    else:
        lines.append(_themes_line("after the model", score.model))
        lines.append("  by source (F1, heuristics -> after the model):")
        for name, (before, after) in score.by_source.items():
            lines.append(f"    {name:<14} {before.f1:.2f} -> {after.f1:.2f}  ({before.n} signals)")
        lines.extend(f"    - {line}" for line in score.differences)
    return "\n".join(lines)


# --- command line ---------------------------------------------------------------------

def _client(no_llm: bool) -> tuple[Optional[LLMClient], Optional[str]]:
    """(client, None), (None, None) with --no-llm, or (None, why not)."""
    if no_llm:
        return None, None
    try:
        llm = build_llm_client()
    except ValueError as exc:
        return None, str(exc)
    if llm is None:
        return None, "no API key for the configured LLM_PROVIDER (or pass --no-llm)"
    return llm, None


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m collector.label_eval", description=__doc__.split("\n\n")[0])
    commands = parser.add_subparsers(dest="command", required=True)

    export = commands.add_parser("export", help="write pains for you to label (needs the database)")
    export.add_argument("--out", required=True, type=Path)
    export.add_argument("--size", type=int, default=100)
    export.add_argument("--seed", type=int, default=0)
    export.add_argument("--force", action="store_true", help="replace the file if it exists")

    pains = commands.add_parser("score-pains", help="score the labelling on the pains you labelled")
    pains.add_argument("--labels", required=True, type=Path)
    pains.add_argument("--no-llm", action="store_true")
    pains.add_argument("--batch-size", type=int, default=20)

    themes = commands.add_parser("score-themes", help="score the themes on the hand-labelled fixture")
    themes.add_argument("--fixture", type=Path, default=DEFAULT_FIXTURE)
    themes.add_argument("--no-llm", action="store_true")
    themes.add_argument("--batch-size", type=int, default=20)

    args = parser.parse_args(argv)

    if args.command == "export":
        from db.session import SessionLocal

        db = SessionLocal()
        try:
            rows = pains_to_label(db, args.size, args.seed)
        finally:
            db.close()
        try:
            write_csv(args.out, rows, overwrite=args.force)
        except FileExistsError as exc:
            print(exc, file=sys.stderr)
            return 2
        groups = Counter((r["source"], r["kind_from_labels"] or UNCLASSIFIED) for r in rows)
        print(f"{len(rows)} pains written to {args.out}:")
        for (source, kind), count in sorted(groups.items()):
            print(f"  {source:<14} {kind:<13} {count}")
        print(
            "Fill label_pain_kind for each row with one of: "
            f"{', '.join(KIND_CHOICES)}. (label_themes and note are optional; 'none' = not a "
            "request, or you can't tell.)"
        )
        return 0

    llm, problem = _client(args.no_llm)
    if problem:
        print(problem, file=sys.stderr)
        return 2
    try:
        if args.command == "score-pains":
            rows, pending = read_labeled(args.labels)
            calls = -(-len(rows) // args.batch_size)
            if llm:
                print(f"Asking {llm.provider}/{llm.model}: {calls} calls for {len(rows)} pains")
            print(format_pain_report(evaluate_pains(rows, llm, pending=pending, batch_size=args.batch_size)))
        else:
            fixture = json.loads(args.fixture.read_text(encoding="utf-8"))
            if llm:
                print(f"Asking {llm.provider}/{llm.model}: {-(-len(fixture['signals']) // args.batch_size)} calls")
            print(format_fixture_report(evaluate_fixture(fixture, llm, batch_size=args.batch_size)))
    except LLMError as exc:
        print(f"The model call failed: {exc}", file=sys.stderr)
        return 1
    except (ValueError, OSError) as exc:
        print(exc, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
