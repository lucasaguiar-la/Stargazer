import time
from unittest.mock import MagicMock

import pytest

from collector.signals import junk
from collector.signals.big_orgs import BIG_ORGS
from collector.signals.sources import github as github_module
from collector.signals.sources.github import GitHubSource
from config.settings import Settings, parse_day_list


def _repo(name="cool-tool", owner="acme", stars=300, license="mit", topics=(), **extra):
    repo = {
        "name": name, "full_name": f"{owner}/{name}", "description": "A real project",
        "html_url": f"https://github.com/{owner}/{name}", "topics": list(topics),
        "stargazers_count": stars, "pushed_at": "2026-11-20T10:00:00Z",
        "license": {"key": license} if license else None,
        "is_template": False, "mirror_url": None,
    }
    repo.update(extra)
    return repo


@pytest.fixture(autouse=True)
def _clear_readme_cache():
    github_module._readme_cache.clear()
    yield
    github_module._readme_cache.clear()


def _source(items, readme_size=2000, **kwargs):
    client = MagicMock()
    client.search_repositories.return_value = {"items": items}
    client.get_readme_size.return_value = readme_size
    defaults = dict(min_readme_bytes=500, require_license=True, exclude_junk=True)
    defaults.update(kwargs)
    return GitHubSource(client=client, **defaults), client


# --- junk rules ---------------------------------------------------------------

@pytest.mark.parametrize(
    "repo, expected",
    [
        (_repo("awesome-python"), "awesome-list"),
        (_repo("Awesome_Rust"), "awesome-list"),
        (_repo("my-list", topics=["awesome", "python"]), "awesome-list"),
        (_repo("my-list", topics=["awesome-list"]), "awesome-list"),
        (_repo("python-course-2026"), "course/tutorial"),
        (_repo("learn-rust"), "course/tutorial"),
        (_repo("web", topics=["tutorial"]), "course/tutorial"),
        (_repo("bootcamp-notes"), "course/tutorial"),
        (_repo("dotfiles"), "dotfiles"),
        (_repo("lucas-dotfiles"), "dotfiles"),
        (_repo("cfg", topics=["dotfiles"]), "dotfiles"),
        (_repo("linux-mirror"), "mirror"),
        (_repo("kernel", mirror_url="https://git.example/kernel"), "mirror"),
        (_repo("kernel", description="Mirror of the upstream repository"), "mirror"),
        (_repo("kernel", description="A read-only mirror of x"), "mirror"),
        (_repo("fastapi-template"), "template"),
        (_repo("py-boilerplate"), "template"),
        (_repo("proj", is_template=True), "template"),
        (_repo("proj", topics=["cookiecutter"]), "template"),
    ],
)
def test_junk_rules(repo, expected):
    assert junk.junk_reason(repo) == expected


@pytest.mark.parametrize(
    "repo",
    [
        _repo("awesomewm"),  # a window manager, not a list
        _repo("machine-learning-kit"),  # "learning" alone is not a course
        _repo("templater"),  # only whole words count
        _repo("mirrorball"),
        _repo("learnable-hashing"),
        _repo("fast-api", description="Mirrors requests to a backup service"),
        _repo("coursera-dl-tools" if False else "sync-tool"),
    ],
)
def test_real_projects_are_not_junk(repo):
    assert junk.junk_reason(repo) is None


def test_extra_junk_words_apply_to_names_and_topics():
    assert junk.junk_reason(_repo("my-leetcode-solutions"), ["leetcode"]) == "course/tutorial"
    assert junk.junk_reason(_repo("x", topics=["leetcode"]), ["leetcode"]) == "course/tutorial"
    assert junk.junk_reason(_repo("my-leetcode-solutions")) is None


# --- source filtering ---------------------------------------------------------

def test_source_drops_junk_and_unlicensed_repositories():
    items = [
        _repo("awesome-go"), _repo("good-one"), _repo("no-license", license=None),
        _repo("dotfiles"), _repo("another-good"),
    ]
    source, _ = _source(items)
    assert [s.url.rsplit("/", 1)[-1] for s in source.fetch_topic("go", 10)] == [
        "good-one", "another-good",
    ]


def test_license_requirement_can_be_turned_off():
    source, _ = _source([_repo("no-license", license=None)], require_license=False)
    assert len(source.fetch_topic("go", 5)) == 1


def test_junk_filter_can_be_turned_off():
    source, _ = _source([_repo("awesome-go")], exclude_junk=False)
    assert len(source.fetch_topic("go", 5)) == 1


def test_source_overfetches_and_keeps_only_the_wanted_number():
    items = [_repo(f"project-{i}", stars=900 - i) for i in range(30)]
    source, client = _source(items)
    signals = source.fetch_topic("python", 4)
    assert client.search_repositories.call_args.kwargs["per_page"] == 20  # 4 * 5
    assert [s.metric for s in signals] == [900, 899, 898, 897]  # best stars first


