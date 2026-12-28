🇧🇷 [Leia em Português](README.pt-BR.md)

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="brand/readme/readme-header-1600x400-escuro.svg">
  <img alt="Stargazer" src="brand/readme/readme-header-1600x400-claro.svg" width="100%">
</picture>

# Stargazer

**The open source sky, mapped.** A radar for developer trends and unmet needs. Stargazer collects data from GitHub and other public sources to find repositories that are growing but not yet famous, and problems people keep asking about but nobody has solved. The goal is to turn that data, plus your CV, into portfolio project ideas backed by real evidence. Open source and self-hosted.

## Status

What works today: a GitHub collector that stores daily metric snapshots, rankings and trending lists per language, weekly and monthly reports, a job market radar with a demand score per stack, signals from several sources (GitHub, Hacker News, dev.to, Stack Overflow, optionally Reddit) with a cross-source trending ranking, a REST API and a web interface.

What is planned: filters that skip well-known repositories, pain-point detection, and project ideas generated from your CV. See [Where it's going](#where-its-going).

## Stack

| Layer | Technology |
|---|---|
| Frontend | React 18, Vite, Tailwind CSS |
| API | FastAPI, Uvicorn |
| Database | PostgreSQL 16 |
| ORM and migrations | SQLAlchemy 2, Alembic |
| Collector | Python, APScheduler |
| Containers | Docker, Docker Compose |

## Features

- Collects the top repositories per language from the GitHub API (Python, JavaScript, TypeScript, Go, Rust, Java, C++, C#, Kotlin and Swift are supported; the default set is configurable).
- Keeps a daily snapshot of stars, forks, open issues and an engagement score, so you can see how a repository changes over time.
- A weekly radar page (`/radar`): the trending themes, the fastest-rising repositories and the pains with the least competition on GitHub, each with a link to its full list (`/signals`). The home page is built around it.
- An Explorar page (`/explorar`) groups the repository views: ranking per language by stars, engagement or growth, trending (the repositories that gained the most stars in the last 7 or 30 days) and the reports. The old `/ranking/<language>`, `/trending` and `/reports` addresses redirect to it.
- Search by name or description, with a language filter.
- Repository page with a star history chart.
- Weekly and monthly reports per language, which an admin can also generate on demand from the interface (admin mode, see Protection).
- Job market radar per language, using Adzuna and RemoteOK, to compare what is popular on GitHub with what companies are hiring for.
- Signals from GitHub, Hacker News, dev.to and Stack Overflow (and Reddit, off by default), one common format, each source switchable, with a history to measure weekly growth.
- Trending topics: scores are percentiles inside each source and window, old signals lose weight, and a topic only counts as rising when at least two independent sources back it.
- A demand score per stack from the job market, normalized across Adzuna and RemoteOK, shown as context next to the trending themes of a language (it is not part of any score).
- REST API with Swagger UI.
- JSON logs, health checks, and a record of every collector run.

## Where it's going

Stargazer is moving from "what is popular" to "what is worth building". These items are planned and not implemented yet:

- **No scraping.** Platforms without an API are out of scope, or can be added through a file you import yourself.
- **Rising, not famous.** Done for the GitHub signal source: it searches with `created:>`, `pushed:>`, `stars:50..1000`, `fork:false`, `archived:false` and an optional `topic:` filter, drops junk (awesome-lists, courses and tutorials, dotfiles, mirrors, templates), requires a license and a minimal README, and leaves out the repositories of big companies and AI labs. All of it is configurable.
- **Pain points.** Done for the collection: open feature requests ranked by reactions, unanswered Stack Overflow questions, Ask HN posts and requests for a tool, each pain classified when its labels say what it asks for, and the main ones checked for free space on GitHub. Still to come: a model-based labelling of the pains the labels leave unclassified.
- **Ideas from your CV.** You paste your CV, review the profile extracted from it, and get five project ideas. Each one lists the problem, links to the signals behind it, an MVP, a stack that builds on what you already know, what it shows in a portfolio, the risks, and the first three steps. Output is validated in code: the schema must match, the cited signals must exist, and a GitHub check must confirm there is room for the idea.
- **Your data stays with you.** In a self-hosted setup, your profile and history live on your server, and you bring your own API key or local model.

## Run with Docker Compose

This is the recommended way. One command starts the database, the API, the collector and the frontend.

### 1. Configure environment variables

```bash
cp .env.example .env
```

Edit `.env` and set:

```
POSTGRES_PASSWORD=your_password_here
GITHUB_TOKEN=ghp_your_token_here
```

A `GITHUB_TOKEN` raises the GitHub rate limit from 60 to 5,000 requests per hour. Create one at [github.com/settings/tokens](https://github.com/settings/tokens). The `public_repo` scope is enough.

Optional, for the job market radar:

```
ADZUNA_APP_ID=your_app_id
ADZUNA_APP_KEY=your_app_key
```

You can get these for free at [developer.adzuna.com](https://developer.adzuna.com). Without them, Adzuna is skipped and only RemoteOK (no credentials needed) is used. The collection does not fail.

The `.env` stays out of the images: `.dockerignore` keeps it, the database dumps, `.venv`, `.git` and the frontend out of the backend's build context (and `node_modules` and `dist` out of the frontend's), and the compose file hands the variables to the containers when they start. After changing those files, rebuild with `docker compose build`.

The API and the collector both get the whole `.env` (`env_file`), and the compose file sets only `DATABASE_URL`, pointed at the postgres service. A variable left out of `.env` takes its default from `config/settings.py`, the only place the defaults are written, so a new setting needs no change to the compose file. After editing `.env`, `docker compose up -d` recreates the containers with the new values.

### 2. Start the containers

```bash
docker compose up -d
```

Wait a few seconds for the database to start and the migrations to run. Then:

| Service | URL |
|---|---|
| Frontend | http://localhost:3010 |
| API (Swagger UI) | http://localhost:8010/docs |
| API (health check) | http://localhost:8010/health |

### 3. Check that everything is running

```bash
docker compose ps
docker compose logs api
docker compose logs collector
```

---

## Local development (without Docker)

### Backend

You need PostgreSQL running locally.

```bash
# Create and activate a virtual environment
python -m venv venv
.\venv\Scripts\activate        # Windows
source venv/bin/activate       # Linux / macOS

# Install dependencies
pip install -r requirements.txt

# Copy and edit the environment file
cp .env.example .env
# Set DATABASE_URL and GITHUB_TOKEN

# Back up the database first if it already holds data (see "Upgrading" below)
# Run migrations
alembic upgrade head

# Start the API with auto-reload
uvicorn api.main:app --reload --port 8000
```

**Upgrading.** Back up the database before `alembic upgrade head` (the compose stack runs it every time the API starts). Migration **009 rewrites the `signals.themes` of every stored GitHub, dev.to and Stack Overflow signal** from its tags (synonyms merged, generic tags and extra languages dropped), and the old values are not kept: its downgrade does nothing. Take a dump first, and keep it until the new rankings look right:

```bash
docker compose exec -T postgres sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB"' > stargazer-backup-$(date +%F).sql
# restore: docker compose exec -T postgres sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < stargazer-backup-<date>.sql
```

Migration **010** only adds the empty `signals.created_at` column. The next signals collection fills it for the repositories it finds again, and only those get an estimated speed.

Migration **011** only adds the empty `signals.pain_kind` column. The next signals collection fills it for the issues it finds again; until then they list as unclassified.

Migration **012** only adds the empty `signals.free_space_keyword` column. The collector fills it, for the main pains, after its next signals collection; until then the pains list without free space.

The `tags` column is never touched, so themes can be recomputed from it after a change to the synonym map or to the generic list (`core/themes.py`).

Run a single collection by hand:

```bash
python -c "from collector.pipeline import run_full_collection; run_full_collection()"
```

Run the job market collection by hand (Adzuna and RemoteOK):

```bash
python -c "from collector.market_pipeline import run_full_market_collection; print(run_full_market_collection())"
```

Run the tests and the lint:

```bash
pip install -r requirements-dev.txt
pytest
ruff check .   # unused or undefined names, misplaced imports (ruff.toml)
```

`tests/integration` runs against a real PostgreSQL: it applies every migration to an empty database, checks that the migrations and the models describe the same schema, undoes and redoes them, and runs the `ON CONFLICT` upserts and the window-function queries that SQLite can't. It skips without `INTEGRATION_DATABASE_URL`, so a plain `pytest` still passes with no Postgres:

```bash
INTEGRATION_DATABASE_URL=postgresql://postgres@127.0.0.1:5432/stargazer_test pytest tests/integration
```

These tests **drop every table** of that database, so use one made for them: its name must contain `test`, and the variable is not `DATABASE_URL` on purpose, so the application's own database can't be passed by accident.

GitHub Actions (`.github/workflows/ci.yml`) runs the same on every push to `master` and on every pull request: `ruff check .`, a check that the migrations have a single head and `pytest` (integration tests included, on a PostgreSQL service container) on Python 3.12, then `npm run lint` and `npm run build` on Node 20 for the frontend.
### Frontend

You need Node.js 20 or newer, and the API running on `localhost:8000`.

```bash
cd frontend

# Install dependencies
npm install

# Start the dev server
npm run dev
```

It opens at `http://localhost:5173`. Vite proxies `/api` to `localhost:8000`, so there are no CORS issues.

```bash
# Lint (ESLint, zero warnings allowed) and production build
npm run lint
npm run build
npm run preview   # serve the build locally
```

---

## API endpoints

| Method | Route | Description |
|---|---|---|
| GET | `/health` | API status and database connection |
| GET | `/collector/status` | Collector state: `last_run` (latest GitHub run) and `sources`, one entry per source with its last run, last success, estimated next run and `overdue` |
| GET | `/languages` | Collected languages, with repository count, open job count (raw sum across sources) and `demand_score` |
| GET | `/languages/{lang}/ranking` | Top repositories for a language (`metric`: stars, engagement, growth) |
| GET | `/languages/{lang}/market` | Open jobs for a language (Adzuna needs `ADZUNA_APP_ID` and `ADZUNA_APP_KEY`; RemoteOK needs nothing) |
| GET | `/market/demand` | Job-market demand per stack, normalized so Adzuna and RemoteOK are comparable |
| GET | `/repositories/{id}` | A repository with its latest metrics snapshot |
| GET | `/repositories/{id}/history` | Snapshot history (`days`: 1 to 365) |
| GET | `/repositories/search/` | Search by name or description |
| GET | `/reports/trending` | Repositories with the most star growth (`days`: 7 or 30) |
| GET | `/reports/weekly` | Weekly report per language |
| GET | `/reports/monthly` | Monthly report per language |
| POST | `/reports/generate` | Generate a report on demand. Needs the `X-Admin-Token` header |
| GET | `/signals` | Collected signals (`source`, `type`: trend/pain/question, `tag`, `theme`, `limit`, `offset`) |
| GET | `/signals/pains` | Pains: open feature requests (`sort`: `thumbs_up` or `engagement`, `language`, `source`, `min_reactions`, `kind`, `limit`, `offset`) |
| GET | `/signals/sources` | Signal sources with their state (`enabled`, `configured`) |
| GET | `/signals/growth` | Weekly growth of a topic (`topic`, `weeks`, `source`, `type`), one series per source |
| GET | `/signals/rising` | Repositories ordered by growth speed, in stars per day: measured on our snapshots, or estimated from the repository's age until there are two (`topic`, `window_days`, `limit`) |
| GET | `/signals/trending` | Themes ranked across sources (`window_days`, `limit`, `trending_only`, `type`, `language`, `category`), with `trending`, `languages` and per-source detail, plus the `categories` that can be used as filters |
| GET | `/signals/free-space` | History of free-space checks (`keyword`, `limit`) |
| POST | `/signals/free-space` | Check a keyword: count the repositories that already cover it and find the biggest competitor. Needs the `X-Admin-Token` header |
| POST | `/signals/collect` | Run the enabled sources now and return the result per source. Needs the `X-Admin-Token` header |
| GET | `/admin/session` | Check an admin token (the frontend uses it to switch admin mode on). Needs the `X-Admin-Token` header |

Full interactive docs are at `http://localhost:8010/docs` (Docker) or `http://localhost:8000/docs` (local).

---

## Signals

Each source is an adapter (`collector/signals/sources/`) that returns signals in one shape: source, type, title, URL, tags, raw metric and date. The contract is in `collector/signals/base.py` (`SignalSource.fetch_topic`), and the search topics are the languages in `LANGUAGES`. Every source has its own on/off flag.

| Source | Type | What it collects | On/off | Credentials |
|---|---|---|---|---|
| `github` | trend | rising repositories of the language: created and pushed within a configurable window (default 365 and 30 days) and between 50 and 1,000 stars (up to 5,000 in the narrow creation windows), without forks or archived repositories, optionally narrowed by `topic:`, cleaned of junk and of big companies' repositories, sampled from several creation windows (see below) | `SIGNALS_GITHUB_ENABLED`, `SIGNALS_GITHUB_CREATED_WITHIN_DAYS`, `SIGNALS_GITHUB_PUSHED_WITHIN_DAYS` (0 turns a filter off), `SIGNALS_GITHUB_EXTRA_WINDOWS_DAYS` (`30,90`; empty = a single search), `SIGNALS_GITHUB_MIN_STARS`, `SIGNALS_GITHUB_MAX_STARS` (0 = no upper bound), `SIGNALS_GITHUB_EXTRA_WINDOWS_MAX_STARS` (`5000`), `SIGNALS_GITHUB_EXCLUDE_FORKS`, `SIGNALS_GITHUB_EXCLUDE_ARCHIVED`, `SIGNALS_GITHUB_TOPICS` (comma-separated, ANDed: the repository needs all of them), `SIGNALS_GITHUB_HELP_WANTED` (`off`, `help-wanted`, `good-first-issue` or `both`), `SIGNALS_GITHUB_EXCLUDE_JUNK`, `SIGNALS_GITHUB_JUNK_WORDS`, `SIGNALS_GITHUB_REQUIRE_LICENSE`, `SIGNALS_GITHUB_MIN_README_BYTES` (0 = no check), `SIGNALS_GITHUB_EXCLUDE_BIG_ORGS`, `SIGNALS_GITHUB_BLOCKED_ORGS` | `GITHUB_TOKEN` (optional) |
| `github_issues` | pain | open issues of repositories of the language carrying a feature-request label, ordered by reactions | `SIGNALS_GITHUB_ISSUES_ENABLED`, `SIGNALS_GITHUB_ISSUES_LABELS` (comma-separated, any of them), `SIGNALS_GITHUB_ISSUES_MIN_REACTIONS` (0 = no floor), `SIGNALS_GITHUB_ISSUES_CREATED_WITHIN_DAYS` (0 = any age), `SIGNALS_GITHUB_ISSUES_MAX_PER_OWNER` (0 = no cap) | `GITHUB_TOKEN` (optional, recommended) |
| `hackernews` | trend | stories of the week about the language, by points (Algolia search API); themes found in the title | `SIGNALS_HACKERNEWS_ENABLED`, `SIGNALS_HACKERNEWS_VOCAB_MIN_SIGNALS`, `SIGNALS_THEME_AMBIGUOUS_TERMS` | none |
| `devto` | trend | articles of the week tagged with the language, by reactions (API v1) | `SIGNALS_DEVTO_ENABLED` | none |
| `stackoverflow` | question | most-voted questions of the week per tag (Stack Exchange API) | `SIGNALS_STACKOVERFLOW_ENABLED` | `STACKEXCHANGE_KEY` (optional) |
| `stackoverflow_unanswered` | pain | questions of the language with no answer, by votes (Stack Exchange API); closed ones and the ones under the vote floor are left out | `SIGNALS_STACKOVERFLOW_UNANSWERED_ENABLED`, `SIGNALS_STACKOVERFLOW_UNANSWERED_WITHIN_DAYS` (180), `SIGNALS_STACKOVERFLOW_UNANSWERED_MIN_SCORE` (3) | `STACKEXCHANGE_KEY` (optional) |
| `hackernews_ask` | pain | Ask HN posts that mention the language, by points (Algolia search API) | `SIGNALS_HACKERNEWS_ASK_ENABLED`, `SIGNALS_HACKERNEWS_ASK_WITHIN_DAYS` (180), `SIGNALS_HACKERNEWS_ASK_MIN_POINTS` (5) | none |
| `tool_requests` | pain | "is there a tool for...?": Ask HN titles that ask it and Software Recommendations questions of the language with no accepted answer; every item is a `new_tool` pain | `SIGNALS_TOOL_REQUESTS_ENABLED`, `SIGNALS_TOOL_REQUESTS_WITHIN_DAYS` (365), `SIGNALS_TOOL_REQUESTS_MIN_SCORE` (1) | `STACKEXCHANGE_KEY` (optional) |
| `reddit` | pain | posts of the week complaining about the language (keyword heuristic) | `SIGNALS_REDDIT_ENABLED` (off by default) | `REDDIT_CLIENT_ID` and `REDDIT_CLIENT_SECRET` (required) |

The GitHub source only looks at repositories created and pushed within the configured windows, and inside the configured star range (50 to 1,000 by default; anything above is considered famous, and the narrow creation windows below go higher), skips forks and archived repositories, can be limited to repositories with given topics, so it surfaces new, active, still unknown projects instead of the all-time most-starred. The main collector (rankings, trending and reports by stars) is not affected. **Topics are ANDed:** `SIGNALS_GITHUB_TOPICS=cli,ai` only returns repositories that have both topics, and many repositories have no topics at all, so every extra topic can shrink the results a lot. When a search comes back empty, the collector logs a warning with the exact query and a hint (fewer topics, or a wider star range and windows). **Cleaning the results.** After the search, the GitHub source drops junk by name and topic heuristics: `awesome-*` lists, courses and tutorials, dotfiles, mirrors (including GitHub's `mirror_url`) and templates (including GitHub's template flag), and it requires a license and a README of at least `SIGNALS_GITHUB_MIN_README_BYTES` bytes. Names are split into words, so `machine-learning-kit` is not a course, but the rules are heuristics and a real project can occasionally trip one; add your own words with `SIGNALS_GITHUB_JUNK_WORDS`. The README check costs one API call per candidate, runs last, stops as soon as enough repositories are found and is cached for 7 days. **Big organizations.** Repositories of big companies and AI labs (Microsoft, Google, AWS, Meta, Apple, OpenAI, Anthropic, NVIDIA and others, listed in `collector/signals/big_orgs.py`) are left out: their launches get stars because of who published them. `SIGNALS_GITHUB_BLOCKED_ORGS` adds owner logins (user accounts work too) and `SIGNALS_GITHUB_EXCLUDE_BIG_ORGS=false` turns the built-in list off. This replaced the old blocklist of the collector's top repositories per language, which the star ceiling had made useless (all of them were above it); `SIGNALS_GITHUB_BLOCKLIST_TOP_N` is gone and an old value in `.env` is ignored. dev.to has no keyword search, so the adapter filters by tag (`c++` becomes `cpp`, `c#` becomes `csharp`). Hacker News search ignores punctuation, so titles are re-checked locally to keep `c++`, `c#` and `go` from matching unrelated stories. Stack Exchange allows 300 requests a day without a key and 10,000 with a free one; the adapter honours `backoff` and warns when the quota runs low.

**Creation windows.** A GitHub search returns the most-starred first and Stargazer keeps `SIGNALS_PER_TOPIC` (20) per language, so a single one-year window only ever showed repositories just under `SIGNALS_GITHUB_MAX_STARS`, while the young ones growing fastest never appeared. In real Python searches (December 2026), the 20 picks of the one-year window all had 965 to 998 stars and a median of 6 stars a day; the 30-day window had a median of 57. So the source also searches the narrower windows in `SIGNALS_GITHUB_EXTRA_WINDOWS_DAYS` (30 and 90 days) and the windows take turns filling the limit, narrowest first and each repository once (about 7, 7 and 6 of 20; a window that runs out leaves its turns to the others). Windows that are not narrower than `SIGNALS_GITHUB_CREATED_WITHIN_DAYS` are ignored. The narrow windows also have a higher ceiling, `SIGNALS_GITHUB_EXTRA_WINDOWS_MAX_STARS` (5,000): a repository that passes 1,000 stars in a few weeks is the fastest riser there is, and the main ceiling hid it. Across the ten default languages, three in four of the young repositories above 1,000 stars had fewer than 5,000 (December 2026); the ones above it are mostly famous already or suspiciously inflated, so raise it with care. The price is one search per window per language: 30 per cycle instead of 10 with the defaults, about two and a half minutes of pacing. Slicing the star range instead was tried and discarded: each slice clumps at its own ceiling (199 to 200 stars in the 50 to 200 slice).

**Repositories asking for help.** `SIGNALS_GITHUB_HELP_WANTED` limits the `github` source to repositories with open issues labelled `help wanted` (`help-wanted-issues:>0`), `good first issue` (`good-first-issues:>0`) or both (`both`, ANDed). It is `off` by default. GitHub only counts labels with exactly those names; repositories that use others (such as `up-for-grabs`) are left out, and the stacked filters can empty the search (the log warning says so).

**Free space.** `POST /signals/free-space` with `{"keyword": "invoice generator"}` counts the repositories that mention the word in their name, description or topics (forks left out) and keeps the biggest competitor by stars, twice: among all of them and among the **active** ones (not archived and pushed within the last `FREE_SPACE_ACTIVE_DAYS`, 365 by default). Each check costs 2 GitHub searches, so a result younger than `FREE_SPACE_CACHE_HOURS` (24) hours is returned as is (`cached: true`) unless `"refresh": true`. The result is kept in `keyword_checks`, one row per keyword per day, and `GET /signals/free-space` lists the history. The count is approximate because GitHub matches loose terms: use it to compare keywords and watch competition change, not as an absolute number. To use the check from code (the Phase 3 recommender), call `collector.free_space.check_free_space(db, keyword)` directly, without going through the API.

**Free space of the main pains.** After each signals collection the collector reads the keyword of each of the `FREE_SPACE_PAINS_TOP` (30) main pains, the ones `GET /signals/pains` lists first (the best of each source first), and checks it, so each pain in that list carries `free_space`: how many repositories already cover the keyword, how many are active, and the biggest of each. The keyword is one theme, not a phrase (GitHub reads a phrase as loose words): the first of the pain's own themes (the tags of a Stack Exchange question) or, if it has none, the first known theme found in its title (the same vocabulary the Hacker News titles are matched against). Themes too broad to mean anything (`SIGNALS_THEME_CATEGORIES`: `ai`, `cli`, `web`...) are skipped, and a pain with no other theme stays without a keyword (`free_space: null`); the GitHub issues, which have no themes, are linked only when their title names a known one. It is a guess about the neighbourhood of the pain, not proof that it is solved. The 24 hour cache applies, and a keyword shared by several pains is checked once. Each check the cache cannot answer costs 2 GitHub searches, so at most `FREE_SPACE_MAX_CHECKS_PER_CYCLE` (10) are made per cycle, the best-ranked pains first; the rest wait for the next cycle (the cache makes the steady state cheap: with the 6 hour cycle, a keyword is checked about once a day). `0` only reuses stored checks, `FREE_SPACE_PAINS_ENABLED=false` turns the linking off, and a GitHub error or an exhausted quota only defers the remaining checks. This step needs no admin token: it runs inside the collector, not behind an endpoint.

**Protection.** The endpoints that spend GitHub quota require the `X-Admin-Token` header, compared with `ADMIN_TOKEN` (at least 24 characters; without it they answer 503). There is also a per-IP limit (`ADMIN_RATE_LIMIT` requests every `ADMIN_RATE_WINDOW_SECONDS`) that counts attempts with a wrong token. The IP is the last value of `X-Forwarded-For`, which the frontend's nginx overwrites with the address it saw. Someone who reaches port 8010 without going through nginx can forge that header and escape the per-IP limit; the token still holds. If the API doesn't need to be reachable over the network, publish the port on loopback only (`127.0.0.1:8010:8000` in the compose file). It protects every POST: `/signals/free-space`, `/signals/collect` and `/reports/generate` (a test fails if a new POST route comes without it); the GET endpoints stay public. **Admin mode in the interface.** The public site shows no action that needs the token. Whoever has `ADMIN_TOKEN` clicks `Admin` in the footer and enters it: the frontend asks `GET /admin/session` to check it, keeps it for that browser tab only (`sessionStorage`, so closing the tab signs out), sends it as `X-Admin-Token` and then shows the `Gerar agora` button on the reports tab. A token the server later refuses ends the admin mode. The token travels in a header, so serve the site over HTTPS.

**Pain sources.** `GET /signals/pains` lists the pains of every pain source: the feature-request issues below, unanswered Stack Overflow questions, Ask HN posts and requests for a tool (`stackoverflow_unanswered`, `hackernews_ask`, `tool_requests`, none of which needs credentials). Each item carries the source's own count (`metric` and `metric_label`: thumbs up, votes or points), and `source` narrows the list to one source. The counts of different sources are not comparable, so each source's best comes first, then its next best, and so on; the `SIGNALS_GITHUB_ISSUES_MIN_REACTIONS` floor binds only the issues, and an explicit `min_reactions` binds all. An item stops being listed once it is not found for three collection intervals (an answered question, a closed issue), counted from its own source's last collection. The Stack Exchange sources spend one call per language per collection (300 a day without `STACKEXCHANGE_KEY`; the stack of five languages, with the two older sources, makes about 60). `tool_requests` searches Ask HN once, for all languages, and files each title under the language it names (those that name none stay without a language, and only show when the list isn't filtered by language). A Software Recommendations question with an accepted answer is dropped: the tool was found. These sources have no labels to classify, so only `tool_requests` sets a kind (`new_tool`). 

**Pains (issues).** The `github_issues` source runs one search per language: open issues, in repositories that are not archived, with at least one of the configured labels, `SIGNALS_GITHUB_ISSUES_MIN_REACTIONS` (5) reactions or more, opened in the last `SIGNALS_GITHUB_ISSUES_CREATED_WITHIN_DAYS` (365) days. The search is sorted by thumbs up; the reactions-plus-comments order is computed over those results (up to 100), and the selection alternates between the two until `SIGNALS_PER_TOPIC`. Issues of the repositories of big companies and AI labs (the same list and `SIGNALS_GITHUB_BLOCKED_ORGS` as the repository source, turned off by `SIGNALS_GITHUB_EXCLUDE_BIG_ORGS=false`) are left out, since their requests gather reactions from a huge user base and not from an unmet need. At most `SIGNALS_GITHUB_ISSUES_MAX_PER_OWNER` (1) issue of one organization or user is kept per language, however many repositories it has, so a language dominated by a few maintainers may return fewer than the limit. The language is the repository's: these are pains of projects written in it, not necessarily about it. Each pain is classified by its labels (`core/pain_kinds.py`) as `maintenance` (bug, refactor, performance, dependencies, docs, tests), `new_tool` (out of scope, wontfix, new tool: a gap for someone to build outside the project), `extension` (plugin, integration, adapter, add-on) or `contribution` (good first issue, help wanted); when labels of several kinds are present, the nature of the work wins over the invitation to do it, in that order. Issues whose labels say none of these (a plain `enhancement`) stay unclassified, left for a later model-based labelling. `GET /signals/pains` lists them by thumbs up (default) or by reactions plus comments, can be narrowed with `kind`, and its `meta.kinds` counts the pains of each kind. The reaction floor counts every reaction, thumbs down included. Closed issues stop coming back from the search and drop off the list after three collection intervals (18 h by default). These issues show up in `/signals` and `/signals/pains`, but not in `/signals/trending` or `/signals/growth`. GitHub's search has its own quota (10 a minute without a token, 30 with one); without `GITHUB_TOKEN` the collection waits for it to reset.

**Runs per source.** Each source writes its own record to `collector_runs` (column `source`: `github`, `adzuna`, `remoteok`, `signals:<name>`). GitHub writes one row per language (`repos_collected` stores them, `repos_updated` counts those that were already known; the language is `partial` when some repositories failed, with the first error in `error_message`, and `error` when none could be stored); the others write one per cycle. Statuses are `running`, `success`, `partial` (part of it failed), `error` and `skipped` (enabled, but missing credentials). On start, the collector marks runs left in `running` as `error`. `GET /collector/status` reports every source; `next_run_estimate` is the start of the last run plus the interval, and `overdue` means it should have run again by now (the API and the collector are separate processes, so this is an estimate).

**Language and theme.** A signal sits on two axes. The language is the one it was searched under (the `topic` of its snapshots). The themes (`themes` column, `theme` filter on `GET /signals`) are what the item says about itself: a GitHub repository's topics, a dev.to article's tags, a Stack Overflow question's tags, with language names taken out (including other spellings such as `cpp`, `csharp` and `golang`). Hacker News stories have no tags, so their themes are found in the title (see below), and a subreddit or an issue label is not a theme, so Reddit posts and issues have no themes. Tags are normalized before they become themes (`core/themes.py`): spaces and underscores become hyphens; synonyms collapse into one theme (`llms` and `large-language-models` become `llm`, `k8s` becomes `kubernetes`, `mcp-server` and `model-context-protocol` become `mcp`, `agents` and `ai-agent` become `ai-agents`); generic tags that fit anything are dropped (`webdev`, `beginners`, `showdev`, `opensource`...); and languages that the collector does not search (`php`, `css`, `html`, `sql`...) are dropped like the searched ones, since they belong to the language axis, and so are language versions (`python-3.15`, `java-21`). The synonym map (`SYNONYMS`), the generic list (`GENERIC_THEMES`) and the extra languages (`OTHER_LANGUAGES`) are plain constants in that file. Migrations 008 and 009 fill in the themes of the signals already stored.

**History and growth.** The `signals` table keeps each item once; on every collection, `signal_snapshots` stores one row per (signal, topic, day) with that day's metric. `GET /signals/growth?topic=python&weeks=8` groups the snapshots by ISO week (Monday to Sunday) and returns, per source, the signal count, the metric total and the change against the previous week. It is computed per source because the metrics have different units, and the current week is flagged `partial`. Seeing a change takes at least two weeks of collection.

**Hacker News themes.** A story has no tags, so its themes are the themes that other sources already use, found in the title (`collector/signals/theme_matching.py`). The vocabulary is read from the database at the start of each collection: a theme enters it when at least `SIGNALS_HACKERNEWS_VOCAB_MIN_SIGNALS` (3) signals of GitHub, dev.to or Stack Overflow collected in the last 30 days carry it, and the stories' own themes never feed it. Matching is conservative: whole words only (`ai` is not in "Gaia", `rag` is not in "Ragnarok"; `+` and `#` count as part of a word); a plural also matches (`CLIs` is `cli`); a hyphen also matches a space (`self-hosted` is "self hosted") and so do the theme's synonyms (`Postgres` is `postgresql`, `K8s` is `kubernetes`, `Node.js` is `nodejs`); the longest term wins ("Claude Code" gives `claude-code`, not also `claude`); themes that start with a language (`python-3.15`) are not matched; everyday words that appear as tags (`api`, `bot`, `skills`, `agent`, `data`, `web`...) are in a built-in ignore list (`AMBIGUOUS_TERMS`), extended with `SIGNALS_THEME_AMBIGUOUS_TERMS`; and a few product names that are also words only match in their own capitalisation (`React` but not the `ReAct` pattern or the verb, `Cursor`, `Windows`). A title is only a guess, so a story with no known theme simply has none. Stories already stored get their themes the next time a collection finds them; there is no migration. Reddit stays out of the theme ranking.

**The same story posted again.** Hacker News gets one story submitted again and again under different URLs, and each copy would count as an independent signal. In `/signals/trending`, titles of **one source** whose words overlap enough count as one signal (`core/title_dedup.py`). The comparison is by sets of words: case, punctuation, word order and a leading `Show HN:` don't matter, `+` and `#` are part of a word (`C++` is not `C`), and the similarity is the shared words over all the words of both titles, at least `SIGNALS_TITLE_DEDUP_SIMILARITY` (0.8; 0 turns it off, 1 needs the same words). A chain counts as one group (A is close to B and B to C). The copy with the highest raw metric stays, and it also takes the themes of its repeats, so two questions with one title and different tags don't make a theme lose its signal. A title with extra words is another story ("Laravel Rust" and "Introducing Laravel Rust" stay apart), and the same title in two different sources is never merged, because that is exactly what corroboration is made of. It applies when reading, so it also cleans what is already stored; the stored rows are not touched.

**Theme regression set.** `tests/fixtures/theme_signals.json` holds 24 real signals (6 GitHub, 7 dev.to, 4 Stack Overflow, 7 Hacker News) with the themes a person expects for each, and `tests/unit/test_theme_regression.py` checks the extraction against them, so a change to the synonyms, the generic list, the languages or the title matching that moves a theme shows up as a failing case. The expected themes are written by hand from the title and the tags, not copied from the code's output, and the set includes the cases that must come out empty (only generic tags, a Python release). Hacker News cases are matched against the `vocabulary` stored in the same file, so the result does not depend on the database. When a case fails, decide who is wrong: the code, or the label (edit the file and say why in `note`). To add a case, copy a real signal and label it before running the test. The Phase 3 LLM labelling is meant to start from the heuristic themes and refine them, and this file is its evaluation set.

**LLM labelling.** The themes come from the tags and the pain kind from the issue labels, and both miss what only the title says. With `LLM_LABELING_ENABLED=true` (off by default: it makes paid API calls), the collector asks a model, after each collection, to read the signals it has not labelled yet in batches of `LLM_LABEL_BATCH_SIZE` (20), at most `LLM_LABEL_MAX_PER_CYCLE` (200) per cycle, pains first. The model's themes are checked again in code (canonical spelling, no languages, no generic tags, at most six) and then merged: for the sources whose themes are the item's own tags or topics (GitHub, dev.to, Stack Overflow, tool requests) they are added after the tags' themes, which are never dropped, and for the others (Hacker News, issues, Reddit) they replace the heuristic ones; if the model gives none, the heuristic ones stay, and for a pain whose labels left `pain_kind` empty it fills the kind from `new_tool`, `extension`, `contribution` and `maintenance`. A kind read from the labels is never overridden. `signals.labeled_at` marks what was labelled, and from then on the collection no longer overwrites that signal's themes. Titles and tags are untrusted data from public sites: they go to the model as a JSON block with the angle brackets escaped, the model has no tools, its answer is a closed JSON schema, and an id that was not sent, an unknown kind or a malformed theme is dropped. If the model refuses or breaks on a batch, its signals are retried one by one, and one that fails even alone is marked as done with its heuristic themes. An invalid key, a wrong model name or an unavailable provider stops the cycle, and the run (`signals:labeling` in `collector_runs`) carries the sanitized reason. The provider is `LLM_PROVIDER` (`anthropic`, default model `claude-haiku-5-5`, or `gemini`, default `gemini-3.5-flash-lite`; `LLM_MODEL` overrides it) with its key in `ANTHROPIC_API_KEY` or `GEMINI_API_KEY`, which only the collector receives. Both go through `ai/llm`: plain httpx at the provider's fixed official URL (no SDK, no configurable base URL, redirects and proxy variables ignored), the key in a header only, and errors made of fixed text (provider, kind and status; never what the provider or the network said), so a key does not end up in logs, in `collector_runs` or in an exception. `core/redact` also masks API keys by their shape.

**Evaluating the labelling.** Nothing here trusts the model without measuring it. `python -m collector.label_eval export --size 100 --out /tmp/pains_to_label.csv` (inside the collector container, then `docker compose cp` the file out) writes about 100 pains balanced by source and by the kind their issue labels gave (the unclassified ones are a group of their own, and the one the model is for) to a CSV with an empty `label_pain_kind` column. You fill it in by hand with `new_tool`, `extension`, `contribution`, `maintenance` or `none`; `label_themes` and `note` are optional, and the ground truth is never generated by a model. It refuses to overwrite a file that exists, so a labelled file is not lost. `score-pains --labels file.csv` then asks the configured model about those pains and prints how often it is right next to what the issue labels alone give, and what the pipeline ends with; `score-themes` does the same for the themes on `tests/fixtures/theme_signals.json`, per source. Both take `--no-llm` to print only the heuristics' score, for free. For tests, `ai.llm.FakeLLM` implements the same `LLMClient` as the providers, answers from a script and records its calls, and `FakeLLM.echo()` answers with the data it was given, to prove that what comes in does not come out.

**Trending themes.** `GET /signals/trending?window_days=7` ranks **themes** (not languages) across sources without adding raw metrics (stars, votes, points and upvotes are on different scales). A signal counts once under each of its themes, whatever the language it was found under, and `languages` lists where a theme shows up. `?language=python` keeps only the signals found under that language, so the ranking (and the percentiles) are those of the language. Sources whose signals have no themes (Reddit) do not take part. In the response, each item's `theme` replaces the old `topic` (which used to be the language), `languages` is new, and the top level has `language` and `category` (the filters applied) and `categories`.

**Categories.** Some themes are so broad that they would dominate any ranking (`ai`, `devops`, `security`, `testing`...). The ones listed in `SIGNALS_THEME_CATEGORIES` (comma-separated, written like themes: `k8s` works) are not ranked: they come back in `categories`, with their signal count, as filters. `?category=ai` ranks the themes of the signals that carry `ai` (`llm`, `mcp`, `ai-agents`...), and it combines with `language`. The counts follow the `language` filter. Changing the list needs no migration: it is applied when reading. It is computed at read time from `signals` and `signal_snapshots`:

1. each signal becomes a percentile inside its own source and window (latest snapshot of the window, all topics together, ties by mid-rank). For GitHub the percentile ranks **stars gained per day**, not total stars (see below), and repositories with no speed at all are counted in `awaiting_history`; a source with fewer than `SIGNALS_PERCENTILE_MIN_SAMPLE` signals goes to `sources_skipped`;
2. the percentile is multiplied by an age decay, `0.5^(age / SIGNALS_DECAY_HALF_LIFE_DAYS)`;
3. a topic's score in a source is the mean of its `SIGNALS_TRENDING_TOP_N` best results (missing ones count as 0), so it stays between 0 and 1;
4. the signal score is the mean over every scored source, which rewards being backed by several.

**The two-sources rule applies to the theme, not to the language.** A theme is `trending: true` only when at least `SIGNALS_TRENDING_MIN_SOURCES` (2) distinct sources back it, whatever the language of their signals: `llm` in a Python repository on GitHub and in a Go article on dev.to is two sources, while two sources that are both full of Python but talk about different things back nothing. One source found under two languages is still one source. With `?language=` the sources have to agree inside that language. Backing means each has a signal for the theme at or above the `SIGNALS_TRENDING_MIN_PERCENTILE` percentile (50) with a decay weight of at least 0.25. `source_count` is the number of backing sources. Themes that fail stay in the ranking with `trending: false` (use `trending_only=true` to filter them out). `sources_without_themes` lists the sources that were left out of the ranking because their signals carry no themes (Reddit, when it is on or has data), with the reason and how many of their signals the window held. The defaults are heuristics; tune them with environment variables. For GitHub's decay to work, `published_at` (the last push date) is refreshed on every collection.

**Growth speed.** GitHub's search can't sort by stars gained per day, so Stargazer works it out, in two ways. **Measured**, on our own history: (stars in the last snapshot of the window - stars in the first) / days between them (`SIGNALS_VELOCITY_MIN_DAYS`, 1 by default, so two snapshots on different days). **Estimated**, while that history doesn't exist yet: the stars / days since the repository was created (at least 1), so a repository is ranked from its first collection; the measured speed replaces the estimate as soon as there are snapshots on two days. It applies only to sources whose metric just accumulates (`cumulative_metric` in the adapter; today only GitHub). An estimate is an average over the repository's whole life, launch spike included, so it tends to run higher than what is measured later, and a repository can drop in the ranking on its second day. Both kinds are ranked together and labelled: `basis` (`measured` or `estimated`, with `age_days`) in `GET /signals/rising`, and `velocity_estimated` on the top signal of `GET /signals/trending`. Only a repository with neither (one snapshot and no stored creation date) is left out and counted in `awaiting_history`. In the interface both cases are the **awaiting history** state: a badge on each estimated repository, a notice saying how many of the ranking are still estimated (`measured` and `estimated` in `GET /signals/rising`, counted beyond the `limit`), and in the trending tab a line per source (`awaiting_history` there carries `signals`, left out, and `estimated`). `GET /signals/rising` also returns the total, the days observed, the first and last day seen and, for measured speeds, the gain (`change`).

**Job-market demand.** Open-posting counts can't be added across sources: Adzuna counts every posting (thousands per stack) while RemoteOK only exposes about 100. `GET /market/demand` turns each source's counts into a percentile among stacks inside that source, so only the relative position matters, then takes a weighted mean. Two guards keep the small RemoteOK sample from adding noise: it weighs less (`MARKET_WEIGHT_REMOTEOK=0.4` against `MARKET_WEIGHT_ADZUNA=1.0`), and it needs a minimum sample (`MARKET_MIN_STACKS`, `MARKET_MIN_TOTAL_POSTINGS`, and `MARKET_MIN_STACK_POSTINGS` per stack). A stack with no usable source gets `demand_score: null`, never 0. The score also appears in `GET /languages`. `GET /signals/trending?language=python` returns the stack's figure in `stack_demand`, as context only.

Demand favours stacks that are already popular, which works against finding what is worth building. That is why it is not part of the theme score: trending ranks themes, which have no demand figure, and mixing the language's figure into every theme of that language would only reorder nothing. It used to be blended in with `SIGNALS_DEMAND_WEIGHT`; that setting is gone (an old value in `.env` is ignored). In the planned idea flow, the user's profile should weigh more than the market.

A source that is enabled but missing credentials shows up as `skipped`. To add a source, describe it in `core/signal_sources.py` (its type, whether its metric accumulates, whether it takes part in the per-topic analytics), write the adapter, register it in `collector/signals/registry.py` and add the `signals_<name>_enabled` flag in `config/settings.py`. The adapter takes what it is from `core/signal_sources.py`, so the API reads the same answer without importing the collector. Collection runs every `SIGNALS_COLLECT_INTERVAL_HOURS` hours in the scheduler.

---

## Project structure

```
stargazer/
├── api/                  # FastAPI: thin routers (validate, call a service, shape the answer), schemas
├── services/             # Use cases shared by the API and the collector: trending themes, rising repositories, market demand
├── collector/            # ETL: github_client, market_client, pipeline, market_pipeline, scheduler
│   └── signals/          # Source adapters (github, github_issues, hackernews, devto, stackoverflow, reddit and the pain sources stackoverflow_unanswered, hackernews_ask, tool_requests), registry of the adapters and pipeline
├── core/                 # Domain logic without a database: themes, pain kinds, signal sources, scoring, velocity, market demand
├── db/                   # SQLAlchemy models, session, Alembic migrations, queries/ (the newest snapshot per group, repositories, market, signals)
├── ai/                   # LLM clients (ai/llm: one interface, Anthropic and Gemini over httpx)
├── config/               # Settings (Pydantic BaseSettings), logger
├── frontend/             # React + Vite + Tailwind CSS
│   ├── src/
│   │   ├── api/          # client.js: fetch helpers for the API
│   │   ├── components/   # Navbar, RepoCard, HistoryChart, badges...
│   │   ├── hooks/        # useFetch: loading, error and retry of a request
│   │   ├── lib/          # format.js: numbers, scores, speeds and "há 3 dias" in pt-BR
│   │   └── pages/        # Home, Radar, Explorar (Ranking, Trending, Reports), Signals, RepoDetail, Search
│   ├── Dockerfile
│   └── nginx.conf
├── brand/                # README header, social media images and print logos
├── tests/                # Unit and PostgreSQL integration tests (pytest)
├── Dockerfile
├── docker-compose.yml
├── alembic.ini
├── requirements.txt
└── .env.example
```

---

## Roadmap

- **Phase 1 (done):** GitHub collector, REST API, React frontend, Docker, migrations, logs, weekly and monthly reports, job market radar.
- **Phase 2 (done):** Source adapters, a `signals` table with history, score normalization, the "rising in at least two sources" rule and market demand per stack are in. The rising-repository filters for the GitHub source are all in (date, star range, fork, archive, topic, junk, license, README and big organizations).
- **Phase 3:** Pain-point detection. AI labels signals in batches during collection, refining the themes the heuristics already give instead of starting from nothing, and is scored against the theme regression set (`tests/fixtures/theme_signals.json`). CV profile extraction and idea generation with validation. A fake LLM and an evaluation set for the labelling are done (`collector/label_eval.py`).
- **Phase 4:** Saving and tracking ideas, export to README and issue skeletons, demand versus supply map by topic. The home page built around the weekly radar is already in.

---

## License

MIT. See [LICENSE](./LICENSE).
