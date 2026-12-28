import csv
import json
from datetime import datetime, timezone

import pytest

from ai.llm import FakeLLM, LLMError, LLMErrorKind
from collector import label_eval
from collector.label_eval import (
    COLUMNS,
    DEFAULT_FIXTURE,
    EvalRow,
    evaluate_fixture,
    evaluate_pains,
    pains_to_label,
    read_labeled,
    score_pains,
    score_themes,
    select_balanced,
    write_csv,
)
from collector.signal_labeling import MAX_THEMES, TAG_THEME_SOURCES, Label
from collector.signals.pain_kinds import PainKind
from db.models import SignalRecord

NOW = datetime(2026, 12, 27, 12, 0, tzinfo=timezone.utc)


def pain(db, n, *, source="github_issues", kind=None, type="pain", tags=("cli",), themes=("cli",)):
    db.add(
        SignalRecord(
            id=n, source=source, signal_type=type, title=f"Pain   number\n{n}", url=f"https://x.org/{n}",
            tags=list(tags), themes=list(themes), metric=1, metric_label="x", published_at=NOW,
            pain_kind=kind, collected_at=NOW,
        )
    )
    db.commit()


# --- the selection ---------------------------------------------------------------------

def test_the_selection_takes_the_groups_in_turn():
    items = [("a", n) for n in range(30)] + [("b", n) for n in range(30)] + [("c", n) for n in range(30)]
    picked = select_balanced(items, 12, key=lambda item: item[0])
    assert len(picked) == 12
    assert {name: sum(1 for p in picked if p[0] == name) for name in "abc"} == {"a": 4, "b": 4, "c": 4}


def test_a_small_group_gives_what_it_has_and_the_others_fill_in():
    items = [("big", n) for n in range(50)] + [("small", n) for n in range(3)] + [("mid", n) for n in range(20)]
    picked = select_balanced(items, 30, key=lambda item: item[0])
    counts = {name: sum(1 for p in picked if p[0] == name) for name in ("big", "small", "mid")}
    assert counts["small"] == 3 and sum(counts.values()) == 30
    assert abs(counts["big"] - counts["mid"]) <= 1  # 27 left to share between the two


def test_it_never_returns_more_than_there_is_nor_repeats():
    items = [("a", n) for n in range(5)]
    picked = select_balanced(items, 100, key=lambda item: item[0])
    assert sorted(picked) == items


def test_the_same_data_and_seed_give_the_same_selection_and_another_seed_another():
    items = [(name, n) for name in "abc" for n in range(40)]
    first = select_balanced(items, 20, key=lambda item: item[0], seed=1)
    assert select_balanced(items, 20, key=lambda item: item[0], seed=1) == first
    assert select_balanced(items, 20, key=lambda item: item[0], seed=2) != first


def test_the_pains_are_balanced_by_source_and_by_the_kind_the_labels_gave(db_session):
    n = 0
    for source in ("github_issues", "other"):
        for kind in (None, "extension", "maintenance"):
            for _ in range(10):
                n += 1
                pain(db_session, n, source=source, kind=kind)
    pain(db_session, 999, type="trend")  # not a pain: never offered

    rows = pains_to_label(db_session, 12)

    assert len(rows) == 12
    counts = {}
    for row in rows:
        key = (row["source"], row["kind_from_labels"])
        counts[key] = counts.get(key, 0) + 1
    assert set(counts.values()) == {2} and len(counts) == 6
    assert all(row["signal_id"] != 999 for row in rows)


def test_the_rows_leave_the_labels_empty_and_keep_the_title_on_one_line(db_session):
    pain(db_session, 1, kind="new_tool", tags=("cli", "rust"), themes=("cli",))
    (row,) = pains_to_label(db_session, 5)
    assert list(row) == COLUMNS
    assert row["label_pain_kind"] == row["label_themes"] == row["note"] == ""
    assert row["title"] == "Pain number 1"
    assert (row["kind_from_labels"], row["tags"], row["themes_heuristic"]) == ("new_tool", "cli, rust", "cli")


