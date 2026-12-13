"""Polite, sequential Wikimedia Commons client for ingest.py.

Rules enforced here (see ingest.py and README.md):
- one fixed, descriptive User-Agent, no personal data, never rotated
- strictly sequential requests, at least MIN_INTERVAL seconds apart
  (API requests and downloads share the same clock)
- API requests are additionally spaced API_INTERVAL apart: our User-Agent has
  no contact details on purpose, so Wikimedia treats us as an "unidentified"
  client, limited to 10 API requests per minute per IP
  (https://www.mediawiki.org/wiki/Wikimedia_APIs/Rate_limits). We stay below
  that instead of running into 429s.
- after a 429 the gap for that kind of request grows (we slow down; we never
  try to get around a limit)
- maxlag=5 on every API request; maxlag errors wait and retry
- 429/503 honour Retry-After and back off exponentially
- more than MAX_CONSECUTIVE_BLOCKED consecutive 429/403 responses, or anything
  that looks like a block message, raises BlockedError so the caller can stop
  cleanly (save the manifest, print the summary, exit non-zero)
- successful API responses are cached on disk for a day, so a dry run followed
  by the real run (or a resumed run) does not hit the API twice
"""
from __future__ import annotations

import email.utils
import hashlib
import json
import logging
import time
from pathlib import Path

import requests

API_URL = "https://commons.wikimedia.org/w/api.php"
USER_AGENT = "car-quiz-catalogue/0.1 (private non-commercial project)"
MIN_INTERVAL = 1.1  # seconds between any two requests (spec: at least 1 s)
API_INTERVAL = 6.5  # seconds between API requests: <= ~9 per minute (limit 10/min unidentified)
MAX_API_INTERVAL = 30.0
DOWNLOAD_INTERVAL = MIN_INTERVAL
MAX_DOWNLOAD_INTERVAL = 15.0
MAXLAG = 5
MAX_CONSECUTIVE_BLOCKED = 5  # stop when this is exceeded
MAX_RETRIES = 8  # per request, for 429/503/maxlag/network errors
MAX_BACKOFF = 300.0
CACHE_TTL = 24 * 3600

log = logging.getLogger("ingest")

BLOCK_HINTS = (
    "you have been blocked",
    "has been blocked",
    "your ip",
    "robot policy",
    "user-agent policy",
    "user agent policy",
    "w.wiki/4wjs",
)


class BlockedError(RuntimeError):
    """Commons is refusing us: stop the run cleanly, do not retry."""


class RequestFailed(RuntimeError):
    """A single request failed permanently (404, too many retries, ...)."""

    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


def _retry_after_seconds(resp: requests.Response | None) -> float | None:
    if resp is None:
        return None
    value = resp.headers.get("Retry-After")
    if not value:
        return None
    value = value.strip()
    if value.isdigit():
        return float(value)
    try:
        when = email.utils.parsedate_to_datetime(value)
    except (TypeError, ValueError):
        return None
    return max(0.0, when.timestamp() - time.time())


