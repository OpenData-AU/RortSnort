"""Shared polite HTTP client."""
from __future__ import annotations

import time

import httpx

UA = "RortSnort/0.1 (public-interest research; Australian government open data)"


class Client:
    def __init__(self, min_interval: float = 0.5, timeout: float = 120):
        self._c = httpx.Client(headers={"User-Agent": UA}, timeout=timeout, follow_redirects=True, http2=False)
        self._min = min_interval
        self._last = 0.0

    def get(self, url: str, params=None, retries: int = 4) -> httpx.Response:
        for attempt in range(retries + 1):
            wait = self._min - (time.monotonic() - self._last)
            if wait > 0:
                time.sleep(wait)
            self._last = time.monotonic()
            try:
                r = self._c.get(url, params=params)
                if r.status_code in (429, 500, 502, 503, 504) and attempt < retries:
                    time.sleep(2 ** attempt * 2)
                    continue
                r.raise_for_status()
                return r
            except (httpx.TransportError,) as e:
                if attempt >= retries:
                    raise
                time.sleep(2 ** attempt * 2)
        raise RuntimeError("unreachable")

    def download(self, url: str, dest, chunk: int = 1 << 20) -> None:
        from pathlib import Path
        dest = Path(dest)
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_suffix(dest.suffix + ".part")
        for attempt in range(10):
            have = tmp.stat().st_size if tmp.exists() else 0
            headers = {"Range": f"bytes={have}-"} if have else {}
            try:
                with self._c.stream("GET", url, headers=headers) as r:
                    if r.status_code == 416:  # already complete
                        break
                    r.raise_for_status()
                    mode = "ab" if (have and r.status_code == 206) else "wb"
                    with open(tmp, mode) as f:
                        for b in r.iter_bytes(chunk):
                            f.write(b)
                break
            except (httpx.TransportError, httpx.HTTPStatusError):
                if attempt == 9:
                    raise
                time.sleep(min(60, 2 ** attempt))
        tmp.replace(dest)

    def close(self):
        self._c.close()
