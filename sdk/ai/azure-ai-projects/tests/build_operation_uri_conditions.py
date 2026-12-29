"""Build the ``client path -> uriRegex`` table in operation_uri_conditions.py from the generated
azure-ai-projects operations.

PostEmitter.ps1 regenerates the table after each emit. To regenerate it by hand
(test_sanitizer_conditions.py fails when the table is stale):
    python tests/build_operation_uri_conditions.py tests/operation_uri_conditions.py
    python -m black -l 120 tests/operation_uri_conditions.py

Sources:
  azure/ai/projects/_client.py                 client attribute -> operations class
  azure/ai/projects/operations/_operations.py  request builders (method + route), generated classes
  azure/ai/projects/operations/_patch*.py      hand-written subclasses that override/add public methods

A public method's routes are the request builders it reaches by following ``self.<m>(...)`` and
``super().<m>(...)`` calls through the patch class and then the generated class.
"""

import ast
import re
import sys
from pathlib import Path

PKG = Path(__file__).resolve().parent.parent / "azure" / "ai" / "projects"
OPS = PKG / "operations"


def _parse(path: Path) -> ast.Module:
    return ast.parse(path.read_text(encoding="utf-8"))


def _attribute_classes(func) -> dict:
    """Collect ``self.<attr> = <Class>Operations(...)`` assignments."""
    found = {}
    for node in ast.walk(func):
        if (
            isinstance(node, ast.Assign)
            and isinstance(node.value, ast.Call)
            and isinstance(node.value.func, ast.Name)
            and node.value.func.id.endswith("Operations")
        ):
            for target in node.targets:
                if (
                    isinstance(target, ast.Attribute)
                    and isinstance(target.value, ast.Name)
                    and target.value.id == "self"
                ):
                    found[target.attr] = node.value.func.id
    return found


def _builder_route(func: ast.FunctionDef):
    url = method = None
    for node in ast.walk(func):
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "_url" for t in node.targets):
            if isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
                url = node.value.value
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "HttpRequest":
            for kw in node.keywords:
                if kw.arg == "method" and isinstance(kw.value, ast.Constant):
                    method = kw.value.value
    return method, url


def route_actions(route: str, routes) -> list:
    """Custom-method suffixes of sibling routes, such as ``disable`` for ``/agents/{agent_name}``
    when ``/agents/{agent_name}:disable`` exists. Parameter names are ignored."""
    shape = re.sub(r"\{[^}]+\}", "{}", route)
    found = set()
    for other in routes:
        m = re.fullmatch(r"(.*):([A-Za-z_]+)", re.sub(r"\{[^}]+\}", "{}", other))
        if m and m.group(1) == shape:
            found.add(m.group(2))
    return sorted(found)


def route_to_regex(route: str, actions=()) -> str:
    """``/models/{name}/versions`` -> Test Proxy ``uriRegex``.

    Path parameters match one segment and may contain ``:`` (``twilio:%2B12025550100``). A final
    parameter stops before a known ``:action`` suffix, so ``/agents/{agent_name}`` does not also
    match ``/agents/{agent_name}:disable``. The trailing anchor stops ``/agents/{name}`` from also
    matching ``/agents/{name}/versions``. The start is unanchored because the proxy matches the
    full request URI, which begins with the project endpoint.
    """
    parts = [p for p in re.split(r"(\{[^}]+\})", route) if p]
    final = r"[^/?]+"
    if actions:
        final = rf"(?:[^/?:]|:(?!(?:{'|'.join(actions)})(?:\?|$)))+"
    body = "".join(
        (final if i == len(parts) - 1 else "[^/?]+") if p.startswith("{") else re.escape(p) for i, p in enumerate(parts)
    )
    return body + r"(?:\?|$)"


class Cls:
    def __init__(self, node: ast.ClassDef, base: "str | None", origin: str):
        self.name = node.name
        self.base = base
        self.origin = origin
        self.methods = {}
        self.nested = {}
        for item in node.body:
            if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if any(isinstance(d, ast.Name) and d.id == "overload" for d in item.decorator_list):
                    continue
                if item.name == "__init__":
                    self.nested.update(_attribute_classes(item))
                self.methods[item.name] = item


def load_classes():
    """Return (generated classes, patch classes keyed by public name, builders)."""
    builders, generated = {}, {}
    for node in _parse(OPS / "_operations.py").body:
        if isinstance(node, ast.FunctionDef) and node.name.startswith("build_") and node.name.endswith("_request"):
            builders[node.name] = _builder_route(node)
        elif isinstance(node, ast.ClassDef) and node.name.endswith("Operations"):
            generated[node.name] = Cls(node, None, "_operations.py")

    patched = {}
    for path in sorted(OPS.glob("_patch*.py")):
        tree = _parse(path)
        aliases = {}
        for node in tree.body:
            if isinstance(node, ast.ImportFrom) and node.module and node.module.endswith("_operations"):
                for alias in node.names:
                    aliases[alias.asname or alias.name] = alias.name
        for node in tree.body:
            if isinstance(node, ast.ClassDef) and node.bases and isinstance(node.bases[0], ast.Name):
                base = node.bases[0].id
                base = f"gen:{aliases[base]}" if base in aliases else base
                patched[node.name] = Cls(node, base, path.name)
    return generated, patched, builders


