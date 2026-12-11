# CoPilot skills for azure-ai-projects development

## General Prerequisite

* Clone the `azure-sdk-for-python` repo to your local machine, if you don't already have it:
  ```
  git clone https://github.com/Azure/azure-sdk-for-python.git
  ```
* Change to the directory `sdk\ai\azure-ai-projects`. 
* Switch to the feature branch staging the next release: `git switch feature/azure-ai-projects/vnext`.
* Make sure you don't have any files edited or added in this branch (clean `git status` state).

## Emit from TypeSpec and create a PR

### Skill Prerequisite

1. Windows machine with PowerShell (Windows PowerShell 5.1+)<br>Install: `winget install --id Microsoft.PowerShell --source winget`
1. Git CLI, configured user identity, and authenticated access to GitHub remote<br>Install: `winget install --id Git.Git --source winget`<br>Configure: `git config --global user.name "<your-name>"` and `git config --global user.email "<your-email>"`
1. GitHub CLI (gh), authenticated (for PR creation)<br>Install: `winget install --id GitHub.cli --source winget`<br>Login: `gh auth login`
1. Python 3.9 or newer (matches pyproject.toml requires-python >=3.9)<br>Install: `winget install --id Python.Python.3 --source winget`
1. `pip` installed<br>Setup/upgrade: `python -m ensurepip --upgrade` and `python -m pip install --upgrade pip`
1. TypeSpec tsp-client command available in PATH (used by skill Step 4)<br>Install: `npm install -g @azure-tools/typespec-client-generator-cli`
1. Node.js + npm (typically required to install/use tsp-client)<br>Install: `winget install --id OpenJS.NodeJS.LTS --source winget`
1. Dependencies for developing azure-ai-projects, per dev_requirements.txt (this covers tools such as black and azpysdk support)<br>Install: `python -m pip install -r dev_requirements.txt`
1. Local clone of Azure/azure-rest-api-specs only if using the local TypeSpec source option<br>Setup: `git clone https://github.com/Azure/azure-rest-api-specs.git`

### Using GitHub CoPilot in VSCode

* Open VSCode in the current folder.
* Open the CoPilot chat window ("Toggle Chat").
* Make sure you are in "Agent" mode.
* Start typing `/` followed by the skill name, like `/azure-ai-projects` and press tab to auto complete it to the designed skill, like `/azure-ai-projects-emit-from-typespec`, then press Enter.
* Answer some questions and approve execution to go through the workflow

### Using CoPilot CLI or Agency Copilot CLI

* Install [GitHub CoPilot CLI](https://docs.github.com/copilot/how-tos/copilot-cli/set-up-copilot-cli/install-copilot-cli) or [Agency CoPilot CLI](https://aka.ms/agency) (VPN required) if you don't already have it.
* Run CoPilot CLI by typing `copilot`
* Start typing `/` followed by the skill name, like `/azure-ai-projects` and press tab to auto complete it to the desired skill, like `/azure-ai-projects-emit-from-typespec`, then press Enter.
* Answer some questions and approve execution to go through the workflow

## Skills

### azure-ai-projects-cloud-regeneration

This package-only cloud workflow installs the repository-pinned TypeSpec CLI,
emitter dependencies, and Python development requirements on a dedicated Actions
runner, then regenerates and validates `azure-ai-projects`. A cloud agent downloads
a baseline-checked patch instead of installing dependencies through its restricted
network. The shared Copilot setup workflow is not changed.

Example cloud-agent prompt:

> Work only in sdk/ai/azure-ai-projects. Follow AGENTS.md and the
> azure-ai-projects-cloud-regeneration skill to regenerate from the commit already
> pinned in tsp-location.yaml.

The manually dispatched workflow must first be merged into the default branch.
Dispatch requires repository Actions-write permission; a maintainer can dispatch
it when the cloud agent's credential is read-only. Its Actions entry point must
live at the repository root in `.github/workflows/azure-ai-projects-regenerate.yml`
because GitHub ignores workflows under package directories. All generation
orchestration and instructions live in this package, and no setup is added to
unrelated cloud-agent tasks.

See [the skill](azure-ai-projects-cloud-regeneration/SKILL.md) for dispatch,
artifact application, validation scope, and feed-failure handling.

### azure-ai-projects-emit-from-typespec

This skill creates a new topic branch, emits SDK from TypeSpec, runs some post-processing and creates a PR.

### azure-ai-projects-update-changelog

This skill updates the file CHANGELOG.md, comparing the source in the current branch which the source of the latest public release. It does not create a new topic branch or a PR.

### azure-ai-projects-author-samples

This skill compares a newly emitted or merged public API surface with its selected base, then creates or updates idiomatic synchronous and asynchronous Python samples. It also keeps unrecorded samples excluded from the recorded sample harness.

### azure-ai-projects-author-tests

This skill updates existing pytest coverage and authors complete sync/async Test Proxy tests for new behavior. New recorded service tests remain enabled so missing-recording errors surface in PR validation and authors can contact the SDK maintainer for help.

### azure-ai-projects-record-sample

This skill prompts for record-and-playback, record-only, playback-only, or live test locally, then runs one parameterized sample test. It scans required environment variables and passes effective `.env` values as pytest arguments.

### azure-ai-projects-rerecord-tests

This skill re-records pytest service tests with the Test Proxy, verifies the recordings in playback with sanitized default values only, and scans them for unsanitized secrets. With approval, it pushes the recordings to `Azure/azure-sdk-assets` and publishes the updated `assets.json` files, in a new draft pull request or in the open pull request of the current branch. Use it when PR validation reports missing recordings or recorded tests fail in playback. Sample tests are recorded with `azure-ai-projects-record-sample` instead.

### azure-ai-projects-model-reference-graph

This skill generates structured and readable graphs that trace every generated model through direct references, inheritance, runtime ownership, and public operation methods. It supports model-usage investigation and TypeSpec removal analysis without treating static reachability as proof that a model is safe to remove.

### azure-ai-projects-run-issue-regeneration

This skill orchestrates an unattended TypeSpec regeneration for a GitHub issue already assigned to Copilot (an issue labeled with a `TypeSpec commit` and `Base branch`). It validates those inputs, then runs `azure-ai-projects-emit-from-typespec`, `azure-ai-projects-author-samples`, and `azure-ai-projects-author-tests` in order against the issue assignment's existing working branch and draft pull request, instead of the interactive branch/PR creation those skills use for a human developer. Use the other skills directly for interactive, local regeneration.

The Copilot cloud agent must not clone other repositories, so it cannot fetch the TypeSpec sources itself. Before each session, the repository's `copilot-setup-steps.yml` workflow runs this skill's `scripts/StageSpecInput.ps1`, which stages the sources for the `TypeSpec commit` named in the linked issue. If a session reports that the staged input is missing, start the regeneration from an issue in that format, or run the skills locally. The scripts' Pester tests are in the skill's `tests/` folder.

Changelog updates are excluded from this workflow. The SDK maintainer runs `azure-ai-projects-update-changelog` separately at their discretion.
