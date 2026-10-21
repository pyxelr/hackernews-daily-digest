# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.2.3] - 2026-10-21

### Fixed

- The workflow now passes the same fallback chain as the code default. v1.2.2
  changed only the default in `src/config.py`, but `daily-digest.yml` supplies
  its own value for `GEMINI_FALLBACK_MODELS`, so CI kept running the old
  `gemini-3.7-flash,gemini-3.6-flash,gemini-3.5-flash` chain. Google routes
  those to `gemini-3.8-flash` and `gemini-3.6-flash`, so each failing batch
  called two models four times, and on 2026-10-21 that exhausted the free-tier
  limit of 5 requests per minute on `gemini-3.6-flash` (`429
  RESOURCE_EXHAUSTED`).

### Changed

- `GEMINI_FALLBACK_MODELS` now defaults to `gemini-3.6-flash,gemini-3.5-flash-lite`.
  On 2026-10-20 and 2026-10-21 every batch failed with `503`/`504` across the
  whole Flash line and the digest went out with `(summary unavailable)`
  placeholders. `gemini-3.5-flash-lite` is a distinct, Stable, free-tier model,
  so it is the alternate most likely to have capacity when the Flash models are
  overloaded.

## [1.2.2] - 2026-10-10

### Changed

- `GEMINI_FALLBACK_MODELS` now defaults to `gemini-3.6-flash` alone, down from
  `gemini-3.7-flash`, `gemini-3.6-flash` and `gemini-3.5-flash`. Google now
  routes `gemini-3.7-flash` to `gemini-3.8-flash` and `gemini-3.5-flash` to
  `gemini-3.6-flash`, so the old chain was effectively `3.8`, `3.6`, `3.6`: two
  of its three alternates re-tried a model that had already failed, spending
  retries without any chance of a different outcome. The one remaining
  alternate is a distinct model.
- The README links the Gemini models page and the deprecation schedule, where
  retired IDs and their replacements are tracked.

## [1.2.1] - 2026-09-03

### Changed

- Default model is now `gemini-3.8-flash`, and `GEMINI_FALLBACK_MODELS`
  defaults to three alternates (`gemini-3.7-flash`, `gemini-3.6-flash`,
  `gemini-3.5-flash`) rather than one. Capacity pressure turns out to hit the
  whole Flash line at once, not a single model ID: a digest on 2026-09-03 saw
  eight `503`s walk through both configured models and still lose a batch, with
  no `429`s anywhere, so quota was never involved.
- `MAX_RETRIES` drops from 4 to 2. A model answering `503` for capacity does not
  recover in the seconds a retry waits, so moving to the next model beats
  hammering the current one. It also keeps the longer chain affordable: four
  models at four attempts each would need roughly 1180s of the 600s budget, so
  the first batch would have starved the rest.

### Fixed

- A batch now survives any single healthy model in the chain. Previously, with
  one fallback, both models being unavailable meant placeholder summaries; the
  digest now walks down to the last alternate and still returns full summaries.
  Total failure also costs about 60s instead of exhausting the time budget.

## [1.2.0] - 2026-08-28

### Added

- `GEMINI_FALLBACK_MODELS` (default `gemini-3.6-flash`): comma-separated models
  tried in order when the preferred one is unavailable. On 2026-08-28
  `gemini-3.7-flash` returned `503 UNAVAILABLE` for every batch across several
  hours, which produced a complete digest in which all 30 summaries were
  `(summary unavailable)`. A single unhealthy model ID no longer empties the
  digest.

### Changed

- Once a model is exhausted the run switches to the next one and stays there for
  the remaining batches, rather than re-probing a model that just failed every
  retry and spending the shared time budget again on each batch.
- Retry and failure logs name the model they refer to, so a run that switched
  mid-flight is readable after the fact.

## [1.1.0] - 2026-08-28

### Fixed

- Scheduled runs could hang until the CI job timeout killed them, sending no
  digest at all. The `google-genai` SDK ships with no default request timeout
  (`http_options.timeout` is `None`, which httpx reads as "wait forever"), so a
  single stalled Gemini connection blocked the run indefinitely. Every request
  is now capped by `GEMINI_TIMEOUT_SECONDS`.
- A killed run left a completely empty log, making the failure impossible to
  diagnose. GitHub Actions hands the step a pipe, so Python block-buffered
  stdout and the entire buffer was discarded along with the process. The
  workflow now sets `PYTHONUNBUFFERED=1`.
- Article fetching could stall forever on a server that dribbles out bytes:
  `requests`' `timeout` bounds each socket read, not the call as a whole. Bodies
  are now streamed under a hard per-URL wall-clock deadline and a 2 MB size cap,
  which also bounds the concurrent fetch phase.
- The Gemini retry loop slept through its final backoff (up to 48s) before
  giving up, even though no attempt remained to use it.

### Added

- `GEMINI_TIMEOUT_SECONDS` (default 90): hard cap on a single Gemini request.
- `SUMMARY_DEADLINE_SECONDS` (default 600): total wall-clock budget for the
  summarization phase, retry backoff included. Once spent, the remaining batches
  take placeholder summaries, so a degraded Gemini delays the digest instead of
  losing it.
- Each log phase reports its elapsed time, including when it fails.