def build():
    generated, patched, builders = load_classes()
    routes = {route for _, route in builders.values() if route}

    def to_regex(route: str) -> str:
        return route_to_regex(route, route_actions(route, routes))

    def chain(public_name: str):
        """Most-derived first: patch class(es), then the generated class."""
        out, name = [], public_name
        while name in patched and patched[name] not in out:
            cls = patched[name]
            out.append(cls)
            if cls.base and cls.base.startswith("gen:"):
                name = cls.base[4:]
                break
            name = cls.base
        if name in generated:
            out.append(generated[name])
        return out

    def builders_for(classes, start: int, method: str, seen: set) -> set:
        for i in range(start, len(classes)):
            func = classes[i].methods.get(method)
            if func is None:
                continue
            key = (id(classes[i]), method)
            if key in seen:
                return set()
            seen.add(key)
            found = set()
            for n in ast.walk(func):
                if not isinstance(n, ast.Call):
                    continue
                f = n.func
                if isinstance(f, ast.Name) and f.id in builders:
                    found.add(f.id)
                elif isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) and f.value.id == "self":
                    found |= builders_for(classes, 0, f.attr, seen)
                elif (
                    isinstance(f, ast.Attribute)
                    and isinstance(f.value, ast.Call)
                    and isinstance(f.value.func, ast.Name)
                    and f.value.func.id == "super"
                ):
                    found |= builders_for(classes, i + 1, f.attr, seen)
            return found
        return set()

    root_attrs = {}
    for node in ast.walk(_parse(PKG / "_client.py")):
        if isinstance(node, ast.FunctionDef) and node.name == "__init__":
            root_attrs.update(_attribute_classes(node))

    table, multi, no_route, reached = {}, {}, {}, set()

    def walk(prefix: str, public_class: str):
        classes = chain(public_class)
        if not classes:
            no_route[prefix] = f"class {public_class} not found"
            return
        public = sorted({m for c in classes for m in c.methods if not m.startswith("_")})
        for name in public:
            key = f"{prefix}.{name}"
            found = builders_for(classes, 0, name, set())
            reached.update(found)
            origin = next(c.origin for c in classes if name in c.methods)
            if not found:
                no_route[key] = origin
            elif len(found) == 1:
                b = found.pop()
                http_method, route = builders[b]
                table[key] = {
                    "method": http_method,
                    "route": route,
                    "uriRegex": to_regex(route),
                    "origin": origin,
                }
            else:
                requests = sorted({builders[b] for b in found}, key=lambda r: (r[1], r[0]))
                multi[key] = [f"{m} {r}" for m, r in requests]
                regexes = list(dict.fromkeys(to_regex(r) for _, r in requests))
                table[key] = {
                    "method": "+".join(dict.fromkeys(m for m, _ in requests)),
                    "route": " + ".join(dict.fromkeys(r for _, r in requests)),
                    "uriRegex": "|".join(f"(?:{r})" for r in regexes),
                    "origin": origin,
                }
        nested = {}
        for c in reversed(classes):
            nested.update(c.nested)
        for attr, cls in nested.items():
            walk(f"{prefix}.{attr}", cls)

    for attr, cls in root_attrs.items():
        walk(attr, cls)

    return dict(sorted(table.items())), multi, no_route, sorted(set(builders) - reached)


def render(table: dict, multi: dict) -> str:
    by_regex = {}
    for key, entry in table.items():
        by_regex.setdefault(entry["uriRegex"], []).append(f"{entry['method']} {key}")
    lines = [
        "# ------------------------------------",
        "# Copyright (c) Microsoft Corporation.",
        "# Licensed under the MIT License.",
        "# ------------------------------------",
        "# pylint: disable=line-too-long",
        "# Generated by build_operation_uri_conditions.py from the generated azure-ai-projects",
        "# operations (_client.py, operations/_operations.py, operations/_patch*.py). Do not edit;",
        "# regenerate after emitting the SDK. Add hand-written keys to operation_uri_conditions_patch.py.",
        "#",
        "# Keys are client attribute paths (project_client.<key>). Values are Test Proxy sanitizer",
        "# conditions. The proxy matches only the request URI, not the HTTP method, so entries that",
        "# list 'same URI as' cannot be told apart by a condition. Methods that send several requests",
        "# match the URIs of all of them.",
        "",
        "OPERATION_URI_CONDITIONS = {",
    ]
    for key, entry in table.items():
        shared = [k for k in by_regex[entry["uriRegex"]] if not k.endswith(" " + key)]
        note = f"    # {entry['method']} {entry['route']}"
        if entry["origin"] != "_operations.py":
            note += f"  [{entry['origin']}]"
        if shared:
            note += "; same URI as: " + ", ".join(shared)
        lines.append(note)
        lines.append(f"    \"{key}\": {{\"uriRegex\": r\"{entry['uriRegex']}\"}},")
    lines.append("}")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    table, multi, no_route, unreached = build()
    text = render(table, multi)
    if len(sys.argv) > 1:
        out = Path(sys.argv[1])
        out.write_text(text, encoding="utf-8")
    print(f"single-route entries: {len(table)}")
    print(f"multi-request methods: {len(multi)}")
    for k, v in multi.items():
        print(f"   {k}: {v}")
    print(f"public methods with no generated route: {len(no_route)}")
    for k, v in sorted(no_route.items()):
        print(f"   {k}  [{v}]")
    print(f"builders not reached from a public method: {len(unreached)}")
    for u in unreached:
        print("  ", u)
