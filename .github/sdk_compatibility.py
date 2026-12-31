"""Compare the SDK surface used by MirrorLake without opening a workspace."""

import argparse
import inspect
import json
import tomllib
from dataclasses import MISSING, fields, is_dataclass
from enum import Enum
from importlib.metadata import version
from pathlib import Path
from types import UnionType
from typing import Union, get_args, get_origin, get_type_hints

from databricks.sdk.service import catalog, jobs

HERE = Path(__file__).resolve().parent
BASELINE = HERE / "sdk_baseline.json"
SERVICES = {"catalogs": catalog.CatalogsAPI, "schemas": catalog.SchemasAPI, "jobs": jobs.JobsAPI}


def type_name(annotation):
    # Python 3.14 renders typing.Optional as a pipe union. Compare the types,
    # including nested unions, independently of the interpreter's spelling.
    args = get_args(annotation)
    if get_origin(annotation) in (Union, UnionType):
        members = sorted(type_name(arg) for arg in args if arg is not type(None))
        if len(members) == 1 and type(None) in args:
            return f"Optional[{members[0]}]"
        if type(None) in args:
            members.append("NoneType")
        return f"Union[{', '.join(members)}]"
    name = inspect.formatannotation(annotation).replace("databricks.sdk.service.", "")
    if args:
        return f"{name.partition('[')[0]}[{', '.join(map(type_name, args))}]"
    return name


def signature(method, visit):
    hints = get_type_hints(method)
    params = {}
    for key, param in inspect.signature(method).parameters.items():
        if key == "self":
            continue
        hint = hints.get(key, inspect.Parameter.empty)
        default = "" if param.default is param.empty else f" = {param.default!r}"
        params[key] = f"{param.kind.name} {type_name(hint)}{default}"
        visit(hint)
    result = hints.get("return", type(None))
    params["return"] = type_name(result)
    visit(result)
    return params


def field_type(field, hint):
    if field.default_factory is not MISSING:
        return type_name(hint) + " = factory"
    default = "" if field.default is MISSING else f" = {field.default!r}"
    return type_name(hint) + default


def snapshot():
    inventory = json.loads((HERE / "operations.json").read_text())
    methods, models, enums = {}, {}, {}

    def visit(annotation):
        for arg in get_args(annotation):
            visit(arg)
        if not inspect.isclass(annotation):
            return
        name = type_name(annotation)
        if issubclass(annotation, Enum):
            enums[name] = {key: item.value for key, item in annotation.__members__.items()}
        elif is_dataclass(annotation) and name not in models:
            models[name] = {}
            hints = get_type_hints(annotation)
            for field in fields(annotation):
                hint = hints[field.name]
                models[name][field.name] = field_type(field, hint)
                visit(hint)

    for service, api in SERVICES.items():
        for name, method in inspect.getmembers(api, inspect.isfunction):
            if name.startswith("_"):
                continue
            operation = f"{service}.{name}"
            methods[operation] = signature(method, visit) if operation in inventory else {}
    return {
        "sdk": version("databricks-sdk"),
        "methods": methods,
        "models": models,
        "enums": enums,
    }


def compare(before, after):
    changes = []

    def record(kind, name, old, new):
        if old == new:
            return
        change = "added" if old is None else "removed" if new is None else "changed"
        severity = "breaking"
        if change == "added":
            severity = "review"
            if kind == "method":
                severity = "additive"
            if kind in {"parameter", "model field"}:
                severity = "additive" if " = " in new else "breaking"
        changes.append(
            dict(kind=kind, name=name, change=change, severity=severity, before=old, after=new)
        )

    for group, kind, member in [
        ("methods", "method", "parameter"),
        ("models", "model", "model field"),
        ("enums", "enum", "enum member"),
    ]:
        old, new = before[group], after[group]
        for name in sorted(old.keys() | new.keys()):
            if name not in old or name not in new:
                record(kind, name, old.get(name), new.get(name))
                continue
            left, right = old[name], new[name]
            for key in sorted(left.keys() | right.keys()):
                category = "return type" if group == "methods" and key == "return" else member
                record(category, f"{name}.{key}", left.get(key), right.get(key))
    return changes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["generate", "check", "report"])
    args = parser.parse_args()
    current = snapshot()
    if args.mode == "report":
        baseline = json.loads(BASELINE.read_text())
        print(
            json.dumps(
                {
                    "pinned": baseline["sdk"],
                    "candidate": current["sdk"],
                    "changes": compare(baseline, current),
                },
                indent=2,
            )
        )
        return
    project = tomllib.loads((HERE.parent / "pyproject.toml").read_text())["project"]
    if f"databricks-sdk=={current['sdk']}" not in project["dependencies"]:
        raise SystemExit("Use the pinned SDK for baseline checks and generation.")
    data = json.dumps(current, indent=2, sort_keys=True) + "\n"
    if args.mode == "generate":
        BASELINE.write_text(data)
    elif BASELINE.read_text() != data:
        raise SystemExit("SDK baseline differs. Inspect the report before regenerating.")
    else:
        print(f"SDK {current['sdk']} matches the baseline.")


if __name__ == "__main__":
    main()
