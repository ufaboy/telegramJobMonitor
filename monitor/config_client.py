from __future__ import annotations

from typing import Any

import httpx


class WorkerApiClient:
    """Client for reading config and reading/saving monitor state in Cloudflare Worker KV."""

    def __init__(self, worker_url: str, api_secret: str, timeout: float = 20.0) -> None:
        self.base_url = worker_url.rstrip("/")
        self.headers = {
            "Authorization": f"Bearer {api_secret}",
            "Content-Type": "application/json",
        }
        self.timeout = timeout

    async def get_config(self) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.get(f"{self.base_url}/api/config", headers=self.headers)
            resp.raise_for_status()
            return resp.json()

    async def get_state(self) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.get(f"{self.base_url}/api/state", headers=self.headers)
            resp.raise_for_status()
            return resp.json()

    async def save_state(self, state: dict[str, Any]) -> None:
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.put(
                f"{self.base_url}/api/state",
                headers=self.headers,
                json=state,
            )
            resp.raise_for_status()
