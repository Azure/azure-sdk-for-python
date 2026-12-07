---
name: azure-ai-projects-emit-from-typespec
license: MIT
metadata:
  version: "1.0.0"
  distribution: local
description: "Emit the azure-ai-projects Python SDK from TypeSpec, apply post-emitter fixes, and create a Pull Request. WHEN: \"emit SDK from TypeSpec\", \"generate azure-ai-projects SDK\", \"update azure-ai-projects from TypeSpec\", \"emit from TypeSpec\", \"regenerate azure-ai-projects\". DO NOT USE FOR: other Azure SDK packages, manual code edits without TypeSpec. INVOKES: PostEmitter.ps1 script, git commands, gh CLI for PR creation."
compatibility:
  requires: "azure-sdk-mcp server, local azure-sdk-for-python clone, git, gh CLI"
---

# Emit azure-ai-projects Python SDK from TypeSpec

This skill guides Copilot through emitting the azure-ai-projects Python SDK from TypeSpec,
applying post-emitter fixes, updating the changelog, installing package from sources and creating a Pull Request.

**Working directory:** `sdk/ai/azure-ai-projects`

---

## Step 1: Preflight checks (required)

Before asking workflow questions, validate prerequisites in this section.

If any required check fails:
- Stop immediately and report the failing check.
- Show the exact install/fix command.
- Do not continue until the user confirms it is fixed.

Run these checks in order:

### 1a. Confirm required commands are available

Run:

```
pwsh --version
git --version
gh --version
python --version
pip --version
node --version
npm --version
tsp-client --version
```

If any command is missing, stop and show the matching install command:
- PowerShell: `winget install --id Microsoft.PowerShell --source winget`
- Git: `winget install --id Git.Git --source winget`
- GitHub CLI: `winget install --id GitHub.cli --source winget`
- Python 3: `winget install --id Python.Python.3 --source winget`
- Node.js LTS (includes npm): `winget install --id OpenJS.NodeJS.LTS --source winget`
- TypeSpec client generator: `npm install -g @azure-tools/typespec-client-generator-cli`

### 1b. Confirm working directory

Run:

```
git rev-parse --show-toplevel
git rev-parse --show-prefix
```

Expected:
- `git rev-parse --show-prefix` returns exactly `sdk/ai/azure-ai-projects/`

If not, stop and ask the user to switch to the `sdk/ai/azure-ai-projects` folder.

### 1c. Confirm Python version is supported

Run:

```
python -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 9) else 1)"
```

If this fails, stop and ask the user to install or activate Python 3.9+.

### 1d. Confirm GitHub CLI authentication

Run:

```
gh auth status
```

If not authenticated, stop and ask the user to run:

```
gh auth login
```

### 1e. Confirm Git identity is configured

Run:

```
git config user.name
git config user.email
```

If either value is empty, stop and ask the user to run:

```
git config user.name "<your-name>"
git config user.email "<your-email>"
```

### 1f. Confirm repository is clean

Run:

```
git status --porcelain
```

If output is not empty, stop and ask the user to commit/stash/discard local changes before continuing.

### 1g. Install development dependencies

Run:

```
python -m pip install -r dev_requirements.txt
```

If this command fails, stop and report the error to the user.

Important:
- Azure CLI (`az`) is not required for this skill workflow and must not be checked in preflight.
- Do not proceed to Step 2 until all required preflight checks pass.

---

## Step 2: Gather information from the user

Ask the user the following questions **one at a time**, waiting for each answer before proceeding.

### 2a. Topic branch name

Ask the user to choose **one** of the following two options for the target topic branch:

1. **Create a new topic branch (with default branch name)**  – Create a new topic branch for the emitted changes. If selected, this default branch name will be used "<github-userid>/<emit-from-typespec-DD-MM-HH-MM>", where `github-userid` is the user's personal GitHub ID (not the Microsoft Enterprise Managed User (EMU) account!) and `DD-MM-HHMM` is the current date-time using date, month, hour and minute. For example, if the GitHub ID is "dargilco" and the current date and time is May 1st, 2026 at 8:13am, the default branch name would be `dargilco/emit-from-typespec-01-05-0813`. This should be the default option, and the default branch name should be displayed. If you press enter without typing anything, this option will be selected.

2. **Create a new topic branch (branch name given by user)** - Ask the user for the branch name. Mention that a common format is "<github-userid>/<work-title>". If the user enters a branch name `feature/azure-ai-projects/vnext` then stop and report that they cannot emit directly to the current feature branch.

3. **Emit to current branch** – Emit directly to the current branch without creating a new topic branch. This is not common, but may be necessary if the user is re-running this workflow because of a previous failure, where the topic branch was already created. If the current branch is named `feature/azure-ai-projects/vnext` then stop and report that they cannot emit directly to the current feature branch.

### 2b. TypeSpec source

Ask the user to choose **one** of the following three options for the TypeSpec source:

