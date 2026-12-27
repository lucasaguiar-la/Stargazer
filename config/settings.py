from typing import Literal, Optional

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings


MIN_ADMIN_TOKEN_LENGTH = 24


def parse_day_list(value: str) -> list[int]:
    """Positive whole numbers of days from a comma-separated string (empty = none)."""
    days = [int(item) for item in (part.strip() for part in value.split(",")) if item]
    if any(day <= 0 for day in days):
        raise ValueError(f"days must be positive, got {value!r}")
    return days


class Settings(BaseSettings):
    # Database
    database_url: Optional[str] = None
    
    # These are used to build database_url if not provided
    postgres_user: str = "meridian"
    postgres_password: str = "changeme"
    postgres_db: str = "meridian"
    postgres_host: str = "localhost"
    postgres_port: str = "5444"

    @model_validator(mode="after")
    def assemble_database_url(self) -> "Settings":
        if not self.database_url:
            self.database_url = (
                f"postgresql://{self.postgres_user}:{self.postgres_password}@"
                f"{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
            )
        return self

    @model_validator(mode="after")
    def check_admin_token(self) -> "Settings":
        # Set from outside the API (a short token is guessable), so refuse it.
        if self.admin_token and len(self.admin_token) < MIN_ADMIN_TOKEN_LENGTH:
            raise ValueError(
                f"ADMIN_TOKEN must have at least {MIN_ADMIN_TOKEN_LENGTH} characters; generate "
                'one with: python -c "import secrets; print(secrets.token_urlsafe(32))"'
            )
        return self

    @model_validator(mode="after")
    def check_github_star_range(self) -> "Settings":
        if self.signals_github_max_stars and (
            self.signals_github_min_stars > self.signals_github_max_stars
        ):
            raise ValueError(
                "SIGNALS_GITHUB_MIN_STARS must not be greater than SIGNALS_GITHUB_MAX_STARS"
            )
        return self

    @model_validator(mode="after")
    def check_github_extra_windows_ceiling(self) -> "Settings":
        ceiling = self.signals_github_extra_windows_max_stars
        if ceiling and ceiling < self.signals_github_min_stars:
            raise ValueError(
                "SIGNALS_GITHUB_EXTRA_WINDOWS_MAX_STARS must be 0 (no upper bound) or at "
                "least SIGNALS_GITHUB_MIN_STARS"
            )
        return self

    @model_validator(mode="after")
    def check_github_extra_windows(self) -> "Settings":
        try:
            parse_day_list(self.signals_github_extra_windows_days)
        except ValueError:
            raise ValueError(
                "SIGNALS_GITHUB_EXTRA_WINDOWS_DAYS must be a comma-separated list of positive "
                "numbers of days, e.g. 30,90 (empty = no extra window)"
            )
        return self

    # GitHub API
    github_token: str = ""
    # Gap between two GitHub searches (any job, same process). Bursts of searches
    # trip GitHub's secondary rate limit, which then blocks the token for minutes.
    github_search_min_interval_seconds: float = Field(5.0, ge=0)

    # Admin: protects the endpoints that spend GitHub quota (see api/security.py).
    # Empty = those endpoints answer 503. Sent by the client in `X-Admin-Token`.
    admin_token: str = ""
    # Requests allowed per client IP in the window, wrong tokens included.
    admin_rate_limit: int = Field(10, ge=1)
    admin_rate_window_seconds: int = Field(600, ge=1)

    # Free-space check (collector/free_space.py): a keyword checked within this many
    # hours is answered from the stored result; "active" repositories were pushed
    # within the last N days.
    free_space_cache_hours: int = Field(24, ge=0)
    free_space_active_days: int = Field(365, ge=1)
    # After each signals collection the collector checks the free space of the keyword
    # behind each of the `free_space_pains_top` main pains (collector/pain_free_space.py).
    # A check the cache can't answer costs two GitHub searches, so at most
    # `free_space_max_checks_per_cycle` are made per cycle (0 = only reuse stored ones).
    free_space_pains_enabled: bool = True
    free_space_pains_top: int = Field(30, ge=1)
    free_space_max_checks_per_cycle: int = Field(10, ge=0)

    # LLM (ai/llm): the operator's provider and key. The key is a SecretStr so a settings
    # dump or a repr never prints it. Without the key of the chosen provider, nothing that
    # needs a model runs.
    llm_provider: str = "anthropic"  # anthropic | gemini
    llm_model: str = ""  # empty = the provider's default (ai/llm/factory.py)
    llm_timeout_seconds: float = Field(60.0, gt=0)
    anthropic_api_key: SecretStr = SecretStr("")
    gemini_api_key: SecretStr = SecretStr("")

    # Batch labelling of the signals (collector/signal_labeling.py): after each collection,
    # the model reads the themes (and the kind of each pain) of the signals it hasn't
    # labelled yet. Off by default: it costs API calls.
    llm_labeling_enabled: bool = False
    llm_label_batch_size: int = Field(20, ge=1, le=50)
    # Signals labelled per cycle, pains first; the rest wait for the next one (0 = none).
    llm_label_max_per_cycle: int = Field(200, ge=0)

    # Collector
    collect_interval_hours: int = 6
    # Comma-separated list of languages (kept as a plain str, not List[str]:
    # pydantic-settings tries to JSON-decode complex types read from env/.env,
    # which breaks a plain comma-separated value like "python,javascript,...").
    languages: str = "python,javascript,typescript,go,rust,java,c++,c#,kotlin,swift"
    repos_per_language: int = 100

    # Job market (Adzuna API, https://developer.adzuna.com; RemoteOK, no auth needed)
    adzuna_app_id: str = ""
    adzuna_app_key: str = ""
    adzuna_country: str = "br"
    market_collect_interval_hours: int = 24
    # Demand score per stack (percentile of open postings among stacks, per source).
    # RemoteOK only sees ~100 postings, so it weighs less and needs a minimum sample.
    market_weight_adzuna: float = 1.0
    market_weight_remoteok: float = 0.4
    market_min_stacks: int = 5  # a source needs this many stacks for percentiles to mean anything
    market_min_total_postings: int = 30  # ...and this many postings in total
    market_min_stack_postings: int = 3  # small-sample sources: ignore stacks below this

    # Signals (source adapters: github=trend, stackoverflow=question, reddit=pain).
    # Each source has its own on/off flag. Reddit stays off by default because it
    # needs OAuth credentials (https://www.reddit.com/prefs/apps, "script" or "web app").
    signals_github_enabled: bool = True
    signals_stackoverflow_enabled: bool = True
    signals_reddit_enabled: bool = False
    # GitHub source = rising repos: created and pushed within these windows, in
    # days (0 turns a filter off; both 0 gives the all-time most-starred).
    signals_github_created_within_days: int = Field(365, ge=0)
    signals_github_pushed_within_days: int = Field(30, ge=0)
    # Narrower creation windows searched besides CREATED_WITHIN_DAYS (days,
    # comma-separated; empty = one search). A search returns the most-starred first,
    # so one wide window only ever shows repositories near the star ceiling; the narrow
    # ones bring the young, fast-growing ones. The windows share SIGNALS_PER_TOPIC.
    # Each window costs one search per language.
    signals_github_extra_windows_days: str = "30,90"
    # Star range of the GitHub source. It defines what counts as "famous":
    # repositories above the maximum are left out (0 = no upper bound).
    signals_github_min_stars: int = Field(50, ge=0)
    signals_github_max_stars: int = Field(1000, ge=0)
    # Ceiling of the extra (narrow) windows above, never lower than the one of the
    # main window (0 = no upper bound). Young repositories that pass the main ceiling
    # in weeks are the fastest risers. Above a few thousand stars in a month or two
    # the results are famous already, or inflated.
    signals_github_extra_windows_max_stars: int = Field(5000, ge=0)
    # Forks and archived repos are noise when hunting for new projects.
    signals_github_exclude_forks: bool = True
    signals_github_exclude_archived: bool = True
    # Optional GitHub `topic:` filters (comma-separated, plain str like `languages`).
    # They are ANDed: "cli,ai" only returns repositories that have BOTH topics, and
    # many repositories have no topics at all, so each extra topic can shrink the
    # results a lot (an empty search is logged as a warning). Empty = no topic filter.
    signals_github_topics: str = ""
    # Keep only repositories with open issues labelled `help wanted` and/or `good first
    # issue` (GitHub's help-wanted-issues / good-first-issues qualifiers, which count
    # only labels with exactly those names): off | help-wanted | good-first-issue | both
    # (both = AND).
    signals_github_help_wanted: Literal["off", "help-wanted", "good-first-issue", "both"] = "off"
    # Cleaning of the results. Junk = awesome-lists, courses/tutorials, dotfiles,
    # mirrors and templates (name/topic heuristics); JUNK_WORDS adds your own words
    # (comma-separated, matched against repository names and topics).
    signals_github_exclude_junk: bool = True
    signals_github_junk_words: str = ""
    # Leave out repositories of big companies and AI labs (the built-in list in
    # collector/signals/big_orgs.py). BLOCKED_ORGS adds owner logins to it
    # (comma-separated), and they are left out even with the built-in list off.
    signals_github_exclude_big_orgs: bool = True
    signals_github_blocked_orgs: str = ""
    signals_github_require_license: bool = True
    # Minimal README size in bytes (0 = don't check; each check is one API call).
    signals_github_min_readme_bytes: int = Field(500, ge=0)
    # GitHub issues source = pains: open issues carrying a feature-request label,
    # ordered by reactions. Labels are comma-separated and ORed.
    signals_github_issues_enabled: bool = True
    signals_github_issues_labels: str = "enhancement,feature request,feature-request,feature"
    # Floor on the total reactions of an issue (0 = no floor). Without it, ranking
    # by interactions fills up with bot comment threads nobody reacted to.
    signals_github_issues_min_reactions: int = Field(5, ge=0)
    # Only issues opened in the last N days (0 = any age).
    signals_github_issues_created_within_days: int = Field(365, ge=0)
    # Cap per organization (or user) inside a language, whatever its number of
    # repositories, so one maintainer can't take the whole list (0 = no cap).
    # The big-organization list of the repository source (EXCLUDE_BIG_ORGS and
    # BLOCKED_ORGS above) also applies to the issues.
    signals_github_issues_max_per_owner: int = Field(1, ge=0)
    # No credentials needed, so they run by default.
    signals_hackernews_enabled: bool = True
    signals_devto_enabled: bool = True
    # More pain sources, none of which needs credentials. They are listed with the
    # issues in /signals/pains and kept out of the trending ranking.
    # Stack Overflow: questions of the language with no answer, by votes.
    signals_stackoverflow_unanswered_enabled: bool = True
    signals_stackoverflow_unanswered_within_days: int = Field(180, ge=1)
    signals_stackoverflow_unanswered_min_score: int = Field(3, ge=0)
    # Ask HN: posts that mention the language, by points.
    signals_hackernews_ask_enabled: bool = True
    signals_hackernews_ask_within_days: int = Field(180, ge=1)
    signals_hackernews_ask_min_points: int = Field(5, ge=0)
    # "Is there a tool for...?": Ask HN titles that ask it, and Software Recommendations
    # questions of the language that have no accepted answer.
    signals_tool_requests_enabled: bool = True
    signals_tool_requests_within_days: int = Field(365, ge=1)
    signals_tool_requests_min_score: int = Field(1, ge=0)
    signals_collect_interval_hours: int = 6
    signals_per_topic: int = 20
    # Trending score: percentile inside each source/window, decayed by signal age.
    signals_decay_half_life_days: float = 7.0
    signals_trending_min_sources: int = 2
    signals_trending_min_percentile: float = 50.0
    signals_trending_top_n: int = 5
    signals_percentile_min_sample: int = 5
    # Growth speed (units/day) of cumulative metrics such as GitHub stars is measured
    # once two snapshots are at least this many days apart; before that it is
    # estimated from the item's age (core/signal_velocity.py).
    signals_velocity_min_days: int = Field(1, ge=1)
    # Themes so broad that they would dominate the trending ranking (ai, devops...).
    # They are not ranked: /signals/trending lists them as filters (`category`).
    # Comma-separated, plain str like `languages`.
    signals_theme_categories: str = (
        "ai,devops,security,testing,performance,architecture,backend,frontend,mobile,"
        "database,cloud,data,web,automation,developer-tools,cli,macos,windows,linux"
    )
    # Hacker News has no tags: its titles are matched against the themes of the other
    # sources. A theme joins that vocabulary once this many stored signals carry it.
    signals_hackernews_vocab_min_signals: int = Field(3, ge=1)
    # Extra themes never to match in a title (comma-separated, on top of the built-in
    # list of everyday words in collector/signals/theme_matching.py).
    signals_theme_ambiguous_terms: str = ""
    # Titles of one source whose words overlap at least this much (0-1) are the same
    # story posted again and count as one signal in the trending ranking (0 = off).
    signals_title_dedup_similarity: float = Field(0.8, ge=0.0, le=1.0)
    stackoverflow_window_days: int = 7
    hackernews_window_days: int = 7
    devto_window_days: int = 7
    stackexchange_key: str = ""  # optional, raises the Stack Exchange API quota
    reddit_client_id: str = ""
    reddit_client_secret: str = ""
    reddit_user_agent: str = "stargazer/1.0"
    # Comma-separated (plain str for the same reason as `languages`).
    reddit_subreddits: str = "programming,learnprogramming,ExperiencedDevs"

    # App
    log_level: str = "INFO"
    app_version: str = "1.0.0"

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        # .env carries docker-compose-only keys (POSTGRES_DB/USER/PASSWORD) that
        # this model doesn't declare; without this they'd fail as forbidden extras.
        extra = "ignore"


settings = Settings()
