"""
Modrinth API client (read-only) for querying mod builds and project metadata.
"""

import json
import logging
import time
from typing import Any, Dict, List, Optional

import httpx

from source.models import ModrinthProject, ModrinthVersion

logger = logging.getLogger("packtool")

CHANNEL_RANK = {"release": 0, "beta": 1, "alpha": 2}


class ModrinthClient:
    """Thin client for Modrinth API v2."""

    BASE_URL = "https://api.modrinth.com/v2"
    USER_AGENT = "packtool/0.0.1 (contact: TODO)"

    def __init__(self, token: Optional[str] = None):
        headers = {"User-Agent": self.USER_AGENT}
        if token:
            headers["Authorization"] = token  # Modrinth takes the raw token, no "Bearer"
        self.client = httpx.Client(headers=headers, timeout=30.0)

    def _request(self, method: str, endpoint: str, params: Optional[Dict] = None) -> Any:
        """Send a request. Return parsed JSON, or None on 404."""
        for attempt in range(3):
            try:
                response = self.client.request(method, self.BASE_URL + endpoint, params=params)
            except httpx.RequestError:
                if attempt == 2:
                    raise
                time.sleep(2 ** attempt)
                continue
            if response.status_code == 200:
                return response.json()
            if response.status_code == 404:
                return None
            if response.status_code == 429:
                time.sleep(float(response.headers.get("X-Ratelimit-Reset", "2")))
                continue
            response.raise_for_status()
        raise RuntimeError(f"Modrinth request failed after retries: {endpoint}")

    def get_project(self, id_or_slug: str) -> Optional[ModrinthProject]:
        """Get a project by ID or slug."""
        data = self._request("GET", f"/project/{id_or_slug}")
        if data is None:
            return None
        return ModrinthProject(**data)

    def get_versions(
        self,
        id_or_slug: str,
        loader: Optional[str] = "fabric",
        game_version: Optional[str] = None,
    ) -> List[ModrinthVersion]:
        """Get versions for a project. Modrinth returns newest first."""
        params = {}
        if loader:
            params["loaders"] = json.dumps([loader])
        if game_version:
            params["game_versions"] = json.dumps([game_version])
        data = self._request("GET", f"/project/{id_or_slug}/version", params)
        if not data:
            return []
        return [ModrinthVersion(**v) for v in data]


class ModrinthAPI:
    """High-level wrapper used by the resolver."""

    def __init__(self, token: Optional[str] = None):
        self.client = ModrinthClient(token)
        self._project_cache: Dict[str, Optional[ModrinthProject]] = {}
        self._version_cache: Dict[tuple, List[ModrinthVersion]] = {}

    def get_project(self, slug: str) -> Optional[ModrinthProject]:
        if slug not in self._project_cache:
            self._project_cache[slug] = self.client.get_project(slug)
        return self._project_cache[slug]

    @staticmethod
    def loader_for(project: ModrinthProject, pack_loader: str) -> Optional[str]:
        """Pick the Modrinth loader name to query for a project.

        Returns the loader name, or None when the project can't work in the pack.
        Each project type uses its own loader names:
          mod, modpack -> the pack loader (fabric)
          shader       -> iris (Fabulously Optimized ships Iris; optifine-only shaders don't work)
          resourcepack -> minecraft
          datapack     -> datapack
        """
        wanted = {
            "mod": pack_loader,
            "modpack": pack_loader,
            "shader": "iris",
            "resourcepack": "minecraft",
            "datapack": "datapack",
        }.get(project.project_type)
        if wanted is None or wanted not in project.loaders:
            return None
        return wanted

    def get_versions(
        self,
        slug: str,
        loader: str = "fabric",
        game_version: Optional[str] = None,
        channel: str = "release",
    ) -> List[ModrinthVersion]:
        """Versions at or above `channel` (release > beta > alpha), newest first."""
        project = self.get_project(slug)
        if not project:
            return []
        loader_filter = self.loader_for(project, loader)
        if loader_filter is None:
            return []  # project can't run on this setup
        use_loader = loader_filter or None
        key = (slug, use_loader, game_version)
        if key not in self._version_cache:
            self._version_cache[key] = self.client.get_versions(slug, use_loader, game_version)
        floor = CHANNEL_RANK.get(channel, 0)
        return [
            v for v in self._version_cache[key]
            if v.status == "listed" and CHANNEL_RANK.get(v.version_type, 2) <= floor
        ]

    def get_newest_version(
        self,
        slug: str,
        game_version: Optional[str] = None,
        loader: str = "fabric",
        channel: str = "release",
    ) -> Optional[ModrinthVersion]:
        """Newest version in exactly one channel, by date_published."""
        versions = [
            v for v in self.get_versions(slug, loader, game_version, channel="alpha")
            if v.version_type == channel
        ]
        versions.sort(key=lambda v: v.date_published, reverse=True)
        return versions[0] if versions else None
