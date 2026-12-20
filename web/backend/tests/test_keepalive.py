"""Tests for the Render self-ping keep-alive task."""

from __future__ import annotations

import asyncio

import httpx

from web.backend.app.keepalive import (
    DEFAULT_INTERVAL_SECONDS,
    keepalive_interval_seconds,
    resolve_keepalive_url,
    run_keepalive,
)


def test_keepalive_configuration_resolution() -> None:
    assert resolve_keepalive_url({}) is None
    assert (
        resolve_keepalive_url(
            {
                "RENDER": "true",
                "RENDER_EXTERNAL_URL": "https://bondengine-app.onrender.com/",
            }
        )
        == "https://bondengine-app.onrender.com"
    )
    assert (
        resolve_keepalive_url(
            {
                "RENDER": "true",
                "RENDER_EXTERNAL_HOSTNAME": "example.onrender.com",
            }
        )
        == "https://example.onrender.com"
    )
    assert (
        resolve_keepalive_url(
            {"BONDENGINE_KEEPALIVE_URL": "http://127.0.0.1:8000/"}
        )
        == "http://127.0.0.1:8000"
    )
    assert (
        resolve_keepalive_url(
            {
                "RENDER": "true",
                "RENDER_EXTERNAL_URL": "https://example.onrender.com",
                "BONDENGINE_KEEPALIVE_DISABLED": "true",
            }
        )
        is None
    )
    assert keepalive_interval_seconds({}) == DEFAULT_INTERVAL_SECONDS
    assert (
        keepalive_interval_seconds(
            {"BONDENGINE_KEEPALIVE_INTERVAL_SECONDS": "120"}
        )
        == 120.0
    )
    assert (
        keepalive_interval_seconds(
            {"BONDENGINE_KEEPALIVE_INTERVAL_SECONDS": "invalid"}
        )
        == DEFAULT_INTERVAL_SECONDS
    )


def test_keepalive_pings_health_endpoint() -> None:
    calls: list[str] = []
    hit_twice = asyncio.Event()

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(str(request.url))
        if len(calls) >= 2:
            hit_twice.set()
        return httpx.Response(200, json={"status": "ok"})

    async def scenario() -> None:
        stop_event = asyncio.Event()
        task = asyncio.create_task(
            run_keepalive(
                "https://bondengine-app.onrender.com/",
                interval_seconds=0.01,
                stop_event=stop_event,
                transport=httpx.MockTransport(handler),
            )
        )
        await asyncio.wait_for(hit_twice.wait(), timeout=2.0)
        stop_event.set()
        await asyncio.wait_for(task, timeout=2.0)

    asyncio.run(scenario())
    assert calls[:2] == [
        "https://bondengine-app.onrender.com/api/v1/health",
        "https://bondengine-app.onrender.com/api/v1/health",
    ]
