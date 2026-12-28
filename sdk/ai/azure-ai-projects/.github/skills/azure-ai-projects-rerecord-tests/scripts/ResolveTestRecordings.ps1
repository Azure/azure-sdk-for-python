# Copyright (c) Microsoft Corporation.
# Licensed under the MIT License.

# Resolves a pytest selection to collected nodes, and maps each node to the assets.json file and recording file
# that the Test Proxy uses for it, and to the environment variables that its preparers require.

[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string[]]$Tests,

    [string]$Keyword,
    [string]$PythonExecutable,
    [string]$PackageRoot
)

$ErrorActionPreference = "Stop"
if ($PackageRoot) {
    $packageRoot = (Get-Item -LiteralPath (Resolve-Path -LiteralPath $PackageRoot).Path).FullName
} else {
    $packageRoot = (Get-Item -LiteralPath (Resolve-Path (Join-Path $PSScriptRoot "..\..\..\..")).Path).FullName
}
if (-not $PythonExecutable) {
    $windowsVenvPython = Join-Path $packageRoot ".venv\Scripts\python.exe"
    $posixVenvPython = Join-Path $packageRoot ".venv\bin\python"
    if (Test-Path -LiteralPath $windowsVenvPython) {
        $PythonExecutable = $windowsVenvPython
    } elseif (Test-Path -LiteralPath $posixVenvPython) {
        $PythonExecutable = $posixVenvPython
    } else {
        $PythonExecutable = "python"
    }
}

$temporaryDirectory = Join-Path ([System.IO.Path]::GetTempPath()) ("resolve-test-recordings-{0}" -f [guid]::NewGuid())
$pluginPath = Join-Path $temporaryDirectory "rerecord_test_collector.py"
$outputPath = Join-Path $temporaryDirectory "test-nodes.json"
$pluginSource = @'
from __future__ import annotations

import ast
import json
import os
from pathlib import Path

# Variables that the test harness reads itself. They are never test inputs.
HARNESS_NAMES = {"AZURE_TEST_RUN_LIVE", "AZURE_SKIP_LIVE_RECORDING", "PYTEST_CURRENT_TEST"}


def _parse(path: Path, cache: dict) -> ast.Module:
    if path not in cache:
        cache[path] = ast.parse(path.read_text(encoding="utf-8-sig"), filename=str(path))
    return cache[path]


def _name(node):
    return node.attr if isinstance(node, ast.Attribute) else getattr(node, "id", None)


def _string_enums(tests_root: Path, cache: dict) -> dict:
    """Map each module-level class with string constant members (such as `EnvVar`) to its member values."""
    enums: dict = {}
    for path in sorted(tests_root.rglob("*.py")):
        if "recordings" in path.relative_to(tests_root).parts:
            continue
        try:
            module = _parse(path, cache)
        except SyntaxError:
            continue
        for node in module.body:
            if not isinstance(node, ast.ClassDef):
                continue
            # A member is either a string constant or `auto()`, which the enum maps to the member name.
            members = {
                statement.targets[0].id: (
                    statement.value.value if isinstance(statement.value, ast.Constant) else statement.targets[0].id
                )
                for statement in node.body
                if isinstance(statement, ast.Assign)
                and len(statement.targets) == 1
                and isinstance(statement.targets[0], ast.Name)
                and (
                    (isinstance(statement.value, ast.Constant) and isinstance(statement.value.value, str))
                    or (isinstance(statement.value, ast.Call) and _name(statement.value.func) == "auto")
                )
            }
            if members:
                enums[node.name] = members
    return enums


def _preparer_definitions(tests_root: Path, cache: dict) -> tuple:
    """Map module-level `EnvironmentVariableLoader` preparers to their keyword names.

    Returns `(preparers, query_preparers, enums)`. `preparers` maps each
    `functools.partial(EnvironmentVariableLoader, ...)`
    name to its keys; a `**` expansion that references a string enum contributes all of that enum's values.
    `query_preparers` names module-level functions that return an `EnvironmentVariableLoader`; their keys are the
    enum members or strings passed at each decorator site.
    """
    enums = _string_enums(tests_root, cache)
    preparers: dict = {}
    query_preparers: set = set()
    for path in sorted(tests_root.rglob("*.py")):
        if "recordings" in path.relative_to(tests_root).parts:
            continue
        try:
            module = _parse(path, cache)
        except SyntaxError:
            continue
        for node in module.body:
            if isinstance(node, ast.FunctionDef) and any(
                isinstance(child, ast.Call) and _name(child.func) == "EnvironmentVariableLoader"
                for statement in node.body
                if isinstance(statement, ast.Return)
                for child in ast.walk(statement)
            ):
                query_preparers.add(node.name)
                continue
            if not isinstance(node, ast.Assign) or not isinstance(node.value, ast.Call):
                continue
            call = node.value
            if _name(call.func) != "partial" or not call.args:
                continue
            if _name(call.args[0]) != "EnvironmentVariableLoader":
                continue
            keys = {keyword.arg for keyword in call.keywords if keyword.arg}
            for keyword in call.keywords:
                if keyword.arg is None:
                    for child in ast.walk(keyword.value):
                        if isinstance(child, ast.Name) and child.id in enums:
                            keys |= set(enums[child.id].values())
            for target in node.targets:
                if isinstance(target, ast.Name):
                    preparers[target.id] = sorted(keys)
    return preparers, query_preparers, enums


