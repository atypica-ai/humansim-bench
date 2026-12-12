"""POST that waits out rate limits and outages instead of scoring them as wrong answers.

A 429, a 5xx or a dropped connection says nothing about the contestant, so it must not
become an unanswered question. post_with_backoff waits and retries; if the service is still
failing after GIVE_UP_AFTER_SEC, it raises, so the trial ends as an error that shows up in
the job and can be rerun, not as a low score.
"""
import asyncio
import time

import httpx

GIVE_UP_AFTER_SEC = 900
MAX_WAIT_SEC = 60


async def post_with_backoff(client: httpx.AsyncClient, url: str, **kwargs) -> httpx.Response:
    started, wait = time.monotonic(), 5.0
    while True:
        try:
            res = await client.post(url, **kwargs)
            if res.status_code != 429 and res.status_code < 500:
                return res
            problem = f"{res.status_code} {res.text[:200]}"
        except httpx.TransportError as error:
            problem = repr(error)
        if time.monotonic() - started > GIVE_UP_AFTER_SEC:
            raise RuntimeError(f"gave up on {url} after {GIVE_UP_AFTER_SEC}s: {problem}")
        await asyncio.sleep(wait)
        wait = min(wait * 2, MAX_WAIT_SEC)
