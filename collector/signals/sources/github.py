import time
from collections import Counter
from typing import Callable, Iterable, Iterator, Optional, Sequence

from collector.github_client import GitHubClient, build_search_query, parse_repo_topics
from collector.signals.base import Signal, SignalSource, SignalType, from_iso, logger
from collector.signals.big_orgs import BIG_ORGS
from collector.signals.junk import junk_reason
from collector.signals.themes import extract_themes
from config.settings import parse_day_list, settings

OVERFETCH = 5  # candidates fetched per wanted signal: filters drop some (GitHub caps a page at 100)
README_CACHE_SECONDS = 7 * 86400

# full_name -> (checked_at, readme size). Module level so it outlives the
# per-cycle source instances: a README rarely changes and each check is a call.
_readme_cache: dict[str, tuple[float, int]] = {}


class GitHubSource(SignalSource):
    """Trend: rising repositories of a language.

    The search keeps only repositories created within `created_within_days`
    and pushed within `pushed_within_days` (0 turns a filter off) and with
    between `min_stars` and `max_stars` stars (max 0 = no upper bound). The star
    range defines "famous": above `max_stars` a repository is left out, so the
    most-starred ones among the new, active and still unknown come up. Forks and
    archived repositories are left out, and `repo_topics` (GitHub `topic:`
    qualifiers, all required) narrows the search further when set. `help_wanted` keeps only
    repositories with open `help wanted` and/or `good first issue` issues.

    A search returns the most-starred first, so over one wide window every result
    sits just under `max_stars` and the young repositories that grow fastest never
    show up. So `extra_windows_days` adds narrower creation windows: one search per
    window, and they take turns filling the limit (narrowest first, each
    repository once). Those windows have a higher ceiling,
    `extra_windows_max_stars`: a young repository that passed `max_stars` in weeks
    is the fastest riser there is, not an old favourite.

    The results are then cleaned: junk (awesome-lists, courses and tutorials,
    dotfiles, mirrors, templates) is dropped, a license and a minimal README
    are required, and the repositories of big companies and AI labs
    (collector/signals/big_orgs.py, plus `blocked_orgs`) are left out: their
    launches get stars because of who published them.
    """

    name = "github"
    signal_type = SignalType.TREND
    cumulative_metric = True  # stars: what matters for "rising" is stars gained per day

    def __init__(
        self,
        client: Optional[GitHubClient] = None,
        created_within_days: Optional[int] = None,
        pushed_within_days: Optional[int] = None,
        min_stars: Optional[int] = None,
        max_stars: Optional[int] = None,
        exclude_forks: Optional[bool] = None,
        exclude_archived: Optional[bool] = None,
        repo_topics: Optional[Sequence[str]] = None,
        help_wanted: Optional[str] = None,
        exclude_junk: Optional[bool] = None,
        junk_words: Optional[Sequence[str]] = None,
        require_license: Optional[bool] = None,
        min_readme_bytes: Optional[int] = None,
        extra_windows_days: Optional[Sequence[int]] = None,
        extra_windows_max_stars: Optional[int] = None,
        exclude_big_orgs: Optional[bool] = None,
        blocked_orgs: Optional[Sequence[str]] = None,
    ) -> None:
        self._client = client
        self._created_within_days = (
            settings.signals_github_created_within_days
            if created_within_days is None
            else created_within_days
        )
        if extra_windows_days is None:
            extra_windows_days = parse_day_list(settings.signals_github_extra_windows_days)
        # Creation windows to search, narrowest first; the main one (0 = any age) is
        # the widest, so an extra window that isn't narrower than it adds nothing.
        widest = self._created_within_days
        self._windows = [
            *sorted({d for d in extra_windows_days if d > 0 and (widest <= 0 or d < widest)}),
            widest,
        ]
        self._pushed_within_days = (
            settings.signals_github_pushed_within_days
            if pushed_within_days is None
            else pushed_within_days
        )
        self._min_stars = settings.signals_github_min_stars if min_stars is None else min_stars
        self._max_stars = settings.signals_github_max_stars if max_stars is None else max_stars
        if extra_windows_max_stars is None:
            extra_windows_max_stars = settings.signals_github_extra_windows_max_stars
        # The narrow windows only ever raise the ceiling (0 = no upper bound).
        self._narrow_max_stars = (
            max(self._max_stars, extra_windows_max_stars)
            if self._max_stars and extra_windows_max_stars
            else 0
        )
        if exclude_big_orgs is None:
            exclude_big_orgs = settings.signals_github_exclude_big_orgs
        self._blocked_orgs = frozenset(
            parse_repo_topics(
                settings.signals_github_blocked_orgs if blocked_orgs is None else blocked_orgs
            )
        ) | (BIG_ORGS if exclude_big_orgs else frozenset())
        self._exclude_forks = (
            settings.signals_github_exclude_forks if exclude_forks is None else exclude_forks
        )
        self._exclude_archived = (
            settings.signals_github_exclude_archived
            if exclude_archived is None
            else exclude_archived
        )
        self._repo_topics = parse_repo_topics(
            settings.signals_github_topics if repo_topics is None else repo_topics
        )
        self._help_wanted = (
            settings.signals_github_help_wanted if help_wanted is None else help_wanted
        )
        self._exclude_junk = (
            settings.signals_github_exclude_junk if exclude_junk is None else exclude_junk
        )
        self._junk_words = parse_repo_topics(
            settings.signals_github_junk_words if junk_words is None else junk_words
        )
        self._require_license = (
            settings.signals_github_require_license
            if require_license is None
            else require_license
        )
        self._min_readme_bytes = (
            settings.signals_github_min_readme_bytes
            if min_readme_bytes is None
            else min_readme_bytes
        )
        self._readme_checks_broken = False

    # -- fetching -------------------------------------------------------------

    def fetch_topic(self, topic: str, limit: int) -> list[Signal]:
        if self._client is None:
            self._client = GitHubClient()
        results = {
            days: self._client.search_repositories(
                language=topic,
                per_page=min(limit * OVERFETCH, 100),
                **self._search_args(days),
            ).get("items", [])
            for days in self._windows
        }
        found = {repo["full_name"].lower() for items in results.values() for repo in items}
        if not found:
            self._warn_empty(topic)
            return []

        rejected: Counter = Counter()
        tried: set[str] = set()
        queues = {
            days: self._accepted(items, tried, rejected)
            for days, items in results.items()
        }
        taken: Counter = Counter()
        signals: list[Signal] = []
        while queues and len(signals) < limit:
            for days, queue in list(queues.items()):
                if len(signals) >= limit:
                    break
                repo = next(queue, None)
                if repo is None:
                    del queues[days]
                    continue
                signals.append(self._to_signal(repo, topic))
                taken[f"{days}d" if days > 0 else "any age"] += 1

        if rejected or len(self._windows) > 1:
            logger.info(
                "GitHub source for %s: kept %d of %d candidates (by creation window: %s), "
                "dropped %s",
                topic, len(signals), len(found), dict(taken), dict(rejected),
            )
        if not signals:
            logger.warning(
                "GitHub search for %s found %d repositories but every one was filtered out "
                "(%s); loosen the junk/organization/license/README settings or the search filters",
                topic, len(found), dict(rejected),
            )
        return signals

    def _accepted(
        self, repos: Iterable[dict], tried: set[str], rejected: Counter
    ) -> Iterator[dict]:
        """The repositories of one window that pass the filters and no window has tried.

        Lazy on purpose: the README check costs an API call, so it only runs for the
        repositories actually pulled.
        """
        for repo in repos:
            key = repo["full_name"].lower()
            if key in tried:
                continue
            tried.add(key)
            reason = self._reject_reason(repo) or self._readme_reason(repo)
            if reason:
                rejected[reason] += 1
                continue
            yield repo

    def _to_signal(self, repo: dict, topic: str) -> Signal:
        description = (repo.get("description") or "").strip()
        title = repo["full_name"]
        if description:
            title = f"{title} — {description[:120]}"
        repo_topics = repo.get("topics") or []
        tags = [topic, *repo_topics]
        created_at = repo.get("created_at")
        return Signal(
            source=self.name,
            type=self.signal_type,
            title=title,
            url=repo["html_url"],
            tags=tuple(dict.fromkeys(tags)),
            themes=extract_themes(repo_topics),
            metric=int(repo.get("stargazers_count", 0)),
            metric_label="stars",
            topic=topic,
            published_at=from_iso(repo["pushed_at"]),
            created_at=from_iso(created_at) if created_at else None,
        )

    # -- filters --------------------------------------------------------------

    def _reject_reason(self, repo: dict) -> Optional[str]:
        """Cheap checks on the search item itself (no extra API call)."""
        owner = (repo.get("full_name") or "").partition("/")[0].lower()
        if owner in self._blocked_orgs:
            return "blocked organization"
        if self._exclude_junk:
            reason = junk_reason(repo, self._junk_words)
            if reason:
                return reason
        if self._require_license and not repo.get("license"):
            return "no license"
        return None

    def _readme_reason(self, repo: dict) -> Optional[str]:
        """Needs one API call per repository, so it runs last and results are cached."""
        if self._min_readme_bytes <= 0 or self._readme_checks_broken:
            return None
        full_name = repo["full_name"]
        cached = _readme_cache.get(full_name)
        if cached and time.time() - cached[0] < README_CACHE_SECONDS:
            size = cached[1]
        else:
            try:
                size = self._client.get_readme_size(full_name)
            except Exception as exc:
                # Don't hammer a failing endpoint, and don't lose signals over it.
                self._readme_checks_broken = True
                logger.warning(
                    "README check failed (%s); keeping repositories without verifying "
                    "their README until the next cycle", exc,
                )
                return None
            _readme_cache[full_name] = (time.time(), size)
        return None if size >= self._min_readme_bytes else "README too short or missing"

    # -- diagnostics ----------------------------------------------------------

    def _search_args(self, created_within_days: Optional[int] = None) -> dict:
        """Search filters for one creation window (default: the widest one)."""
        if created_within_days is None:
            created_within_days = self._created_within_days
        narrow = created_within_days != self._created_within_days
        return dict(
            created_within_days=created_within_days,
            pushed_within_days=self._pushed_within_days,
            min_stars=self._min_stars,
            max_stars=self._narrow_max_stars if narrow else self._max_stars,
            exclude_forks=self._exclude_forks,
            exclude_archived=self._exclude_archived,
            repo_topics=self._repo_topics,
            exclude_junk=self._exclude_junk,
            help_wanted=self._help_wanted,
        )

    def _warn_empty(self, topic: str) -> None:
        """Say why a search came back empty: the filters are strict and stack up."""
        query = build_search_query(topic, **self._search_args())
        if self._repo_topics:
            hint = (
                "SIGNALS_GITHUB_TOPICS is ANDed (the repository must have ALL of "
                f"{', '.join(self._repo_topics)}) and many repositories have no topics "
                "at all; try fewer topics, or none"
            )
        else:
            hint = "try a wider star range or longer created/pushed windows"
        if self._help_wanted != "off":
            hint += (
                "; SIGNALS_GITHUB_HELP_WANTED only counts issues labelled exactly "
                "`help wanted` / `good first issue`"
            )
        logger.warning(
            "GitHub search for %s returned no repositories (query: %s); %s", topic, query, hint
        )