# --- README -------------------------------------------------------------------

def test_short_or_missing_readme_is_dropped():
    sizes = {"acme/tiny": 40, "acme/missing": 0, "acme/solid": 5000}
    source, client = _source([_repo("tiny"), _repo("missing"), _repo("solid")])
    client.get_readme_size.side_effect = lambda full_name: sizes[full_name]
    assert [s.title.split(" ")[0] for s in source.fetch_topic("go", 5)] == ["acme/solid"]


def test_readme_is_only_checked_for_repositories_that_passed_the_cheap_filters():
    items = [_repo("awesome-x"), _repo("no-license", license=None), _repo("ok")]
    source, client = _source(items)
    source.fetch_topic("go", 5)
    assert [c.args[0] for c in client.get_readme_size.call_args_list] == ["acme/ok"]


def test_readme_checks_stop_once_enough_signals_were_found():
    items = [_repo(f"p{i}") for i in range(10)]
    source, client = _source(items)
    assert len(source.fetch_topic("go", 2)) == 2
    assert client.get_readme_size.call_count == 2


def test_readme_results_are_cached_between_cycles():
    source, client = _source([_repo("ok")])
    source.fetch_topic("go", 5)
    source2, client2 = _source([_repo("ok")])
    source2.fetch_topic("go", 5)
    assert client.get_readme_size.call_count == 1
    assert client2.get_readme_size.call_count == 0


def test_stale_readme_cache_entries_are_checked_again():
    github_module._readme_cache["acme/ok"] = (time.time() - 8 * 86400, 10)
    source, client = _source([_repo("ok")])
    assert len(source.fetch_topic("go", 5)) == 1
    assert client.get_readme_size.call_count == 1


def test_readme_check_can_be_turned_off():
    source, client = _source([_repo("ok")], min_readme_bytes=0)
    assert len(source.fetch_topic("go", 5)) == 1
    client.get_readme_size.assert_not_called()


def test_failing_readme_endpoint_keeps_repositories_and_stops_checking(caplog):
    source, client = _source([_repo("a"), _repo("b"), _repo("c")])
    client.get_readme_size.side_effect = RuntimeError("rate limited")
    with caplog.at_level("WARNING", logger="stargazer.signals"):
        assert len(source.fetch_topic("go", 5)) == 3
    assert client.get_readme_size.call_count == 1  # not hammered
    assert any("README check failed" in r.getMessage() for r in caplog.records)


# --- diagnostics --------------------------------------------------------------

def test_everything_filtered_out_warns_with_the_reasons(caplog):
    source, _ = _source([_repo("awesome-x"), _repo("nolic", license=None)])
    with caplog.at_level("WARNING", logger="stargazer.signals"):
        assert source.fetch_topic("go", 5) == []
    message = caplog.records[-1].getMessage()
    assert "found 2 repositories" in message and "every one was filtered out" in message
    assert "awesome-list" in message and "no license" in message


# --- creation windows ---------------------------------------------------------

def _windowed_source(pools, **kwargs):
    """A source whose search answers depend on the creation window: {days: [repo names]}."""
    client = MagicMock()
    client.search_repositories.side_effect = lambda **search: {
        "items": [_repo(name) for name in pools.get(search["created_within_days"], [])]
    }
    client.get_readme_size.return_value = 2000
    defaults = dict(
        created_within_days=365, extra_windows_days=(30, 90), min_readme_bytes=0,
        require_license=True, exclude_junk=True,
    )
    defaults.update(kwargs)
    return GitHubSource(client=client, **defaults), client


def _names(signals):
    return [s.url.rsplit("/", 1)[-1] for s in signals]


def _searched_windows(client):
    return [c.kwargs["created_within_days"] for c in client.search_repositories.call_args_list]


def test_the_windows_take_turns_filling_the_limit():
    source, client = _windowed_source({
        30: ["new-a", "new-b", "new-c"],
        90: ["mid-a", "mid-b", "mid-c"],
        365: ["old-a", "old-b", "old-c"],
    })
    assert _names(source.fetch_topic("go", 6)) == [
        "new-a", "mid-a", "old-a", "new-b", "mid-b", "old-b",
    ]
    assert _searched_windows(client) == [30, 90, 365]


def test_a_repository_found_by_several_windows_counts_once():
    source, _ = _windowed_source({
        30: ["new-a"],
        90: ["new-a", "mid-a"],
        365: ["new-a", "mid-a", "old-a"],
    })
    assert _names(source.fetch_topic("go", 10)) == ["new-a", "mid-a", "old-a"]


def test_a_window_that_runs_out_leaves_its_turns_to_the_others():
    source, _ = _windowed_source({365: ["old-a", "old-b", "old-c", "old-d"]})
    assert _names(source.fetch_topic("go", 3)) == ["old-a", "old-b", "old-c"]


