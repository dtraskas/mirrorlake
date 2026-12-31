"""Local responses for Unity Catalog requests."""

from __future__ import annotations

import re
from typing import Any, TypeGuard, TypeVar

import requests_mock

Value = TypeVar("Value")
PAGE_SIZE = 100
SYSTEM_SCHEMAS = ("default", "information_schema")


def invalid(context: requests_mock.Context, message: str) -> dict[str, str]:
    context.status_code = 400
    return {"error_code": "INVALID_PARAMETER_VALUE", "message": message}


def duplicate(context: requests_mock.Context, name: str) -> dict[str, str]:
    context.status_code = 409
    return {"error_code": "ALREADY_EXISTS", "message": f"{name!r} already exists."}


def missing(context: requests_mock.Context, kind: str, name: str) -> dict[str, str]:
    context.status_code = 404
    return {
        "error_code": f"{kind.upper()}_DOES_NOT_EXIST",
        "message": f"{kind} {name!r} does not exist.",
    }


def read_body(request: requests_mock.Request) -> dict[str, Any]:
    try:
        body = request.json()
    except (TypeError, ValueError):
        return {}
    return body if isinstance(body, dict) else {}


def valid_name(name: object) -> TypeGuard[str]:
    return isinstance(name, str) and bool(re.fullmatch(r"[a-z][a-z0-9_]{0,254}", name))


def valid_metadata(body: dict[str, Any]) -> bool:
    properties = body.get("properties", {})
    return (
        isinstance(body.get("comment", ""), str)
        and isinstance(properties, dict)
        and all(isinstance(value, str) for value in properties.values())
    )


def valid_update(body: dict[str, Any]) -> bool:
    return (
        bool(body)
        and not body.keys() - {"comment", "properties", "new_name"}
        and valid_metadata(body)
        and ("new_name" not in body or valid_name(body["new_name"]))
    )


def rename_key(entries: dict[str, Value], old: str, new: str) -> dict[str, Value]:
    # A rename preserves the original position in creation-order listings.
    return {new if key == old else key: value for key, value in entries.items()}


def force_flag(request: requests_mock.Request) -> bool | None:
    value = request.qs.get("force", ["false"])
    if request.qs.keys() - {"force"} or value not in (["true"], ["false"]):
        return None
    return value == ["true"]


def schema_info(parent: str, name: str, metadata: dict[str, Any]) -> dict[str, Any]:
    return {**metadata, "catalog_name": parent, "name": name, "full_name": f"{parent}.{name}"}


