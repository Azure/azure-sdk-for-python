#
# To emit from TypeSpec, run this in the current folder: 
#
#  tsp-client update --debug  ==> to use the commit mentioned in the local tsp-location.yaml to generate
#  tsp-client update --debug --save-inputs"  ==> To save the local folder TempTypeSpecFiles
#  tsp-client update --debug --local-spec-repo <path>" ==> to use your local TypeSpec folder. Path is like:
#       D:\src\azure-rest-api-specs\specification\ai-foundry\data-plane\Foundry\src\sdk-python-js-azure-ai-projects
#
# Then run this script to "fix" the emitted code:
#  powershell -ExecutionPolicy Bypass -File PostEmitter.ps1
#

# Revert emitted pyprojects.toml, since it overrides the following changes:
# - We added "Programming Language :: Python :: 3.14". The emitter removes it.
# - The emitter uses lower case "i" in "Ai". I want to keep it upper case in the description field: "Microsoft Corporation Azure AI Projects Client Library for Python".
# - We want a vanity link for the "repository" value, deep linking to the SDK folder (not root of repo): https://aka.ms/azsdk/azure-ai-projects-v2/python/code
# See GitHub issue: https://github.com/microsoft/typespec/issues/10311
git restore pyproject.toml

# Revert emitted MANIFEST.in, since it overrides changes I need to get the dist package (*.tar.gz) with required files.
# I would like to keep these two lines, since I have test and sample data files I need:
#   recursive-include tests *
#   recursive-include samples *
# But the emitter keeps changing it back to only include *.py and *.md files:
#   recursive-include tests *.py
#   recursive-include samples *.py *.md
git restore MANIFEST.in

# Fix the client's base URL template. azure-rest-api-specs#48043 renamed the server variable to
# project_endpoint and kept the client parameter name "endpoint" with @clientName. The emitter
# (@typespec/http-client-python 0.40.1) still writes the base URL with the server variable name,
# _endpoint = "{project_endpoint}", while every operation formats the URL with the "endpoint" key.
# PipelineClient.format_url then leaves {project_endpoint} unfilled, and every request fails.
# Remove this workaround once the emitter writes client parameter names into the base URL template.
$files = 'azure\ai\projects\_client.py', 'azure\ai\projects\aio\_client.py'
foreach ($f in $files) {
    $c = Get-Content $f -Raw -ErrorAction Stop
    $c = $c.Replace('_endpoint = "{project_endpoint}"', '_endpoint = "{endpoint}"')
    if (-not $c.Contains('_endpoint = "{endpoint}"')) {
        throw "Unexpected base URL template in $f. Expected _endpoint = ""{endpoint}"" after this fix."
    }
    Set-Content $f $c -NoNewline -ErrorAction Stop
}

# Force streaming in get_session_log_stream for both sync and async operations.
$files = 'azure\ai\projects\operations\_operations.py', 'azure\ai\projects\aio\operations\_operations.py'
foreach ($f in $files) {
    $lines = Get-Content $f
    $inFunc = $false
    for ($i = 0; $i -lt $lines.Length; $i++) {
        if ($lines[$i] -match '^\s*(async\s+)?def\s+get_session_log_stream\(') {
            $inFunc = $true
            continue
        }
        if ($inFunc -and $lines[$i] -match '^\s*(async\s+)?def\s+\w+\(') {
            $inFunc = $false
        }
        if ($inFunc -and $lines[$i] -match 'kwargs\.pop\(.+stream.+False\)') {
            $indent = ([regex]::Match($lines[$i], '^\s*')).Value
            $lines[$i] = $indent + '_stream = True'
        }
    }
    Set-Content $f $lines
}

# Fix Sphinx docutils warnings in class SessionLogEvent: the generated docstring wraps two long
# ``data:`` JSON lines mid-string inside a ``.. code-block::`` section. The wrapped continuation
# lines have wrong indentation (4 spaces instead of 7), causing "unexpected unindent" warnings.
# Join each broken pair back into one line.
$f = 'azure\ai\projects\models\_models.py'
$c = Get-Content $f -Raw
$c = $c -replace '(Starting server)\r?\n[ \t]+(on port 18080)', '$1 $2'
$c = $c -replace '(Successfully)\r?\n[ \t]+(connected to container\"})\.?', '$1 $2'
Set-Content $f $c -NoNewline
$lines = Get-Content $f
$out = @()
foreach ($line in $lines) {
    if ($line -match '^\s*on port 18080' -and $line -notmatch 'data:') { continue }
    if ($line -match '^\s*connected to container' -and $line -notmatch 'data:') { continue }
    if ($line -match '^\s*data: .*2026-03-10T09:33:17.121Z') {
        $out += ('       ' + $line.TrimStart())
        continue
    }
    if ($line -match '^\s*data: .*2026-03-10T09:34:52.714Z') {
        $out += ('       ' + $line.TrimStart())
        continue
    }
    $out += $line
}
Set-Content $f $out