def _query_preparer_keys(decorator, enums: dict) -> list:
    keys = set()
    for argument in decorator.args:
        if isinstance(argument, ast.Constant) and isinstance(argument.value, str):
            keys.add(argument.value)
        elif isinstance(argument, ast.Attribute) and _name(argument.value) in enums:
            keys.add(enums[_name(argument.value)].get(argument.attr, argument.attr))
        elif isinstance(argument, ast.Starred) and _name(argument.value) in enums:
            # `*EnvVar` passes every member of the enum.
            keys |= set(enums[_name(argument.value)].values())
    return sorted(keys)


def _env_var_keys(test_base_path: Path, cache: dict, enums: dict) -> list:
    """Return the variable names keyed in the `envVars` dict, which the package conftest accepts as options."""
    if not test_base_path.is_file():
        return []
    keys = set()
    for node in _parse(test_base_path, cache).body:
        targets = node.targets if isinstance(node, ast.Assign) else [node.target] if isinstance(node, ast.AnnAssign) else []
        if not any(_name(target) == "envVars" for target in targets) or not isinstance(node.value, ast.Dict):
            continue
        for key in node.value.keys:
            if isinstance(key, ast.Attribute) and _name(key.value) in enums:
                keys.add(enums[_name(key.value)].get(key.attr, key.attr))
            elif isinstance(key, ast.Constant) and isinstance(key.value, str):
                keys.add(key.value)
    return sorted(keys)


def _kwargs_keys(function) -> set:
    """Collect the literal keys that a function reads from `kwargs`."""
    keys = set()
    for node in ast.walk(function):
        if isinstance(node, ast.Subscript) and isinstance(node.value, ast.Name) and node.value.id == "kwargs":
            if isinstance(node.slice, ast.Constant) and isinstance(node.slice.value, str):
                keys.add(node.slice.value)
        elif (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr in ("get", "pop")
            and isinstance(node.func.value, ast.Name)
            and node.func.value.id == "kwargs"
            and node.args
            and isinstance(node.args[0], ast.Constant)
            and isinstance(node.args[0].value, str)
        ):
            keys.add(node.args[0].value)
    return keys


def _self_calls(function, forwarding_only: bool) -> set:
    """Collect the `self` methods that a function calls, optionally only those called with `**kwargs`."""
    names = set()
    for node in ast.walk(function):
        if not isinstance(node, ast.Call):
            continue
        target = node.func
        if not (isinstance(target, ast.Attribute) and isinstance(target.value, ast.Name)):
            continue
        if target.value.id not in ("self", "cls"):
            continue
        forwards = any(
            keyword.arg is None and isinstance(keyword.value, ast.Name) and keyword.value.id == "kwargs"
            for keyword in node.keywords
        )
        if forwards or not forwarding_only:
            names.add(target.attr)
    return names


