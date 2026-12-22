"""Free space for the main pains: how crowded is what a pain talks about?

A pain says what people miss; the free-space check (`collector/free_space.py`) says
how many repositories on GitHub already cover a word. This links the two: after each
signals collection, the main pains (the first of the list `GET /signals/pains`
returns, the best of each source first) get the keyword they talk about, and each
keyword is checked. The API then serves the newest stored check along with the pain.

The keyword is a theme, not a phrase: GitHub searches a phrase as loose words, so a
whole title would match nothing useful. A theme is read from what the pain says
about itself (the tags of a Stack Exchange question) or, when it says nothing, found
in its title among the themes the other sources already use (`theme_matching.py`).
Themes too broad to mean anything (`ai`, `cli`, `web`: `SIGNALS_THEME_CATEGORIES`)
are skipped, and a pain with no other theme stays unlinked. This is a guess, like
the free-space count itself: it tells how crowded the neighbourhood of a pain is,
not whether the pain is already solved.

Every check costs two GitHub searches unless the stored one is younger than
`FREE_SPACE_CACHE_HOURS`, so at most `FREE_SPACE_MAX_CHECKS_PER_CYCLE` are made per
cycle. A keyword shared by several pains is checked once, and the pains that rank
first are checked first.
"""
import logging
from datetime import datetime, timedelta, timezone
from typing import Iterable, Optional

import requests
from sqlalchemy.orm import Session

from collector.free_space import check_free_space, stored_check
from collector.github_client import GitHubClient, RateLimitError, normalize_keyword
from collector.signals.registry import pain_sources
from collector.signals.sources.github_issues import GitHubIssuesSource
from collector.signals.theme_matching import ThemeMatcher
from collector.signals.themes import parse_theme_list, theme_categories
from config.settings import settings
from db.signal_queries import PAIN_STALE_AFTER_CYCLES, list_pains, theme_vocabulary

logger = logging.getLogger("stargazer.free_space")

# The themes a title is matched against: those of recently collected signals.
VOCABULARY_DAYS = 30


def pain_keyword(
    themes: Iterable[str], title: str, matcher: ThemeMatcher, categories: Iterable[str]
) -> Optional[str]:
    """The keyword a pain talks about: its first theme that is not a broad category.

    Its own themes come first, then the ones found in its title. None when there is none.
    """
    skipped = set(categories)
    for theme in dict.fromkeys([*themes, *matcher.match(title)]):
        if not theme or theme in skipped:
            continue
        try:
            return normalize_keyword(theme.replace("-", " "))
        except ValueError:  # too long for a search
            continue
    return None


def _matcher(db: Session, now: datetime) -> ThemeMatcher:
    # Pains carry no guessed themes of their own, so no source needs to be left out.
    vocabulary = theme_vocabulary(
        db,
        exclude_source="",
        since=now - timedelta(days=VOCABULARY_DAYS),
        min_signals=settings.signals_hackernews_vocab_min_signals,
    )
    return ThemeMatcher(vocabulary, ignore=parse_theme_list(settings.signals_theme_ambiguous_terms))


def link_pains_to_free_space(
    db: Session,
    *,
    client: Optional[GitHubClient] = None,
    now: Optional[datetime] = None,
) -> dict:
    """Give the main pains their keyword and check the keywords that need it.

    Returns what it did: `pains` looked at, `linked` to a keyword, `keywords`
    distinct, `reused` answered by a stored check, `checked` against GitHub (the
    ones that count toward the cap), `deferred` left for a later cycle because the
    cap was reached or GitHub's quota ran out, and `failed`. Never raises for a
    GitHub error: the pain list does not depend on it.
    """
    summary = {"pains": 0, "linked": 0, "keywords": 0, "reused": 0, "checked": 0,
               "deferred": 0, "failed": 0}
    if not settings.free_space_pains_enabled:
        return {**summary, "disabled": True}
    now = now or datetime.now(timezone.utc)

    pains = list_pains(
        db,
        sources=pain_sources(),
        sort="thumbs_up",
        floors={GitHubIssuesSource.name: settings.signals_github_issues_min_reactions},
        language=None,
        fresh_for=timedelta(hours=PAIN_STALE_AFTER_CYCLES * settings.signals_collect_interval_hours),
        limit=settings.free_space_pains_top,
        offset=0,
    )[0]
    summary["pains"] = len(pains)
    if not pains:
        return summary

    matcher = _matcher(db, now)
    categories = theme_categories()
    keywords: list[str] = []  # in the order of the pains, the best first
    for pain in pains:
        keyword = pain_keyword(pain.themes or [], pain.title, matcher, categories)
        pain.free_space_keyword = keyword
        if keyword:
            summary["linked"] += 1
            keywords.append(keyword)
    db.commit()
    keywords = list(dict.fromkeys(keywords))
    summary["keywords"] = len(keywords)

    budget = settings.free_space_max_checks_per_cycle
    out_of_quota = False
    for keyword in keywords:
        if stored_check(db, keyword, now=now) is not None:
            summary["reused"] += 1
            continue
        if summary["checked"] + summary["failed"] >= budget or out_of_quota:
            summary["deferred"] += 1
            continue
        client = client or GitHubClient()
        try:
            check_free_space(db, keyword, client=client, now=now)
            summary["checked"] += 1
        except RateLimitError:
            logger.warning("GitHub's search quota ran out; the other keywords wait for the next cycle")
            out_of_quota = True
            summary["deferred"] += 1
        except (requests.RequestException, ValueError) as exc:
            db.rollback()
            logger.warning("Free-space check of %r failed: %s", keyword, exc)
            summary["failed"] += 1

    logger.info(
        "Free space of the main pains: %(linked)d of %(pains)d linked to %(keywords)d keywords; "
        "%(reused)d reused, %(checked)d checked, %(deferred)d deferred, %(failed)d failed",
        summary,
    )
    return summary