def test_the_csv_is_not_written_over_a_file_that_exists(tmp_path, db_session):
    pain(db_session, 1)
    path = tmp_path / "pains.csv"
    write_csv(path, pains_to_label(db_session, 5))
    path.write_text("my labels", encoding="utf-8")
    with pytest.raises(FileExistsError):
        write_csv(path, pains_to_label(db_session, 5))
    assert path.read_text(encoding="utf-8") == "my labels"
    write_csv(path, pains_to_label(db_session, 5), overwrite=True)
    assert path.read_bytes().startswith(b"\xef\xbb\xbf")  # a BOM, for Excel


# --- reading what the person labelled ---------------------------------------------------

def labeled_csv(tmp_path, rows, *, delimiter=","):
    path = tmp_path / "labeled.csv"
    with path.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS, delimiter=delimiter)
        writer.writeheader()
        for row in rows:
            writer.writerow({**{c: "" for c in COLUMNS}, **row})
    return path


def test_it_reads_the_labelled_rows_and_counts_the_pending_ones(tmp_path):
    path = labeled_csv(tmp_path, [
        {"signal_id": 1, "source": "github_issues", "title": "A", "tags": "cli, rust", "themes_heuristic": "cli",
         "kind_from_labels": "extension", "label_pain_kind": " New_Tool ", "label_themes": "Machine Learning; python"},
        {"signal_id": 2, "title": "B"},
    ])
    rows, pending = read_labeled(path)
    assert pending == 1 and len(rows) == 1
    row = rows[0]
    assert (row.signal_id, row.label_pain_kind, row.kind_from_labels) == (1, "new_tool", "extension")
    assert row.tags == ("cli", "rust") and row.themes == ("cli",)
    assert row.label_themes == ("machine-learning",)  # canonical; a language is not a theme


def test_it_reads_the_semicolons_an_excel_in_portuguese_saves(tmp_path):
    path = labeled_csv(tmp_path, [{"signal_id": 3, "title": "C; with a semicolon", "label_pain_kind": "none"}], delimiter=";")
    rows, _ = read_labeled(path)
    assert rows[0].title == "C; with a semicolon" and rows[0].label_pain_kind == "none"


def test_a_label_that_is_not_a_kind_is_an_error_that_names_the_line(tmp_path):
    path = labeled_csv(tmp_path, [
        {"signal_id": 1, "title": "A", "label_pain_kind": "extension"},
        {"signal_id": 2, "title": "B", "label_pain_kind": "extensão"},
    ])
    with pytest.raises(ValueError, match="line 3"):
        read_labeled(path)


def test_a_file_without_the_label_column_is_an_error(tmp_path):
    path = tmp_path / "x.csv"
    path.write_text("signal_id,title\n1,A\n", encoding="utf-8")
    with pytest.raises(ValueError, match="label_pain_kind"):
        read_labeled(path)


# --- scores -------------------------------------------------------------------------------

def row(n, truth, *, from_labels="", themes=("cli",), label_themes=()):
    return EvalRow(n, "github_issues", f"Title {n}", ("cli",), themes, from_labels, truth, tuple(label_themes))


def test_theme_scores():
    score = score_themes([({"a", "b"}, {"a", "b"}), ({"a", "x"}, {"a", "b", "c"}), (set(), {"a"})])
    assert (score.n, score.exact) == (3, 1)
    assert score.precision == pytest.approx(3 / 4) and score.recall == pytest.approx(3 / 6)
    assert score.f1 == pytest.approx(2 * 0.75 * 0.5 / 1.25)
    assert score_themes([]).f1 == 0.0