class CommonsClient:
    def __init__(self, cache_dir: Path | None = None, use_cache: bool = True):
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": USER_AGENT, "Accept-Encoding": "gzip"})
        self._last_request = 0.0  # any request
        self._last_kind = {"api": 0.0, "download": 0.0}
        self.interval = {"api": API_INTERVAL, "download": DOWNLOAD_INTERVAL}
        self.consecutive_blocked = 0
        self.cache_dir = cache_dir
        self.use_cache = use_cache and cache_dir is not None
        self.stats = {"api_requests": 0, "api_cache_hits": 0, "downloads": 0,
                      "http_429": 0, "http_503": 0, "http_403": 0, "maxlag_waits": 0,
                      "backoff_seconds": 0.0}

    # -- pacing ---------------------------------------------------------------
    def _wait_turn(self, kind: str) -> None:
        now = time.monotonic()
        ready = max(self._last_request + MIN_INTERVAL, self._last_kind[kind] + self.interval[kind])
        if ready > now:
            time.sleep(ready - now)

    def _mark(self, kind: str) -> None:
        self._last_request = self._last_kind[kind] = time.monotonic()

    def _sleep(self, seconds: float, why: str) -> None:
        seconds = min(MAX_BACKOFF, max(0.0, seconds))
        log.warning("waiting %.0f s (%s)", seconds, why)
        self.stats["backoff_seconds"] += seconds
        time.sleep(seconds)

    def _note_blocked_status(self, resp: requests.Response) -> None:
        """Count 429/403 and raise BlockedError when we must stop."""
        self.consecutive_blocked += 1
        body = ""
        try:
            body = resp.text[:2000].lower()
        except Exception:  # noqa: BLE001 - body is only used for the message
            pass
        if resp.status_code == 403 and any(h in body for h in BLOCK_HINTS):
            raise BlockedError(f"HTTP 403 with block message from {resp.url}: {body[:300]!r}")
        if self.consecutive_blocked > MAX_CONSECUTIVE_BLOCKED:
            raise BlockedError(
                f"{self.consecutive_blocked} consecutive 429/403 responses "
                f"(last: HTTP {resp.status_code} for {resp.url}: {body[:300]!r})")

    def _request(self, url: str, params: dict | None, kind: str) -> requests.Response:
        """One logical GET with pacing, retries and backoff. Returns a 200 response."""
        attempt = 0
        while True:
            attempt += 1
            self._wait_turn(kind)
            try:
                resp = self.session.get(url, params=params, timeout=(15, 90))
            except requests.RequestException as exc:
                self._mark(kind)
                if attempt >= MAX_RETRIES:
                    raise RequestFailed(f"network error for {url}: {exc}") from exc
                self._sleep(2.0 ** attempt, f"network error: {exc.__class__.__name__}")
                continue
            self._mark(kind)
            if kind == "api":
                self.stats["api_requests"] += 1
            else:
                self.stats["downloads"] += 1
            status = resp.status_code

            if status == 200:
                return resp
            if status in (429, 403):
                self.stats[f"http_{status}"] += 1
                self._note_blocked_status(resp)  # may raise BlockedError
                if status == 403:
                    # a plain 403 without a block message: this file is not available to us
                    raise RequestFailed(f"HTTP 403 for {resp.url}", status)
                if kind == "api":
                    self.interval[kind] = min(MAX_API_INTERVAL, self.interval[kind] * 1.5)
                else:
                    self.interval[kind] = min(MAX_DOWNLOAD_INTERVAL, self.interval[kind] * 2)
                log.warning("HTTP 429 for %s; Retry-After=%r; body=%r; %s gap now %.1f s",
                            resp.url[:160], resp.headers.get("Retry-After"), resp.text[:300],
                            kind, self.interval[kind])
                if attempt >= MAX_RETRIES:
                    raise RequestFailed(f"HTTP 429 for {resp.url} after {attempt} attempts", status)
                wait = max(_retry_after_seconds(resp) or 0.0, 5.0 * 2.0 ** (attempt - 1))
                self._sleep(wait, f"HTTP 429 (attempt {attempt})")
                continue
            if status in (500, 502, 503, 504):
                self.consecutive_blocked = 0
                if status == 503:
                    self.stats["http_503"] += 1
                if attempt >= MAX_RETRIES:
                    raise RequestFailed(f"HTTP {status} for {resp.url} after {attempt} attempts", status)
                wait = max(_retry_after_seconds(resp) or 0.0, 5.0 * 2.0 ** (attempt - 1))
                self._sleep(wait, f"HTTP {status} (attempt {attempt})")
                continue
            self.consecutive_blocked = 0
            raise RequestFailed(f"HTTP {status} for {resp.url}", status)

    # -- API ------------------------------------------------------------------
    def _cache_path(self, params: dict) -> Path | None:
        if not self.use_cache:
            return None
        key = json.dumps(params, sort_keys=True, ensure_ascii=False)
        digest = hashlib.sha1(key.encode("utf-8")).hexdigest()
        return self.cache_dir / digest[:2] / f"{digest}.json"

    def api(self, params: dict, cache: bool = True) -> dict:
        params = {**params, "format": "json", "formatversion": "2", "maxlag": MAXLAG}
        cache_path = self._cache_path(params) if cache else None
        if cache_path and cache_path.exists() and time.time() - cache_path.stat().st_mtime < CACHE_TTL:
            self.stats["api_cache_hits"] += 1
            return json.loads(cache_path.read_text(encoding="utf-8"))

        maxlag_attempt = 0
        while True:
            resp = self._request(API_URL, params, "api")
            try:
                data = resp.json()
            except ValueError as exc:
                raise RequestFailed(f"API returned non-JSON: {resp.text[:200]!r}") from exc
            err = data.get("error")
            if err:
                code = err.get("code", "")
                if code == "maxlag":
                    maxlag_attempt += 1
                    self.stats["maxlag_waits"] += 1
                    if maxlag_attempt > MAX_RETRIES:
                        raise RequestFailed("API kept reporting maxlag; giving up")
                    wait = max(_retry_after_seconds(resp) or 5.0, 5.0 * 2.0 ** (maxlag_attempt - 1))
                    self._sleep(wait, f"maxlag: {err.get('info', '')}")
                    continue
                if code in ("blocked", "autoblocked", "globalblocking-blockedtext", "ratelimited"):
                    raise BlockedError(f"API error {code}: {err.get('info', '')}")
                raise RequestFailed(f"API error {code}: {err.get('info', '')}")
            # a successful response resets the 429/403 streak
            self.consecutive_blocked = 0
            if cache_path:
                cache_path.parent.mkdir(parents=True, exist_ok=True)
                tmp = cache_path.with_suffix(".tmp")
                tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
                tmp.replace(cache_path)
            return data

    def api_continued(self, params: dict, max_pages: int = 50):
        """Yield each page of a query that may continue."""
        cont: dict = {}
        for _ in range(max_pages):
            data = self.api({**params, **cont})
            yield data
            if "continue" not in data:
                return
            cont = data["continue"]
        log.warning("stopped paging after %d pages for %s", max_pages, params)

    # -- downloads ------------------------------------------------------------
    def download(self, url: str) -> requests.Response:
        resp = self._request(url, None, "download")
        self.consecutive_blocked = 0
        return resp