def _method_usage(tests_root: Path, cache: dict) -> dict:
    """Map each method defined in a test class to what it reads, and to the methods it calls."""
    methods: dict = {}
    for path in sorted(tests_root.rglob("*.py")):
        if "recordings" in path.relative_to(tests_root).parts:
            continue
        try:
            module = _parse(path, cache)
        except SyntaxError:
            continue
        for node in module.body:
            if isinstance(node, ast.ClassDef):
                for member in node.body:
                    if isinstance(member, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        usage = methods.setdefault(
                            member.name, {"keys": set(), "forwards": set(), "calls": set(), "environment": set()}
                        )
                        usage["keys"].update(_kwargs_keys(member))
                        usage["forwards"].update(_self_calls(member, forwarding_only=True))
                        usage["calls"].update(_self_calls(member, forwarding_only=False))
                        usage["environment"].update(_environment_reads(member)[0])
    return methods


def _closure(function, methods: dict, own: set, edges: str, attribute: str) -> set:
    """Union a function's own values with those of the methods it reaches through the given call edges."""
    values = set(own)
    pending = list(_self_calls(function, forwarding_only=edges == "forwards"))
    visited = set()
    while pending:
        name = pending.pop()
        if name in visited or name not in methods:
            continue
        visited.add(name)
        values |= methods[name][attribute]
        pending.extend(methods[name][edges])
    return values


def _find_definitions(module: ast.Module, class_name, function_name: str) -> list:
    """Return the class (if any) and function definitions that decorate a collected test."""
    scope = module.body
    found = []
    if class_name:
        classes = [node for node in module.body if isinstance(node, ast.ClassDef) and node.name == class_name]
        if not classes:
            return found
        found.append(classes[0])
        scope = classes[0].body
    for node in scope:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == function_name:
            found.append(node)
            break
    return found


def _environment_reads(scope) -> tuple:
    """Collect environment variable names read with literal names: required (`os.environ[...]`) and optional."""
    required, optional = set(), set()
    for node in ast.walk(scope):
        if isinstance(node, ast.Subscript):
            value = node.value
            if isinstance(value, ast.Attribute) and value.attr == "environ":
                key = node.slice
                if isinstance(key, ast.Constant) and isinstance(key.value, str) and isinstance(node.ctx, ast.Load):
                    required.add(key.value)
        elif isinstance(node, ast.Call) and node.args:
            function = node.func
            is_get = (
                isinstance(function, ast.Attribute)
                and function.attr == "get"
                and isinstance(function.value, ast.Attribute)
                and function.value.attr == "environ"
            )
            is_getenv = (isinstance(function, ast.Attribute) and function.attr == "getenv") or (
                isinstance(function, ast.Name) and function.id == "getenv"
            )
            key = node.args[0]
            if (is_get or is_getenv) and isinstance(key, ast.Constant) and isinstance(key.value, str):
                optional.add(key.value)
    return required - HARNESS_NAMES, optional - required - HARNESS_NAMES


def _repository_root(start: Path) -> Path:
    for candidate in (start, *start.parents):
        if (candidate / ".git").exists():
            return candidate
    raise RuntimeError(f"No git repository contains {start}")


def _test_id(repository_root: Path, test_path: Path, suffix: str) -> str:
    """Mirror devtools_testutils.helpers.get_test_id, which names the recording file."""
    components = list(test_path.relative_to(repository_root).parts)
    if "sdk" in components:
        components = components[len(components) - 1 - components[::-1].index("sdk") :]
    for index, component in enumerate(components):
        if component.startswith("test"):
            components.insert(index + 1, "recordings")
            break
    components[-1] = components[-1] + "".join(suffix.split("::"))
    return "/".join(components)


def _assets_json(repository_root: Path, test_id: str):
    """Mirror devtools_testutils.proxy_testcase.get_recording_assets."""
    current = (repository_root / test_id).parent
    while current != current.parent:
        if (current / "assets.json").is_file():
            return current / "assets.json"
        if (current / ".git").exists():
            return None
        current = current.parent
    return None


def pytest_collection_finish(session):
    package_root = Path(os.environ["AZURE_AI_PROJECTS_RERECORD_PACKAGE_ROOT"]).resolve()
    repository_root = _repository_root(package_root)
    cache: dict = {}
    preparers, query_preparers, enums = _preparer_definitions(package_root / "tests", cache)
    method_usage = _method_usage(package_root / "tests", cache)
    env_var_keys = _env_var_keys(package_root / "tests" / "test_base.py", cache, enums)
    # The package conftest fills every `envVars` key that is not passed, with its sanitized default.
    defaulted_keys = set(env_var_keys)
    assets_prefixes: dict = {}
    nodes = []
    for item in session.items:
        test_path = Path(str(item.path)).resolve()
        suffix = item.nodeid.split("::", 1)[1] if "::" in item.nodeid else ""
        relative_test_path = test_path.relative_to(package_root).as_posix()
        class_name = item.cls.__name__ if getattr(item, "cls", None) else None
        function_name = getattr(item, "originalname", None) or item.name.split("[", 1)[0]
        module = _parse(test_path, cache)

        definitions = _find_definitions(module, class_name, function_name)
        used_preparers = []
        preparer_keys = set()
        for definition in definitions:
            for decorator in getattr(definition, "decorator_list", []):
                target = decorator.func if isinstance(decorator, ast.Call) else decorator
                name = _name(target)
                if name in preparers:
                    used_preparers.append(name)
                    preparer_keys |= set(preparers[name])
                elif name in query_preparers and isinstance(decorator, ast.Call):
                    used_preparers.append(name)
                    preparer_keys |= set(_query_preparer_keys(decorator, enums))
        used_keys = set()
        direct_required = set()
        for definition in definitions:
            if isinstance(definition, (ast.FunctionDef, ast.AsyncFunctionDef)):
                used_keys |= _closure(definition, method_usage, _kwargs_keys(definition), "forwards", "keys")
                direct_required |= _closure(
                    definition, method_usage, _environment_reads(definition)[0], "calls", "environment"
                )
        # A live run needs every key that the test reads, and every key that no harness default fills.
        required = {key.upper() for key in preparer_keys & used_keys}
        required |= {key.upper() for key in preparer_keys - defaulted_keys}
        required |= direct_required
        # Optional names are passed when .env sets them, so a module-wide scan is safe.
        optional = ({key.upper() for key in preparer_keys} | set().union(*_environment_reads(module))) - required

        test_id = _test_id(repository_root, test_path, "::" + suffix if suffix else "")
        assets_path = _assets_json(repository_root, test_id)
        recording_path = None
        assets_relative = None
        if assets_path is not None:
            if assets_path not in assets_prefixes:
                assets = json.loads(assets_path.read_text(encoding="utf-8-sig"))
                assets_prefixes[assets_path] = assets.get("AssetsRepoPrefixPath") or ""
            prefix = assets_prefixes[assets_path]
            recording_path = f"{prefix}/{test_id}.json" if prefix else f"{test_id}.json"
            assets_relative = assets_path.relative_to(repository_root).as_posix()

        nodes.append(
            {
                "NodeId": f"{relative_test_path}::{suffix}" if suffix else relative_test_path,
                "TestFile": relative_test_path,
                "AssetsJson": assets_relative,
                "RecordingPath": recording_path,
                "Preparers": sorted(set(used_preparers)),
                "RequiredNames": sorted(required),
                "OptionalNames": sorted(optional),
            }
        )

    Path(os.environ["AZURE_AI_PROJECTS_RERECORD_OUTPUT"]).write_text(
        json.dumps(
            {
                "RepositoryRoot": str(repository_root),
                "EnvVarKeys": env_var_keys,
                "Nodes": nodes,
            }
        ),
        encoding="utf-8",
    )
'@

New-Item -ItemType Directory -Path $temporaryDirectory | Out-Null
[System.IO.File]::WriteAllText($pluginPath, $pluginSource, [System.Text.UTF8Encoding]::new($false))

$oldPythonPath = $env:PYTHONPATH
$oldPackageRoot = $env:AZURE_AI_PROJECTS_RERECORD_PACKAGE_ROOT
$oldOutputPath = $env:AZURE_AI_PROJECTS_RERECORD_OUTPUT
try {
    $env:PYTHONPATH = if ($oldPythonPath) { "$temporaryDirectory$([System.IO.Path]::PathSeparator)$oldPythonPath" } else { $temporaryDirectory }
    $env:AZURE_AI_PROJECTS_RERECORD_PACKAGE_ROOT = $packageRoot
    $env:AZURE_AI_PROJECTS_RERECORD_OUTPUT = $outputPath
    $selection = @($Tests)
    if ($Keyword) {
        $selection += @("-k", $Keyword)
    }
    Push-Location $packageRoot
    try {
        # The playback flags make the package conftest ignore .env, so collection never loads live values.
        $collectionOutput = @(
            & $PythonExecutable -m pytest --collect-only -q -p no:cacheprovider -p rerecord_test_collector @selection `
                --azure_test_run_live=false --azure_skip_live_recording=true 2>&1
        )
        # pytest exits with 5 when nothing is collected; the check below reports that case.
        if ($LASTEXITCODE -ne 0 -and $LASTEXITCODE -ne 5) {
            throw "pytest collection failed:`n$($collectionOutput -join [Environment]::NewLine)"
        }
    } finally {
        Pop-Location
    }
    $resolution = Get-Content -LiteralPath $outputPath -Raw | ConvertFrom-Json
} finally {
    $env:PYTHONPATH = $oldPythonPath
    $env:AZURE_AI_PROJECTS_RERECORD_PACKAGE_ROOT = $oldPackageRoot
    $env:AZURE_AI_PROJECTS_RERECORD_OUTPUT = $oldOutputPath
    Remove-Item -LiteralPath $temporaryDirectory -Recurse -Force -ErrorAction SilentlyContinue
}

if (@($resolution.Nodes).Count -eq 0) {
    $selectionText = $Tests -join " "
    if ($Keyword) {
        $selectionText += " -k '$Keyword'"
    }
    throw "The selection collected no tests: $selectionText"
}
$resolution
