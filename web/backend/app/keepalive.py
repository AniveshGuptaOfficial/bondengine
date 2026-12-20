"""Self-ping keep-alive task for the free Render web service."""

from __future__ import annotations

import asyncio
import logging
import os
from collections.abc import Mapping

import httpx

logger = logging.getLogger(__name__)

DEFAULT_INTERVAL_SECONDS = 300.0
RETRY_DELAY_SECONDS = 60.0
HEALTH_PATH = "/api/v1/health"


def _is_truthy(value: str) -> bool:
    return value.strip().lower() in {"1", "true", "yes", "on"}


def resolve_keepalive_url(
    environ: Mapping[str, str] | None = None,
) -> str | None:
    """Return the public base URL to self-ping, or None when disabled."""
    env = os.environ if environ is None else environ
    if _is_truthy(env.get("BONDENGINE_KEEPALIVE_DISABLED", "")):
        return None
    explicit = env.get("BONDENGINE_KEEPALIVE_URL", "").strip()
    if explicit:
        return explicit.rstrip("/")
    if not _is_truthy(env.get("RENDER", "")):
        return None
    external = env.get("RENDER_EXTERNAL_URL", "").strip()
    if external:
        return external.rstrip("/")
    hostname = env.get("RENDER_EXTERNAL_HOSTNAME", "").strip()
    if hostname:
        return f"https://{hostname}".rstrip("/")
    return None


def keepalive_interval_seconds(
    environ: Mapping[str, str] | None = None,
) -> float:
    env = os.environ if environ is None else environ
    raw = env.get("BONDENGINE_KEEPALIVE_INTERVAL_SECONDS", "").strip()
    if not raw:
        return DEFAULT_INTERVAL_SECONDS
    try:
        value = float(raw)
    except ValueError:
        logger.warning(
            "Invalid BONDENGINE_KEEPALIVE_INTERVAL_SECONDS=%r; using %ss",
            raw,
            DEFAULT_INTERVAL_SECONDS,
        )
        return DEFAULT_INTERVAL_SECONDS
    if value <= 0:
        return DEFAULT_INTERVAL_SECONDS
    return value


async def run_keepalive(
    base_url: str,
    *,
    interval_seconds: float,
    stop_event: asyncio.Event,
    transport: httpx.AsyncBaseTransport | None = None,
) -> None:
    health_url = f"{base_url.rstrip('/')}{HEALTH_PATH}"
    delay = interval_seconds
    async with httpx.AsyncClient(
        timeout=30.0,
        follow_redirects=True,
        transport=transport,
    ) as client:
        while not stop_event.is_set():
            try:
                await asyncio.wait_for(stop_event.wait(), timeout=delay)
                break
            except asyncio.TimeoutError:
                pass
            try:
                response = await client.get(health_url)
                if response.status_code < 400:
                    delay = interval_seconds
                    continue
                logger.warning(
                    "Keep-alive ping returned HTTP %s",
                    response.status_code,
                )
            except Exception as exc:  # network errors should not kill the task
                logger.warning("Keep-alive ping failed: %s", exc)
            delay = min(RETRY_DELAY_SECONDS, interval_seconds)