# Normalize generated reStructuredText bullet lists in model and enum docstrings.
# Join incorrectly indented continuations, then reflow long bullets with valid continuation indentation.
$files = 'azure\ai\projects\models\_models.py', 'azure\ai\projects\models\_enums.py'
foreach ($f in $files) {
    $lines = Get-Content $f
    $out = @()
    $inDocstring = $false
    $inBulletList = $false
    for ($i = 0; $i -lt $lines.Length; $i++) {
        $line = $lines[$i]
        $trimmed = $line.TrimStart()
        $quoteCount = ([regex]::Matches($line, '"""')).Count
        $isClosingQuote = $trimmed -eq '"""'
        $isContinuation = $trimmed -match '^[a-z0-9`(]'
        if ($inDocstring -and $inBulletList -and $isContinuation -and $line -match '^\s{4}\S') {
            while ($out.Count -gt 0 -and -not $out[-1].Trim()) { $out = $out[0..($out.Count - 2)] }
            if ($out.Count -gt 0) {
                $out[-1] = $out[-1].TrimEnd() + ' ' + $trimmed
                continue
            }
        }
        if ($inDocstring -and $inBulletList -and $trimmed -match '^\:') {
            if ($out.Count -gt 0 -and $out[-1].Trim()) { $out += '' }
            $inBulletList = $false
        }
        $out += $line
        if ($trimmed -match '^\*\s') { $inBulletList = $true }
        if ($quoteCount % 2 -eq 1 -and -not $isClosingQuote) { $inDocstring = -not $inDocstring }
        if ($isClosingQuote) { $inDocstring = $false; $inBulletList = $false }
    }
    $wrapped = @()
    foreach ($line in $out) {
        if ($line.Length -le 120 -or $line -notmatch '^(\s*)\*\s+(.+)$') {
            $wrapped += $line
            continue
        }

        $firstPrefix = $Matches[1] + '* '
        $continuationPrefix = $Matches[1] + '  '
        $prefix = $firstPrefix
        $currentLine = $prefix
        foreach ($word in $Matches[2] -split '\s+') {
            if ($currentLine.Length -gt $prefix.Length -and $currentLine.Length + 1 + $word.Length -gt 120) {
                $wrapped += $currentLine
                $prefix = $continuationPrefix
                $currentLine = $prefix + $word
            }
            else {
                $separator = if ($currentLine.Length -eq $prefix.Length) { '' } else { ' ' }
                $currentLine += $separator + $word
            }
        }
        $wrapped += $currentLine
    }
    Set-Content $f $wrapped
}

# Fix Sphinx docutils warnings in get_session_log_stream docstrings (sync + async).
# The pinned TypeSpec docs have correct indentation; the producing emitter version is unverified.
# Follow up by reporting the wrapping to microsoft/typespec with the tsp-location.yaml inputs.
# Remove this workaround when the emitter preserves bullet continuations and SSE data lines.
function Repair-SessionLogDocstring {
    param([string]$Content)

    $pattern = '(?ms)^    (?:async )?def get_session_log_stream\(.*?^        """.*?^        """'
    [regex]::Replace($Content, $pattern, {
        param($docstring)

        $newLine = if ($docstring.Value.Contains("`r`n")) { "`r`n" } else { "`n" }
        $out = [System.Collections.Generic.List[string]]::new()
        $bulletIndent = $null
        $dataIndent = $null
        foreach ($line in [regex]::Split($docstring.Value, '\r?\n')) {
            $trimmed = $line.TrimStart()
            $indent = $line.Length - $trimmed.Length
            if (-not $trimmed -or $trimmed -match '^(?:\*\s|\.\.\s|:\w|"""|event:|data:)') {
                $bulletIndent = $null
                $dataIndent = $null
            }
            if ($null -ne $dataIndent -and $indent -lt $dataIndent) {
                $out[$out.Count - 1] += ' ' + $trimmed
                continue
            }
            $dataIndent = if ($trimmed.StartsWith('data: ')) { $indent } else { $null }
            if ($trimmed -match '^\*\s') {
                $bulletIndent = $indent
            }
            elseif ($null -ne $bulletIndent -and $indent -lt $bulletIndent + 2) {
                $line = (' ' * ($bulletIndent + 2)) + $trimmed
            }
            $out.Add($line)
        }
        $out -join $newLine
    })
}

$files = 'azure\ai\projects\operations\_operations.py', 'azure\ai\projects\aio\operations\_operations.py'
foreach ($f in $files) {
    $c = Get-Content $f -Raw
    $c = Repair-SessionLogDocstring -Content $c
    Set-Content $f $c -NoNewline
}

