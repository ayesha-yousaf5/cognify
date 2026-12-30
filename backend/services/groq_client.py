"""Talks to Groq, stays inside the plan's limits, and explains errors in plain words."""

import asyncio
import json
import logging
import re
import time
from collections import Counter, OrderedDict

from groq import APIStatusError, AsyncGroq

from backend.config import (
    FREE_REQUESTS_PER_DAY,
    FREE_REQUESTS_PER_VISITOR,
    GROQ_API_KEY,
    GROQ_MODEL,
    GROQ_REQUESTS_PER_MINUTE,
    GROQ_RETRY_ATTEMPTS,
    GROQ_RETRY_DELAY,
    GROQ_TOKENS_PER_MINUTE,
    PUBLIC,
)
from backend.visitors import groq_key, visitor_id

logger = logging.getLogger(__name__)


class GroqError(Exception):
    """Groq could not answer. The message is safe to show to the user."""


class TooLongError(GroqError):
    """The request is bigger than the plan allows in one minute."""


def count_tokens(text: str) -> int:
    """A careful guess. Numbers and symbols cost far more than words, so tables are expensive."""
    words = re.findall(r"[^\W\d_]+", text)
    symbols = len(re.findall(r"[\d_]|[^\w\s]", text))
    return int(sum(1 + len(w) // 7 for w in words) * 1.1) + symbols


def status_of(error: Exception) -> int | None:
    return error.status_code if isinstance(error, APIStatusError) else None


def retry_after(error: Exception) -> float | None:
    """How long Groq asks us to wait, in seconds."""
    try:
        return float(error.response.headers["retry-after"])
    except (AttributeError, KeyError, ValueError):
        return None


def explain(error: Exception) -> str:
    """Turn a Groq error into a short message that says what to do."""
    status = status_of(error)
    if status == 401 and PUBLIC:
        return "Groq did not accept your key. Copy it again from console.groq.com and enter it with the key button at the top."
    if status == 401:
        return "Groq did not accept the API key. Check GROQ_API_KEY in your .env file."
    if status == 404:
        return f"Groq does not offer the model '{GROQ_MODEL}'. Change GROQ_MODEL in your .env file."
    if status == 413:
        return "The text is too long for your Groq plan."
    if status == 429:
        wait = retry_after(error) or 60
        if wait > 90:
            return f"Your Groq limit for today is used up. Try again in about {max(1, round(wait / 60))} minutes."
        return "Groq's usage limit was reached. Wait a minute and try again."
    if status:
        return f"Groq returned an error (code {status}). Try again later."
    return "Could not reach Groq. Check your internet connection."


class Pacer:
    """Waits before a request that would go over the per-minute limits."""

    def __init__(self, tokens: int, requests: int):
        self.tokens, self.requests = tokens, requests
        self.sent: list[list[float]] = []      # [time, tokens]

    def wait_time(self, needed: int, now: float) -> float:
        self.sent = [s for s in self.sent if now - s[0] < 60]
        used, count = sum(s[1] for s in self.sent), len(self.sent)
        wait = 0.0
        for when, tokens in self.sent:         # oldest first: wait until enough of them expire
            if used + needed <= self.tokens and count < self.requests:
                break
            wait = when + 60 - now
            used, count = used - tokens, count - 1
        return wait


class GroqClient:
    """Client wrapper for the Groq API."""

    def __init__(self, key: str = GROQ_API_KEY):
        if not key:
            logger.warning("GROQ_API_KEY is not set.")
        self.key = key
        self.client = AsyncGroq(api_key=key or "missing", max_retries=0)
        self.pacer = Pacer(GROQ_TOKENS_PER_MINUTE, GROQ_REQUESTS_PER_MINUTE)
        self.people_waiting = 0

        # Some models "think" first, which can use up the whole answer length
        self.options = {}
        if GROQ_MODEL.startswith("qwen/"):
            self.options["reasoning_effort"] = "none"
        elif GROQ_MODEL.startswith("openai/gpt-oss"):
            self.options["reasoning_effort"] = "low"

    async def chat(self, messages: list[dict], temperature: float = 0.3, max_tokens: int = 800,
                   as_json: bool = False, on_wait=None) -> str:
        """
        Send one request to Groq and return the answer.
        Retries temporary problems, then raises GroqError.
        on_wait(seconds) is called before a wait for the usage limit.
        Requests with on_wait are background reading: they let a person's question go first.
        """
        if PUBLIC and self is groq_client:
            own = client_of_visitor(reading=on_wait is not None)
            if own is not self:
                return await own.chat(messages, temperature, max_tokens, as_json, on_wait)
        if not self.key:
            raise GroqError("GROQ_API_KEY is not set. Add it to your .env file and restart.")

        options = dict(self.options)
        if as_json:
            options["response_format"] = {"type": "json_object"}
        needed = sum(count_tokens(m["content"]) for m in messages) + max_tokens
        needed = min(needed, self.pacer.tokens)

        person = on_wait is None
        self.people_waiting += person
        try:
            attempt = waits = 0
            while True:
                attempt += 1
                record = await self._turn(needed, on_wait)
                try:
                    response = await self.client.chat.completions.create(
                        model=GROQ_MODEL,
                        messages=messages,
                        temperature=temperature,
                        max_tokens=max_tokens,
                        **options,
                    )
                    if getattr(response, "usage", None):
                        record[1] = response.usage.total_tokens
                    text = response.choices[0].message.content or ""
                    return re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL).strip()
                except Exception as e:
                    logger.error(f"Groq API error on attempt {attempt}: {e}")
                    status, asked = status_of(e), retry_after(e)
                    bad_json = status == 400 and "json_validate_failed" in str(e)
                    temporary = status is None or status == 429 or status >= 500 or bad_json
                    if status == 429 and asked is not None and asked <= 90 and waits < 8:
                        # Groq says when to come back (it also limits the words it writes in a minute)
                        waits += 1
                        attempt -= 1
                        await self._wait(asked + 1, on_wait)
                        continue
                    if not temporary or attempt >= GROQ_RETRY_ATTEMPTS or (asked or 0) > 90:
                        raise (TooLongError if status == 413 else GroqError)(explain(e)) from e
                    delay = asked if asked is not None else GROQ_RETRY_DELAY * (2 ** (attempt - 1))
                    await self._wait(delay, on_wait)
        finally:
            self.people_waiting -= person

    async def _turn(self, needed: int, on_wait) -> list[float]:
        """Wait until this request fits the limits, then book its tokens."""
        while True:
            wait = self.pacer.wait_time(needed, time.monotonic())
            if not wait and (on_wait is None or not self.people_waiting):
                record = [time.monotonic(), needed]
                self.pacer.sent.append(record)
                if on_wait:
                    on_wait(0)
                return record
            if on_wait:
                on_wait(wait + 1)
            await asyncio.sleep(min(wait + 0.2, 1))

    async def chat_json(self, messages: list[dict], **options) -> dict:
        """Like chat, but returns the JSON object in the answer."""
        for _ in range(2):
            text = await self.chat(messages, as_json=True, **options)
            start, end = text.find("{"), text.rfind("}")
            try:
                data = json.loads(text[start:end + 1])
                if isinstance(data, dict):
                    return data
            except json.JSONDecodeError:
                logger.error("The answer was not valid JSON")
        raise GroqError("The AI's answer was not complete. Try again.")

    @staticmethod
    async def _wait(seconds: float, on_wait):
        if on_wait:
            on_wait(seconds)
        await asyncio.sleep(seconds)
        if on_wait:
            on_wait(0)


# Module-level singleton instance
groq_client = GroqClient()


# ---- Public website ----
NEEDS_KEY = "Add your free Groq key with the key button at the top"
_clients: OrderedDict[str, GroqClient] = OrderedDict()      # one for each visitor's key, so limits are counted apart
_free = {"day": "", "used": Counter()}


def _used_today() -> Counter:
    day = time.strftime("%Y-%m-%d", time.gmtime())
    if _free["day"] != day:
        _free.update(day=day, used=Counter())
    return _free["used"]


def free_requests_left() -> int:
    """How many questions this visitor can still ask with the website's key."""
    if not groq_client.key:
        return 0
    used = _used_today()
    return max(0, min(FREE_REQUESTS_PER_VISITOR - used[visitor_id()], FREE_REQUESTS_PER_DAY - used.total()))


def client_of_visitor(reading: bool) -> GroqClient:
    """The visitor's own client, or the website's for a few free questions. Whole papers need an own key."""
    key = groq_key()
    if key:
        if key not in _clients:
            _clients[key] = GroqClient(key)
        _clients.move_to_end(key)
        while len(_clients) > 100:
            _clients.popitem(last=False)
        return _clients[key]
    if reading:
        raise GroqError(f"{NEEDS_KEY}. Reading a whole paper needs it. You can try the sample paper without a key.")
    if not groq_client.key:
        raise GroqError(f"{NEEDS_KEY} to ask your own questions.")
    if not free_requests_left():
        raise GroqError(f"{NEEDS_KEY} to ask more. The free questions for today are used up.")
    _used_today()[visitor_id()] += 1
    return groq_client
