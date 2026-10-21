"""Central configuration, loaded from environment variables.

All secrets (Gemini key, Gmail credentials) come from the environment so the
same code runs locally (via a .env file) and in GitHub Actions (via secrets).
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field

# Load a local .env when present. In GitHub Actions there is no .env file and
# the values come from repository secrets, so a missing file is not an error.
try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:  # dotenv is a dev convenience only; not required in CI.
    pass


def _get_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def _get_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass
class Config:
    # --- AI (Google Gemini) ---
    gemini_api_key: str = field(default_factory=lambda: os.getenv("GEMINI_API_KEY", ""))
    gemini_model: str = field(default_factory=lambda: os.getenv("GEMINI_MODEL", "gemini-3.8-flash"))
    # Comma-separated models to try, in order, when the preferred one is
    # unavailable. A popular model ID can 503 for hours while Google rebalances
    # capacity; without an alternate, every story silently falls back to a
    # placeholder summary and the digest goes out empty. Google routes retired
    # IDs to their successor (3.7 -> 3.8, 3.5 -> 3.6), so an alternate only
    # helps if it is a distinct model, and a Flash-Lite model is the likeliest
    # to have capacity when the Flash line is overloaded.
    gemini_fallback_models_raw: str = field(
        default_factory=lambda: os.getenv(
            "GEMINI_FALLBACK_MODELS", "gemini-3.6-flash,gemini-3.5-flash-lite"
        )
    )

    # --- Email (Gmail SMTP) ---
    gmail_username: str = field(default_factory=lambda: os.getenv("GMAIL_USERNAME", ""))
    gmail_app_password: str = field(default_factory=lambda: os.getenv("GMAIL_APP_PASSWORD", ""))
    # Comma-separated list of recipients. Defaults to sending to yourself.
    recipients_raw: str = field(default_factory=lambda: os.getenv("RECIPIENTS", ""))

    # --- Digest behaviour ---
    num_stories: int = field(default_factory=lambda: _get_int("NUM_STORIES", 30))
    # Only include stories with at least this score (0 = no filter).
    min_score: int = field(default_factory=lambda: _get_int("MIN_SCORE", 0))
    # How many top comments to feed the summarizer for sentiment context.
    max_comments: int = field(default_factory=lambda: _get_int("MAX_COMMENTS", 6))
    # How many stories to summarize per Gemini request (keeps calls under the
    # free-tier per-minute limit; 30 stories -> ~4 requests at the default).
    batch_size: int = field(default_factory=lambda: _get_int("BATCH_SIZE", 8))

    # --- Article fetching ---
    fetch_articles: bool = field(default_factory=lambda: _get_bool("FETCH_ARTICLES", True))
    article_timeout: int = field(default_factory=lambda: _get_int("ARTICLE_TIMEOUT", 12))
    article_char_limit: int = field(default_factory=lambda: _get_int("ARTICLE_CHAR_LIMIT", 6000))
    fetch_workers: int = field(default_factory=lambda: _get_int("FETCH_WORKERS", 8))

    # --- Gemini rate limiting (free tier is a few requests/minute) ---
    request_delay_seconds: float = field(
        default_factory=lambda: float(os.getenv("REQUEST_DELAY_SECONDS", "6"))
    )
    # Deliberately low, because the fallback chain is the better lever. A model
    # answering 503 for capacity will not recover in the seconds a retry waits,
    # whereas a different model often answers first time. Four models at four
    # attempts each would also take ~1180s of the 600s budget, so the first
    # batch would starve the rest.
    max_retries: int = field(default_factory=lambda: _get_int("MAX_RETRIES", 2))

    # --- Gemini time budgets ---
    # Hard cap on a single Gemini HTTP request. The google-genai SDK ships with
    # *no* default timeout (http_options.timeout is None, which httpx reads as
    # "wait forever"), so without this one stalled connection hangs the whole
    # run until the CI job timeout kills it.
    gemini_timeout_seconds: int = field(
        default_factory=lambda: _get_int("GEMINI_TIMEOUT_SECONDS", 90)
    )
    # Wall-clock budget for the entire summarization phase, retry backoff
    # included. When it runs out, the remaining batches fall back to placeholder
    # summaries so a degraded Gemini delays the digest instead of losing it.
    summary_deadline_seconds: int = field(
        default_factory=lambda: _get_int("SUMMARY_DEADLINE_SECONDS", 600)
    )

    # --- Display ---
    # IANA timezone for timestamps shown in the email (e.g. "Europe/Warsaw",
    # "America/New_York", "UTC"). https://en.wikipedia.org/wiki/List_of_tz_database_time_zones
    display_timezone: str = field(default_factory=lambda: os.getenv("DISPLAY_TIMEZONE", "Europe/Warsaw"))
    # Optional fixed timezone abbreviation shown next to times. Empty (default)
    # uses the automatic, DST-aware abbreviation (e.g. CET in winter, CEST in
    # summer) which is the accurate label. Set a value only to force it.
    display_tz_label: str = field(default_factory=lambda: os.getenv("DISPLAY_TZ_LABEL", ""))

    # --- Scheduling guard (DST handling) ---
    # GitHub cron is UTC-only and ignores daylight saving. To fire at a fixed
    # *local* hour year-round, the workflow schedules two UTC times (one per DST
    # offset) and this guard lets only the run that lands on the target local
    # hour proceed. Empty = no guard (always run).
    run_only_at_local_hour: str = field(
        default_factory=lambda: os.getenv("RUN_ONLY_AT_LOCAL_HOUR", "")
    )

    # --- Run mode ---
    # When true, write the rendered email to output/ instead of sending it.
    dry_run: bool = field(default_factory=lambda: _get_bool("DRY_RUN", False))

    @property
    def gemini_fallback_models(self) -> list[str]:
        return [m.strip() for m in self.gemini_fallback_models_raw.split(",") if m.strip()]

    @property
    def recipients(self) -> list[str]:
        raw = self.recipients_raw.strip()
        if not raw:
            # Default: email yourself.
            return [self.gmail_username] if self.gmail_username else []
        return [addr.strip() for addr in raw.split(",") if addr.strip()]

    def validate(self, *, require_email: bool = True) -> None:
        """Raise a clear error if required settings are missing."""
        missing: list[str] = []
        if not self.gemini_api_key:
            missing.append("GEMINI_API_KEY")
        if require_email:
            if not self.gmail_username:
                missing.append("GMAIL_USERNAME")
            if not self.gmail_app_password:
                missing.append("GMAIL_APP_PASSWORD")
            if not self.recipients:
                missing.append("RECIPIENTS (or GMAIL_USERNAME as fallback)")
        if missing:
            raise SystemExit(
                "Missing required configuration: "
                + ", ".join(missing)
                + "\nSet them as environment variables (or in a local .env file). "
                "See .env.example."
            )


config = Config()
