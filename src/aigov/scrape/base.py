"""Polite HTTP client for academic document collection.

Every request goes through :class:`PoliteSession`, which

- checks ``robots.txt`` before the first request to each host and refuses
  disallowed URLs (``RobotsDisallowed``);
- waits ``delay`` seconds between requests to the same host;
- retries on timeouts, connection errors, HTTP 429 and 5xx with exponential
  backoff;
- identifies itself with a descriptive User-Agent that includes a contact.

Downloads are written once: an existing file is skipped, and the SHA-256 of
every file is recorded so duplicates served under different URLs are detected.
"""

from __future__ import annotations

import hashlib
import mimetypes
import re
import time
import urllib.robotparser
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable
from urllib.parse import unquote, urlparse

import requests

DEFAULT_USER_AGENT = (
    "aigov-textlab/0.2 (academic research on AI governance documents; "
    "contact: set --contact or AIGOV_CONTACT)"
)
RETRY_STATUS = {429, 500, 502, 503, 504}
EXT_BY_TYPE = {
    "application/pdf": ".pdf",
    "text/html": ".html",
    "application/xhtml+xml": ".html",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": ".docx",
    "text/plain": ".txt",
}


class RobotsDisallowed(Exception):
    """The site's robots.txt does not allow this URL for our user agent."""


@dataclass
class FetchResult:
    url: str
    final_url: str
    status: int
    content_type: str
    content: bytes


@dataclass
class DownloadRecord:
    url: str
    path: Path | None
    status: str                  # downloaded | skipped_exists | duplicate | robots_disallowed | error
    http_status: int | None = None
    content_type: str = ""
    sha256: str = ""
    n_bytes: int = 0
    retrieved_at: str = ""
    error: str = ""
    duplicate_of: str = ""


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def safe_filename(name: str, max_len: int = 120) -> str:
    name = unquote(name)
    name = re.sub(r"[^\w.\-]+", "_", name, flags=re.UNICODE).strip("._")
    return (name or "document")[:max_len]


def extension_for(url: str, content_type: str) -> str:
    ctype = (content_type or "").split(";")[0].strip().lower()
    if ctype in EXT_BY_TYPE:
        return EXT_BY_TYPE[ctype]
    suffix = Path(urlparse(url).path).suffix.lower()
    if suffix in {".pdf", ".html", ".htm", ".docx", ".txt"}:
        return ".html" if suffix == ".htm" else suffix
    guessed = mimetypes.guess_extension(ctype) if ctype else None
    return guessed or ".bin"


class PoliteSession:
    def __init__(self, delay: float = 2.0, retries: int = 3, timeout: float = 60.0,
                 user_agent: str | None = None, contact: str | None = None,
                 respect_robots: bool = True, backoff: float = 2.0,
                 session: requests.Session | None = None,
                 sleep: Callable[[float], None] = time.sleep):
        ua = user_agent or DEFAULT_USER_AGENT
        if contact:
            ua = ua.replace("set --contact or AIGOV_CONTACT", contact)
        self.session = session or requests.Session()
        self.session.headers.update({"User-Agent": ua, "Accept-Language": "en"})
        self.user_agent = ua
        self.delay, self.retries, self.timeout, self.backoff = delay, retries, timeout, backoff
        self.respect_robots = respect_robots
        self._sleep = sleep
        self._last_request: dict[str, float] = {}
        self._robots: dict[str, urllib.robotparser.RobotFileParser | None] = {}

    # ---------------------------------------------------------------- robots
    def _robots_for(self, url: str) -> urllib.robotparser.RobotFileParser | None:
        parts = urlparse(url)
        root = f"{parts.scheme}://{parts.netloc}"
        if root not in self._robots:
            rp = urllib.robotparser.RobotFileParser()
            try:
                resp = self.session.get(f"{root}/robots.txt", timeout=self.timeout)
                if resp.status_code in (401, 403):
                    rp.parse(["User-agent: *", "Disallow: /"])   # access to robots.txt refused
                elif resp.status_code >= 400:
                    rp = None          # no robots.txt: everything allowed
                else:
                    rp.parse(resp.text.splitlines())
            except requests.RequestException:
                rp = None
            self._robots[root] = rp
        return self._robots[root]

    def allowed(self, url: str) -> bool:
        if not self.respect_robots:
            return True
        rp = self._robots_for(url)
        return True if rp is None else rp.can_fetch(self.user_agent, url)

    # ----------------------------------------------------------------- fetch
    def _throttle(self, url: str) -> None:
        host = urlparse(url).netloc
        last = self._last_request.get(host)
        if last is not None:
            wait = self.delay - (time.monotonic() - last)
            if wait > 0:
                self._sleep(wait)
        self._last_request[host] = time.monotonic()

    def fetch(self, url: str) -> FetchResult:
        if not self.allowed(url):
            raise RobotsDisallowed(url)
        last_exc: Exception | None = None
        for attempt in range(self.retries + 1):
            self._throttle(url)
            try:
                resp = self.session.get(url, timeout=self.timeout, allow_redirects=True)
            except requests.RequestException as exc:
                last_exc = exc
            else:
                if resp.status_code not in RETRY_STATUS:
                    resp.raise_for_status()
                    return FetchResult(url, resp.url, resp.status_code,
                                       resp.headers.get("Content-Type", ""), resp.content)
                last_exc = requests.HTTPError(f"HTTP {resp.status_code}", response=resp)
            if attempt < self.retries:
                self._sleep(self.backoff ** attempt)
        assert last_exc is not None
        raise last_exc

    def get_text(self, url: str) -> tuple[str, str]:
        """Return (decoded text, final URL)."""
        res = self.fetch(url)
        enc = requests.utils.get_encoding_from_headers({"content-type": res.content_type}) or "utf-8"
        return res.content.decode(enc, errors="replace"), res.final_url

    # -------------------------------------------------------------- download
    def download(self, url: str, dest_dir: str | Path, stem: str | None = None,
                 seen_hashes: dict[str, str] | None = None, overwrite: bool = False) -> DownloadRecord:
        dest_dir = Path(dest_dir)
        dest_dir.mkdir(parents=True, exist_ok=True)
        stem = safe_filename(stem or Path(urlparse(url).path).stem or urlparse(url).netloc)
        existing = sorted(dest_dir.glob(f"{stem}.*"))
        if existing and not overwrite:
            p = existing[0]
            return DownloadRecord(url, p, "skipped_exists", sha256=sha256_file(p),
                                  n_bytes=p.stat().st_size)
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        try:
            res = self.fetch(url)
        except RobotsDisallowed:
            return DownloadRecord(url, None, "robots_disallowed", retrieved_at=now,
                                  error="robots.txt disallows automated access; download manually")
        except requests.HTTPError as exc:
            code = exc.response.status_code if exc.response is not None else None
            return DownloadRecord(url, None, "error", http_status=code, retrieved_at=now, error=str(exc))
        except requests.RequestException as exc:
            return DownloadRecord(url, None, "error", retrieved_at=now, error=str(exc))

        digest = sha256_bytes(res.content)
        if seen_hashes is not None and digest in seen_hashes:
            return DownloadRecord(url, None, "duplicate", res.status, res.content_type, digest,
                                  len(res.content), now, duplicate_of=seen_hashes[digest])
        path = dest_dir / f"{stem}{extension_for(res.final_url, res.content_type)}"
        path.write_bytes(res.content)
        if seen_hashes is not None:
            seen_hashes[digest] = path.name
        return DownloadRecord(url, path, "downloaded", res.status, res.content_type, digest,
                              len(res.content), now)
