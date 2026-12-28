from collector.signals import registry
from config.settings import settings
from core import signal_sources


def _set_flags(
    monkeypatch, github, stackoverflow, reddit, hackernews=False, devto=False, github_issues=False
):
    monkeypatch.setattr(settings, "signals_github_issues_enabled", github_issues)
    monkeypatch.setattr(settings, "signals_hackernews_enabled", hackernews)
    monkeypatch.setattr(settings, "signals_devto_enabled", devto)
    monkeypatch.setattr(settings, "signals_github_enabled", github)
    monkeypatch.setattr(settings, "signals_stackoverflow_enabled", stackoverflow)
    monkeypatch.setattr(settings, "signals_reddit_enabled", reddit)
    monkeypatch.setattr(settings, "signals_stackoverflow_unanswered_enabled", False)
    monkeypatch.setattr(settings, "signals_hackernews_ask_enabled", False)
    monkeypatch.setattr(settings, "signals_tool_requests_enabled", False)


def test_only_enabled_sources_are_built(monkeypatch):
    _set_flags(monkeypatch, github=True, stackoverflow=False, reddit=False)
    sources, skipped = registry.build_enabled_sources()
    assert [s.name for s in sources] == ["github"]
    assert skipped == []


def test_all_disabled_builds_nothing(monkeypatch):
    _set_flags(monkeypatch, False, False, False)
    assert registry.build_enabled_sources() == ([], [])


def test_enabled_reddit_without_credentials_is_skipped(monkeypatch):
    _set_flags(monkeypatch, False, False, True)
    monkeypatch.setattr(settings, "reddit_client_id", "")
    monkeypatch.setattr(settings, "reddit_client_secret", "")
    sources, skipped = registry.build_enabled_sources()
    assert sources == []
    assert skipped == [{"source": "reddit", "type": "pain", "skipped": "not configured"}]


def test_enabled_reddit_with_credentials_is_built(monkeypatch):
    _set_flags(monkeypatch, False, False, True)
    monkeypatch.setattr(settings, "reddit_client_id", "id")
    monkeypatch.setattr(settings, "reddit_client_secret", "secret")
    sources, skipped = registry.build_enabled_sources()
    assert [s.name for s in sources] == ["reddit"]
    assert skipped == []


def test_list_sources_reports_toggle_and_configuration(monkeypatch):
    _set_flags(monkeypatch, True, False, True)
    monkeypatch.setattr(settings, "reddit_client_id", "")
    by_name = {s["name"]: s for s in signal_sources.list_sources()}
    assert by_name["github"] == {"name": "github", "type": "trend", "enabled": True, "configured": True}
    assert by_name["stackoverflow"]["enabled"] is False
    assert by_name["reddit"]["type"] == "pain"
    assert by_name["reddit"]["enabled"] is True and by_name["reddit"]["configured"] is False


def test_hackernews_and_devto_need_no_credentials(monkeypatch):
    _set_flags(monkeypatch, False, False, False, hackernews=True, devto=True)
    sources, skipped = registry.build_enabled_sources()
    assert [s.name for s in sources] == ["hackernews", "devto"]
    assert skipped == []


def test_every_source_is_listed_with_its_type(monkeypatch):
    _set_flags(monkeypatch, True, True, False, hackernews=True, devto=False)
    by_name = {s["name"]: s for s in signal_sources.list_sources()}
    assert set(by_name) == {
        "github", "github_issues", "stackoverflow", "stackoverflow_unanswered", "hackernews",
        "hackernews_ask", "tool_requests", "devto", "reddit",
    }
    assert by_name["hackernews"]["type"] == "trend" and by_name["hackernews"]["enabled"]
    assert by_name["devto"]["type"] == "trend" and not by_name["devto"]["enabled"]


def test_github_issues_is_a_pain_source_left_out_of_topic_analytics(monkeypatch):
    _set_flags(monkeypatch, False, False, False, github_issues=True)
    sources, skipped = registry.build_enabled_sources()
    assert [s.name for s in sources] == ["github_issues"] and skipped == []
    assert sources[0].signal_type.value == "pain"
    assert signal_sources.non_analytics_sources() == [
        "github_issues", "stackoverflow_unanswered", "hackernews_ask", "tool_requests",
    ]
    assert "github_issues" not in signal_sources.cumulative_sources()


def test_github_issues_without_labels_is_skipped(monkeypatch):
    _set_flags(monkeypatch, False, False, False, github_issues=True)
    monkeypatch.setattr(settings, "signals_github_issues_labels", " , ")
    sources, skipped = registry.build_enabled_sources()
    assert sources == []
    assert skipped == [{"source": "github_issues", "type": "pain", "skipped": "not configured"}]


def test_every_adapter_takes_what_it_is_from_core():
    assert list(registry.SOURCES) == list(signal_sources.SOURCES)
    for name, cls in registry.SOURCES.items():
        info = signal_sources.SOURCES[name]
        assert cls.signal_type is info.signal_type
        assert cls.cumulative_metric is info.cumulative_metric
        assert cls.in_topic_analytics is info.in_topic_analytics
        assert cls.no_themes_reason == info.no_themes_reason


def test_core_knows_whether_a_source_can_run_as_the_adapter_does(monkeypatch):
    cases = [
        {"reddit_client_id": "", "reddit_client_secret": "", "signals_github_issues_labels": " , "},
        {"reddit_client_id": "id", "reddit_client_secret": "s", "reddit_subreddits": " , "},
        {"reddit_client_id": "id", "reddit_client_secret": "s", "signals_github_issues_labels": '"'},
        {"reddit_client_id": "id", "reddit_client_secret": "s", "signals_github_issues_labels": "bug"},
    ]
    for case in cases:
        for key, value in case.items():
            monkeypatch.setattr(settings, key, value)
        for name, cls in registry.SOURCES.items():
            assert signal_sources.is_configured(name) == cls().is_configured(), (name, case)
