import pytest

from collector.signals.pain_kinds import PainKind, classify_pain


@pytest.mark.parametrize(
    "labels, kind",
    [
        (["bug"], PainKind.MAINTENANCE),
        (["type: bug"], PainKind.MAINTENANCE),
        (["kind/bug"], PainKind.MAINTENANCE),
        (["\U0001f41b Bug"], PainKind.MAINTENANCE),
        (["Technical Debt"], PainKind.MAINTENANCE),
        (["documentation"], PainKind.MAINTENANCE),
        (["area: performance"], PainKind.MAINTENANCE),
        (["out of scope"], PainKind.NEW_TOOL),
        (["wontfix"], PainKind.NEW_TOOL),
        (["won't fix"], PainKind.NEW_TOOL),
        (["new tool"], PainKind.NEW_TOOL),
        (["plugin"], PainKind.EXTENSION),
        (["area: plugins"], PainKind.EXTENSION),
        (["Integration"], PainKind.EXTENSION),
        (["add-on"], PainKind.EXTENSION),
        (["good first issue"], PainKind.CONTRIBUTION),
        (["good-first-issue"], PainKind.CONTRIBUTION),
        (["Help Wanted"], PainKind.CONTRIBUTION),
        (["help-wanted"], PainKind.CONTRIBUTION),
        (["hacktoberfest"], PainKind.CONTRIBUTION),
    ],
)
def test_labels_are_read_as_words_whatever_their_spelling(labels, kind):
    assert classify_pain(labels) is kind


@pytest.mark.parametrize(
    "labels",
    [
        [],
        ["enhancement"],
        ["feature request", "feature"],
        ["debug"],  # "bug" only as a whole word
        ["builder"],  # not "build"
        ["pluginless"],
        ["", "  "],
    ],
)
def test_labels_that_say_nothing_leave_the_pain_unclassified(labels):
    assert classify_pain(labels) is None


def test_the_nature_of_the_work_wins_over_the_invitation_to_do_it():
    assert classify_pain(["help wanted", "bug"]) is PainKind.MAINTENANCE
    assert classify_pain(["good first issue", "plugin"]) is PainKind.EXTENSION
    assert classify_pain(["help wanted", "out of scope"]) is PainKind.NEW_TOOL


def test_maintenance_wins_over_extension_and_new_tool():
    assert classify_pain(["integration tests"]) is PainKind.MAINTENANCE
    assert classify_pain(["plugin", "bug"]) is PainKind.MAINTENANCE
    assert classify_pain(["new tool", "docs"]) is PainKind.MAINTENANCE


def test_new_tool_wins_over_extension():
    assert classify_pain(["plugin", "out of scope"]) is PainKind.NEW_TOOL


def test_a_phrase_must_sit_in_one_label_not_across_labels():
    assert classify_pain(["good", "first", "issue"]) is None
    assert classify_pain(["new", "tool"]) is None