### Changed

- Job `timeout-minutes` raised from 20 to 30. It is now only an outer backstop,
  since the script enforces much tighter budgets of its own.
- Article HTML is handed to BeautifulSoup as bytes, so the encoding is read from
  the page's `<meta charset>` rather than guessed from the Content-Type header.

## [1.0.4] - 2026-08-14

### Changed

- Default Gemini model bumped to `gemini-3.7-flash` (still free-tier eligible).
- Locked dependencies refreshed (`uv lock --upgrade`).

### Added

- The summarizer logs which model actually served the request
  (`Requested '<id>', served by '<model_version>'`), so a CI run log shows the
  real model behind a digest even when the configured ID is an alias.

## [1.0.3] - 2026-07-22

### Changed

- Default Gemini model bumped to `gemini-3.6-flash`.
- Dependencies are now managed with [uv](https://docs.astral.sh/uv/) via
  `pyproject.toml` + `uv.lock` (replacing `requirements.txt`), giving reproducible
  pinned installs. CI uses `uv sync --frozen` and `uv run`, and lets uv manage the
  Python interpreter (the separate setup-python step is gone).
- README now recommends using a dedicated Gmail account as the sender (keeps your
  personal Sent folder clean).

## [1.0.2] - 2026-07-15

### Added

- Grey `#N` rank (`#1`, `#2`, …) shown under each story's score badge, so the
  top-to-bottom order by points is explicit. Refreshed the sample digest and
  README screenshot to show it.

## [1.0.1] - 2026-07-15

Layout refresh for better inbox readability.

### Changed

- Redesigned the email to a left-aligned, wider (960px) layout that reads well in
  most mail clients.
- Summaries are now more concise (1-2 lines, about 45 words) and refer to the
  community as "HN" or "Commenters" instead of "Hacker News readers".
- Dropped user-profile links from the per-story meta line.
- Email subject now shows the date (e.g. "15 Jul") instead of the story count.
- When a story's AI summary is unavailable, the fallback text is now just
  "(summary unavailable)" instead of restating the points and comment counts.
- Refreshed the sample digest (`docs/example-digest.html`, 30 stories) and the
  README screenshot to the new layout.
- Documented running the digest locally, without GitHub Actions.
- Sample digest is served via GitHub Pages (`docs/`) and linked from the README
  for a reliable in-browser preview; Pages redeploys only when `docs/` changes.

## [1.0.0] - 2026-07-14

Initial release: a completely free, self-hosted daily Hacker News email digest.

### Added

- Daily email digest of the top Hacker News stories, powered entirely by GitHub
  Actions (no servers, no paid services).
- Stories sorted by points (highest first), each with a short AI summary that
  blends the article with the tone of the HN discussion.
- Links to both the article and its Hacker News discussion for every story.
- AI summaries via the Google Gemini free tier (default `gemini-3.5-flash`),
  batched into a few requests so the whole digest stays within free-tier limits.
- Best-effort article text extraction (requests + BeautifulSoup); falls back to
  the title and top comments when a page cannot be fetched.
- HTML email styled after the reference newsletter: score badge, source domain,
  reply count, author, and relative age per story.
- Header shows the edition day and coverage window; footer shows the generation
  time and the next scheduled run, with a DST-aware timezone label.
- Email delivery over Gmail SMTP using an app password.
- Daily schedule at about 05:17 Poland time, year-round. GitHub cron is UTC-only
  and ignores daylight saving, so two UTC crons are scheduled and a guard keyed
  on the triggering cron lets only the correct one run (robust to GitHub's run
  delays).
- Manual runs via `workflow_dispatch`, including a dry-run mode that uploads the
  rendered HTML as a downloadable artifact instead of sending an email.
- Fast CI dependency installs with uv, and collapsible per-phase log groups
  (fetch, summarize, render and send).
- Configuration via environment variables and repository variables (number of
  stories, model, timezone, batch size, and more).
- `src/list_models.py` helper to list the Gemini models available to your API key.
- Sample rendered digest and a screenshot in `docs/`.

[1.2.3]: https://github.com/pyxelr/hackernews-daily-digest/compare/v1.2.2...v1.2.3
[1.2.2]: https://github.com/pyxelr/hackernews-daily-digest/compare/v1.2.1...v1.2.2
[1.2.1]: https://github.com/pyxelr/hackernews-daily-digest/compare/v1.2.0...v1.2.1
[1.2.0]: https://github.com/pyxelr/hackernews-daily-digest/compare/v1.1.0...v1.2.0
[1.1.0]: https://github.com/pyxelr/hackernews-daily-digest/compare/v1.0.4...v1.1.0
[1.0.4]: https://github.com/pyxelr/hackernews-daily-digest/compare/v1.0.3...v1.0.4
[1.0.3]: https://github.com/pyxelr/hackernews-daily-digest/compare/v1.0.2...v1.0.3
[1.0.2]: https://github.com/pyxelr/hackernews-daily-digest/compare/v1.0.1...v1.0.2
[1.0.1]: https://github.com/pyxelr/hackernews-daily-digest/compare/v1.0.0...v1.0.1
[1.0.0]: https://github.com/pyxelr/hackernews-daily-digest/releases/tag/v1.0.0