class CatalogStore:
    def __init__(self) -> None:
        self._pages: dict[str, tuple[str, int, bool]] = {}
        self._catalogs: dict[str, dict[str, Any]] = {}
        self._schemas: dict[str, dict[str, dict[str, Any]]] = {}

    def register(self, adapter: requests_mock.Adapter, host: str) -> None:
        url = f"{host}/api/2.1/unity-catalog/catalogs"
        adapter.register_uri("POST", url, json=self.create)
        adapter.register_uri("GET", url, json=self.list_catalogs)
        by_name = re.compile(rf"^{re.escape(url)}/[^/?#]+$")
        adapter.register_uri("GET", by_name, json=self.get)
        adapter.register_uri("PATCH", by_name, json=self.update_catalog)
        delete_catalog = re.compile(rf"^{re.escape(url)}/[^/?#]+(?:\?[^#]*)?$")
        adapter.register_uri("DELETE", delete_catalog, json=self.delete_catalog)
        schemas = f"{host}/api/2.1/unity-catalog/schemas"
        adapter.register_uri("POST", schemas, json=self.create_schema)
        adapter.register_uri("GET", schemas, json=self.list_schemas)
        by_full_name = re.compile(rf"^{re.escape(schemas)}/[^/?#]+$")
        adapter.register_uri("GET", by_full_name, json=self.get_schema)
        adapter.register_uri("PATCH", by_full_name, json=self.update_schema)
        delete_path = re.compile(rf"^{re.escape(schemas)}/[^/?#]+(?:\?[^#]*)?$")
        adapter.register_uri("DELETE", delete_path, json=self.delete_schema)

    def create(
        self, request: requests_mock.Request, context: requests_mock.Context
    ) -> dict[str, Any]:
        body = read_body(request)
        if not valid_name(body.get("name")):
            return invalid(context, "Supply a simple lowercase catalog name.")
        if body.keys() - {"name", "comment", "properties"} or not valid_metadata(body):
            return invalid(context, "Expected a string comment and string properties.")
        name = body["name"]
        if name in self._catalogs:
            return duplicate(context, name)
        catalog = {**body, "catalog_type": "MANAGED_CATALOG"}
        self._catalogs[name] = catalog
        self._schemas[name] = {entry: schema_info(name, entry, {}) for entry in SYSTEM_SCHEMAS}
        return catalog

    def get(self, request: requests_mock.Request, context: requests_mock.Context) -> dict[str, Any]:
        name = request.path.rsplit("/", 1)[-1]
        if name in self._catalogs:
            return self._catalogs[name]
        return missing(context, "Catalog", name)

    def update_catalog(
        self, request: requests_mock.Request, context: requests_mock.Context
    ) -> dict[str, Any]:
        name = request.path.rsplit("/", 1)[-1]
        if name not in self._catalogs:
            return missing(context, "Catalog", name)
        body = read_body(request)
        if not valid_update(body):
            return invalid(context, "Expected a valid name or metadata update.")
        new_name = body.pop("new_name", name)
        catalog = {**self._catalogs[name], **body, "name": new_name}
        if new_name != name:
            if new_name in self._catalogs:
                return duplicate(context, new_name)
            children = {
                key: schema_info(new_name, key, schema)
                for key, schema in self._schemas[name].items()
            }
            self._catalogs = rename_key(self._catalogs, name, new_name)
            del self._schemas[name]
            self._schemas[new_name] = children
            self._invalidate_pages("catalogs")
            self._invalidate_pages(f"schemas:{name}")
        self._catalogs[new_name] = catalog
        return catalog

    def delete_catalog(
        self, request: requests_mock.Request, context: requests_mock.Context
    ) -> dict[str, Any]:
        name = request.path.rsplit("/", 1)[-1]
        force = force_flag(request)
        if force is None:
            return invalid(context, "Expected a boolean force flag.")
        if name not in self._catalogs:
            return missing(context, "Catalog", name)
        if not force and self._schemas[name].keys() - set(SYSTEM_SCHEMAS):
            context.status_code = 409
            return {
                "error_code": "CATALOG_NOT_EMPTY",
                "message": "Catalog contains user schemas. Remove them or use force=True.",
            }
        del self._catalogs[name]
        del self._schemas[name]
        self._invalidate_pages("catalogs")
        self._invalidate_pages(f"schemas:{name}")
        return {}

    def list_catalogs(
        self, request: requests_mock.Request, context: requests_mock.Context
    ) -> dict[str, Any]:
        return self._page(request, context, "catalogs", self._catalogs)

    def list_schemas(
        self, request: requests_mock.Request, context: requests_mock.Context
    ) -> dict[str, Any]:
        parents = request.qs.get("catalog_name", [])
        if len(parents) != 1 or not valid_name(parents[0]):
            return invalid(context, "Expected a catalog name.")
        parent = parents[0]
        if parent not in self._catalogs:
            return missing(context, "Catalog", parent)
        return self._page(request, context, f"schemas:{parent}", self._schemas[parent])

    def _page(
        self,
        request: requests_mock.Request,
        context: requests_mock.Context,
        collection: str,
        resources: dict[str, dict[str, Any]],
    ) -> dict[str, Any]:
        key = collection.partition(":")[0]
        allowed = {"max_results", "page_token"}
        if key == "schemas":
            allowed.add("catalog_name")
        if request.qs.keys() - allowed or any(len(v) != 1 for v in request.qs.values()):
            return invalid(context, "Unsupported listing options.")
        limit = request.qs.get("max_results", ["0"])[0]
        if not re.fullmatch(r"[0-9]{1,19}", limit):
            return invalid(context, "Expected a non-negative max_results.")
        size = min(int(limit) or PAGE_SIZE, PAGE_SIZE)
        start, empty = 0, False
        if "page_token" in request.qs:
            cursor = self._pages.get(request.qs["page_token"][0])
            if cursor is None or cursor[0] != collection:
                return invalid(context, "Invalid page token for this collection.")
            _, start, empty = cursor
        end = start if empty else start + size
        result: dict[str, Any] = {key: list(resources.values())[start:end]}
        if end < len(resources):
            # Exercise the SDK's empty-page continuation once on single-item listings.
            empty_next = start == 0 and size == 1
            token = f"{collection}:{end}:{int(empty_next)}"
            self._pages[token] = (collection, end, empty_next)
            result["next_page_token"] = token
        return result

    def create_schema(
        self, request: requests_mock.Request, context: requests_mock.Context
    ) -> dict[str, Any]:
        body = read_body(request)
        parent, name = body.get("catalog_name"), body.get("name")
        if not valid_name(parent) or not valid_name(name):
            return invalid(context, "Expected a lowercase catalog and schema name.")
        if body.keys() - {"catalog_name", "name", "comment", "properties"} or not valid_metadata(
            body
        ):
            return invalid(context, "Expected a string comment and string properties.")
        if parent not in self._catalogs:
            return missing(context, "Catalog", parent)
        if name in self._schemas[parent]:
            return duplicate(context, f"{parent}.{name}")
        schema = schema_info(parent, name, body)
        self._schemas[parent][name] = schema
        return schema

    def get_schema(
        self, request: requests_mock.Request, context: requests_mock.Context
    ) -> dict[str, Any]:
        key = self._schema_key(request, context)
        if isinstance(key, dict):
            return key
        parent, name = key
        return self._schemas[parent][name]

    def _schema_key(
        self, request: requests_mock.Request, context: requests_mock.Context
    ) -> tuple[str, str] | dict[str, str]:
        full_name = request.path.rsplit("/", 1)[-1]
        parent, _, name = full_name.partition(".")
        if not valid_name(parent) or not valid_name(name):
            return invalid(context, "Expected a qualified catalog.schema name.")
        if parent not in self._catalogs:
            return missing(context, "Catalog", parent)
        if name not in self._schemas[parent]:
            return missing(context, "Schema", full_name)
        return parent, name

    def update_schema(
        self, request: requests_mock.Request, context: requests_mock.Context
    ) -> dict[str, Any]:
        key = self._schema_key(request, context)
        if isinstance(key, dict):
            return key
        parent, name = key
        if name in SYSTEM_SCHEMAS:
            return invalid(context, "System schemas cannot be updated.")
        body = read_body(request)
        if not valid_update(body):
            return invalid(context, "Expected a valid name or metadata update.")
        new_name = body.pop("new_name", name)
        siblings = self._schemas[parent]
        if new_name != name:
            if new_name in SYSTEM_SCHEMAS:
                return invalid(context, "Cannot rename a schema to a system name.")
            if new_name in siblings:
                return duplicate(context, f"{parent}.{new_name}")
            self._schemas[parent] = rename_key(siblings, name, new_name)
            self._invalidate_pages(f"schemas:{parent}")
        schema = schema_info(parent, new_name, {**siblings[name], **body})
        self._schemas[parent][new_name] = schema
        return schema

    def delete_schema(
        self, request: requests_mock.Request, context: requests_mock.Context
    ) -> dict[str, Any]:
        if force_flag(request) is None:
            return invalid(context, "Expected a boolean force flag.")
        key = self._schema_key(request, context)
        if isinstance(key, dict):
            return key
        parent, name = key
        if name in SYSTEM_SCHEMAS:
            return invalid(context, "System schemas cannot be deleted.")
        del self._schemas[parent][name]
        self._invalidate_pages(f"schemas:{parent}")
        return {}

    def _invalidate_pages(self, collection: str) -> None:
        self._pages = {
            token: cursor for token, cursor in self._pages.items() if cursor[0] != collection
        }