1. **Latest commit on `feature/foundry-release`** – Automatically find the latest commit to the `feature/foundry-release` branch in [Azure/azure-rest-api-specs](https://github.com/Azure/azure-rest-api-specs) that touched files under `specification/ai-foundry/data-plane/Foundry`, and use that commit hash. This should be the default option. If you press enter without typing anything, this option will be selected.

2. **Local TypeSpec folder** – Emit from a local clone of the [azure-rest-api-specs](https://github.com/Azure/azure-rest-api-specs) repository. If selected, ask for the **full folder path** to the TypeSpec project. This is the folder ending with `\specification\ai-foundry\data-plane\Foundry\src\sdk-python-js-azure-ai-projects`. If it does not end with that string, stop and report the error to the user. Do not continue.

3. **TypeSpec commit hash** – Emit from a specific commit in the [azure-rest-api-specs](https://github.com/Azure/azure-rest-api-specs) repository. If selected, ask for the **full commit SHA** (40 characters).

---

## Step 3: Record the current branch

Before creating the topic branch, record the name of the **current Git branch**. This is the branch that the topic branch will be created from, and the branch the PR will target.

```
git branch --show-current
```

Save this as `BASE_BRANCH`.

---

## Step 4: Create the topic branch

Create the topic branch off the current branch and switch to it:

```
git fetch
git switch -c <topic-branch> origin/<BASE_BRANCH>
```

Replace `<topic-branch>` with the name provided by the user in Step 2a.

---

## Step 5: Emit SDK from TypeSpec

### 5a. Locate the TypeSpec location file

`tsp-client update` reads only `tsp-location.yaml` in the current folder, for both the remote and the local TypeSpec source. This package may keep that file as `tsp-location.yaml.saved` instead, so that release validation (which requires a spec commit from the `main` branch of `Azure/azure-rest-api-specs`) and repository-wide regeneration skip the package. In the folder `sdk/ai/azure-ai-projects`:

- If `tsp-location.yaml` exists, use it.
- Otherwise, if `tsp-location.yaml.saved` exists, accept it as a fallback. Rename it for the emit, and restore its name in Step 5c:

  ```
  git mv tsp-location.yaml.saved tsp-location.yaml
  ```

- If neither file exists, stop and report the error to the user. Do not continue.

### 5b. Run the emitter

If you are emitting from latest commit or a given commit number, edit file `tsp-location.yaml` to update the full hash commit number, then in the folder `sdk/ai/azure-ai-projects` run the command: `tsp-client update --debug`

If you are emitting from a local TypeSpec folder, do not change the commit in the file `tsp-location.yaml`. Run the command: `tsp-client update --debug --local-spec-repo <local-folder-path>`, where `<local-folder-path>` is the full path to the local TypeSpec folder ending with `specification\ai-foundry\data-plane\Foundry\src\sdk-python-js-azure-ai-projects`.

In both cases, before running the command, make the `additionalDirectories` list in `tsp-location.yaml` match the list under `options."@azure-tools/typespec-client-generator-cli".additionalDirectories` in the TypeSpec project's `tspconfig.yaml`, at the commit or in the local folder you emit from. `tsp-client update` copies only the directories that `tsp-location.yaml` lists, so a directory the spec added since the last regeneration otherwise fails to compile with `import-not-found`. Keep the updated list; it is committed with the emitted code.

### 5c. Restore the saved file name

If Step 5a renamed `tsp-location.yaml.saved`, restore its name as soon as the command finishes, whether it succeeded or failed:

```
git mv tsp-location.yaml tsp-location.yaml.saved
```

This keeps any commit update in `tsp-location.yaml.saved`, so the later commit steps never add a `tsp-location.yaml` file.

Note:
- You are only allowed to use the `tsp-client update` command. Do not use any of the other `tsp-client` commands.
- For a remote TypeSpec source, `tsp-client update` clones `Azure/azure-rest-api-specs` from GitHub itself. The Copilot cloud agent must not clone other repositories, so issue-assigned regenerations emit from sources staged before the session instead, as `azure-ai-projects-run-issue-regeneration` describes.
- **If the generation fails**, complete Step 5c, then stop and report the error to the user. Do not continue.

---

## Step 6: Revert changes to files pyproject.toml and MANIFEST.in

After the emit, there will be changes to `pyproject.toml` and `MANIFEST.in` that are not needed. Revert any changes to these files by running:

```
git restore pyproject.toml MANIFEST.in
```

---

## Step 7: Commit and push

Stage all changes (excluding file names that start with `.env`), commit, and push the topic branch:

```
git add -A -- ':!.env*'
git commit -m "Part 1: Emit SDK from TypeSpec"

Co-authored-by: Copilot <223556219+Copilot@users.noreply.github.com>"
git push -u origin <topic-branch>
```

---

## Step 8: Run post-emitter fixes

After a successful emit, run the PowerShell script named `PostEmitter.ps1` located in the `sdk/ai/azure-ai-projects` folder.

This script applies azure-ai-projects specific corrections to the emitted code (restores `pyproject.toml`, fixes enum names, patches Sphinx doc-string issues, and runs `black` formatting).

**If the script fails**, stop and report the error to the user. Do not continue. Do not attempt to analyze the script failures and fix them with Copilot. The script should be fixed by the engineering team if it is not working.

---

## Step 9: Commit and push

Stage all changes (excluding file names that start with `.env`), commit, and push the topic branch:

```
git add -A -- ':!.env*'
git commit -m "Part 2: Apply post-emitter-fixes.cmd"

Co-authored-by: Copilot <223556219+Copilot@users.noreply.github.com>"
git push -u origin <topic-branch>
```

---

## Step 10: Fix patched code related to preview feature headers

The emitted code may have introduced another beta sub-client (a new property on class `BetaOperations`). It may have also added another enum value to the existing internal class `_FoundryFeaturesOptInKeys`. This means that the client library needs to set a new HTTP request header when making REST API calls to the service, to opt-in to the new service features which are still in preview. If that's the case, do the following:

* Update the dictionary `_BETA_OPERATION_FEATURE_HEADERS` defined in `azure\ai\projects\models\_patch.py`, to include a new key-value pair to map the new beta sub-client name to the proper value from `_FoundryFeaturesOptInKeys`. If no new beta sub-client was introduced, but a new enum value was added to `_FoundryFeaturesOptInKeys`, you will need to update one of the existing key-value pairs in `_BETA_OPERATION_FEATURE_HEADERS` to a comma-separated join of multiple values from `_FoundryFeaturesOptInKeys`.

* Do a similar change to the dictionary `EXPECTED_FOUNDRY_FEATURES` defined in the test file `tests\foundry_features_header\foundry_features_header_test_base.py`: add a new key-value pair if a new beta sub-client was introduced, or update an existing key-value pair to include the new enum value if no new beta sub-client was introduced. 

* Finally, look at the two files `azure\ai\projects\operations\_patch.py` and `azure\ai\projects\aio\operations\_patch.py`. They define the public `BetaOperations` classes for the sync and async clients. To support a new sub-client, you will need to add a new property to this class with the proper doc string. You will need to update the import statement at the top of the file to import the new sub-client class. And you will need to update `__all__` statement at the bottom of the file to include the new sub-client class name. Follow the examples you see there for `BetaDatasetsOperations` or `BetaSkillsOperations`.

If a new enum value was added to `_AgentDefinitionOptInKeys`, please print a note on screen that mentions which value was added, and tell the user that a review is needed to make sure this new value is properly used. But otherwise continue on.

Important: Under the `azure\ai\projects` folder, you are only allowed to edit Python source files that start with "_patch". If you see that changes are needed in other files, stop and report this to the user instead of making the changes yourself.

---

## Step 11: Update samples and tests

If there were any breaking changes in existing APIs, like class or method renames:
* update the patched code accordingly in the client library to reflect those changes. Changes should be made to Python source file names that start with "_patch", under the `azure\ai\projects` folder.
* update the samples accordingly to reflect those changes. Changes should be made under `sdk/ai/azure-ai-projects/samples` folder.
* update the tests accordingly to reflect those changes. Changes should be made under `sdk/ai/azure-ai-projects/tests` folder.

---

## Step 12: Install package from sources

In the folder `sdk\ai\azure-ai-projects`, run `pip install -e .` to install the package from sources. If there are any errors, stop and report the error to the user. Do not continue.

---

## Step 13: Run `apiview-stub-generator` to update api.md and api.metadata.yml files

In the folder `sdk\ai\azure-ai-projects`, run the following command:

```
azpysdk apistub .
```

This will update the `api.md` and `api.metadata.yml` files under in local folder.

If it fails, stop and do not continue. If succeeded, do the following cleanup and continue to the next step:

```
rmdir /s /q build
```

---

## Step 14: Commit and push

Stage all changes (excluding file names that start with `.env`), commit, and push the topic branch:

```
git add -A -- ':!.env*'
git commit -m "Part 3: Additional edits"

Co-authored-by: Copilot <223556219+Copilot@users.noreply.github.com>"
git push -u origin <topic-branch>
```

---

## Step 15: Create a Pull Request

Create a draft PR from the **topic branch** to the **base branch** (recorded in Step 3):

```
gh pr create --draft --base <BASE_BRANCH> --head <topic-branch> --assignee @me --title "<PR title>" --body "<PR body>"
```

- **Title:** Use a descriptive title such as `[azure-ai-projects] Emit SDK from TypeSpec (<short description>)`.
- **Body:** Include which TypeSpec source was used and a summary of the changelog entry.

You must show the user the resulting PR URL on screen when done, before you continue to the next step.

Open a new tab in the default operating system browser and navigate to the PR URL (do not use the built-in browser in VS Code, if running this skill in the VS Code GitHub CoPilot chat window). 

---


