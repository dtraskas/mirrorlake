"""Local responses for Unity Catalog requests."""

from __future__ import annotations

import re
from typing import Any

import requests_mock


class CatalogStore:
    def __init__(self) -> None:
        self._catalogs: dict[str, dict[str, str]] = {}

    def register(self, adapter: requests_mock.Adapter, host: str) -> None:
        url = f"{host}/api/2.1/unity-catalog/catalogs"
        adapter.register_uri("POST", url, json=self.create)
        by_name = re.compile(rf"^{re.escape(url)}/[^/?#]+$")
        adapter.register_uri("GET", by_name, json=self.get)

    def create(
        self, request: requests_mock.Request, context: requests_mock.Context
    ) -> dict[str, Any]:
        body = request.json()
        name = body.get("name") if isinstance(body, dict) else None
        if (
            not isinstance(name, str)
            or not re.fullmatch(r"[a-z][a-z0-9_]{0,254}", name)
            or body.keys() != {"name"}
        ):
            context.status_code = 400
            return {
                "error_code": "INVALID_PARAMETER_VALUE",
                "message": "Supply only a simple lowercase catalog name.",
            }
        catalog = {"name": name, "catalog_type": "MANAGED_CATALOG"}
        self._catalogs[name] = catalog
        return catalog

    def get(self, request: requests_mock.Request, context: requests_mock.Context) -> dict[str, Any]:
        name = request.path.rsplit("/", 1)[-1]
        if name in self._catalogs:
            return self._catalogs[name]
        context.status_code = 404
        return {
            "error_code": "CATALOG_DOES_NOT_EXIST",
            "message": f"Catalog {name!r} does not exist.",
        }