# Remove invalid single overload stubs for BetaAgentsOperations.generate/create_from_prompt.
$files = 'azure\ai\projects\operations\_operations.py', 'azure\ai\projects\aio\operations\_operations.py'
foreach ($f in $files) {
    $c = Get-Content $f -Raw
    $c = $c -replace '(?ms)\r?\n    @overload\r?\n    (?:async )?def (?:generate|create_from_prompt)\(\r?\n        self, body: _models\.GenerateVoiceAgentRequest, \*, content_type: str = "application/json", \*\*kwargs: Any\r?\n    \) -> _models\.AgentDetails:\r?\n        """Generate an agent\..*?        """\r?\n\r?\n(?=    @distributed_trace)', "`r`n"
    $c = $c -replace '(?ms)\r?\n    @overload\r?\n    async def (?:generate|create_from_prompt)\(\r?\n        self, body: _models\.GenerateVoiceAgentRequest, \*, content_type: str = "application/json", \*\*kwargs: Any\r?\n    \) -> _models\.AgentDetails:\r?\n        """Generate an agent\..*?        """\r?\n\r?\n(?=    @distributed_trace_async)', "`r`n"
    Set-Content $f $c -NoNewline
}

# Remove malformed overloads where the emitter assigns a body List type to the ETag parameter.
# If only one overload remains for that method, remove that stub too because @overload requires
# at least two declarations. The concrete implementation remains available.
$files = 'azure\ai\projects\operations\_operations.py', 'azure\ai\projects\aio\operations\_operations.py'
foreach ($f in $files) {
    $lines = Get-Content $f
    $out = @()
    for ($i = 0; $i -lt $lines.Length;) {
        if ($lines[$i] -notmatch '^(\s*)@overload\s*$') {
            $out += $lines[$i]
            $i++
            continue
        }

        $indent = $Matches[1]
        $overloads = @()
        while ($i -lt $lines.Length -and $lines[$i] -match ('^' + [regex]::Escape($indent) + '@overload\s*$')) {
            $end = $i + 1
            while ($end -lt $lines.Length -and $lines[$end] -notmatch ('^' + [regex]::Escape($indent) + '@')) {
                $end++
            }
            $overload = $lines[$i..($end - 1)]
            $overloads += ,@{
                Lines = $overload
                MalformedEtag = [bool]($overload -match '^\s*etag:\s*List\[[^\]]+\]')
            }
            $i = $end
        }

        $validOverloads = @($overloads | Where-Object { -not $_.MalformedEtag })
        $removedMalformedEtag = $validOverloads.Count -ne $overloads.Count
        if (-not $removedMalformedEtag -or $validOverloads.Count -gt 1) {
            foreach ($overload in $validOverloads) {
                $out += $overload.Lines
            }
        }
    }
    Set-Content $f $out
}

# Repair same-module references to the preceding EvalItemContentItem alias.
# The OpenAI schema permits one item or a list; no schema change is needed.
# The producing emitter version is unverified. Report with tsp-location.yaml inputs to
# microsoft/typespec and remove this workaround once unpatched output passes the regression test.
function Repair-EvalItemContentAlias {
    param([string]$Content)

    $Content -replace '(["''])_unions\.EvalItemContentItem\1', 'EvalItemContentItem'
}

$f = 'azure\ai\projects\_unions.py'
$c = Get-Content $f -Raw -ErrorAction Stop
$c = Repair-EvalItemContentAlias -Content $c
Set-Content $f $c -NoNewline -ErrorAction Stop

$pythonExecutable = (Get-Command python -ErrorAction Stop).Source

# Regenerate the operation -> uriRegex table used to scope Test Proxy sanitizers in tests/conftest.py.
& $pythonExecutable tests\build_operation_uri_conditions.py tests\operation_uri_conditions.py
if ($LASTEXITCODE -ne 0) {
    throw "Operation URI condition table generation failed with exit code $LASTEXITCODE."
}
& $pythonExecutable -m black -l 120 --quiet tests\operation_uri_conditions.py
if ($LASTEXITCODE -ne 0) {
    throw "Formatting tests\operation_uri_conditions.py failed with exit code $LASTEXITCODE."
}

# Regenerate API review artifacts and the public method inventory.
& $pythonExecutable -m pip install --no-deps --editable .
if ($LASTEXITCODE -ne 0) {
    throw "Editable package installation failed with exit code $LASTEXITCODE."
}
azpysdk apistub .
$apiStubExitCode = $LASTEXITCODE
.\docs\GeneratePublicMethodsDoc.ps1 -PythonExecutable $pythonExecutable
if ($apiStubExitCode -ne 0) {
    throw "API stub generation failed with exit code $apiStubExitCode."
}