def test_pain_scores_separate_the_labels_the_model_and_the_pipeline():
    rows = [
        row(1, "extension", from_labels="extension"),  # labels right
        row(2, "maintenance", from_labels="extension"),  # labels wrong
        row(3, "new_tool"),  # unclassified; model right
        row(4, "contribution"),  # unclassified; model wrong
        row(5, "none"),  # unclassified; model silent
    ]
    predictions = {
        1: Label((), PainKind.NEW_TOOL),  # the model disagrees where the labels were right...
        2: Label((), PainKind.MAINTENANCE),  # ...and agrees where they were wrong
        3: Label((), PainKind.NEW_TOOL),
        4: Label((), PainKind.MAINTENANCE),
    }
    score = score_pains(rows, predictions, pending=2)

    assert (score.labelled, score.pending) == (5, 2)
    assert (score.classified, score.classified_correct) == (2, 1)
    assert score.llm_correct == 2 and score.llm_missing == 1
    assert score.confusion[("none", "missing")] == 1 and score.confusion[("contribution", "maintenance")] == 1
    # the pipeline keeps the labels' kind: right on 1 (labels) and 3 (model) only
    assert score.combined_correct == 2


def test_without_a_model_only_the_heuristics_are_scored():
    score = score_pains([row(1, "extension", from_labels="extension")], None)
    assert score.llm_correct is None and score.combined_correct is None and score.themes_model is None
    assert (score.classified, score.classified_correct) == (1, 1)


def test_themes_are_scored_only_where_the_person_wrote_them_and_after_the_model_if_it_gave_any():
    rows = [
        row(1, "none", themes=("cli",), label_themes=("cli", "rust-lang")),
        row(2, "none", themes=("web",), label_themes=("web",)),
        row(3, "none", themes=("web",)),  # no themes written: not scored
    ]
    predictions = {1: Label(("cli", "rust-lang"), None), 2: Label((), None)}  # 2: none given, the heuristic stays
    score = score_pains(rows, predictions)
    assert score.themes_heuristic.n == score.themes_model.n == 2
    assert score.themes_heuristic.exact == 1 and score.themes_model.exact == 2


def test_the_vocabulary_sent_to_the_model_holds_the_heuristic_themes_never_the_persons():
    rows = [row(1, "none", themes=("cli",), label_themes=("secret-answer",))]
    llm = FakeLLM({"labels": []})
    evaluate_pains(rows, llm)
    assert "secret-answer" not in llm.calls[0]["user"] and '"cli"' in llm.calls[0]["user"]


def test_the_pains_go_to_the_model_in_batches():
    rows = [row(n, "none") for n in range(1, 8)]
    llm = FakeLLM({"labels": []})
    evaluate_pains(rows, llm, batch_size=3)
    assert len(llm.calls) == 3


# --- the hand-labelled themes fixture ----------------------------------------------------

FIXTURE = json.loads(DEFAULT_FIXTURE.read_text(encoding="utf-8"))


def test_the_heuristics_score_on_the_fixture_is_perfect_because_the_regression_test_says_so():
    result = evaluate_fixture(FIXTURE, None)
    assert result.model is None
    assert result.heuristic.n == len(FIXTURE["signals"]) and result.heuristic.exact == result.heuristic.n
    assert all(after is None for _, after in result.by_source.values())


def test_a_model_that_answers_what_a_person_expects_is_exact_where_the_tags_are_kept():
    expected = {n: s["expected_themes"] for n, s in enumerate(FIXTURE["signals"], start=1)}

    def perfect(n, user):
        return {"labels": [{"id": i, "themes": t, "pain_kind": "none"} for i, t in expected.items()]}

    good = evaluate_fixture(FIXTURE, FakeLLM(perfect), batch_size=100)

    # Nothing it says is wrong. Where the tags' themes are kept the model's cap of MAX_THEMES
    # costs nothing; where the model decides it cuts what is beyond the cap.
    assert good.model.precision == 1.0
    cut = [s for s in FIXTURE["signals"] if s["source"] not in TAG_THEME_SOURCES and len(s["expected_themes"]) > MAX_THEMES]
    assert len(good.differences) == len(cut)
    assert good.model.exact == good.model.n - len(cut)
    assert set(good.by_source) == {s["source"] for s in FIXTURE["signals"]}
    assert all(0 <= before.f1 <= 1 and 0 <= after.f1 <= 1 for before, after in good.by_source.values())