def test_the_readme_is_checked_once_and_only_for_repositories_pulled():
    source, client = _windowed_source(
        {30: ["new-a", "new-b"], 90: ["new-a", "mid-a"], 365: ["new-a", "old-a"]},
        min_readme_bytes=500,
    )
    assert _names(source.fetch_topic("go", 3)) == ["new-a", "mid-a", "old-a"]
    assert [c.args[0] for c in client.get_readme_size.call_args_list] == [
        "acme/new-a", "acme/mid-a", "acme/old-a",
    ]


@pytest.mark.parametrize(
    "widest, extra, searched",
    [
        (365, (90, 30, 30, 365, 700), [30, 90, 365]),  # sorted, unique, narrower only
        (30, (30, 90), [30]),
        (0, (30, 90), [30, 90, 0]),  # 0 = any age: the widest of all
        (365, (), [365]),
    ],
)
def test_only_windows_narrower_than_the_main_one_are_searched(widest, extra, searched):
    source, client = _windowed_source({}, created_within_days=widest, extra_windows_days=extra)
    source.fetch_topic("go", 5)
    assert _searched_windows(client) == searched


def test_an_empty_narrow_window_is_not_a_warning(caplog):
    source, _ = _windowed_source({365: ["old-a"]})
    with caplog.at_level("WARNING", logger="stargazer.signals"):
        assert _names(source.fetch_topic("swift", 5)) == ["old-a"]
    assert not [r for r in caplog.records if r.levelname == "WARNING"]


def test_extra_windows_setting_is_validated():
    assert parse_day_list("30, 90,") == [30, 90]
    assert parse_day_list("") == []
    assert Settings().signals_github_extra_windows_days == "30,90"
    for bad in ("30,abc", "0", "-30"):
        with pytest.raises(ValueError, match="SIGNALS_GITHUB_EXTRA_WINDOWS_DAYS"):
            Settings(signals_github_extra_windows_days=bad)


# --- big organizations --------------------------------------------------------

def test_repositories_of_big_organizations_are_left_out():
    source, _ = _source([_repo("sdk", owner="Microsoft"), _repo("indie", owner="acme")])
    assert _names(source.fetch_topic("go", 5)) == ["indie"]


def test_blocked_orgs_add_to_the_built_in_list():
    items = [_repo("a", owner="openai"), _repo("b", owner="SomeCorp"), _repo("c", owner="acme")]
    source, _ = _source(items, blocked_orgs="somecorp")
    assert _names(source.fetch_topic("go", 5)) == ["c"]


def test_the_built_in_list_can_be_turned_off_and_extra_orgs_still_apply():
    items = [_repo("a", owner="openai"), _repo("b", owner="SomeCorp")]
    source, _ = _source(items, exclude_big_orgs=False, blocked_orgs=["SomeCorp"])
    assert _names(source.fetch_topic("go", 5)) == ["a"]


def test_the_owner_has_to_match_exactly():
    source, _ = _source([_repo("x", owner="microsoft-fans"), _repo("google", owner="acme")])
    assert _names(source.fetch_topic("go", 5)) == ["x", "google"]


def test_built_in_organizations_are_lower_case_logins():
    assert all(login == login.lower() and "/" not in login for login in BIG_ORGS)
    assert {"microsoft", "google", "openai", "anthropics"} <= BIG_ORGS


# --- ceiling of the narrow windows --------------------------------------------

def _ceilings(client):
    return {
        c.kwargs["created_within_days"]: c.kwargs["max_stars"]
        for c in client.search_repositories.call_args_list
    }


@pytest.mark.parametrize(
    "main, narrow, expected",
    [
        (1000, 5000, {30: 5000, 90: 5000, 365: 1000}),
        (1000, 500, {30: 1000, 90: 1000, 365: 1000}),  # never lower than the main one
        (1000, 0, {30: 0, 90: 0, 365: 1000}),  # 0 = no upper bound
        (0, 5000, {30: 0, 90: 0, 365: 0}),
    ],
)
def test_only_the_narrow_windows_get_the_higher_ceiling(main, narrow, expected):
    source, client = _windowed_source({}, max_stars=main, extra_windows_max_stars=narrow)
    source.fetch_topic("go", 5)
    assert _ceilings(client) == expected


def test_ceiling_and_organization_defaults_and_validation():
    settings = Settings()
    assert settings.signals_github_extra_windows_max_stars == 5000
    assert settings.signals_github_exclude_big_orgs is True
    assert settings.signals_github_blocked_orgs == ""
    assert Settings(signals_github_extra_windows_max_stars=0)
    with pytest.raises(ValueError, match="EXTRA_WINDOWS_MAX_STARS"):
        Settings(signals_github_extra_windows_max_stars=10)