def test_a_model_that_says_nothing_cannot_make_the_tagged_sources_worse():
    silent = evaluate_fixture(FIXTURE, FakeLLM({"labels": []}), batch_size=100)
    assert silent.model.f1 == silent.heuristic.f1 == 1.0 and silent.differences == []


def test_a_model_that_adds_themes_nobody_expected_loses_precision():
    expected = {n: s["expected_themes"][:MAX_THEMES - 1] for n, s in enumerate(FIXTURE["signals"], start=1)}

    def noisy(n, user):
        return {"labels": [{"id": i, "themes": [*t, "extra-theme"], "pain_kind": "none"} for i, t in expected.items()]}

    bad = evaluate_fixture(FIXTURE, FakeLLM(noisy), batch_size=100)
    assert bad.model.precision < 1.0 and bad.differences


def test_a_failed_call_surfaces_as_an_llm_error():
    llm = FakeLLM(LLMError("fake", LLMErrorKind.REJECTED, 401))
    with pytest.raises(LLMError):
        evaluate_fixture(FIXTURE, llm)


# --- the command line ----------------------------------------------------------------------

def test_the_command_scores_the_themes_without_a_model(capsys):
    assert label_eval.main(["score-themes", "--no-llm"]) == 0
    out = capsys.readouterr().out
    assert "heuristics" in out and "not run" in out


def test_the_command_asks_for_a_key_when_there_is_none(monkeypatch, capsys):
    monkeypatch.setattr(label_eval, "build_llm_client", lambda: None)
    assert label_eval.main(["score-themes"]) == 2
    assert "no API key" in capsys.readouterr().err


def test_the_command_reports_the_model_and_the_scores(monkeypatch, tmp_path, capsys):
    path = labeled_csv(tmp_path, [
        {"signal_id": 1, "title": "A", "tags": "cli", "themes_heuristic": "cli", "label_pain_kind": "new_tool"},
    ])
    llm = FakeLLM({"labels": [{"id": 1, "themes": ["cli"], "pain_kind": "new_tool"}]}, provider="fake", model="m-9")
    monkeypatch.setattr(label_eval, "build_llm_client", lambda: llm)

    assert label_eval.main(["score-pains", "--labels", str(path)]) == 0

    out = capsys.readouterr().out
    assert "fake/m-9: 1 calls for 1 pains" in out and "right on 100% of all of them" in out


def test_the_command_does_not_leak_the_provider_error_text(monkeypatch, tmp_path, capsys):
    path = labeled_csv(tmp_path, [{"signal_id": 1, "title": "A", "label_pain_kind": "none"}])
    monkeypatch.setattr(label_eval, "build_llm_client", lambda: FakeLLM(LLMError("fake", LLMErrorKind.UNAVAILABLE)))
    assert label_eval.main(["score-pains", "--labels", str(path)]) == 1
    assert "fake: the provider is unavailable or timed out" in capsys.readouterr().err


def test_the_export_command_writes_the_file_and_says_how_to_fill_it(monkeypatch, db_session, tmp_path, capsys):
    import db.session

    for n in range(1, 7):
        pain(db_session, n, kind=(None, "extension")[n % 2])
    monkeypatch.setattr(db.session, "SessionLocal", lambda: db_session)
    out = tmp_path / "pains.csv"

    assert label_eval.main(["export", "--size", "4", "--out", str(out)]) == 0

    said = capsys.readouterr().out
    assert "4 pains written" in said and "new_tool, extension, contribution, maintenance, none" in said
    with out.open(encoding="utf-8-sig", newline="") as handle:
        assert len(list(csv.DictReader(handle))) == 4

    monkeypatch.setattr(db.session, "SessionLocal", lambda: db_session)
    assert label_eval.main(["export", "--out", str(out)]) == 2  # does not replace it
    assert "already exists" in capsys.readouterr().err
