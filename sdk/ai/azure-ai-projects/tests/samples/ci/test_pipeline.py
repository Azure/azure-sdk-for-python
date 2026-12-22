# Copyright (c) Microsoft Corporation.
# Licensed under the MIT License.
"""Offline checks for the on-demand pipeline's automatic live-run flow."""

import json
from pathlib import Path

import pytest
import yaml


@pytest.fixture
def pipeline():
    path = Path(__file__).resolve().parents[3] / "tests.yml"
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def live_stages(pipeline):
    stages = pipeline["extends"]["parameters"]["stages"]
    return [stage for stage in stages if stage.get("stage") == "RunSamples"]


def worker(pipeline):
    template = next(
        job
        for job in live_stages(pipeline)[0]["jobs"]
        if job.get("template") == "/eng/pipelines/templates/jobs/live.tests.yml@self"
    )
    parameters = template["parameters"]
    return {
        **parameters,
        "steps": parameters["PreSteps"] + parameters["PostSteps"],
        "dependsOn": parameters["DependsOn"],
        "strategy": {
            "maxParallel": parameters["MaxParallel"],
            "matrix": parameters["Matrix"],
        },
    }


def test_no_manual_approval_stage_or_task(pipeline):
    stages = live_stages(pipeline)
    assert [stage["stage"] for stage in stages] == ["RunSamples"]
    for stage in stages:
        for job in stage["jobs"]:
            assert job.get("pool") != "server"
            assert not any(step.get("task", "").startswith("ManualValidation@") for step in job.get("steps", []))


def test_manual_run_requires_successful_internal_planning_without_a_preview_choice(
    pipeline,
):
    assert pipeline["trigger"] == "none"
    assert pipeline["pr"] == "none"
    assert "runMode" not in {parameter["name"] for parameter in pipeline["parameters"]}
    stages = pipeline["extends"]["parameters"]["stages"]
    assert [stage["stage"] for stage in stages] == [
        "Plan",
        "RunSamples",
        "ReportRejectedSamples",
    ]
    run_stage = next(stage for stage in live_stages(pipeline) if stage["stage"] == "RunSamples")
    assert run_stage["dependsOn"] == "Plan"
    assert run_stage["condition"] == "succeeded()"


def test_run_form_uses_project_mi_without_connection_group_or_region_fields(pipeline):
    parameters = {parameter["name"]: parameter for parameter in pipeline["parameters"]}
    assert {
        "runMode",
        "azureServiceConnection",
        "secretVariableGroup",
        "location",
    }.isdisjoint(parameters)
    assert "projectIdentityName" not in parameters
    assert "identityNamePattern" not in parameters
    # No default: ADO prompts for the ID of the resource group holding the shared identities.
    assert "default" not in parameters["identityResourceGroupId"]
    assert "resource group id" in parameters["identityResourceGroupId"]["displayName"].lower()
    assert "identityResourceGroup" not in parameters
    variables = {entry["name"]: entry["value"] for entry in pipeline["variables"] if "name" in entry}
    assert variables["azureServiceConnection"] == "azure-sdk-tests"
    assert [entry["group"] for entry in pipeline["variables"] if "group" in entry] == [
        "Foundry SDK Env Vars and Secrets"
    ]
    assert {
        "AZURE_SUBSCRIPTION_ID",
        "AZURE_TENANT_ID",
        "LLM_VALIDATION_PROJECT_ENDPOINT",
        "MCP_GITHUB_PAT",
        "PROJ_CONN_OPEN_API_KEY",
    }.isdisjoint(variables)
    stages = pipeline["extends"]["parameters"]["stages"]
    assert all("variables" not in stage for stage in stages)
    admission = next(job for job in live_stages(pipeline)[0]["jobs"] if job.get("job") == "AdmitTestQueues")
    azure_tasks = [step for step in admission["steps"] + worker(pipeline)["steps"] if step.get("task") == "AzureCLI@2"]
    assert len(azure_tasks) == 5
    assert all(step["inputs"]["azureSubscription"] == "${{ variables.azureServiceConnection }}" for step in azure_tasks)


def test_cleanup_and_result_publication_still_run_on_failure(pipeline):
    run_stage = next(stage for stage in live_stages(pipeline) if stage["stage"] == "RunSamples")
    job = worker(pipeline)
    cleanup = next(step for step in job["steps"] if "Remove-SampleResources.ps1" in str(step))
    assert cleanup["condition"] == "always()"
    assert "-ConfirmCleanup" in cleanup["inputs"]["inlineScript"]
    results = next(step for step in job["steps"] if step.get("task") == "1ES.PublishPipelineArtifact@1")
    assert results["condition"] == "always()"
    assert results["inputs"]["artifactName"] == "sample-results-$(QueueName)-$(System.JobAttempt)"


@pytest.mark.parametrize("secret", ["MCP_GITHUB_PAT", "PROJ_CONN_OPEN_API_KEY"])
def test_secrets_stay_scoped_to_provisioning_task(pipeline, secret):
    run_stage = next(stage for stage in live_stages(pipeline) if stage["stage"] == "RunSamples")
    steps = worker(pipeline)["steps"]
    secret_steps = [step for step in steps if secret in step.get("env", {})]
    assert len(secret_steps) == 1
    provisioning = secret_steps[0]
    assert provisioning["env"][secret] == f"$({secret})"
    assert "Invoke-SampleProvisioning.ps1" in provisioning["inputs"]["inlineScript"]
    assert "-ConfirmProvisioning" in provisioning["inputs"]["inlineScript"]
    assert secret not in {parameter["name"] for parameter in pipeline["parameters"]}


def test_failed_runner_still_fails_before_always_run_cleanup(pipeline):
    params = worker(pipeline)
    assert params["BuildTargetingString"] == "azure-ai-projects"
    assert params["DisableAzureResourceCreation"] is True
    assert params["EnvVars"]["AZURE_AI_PROJECTS_LIVE_TEST_STATE"].endswith("/$(QueueName)/deployment-state.json")
    assert "load_live_test_state" in (Path(__file__).resolve().parent.parent.parent / "conftest.py").read_text(
        encoding="utf-8"
    )
    assert any(step.get("condition") == "always()" for step in params["PostSteps"])


def test_shared_live_job_publishes_sample_log_attachments(pipeline):
    options = worker(pipeline)["EnvVars"]["PYTEST_ADDOPTS"].split()
    # azpysdk drops PYTHONPATH, so tests/conftest.py registers the plugin instead of `-p`.
    assert "-p" not in options
    assert "--sample-attachments-dir=$(Pipeline.Workspace)/sample-results/$(QueueName)/attachments" in options
    assert "junit_logging=system-out" in options
    assert "junit_log_passing_tests=true" in options
    assert "--capture=fd" in options
    assert "-s" not in options
    assert "PYTEST_ADDOPTS" not in {entry.get("name") for entry in pipeline["variables"]}


def test_external_validator_is_env_only_and_checked_before_provisioning(pipeline):
    parameters = {parameter["name"] for parameter in pipeline["parameters"]}
    assert {
        "LLM_VALIDATION_PROJECT_ENDPOINT",
        "validationModelVersion",
        "validationModelCapacity",
    }.isdisjoint(parameters)
    steps = worker(pipeline)["steps"]
    validation_steps = [step for step in steps if "LLM_VALIDATION_PROJECT_ENDPOINT" in step.get("env", {})]
    assert len(validation_steps) == 2
    preflight = next(step for step in validation_steps if "--check-validation-config" in str(step))
    readiness = next(step for step in validation_steps if "live_test_job.py" in str(step))
    provisioning = next(step for step in steps if "Invoke-SampleProvisioning.ps1" in str(step))
    for step in validation_steps:
        assert step["env"]["LLM_VALIDATION_PROJECT_ENDPOINT"] == "$(LLM_VALIDATION_PROJECT_ENDPOINT)"
    assert "LLM_VALIDATION_PROJECT_ENDPOINT" not in provisioning.get("env", {})
    assert steps.index(preflight) < steps.index(provisioning) < steps.index(readiness)
    assert preflight["task"] == "AzureCLI@2"
    assert preflight["inputs"]["azureSubscription"] == provisioning["inputs"]["azureSubscription"]
    assert "Set-SampleSubscriptionContext" in preflight["inputs"]["inlineScript"]
    assert "MCP_GITHUB_PAT" not in preflight.get("env", {})


def test_rejected_samples_skip_only_themselves_then_fail_the_run(pipeline):
    stages = pipeline["extends"]["parameters"]["stages"]
    planning = next(stage for stage in stages if stage.get("stage") == "Plan")
    plan = next(step for step in planning["jobs"][0]["steps"] if "New-SampleDeploymentPlan.ps1" in str(step))
    assert "deployment-plan.json" in plan["inputs"]["inlineScript"]
    assert "RejectedTestCount;isOutput=true" in plan["inputs"]["inlineScript"]
    assert "task.complete result=SucceededWithIssues" in plan["inputs"]["inlineScript"]
    report_stage = next(
        stage for stage in pipeline["extends"]["parameters"]["stages"] if stage.get("stage") == "ReportRejectedSamples"
    )
    report = report_stage["jobs"][0]
    assert report_stage["dependsOn"] == ["Plan", "RunSamples"]
    assert report_stage["condition"] == "succeededOrFailed()"
    assert "Plan.RejectedTestCount" in report["variables"]["rejectedCount"]
    assert "REJECTED_COUNT" in report["steps"][1]["pwsh"]


def test_validator_model_is_absent_from_plan_and_provisioning_sources():
    directory = Path(__file__).resolve().parent
    for name in (
        "New-SampleDeploymentPlan.ps1",
        "Invoke-SampleProvisioning.ps1",
    ):
        source = (directory / name).read_text(encoding="utf-8").lower()
        assert "validationmodel" not in source
        assert "validation_model" not in source


@pytest.mark.parametrize("variable", ["AZURE_SUBSCRIPTION_ID", "AZURE_TENANT_ID"])
def test_target_ids_come_from_the_identity_resource_group_id_not_library_variables(pipeline, variable):
    stages = pipeline["extends"]["parameters"]["stages"]
    planning = next(stage for stage in stages if stage.get("stage") == "Plan")
    plan = next(step for step in planning["jobs"][0]["steps"] if "New-SampleDeploymentPlan.ps1" in str(step))
    assert plan["env"]["SAMPLE_IDENTITY_RESOURCE_GROUP_ID"] == "${{ parameters.identityResourceGroupId }}"
    assert all(variable not in step.get("env", {}) for stage in stages for job in stage["jobs"] for step in job.get("steps", []))
    assert variable not in worker(pipeline)["EnvVars"]
    azure_tasks = [step for step in worker(pipeline)["steps"] if step.get("task") == "AzureCLI@2"]
    assert len(azure_tasks) == 4
    for step in azure_tasks:
        assert variable not in step.get("env", {})
    assert variable not in {parameter["name"] for parameter in pipeline["parameters"]}
    assert variable not in pipeline["variables"]
    preflight = next(step for step in azure_tasks if "--check-validation-config" in str(step))
    assert "Set-SampleSubscriptionContext -Plan" in preflight["inputs"]["inlineScript"]
    readiness = next(step for step in azure_tasks if "live_test_job.py" in str(step))
    assert "Set-SampleSubscriptionContext -Plan" in readiness["inputs"]["inlineScript"]


def test_default_model_and_region_use_verified_gpt5_configuration(pipeline):
    parameters = {parameter["name"]: parameter for parameter in pipeline["parameters"]}
    assert parameters["modelName"]["default"] == "gpt-5.2"
    assert parameters["modelVersion"]["default"] == "2025-12-11"
    assert parameters["modelSku"]["default"] == "GlobalStandard"
    assert parameters["modelCapacity"]["default"] == 10


def test_internal_plan_only_collects_and_plans_without_test_framework_bootstrap(
    pipeline,
):
    stages = pipeline["extends"]["parameters"]["stages"]
    planning = next(stage for stage in stages if stage.get("stage") == "Plan")
    steps = planning["jobs"][0]["steps"]
    scripts = [step["pwsh"] for step in steps if "pwsh" in step]
    assert len(scripts) == 1  # Dependency installation; the shared resources are downloaded.
    plan = steps[-1]
    # The planner makes read-only lookups to resolve the tenant and confirm the identity resource group.
    assert plan["task"] == "AzureCLI@2"
    assert plan["name"] == "Plan"
    assert plan["inputs"]["azureSubscription"] == "${{ variables.azureServiceConnection }}"
    assert plan["inputs"]["workingDirectory"] == "$(packageRoot)"
    scripts.append(plan["inputs"]["inlineScript"])
    assert "select_samples.py" in scripts[1]
    assert "New-SampleDeploymentPlan.ps1" in scripts[1]
    assert "-IdentityResourceGroupId $env:SAMPLE_IDENTITY_RESOURCE_GROUP_ID" in scripts[1]
    assert "-Location" not in scripts[1]
    assert plan["env"]["SAMPLE_IDENTITY_RESOURCE_GROUP_ID"] == "${{ parameters.identityResourceGroupId }}"
    assert "SAMPLE_IDENTITY_RESOURCE_GROUP" not in plan["env"]
    assert "SAMPLE_MI_NAME_PATTERN" not in plan["env"]
    assert "SAMPLE_PROJECT_IDENTITY_NAME" not in plan["env"]
    assert "SAMPLE_LOCATION" not in plan["env"]
    for script in scripts:
        assert not any(
            command in script
            for command in (
                "Invoke-Pester",
                "Install-Module",
                "Test-BicepTemplates",
                "ConfirmProvisioning",
                "ConfirmCleanup",
            )
        )
    assert [step for step in steps if step.get("task") == "AzureCLI@2"] == [plan]


def test_round_robin_workers_are_isolated_without_an_environment_dependency(pipeline):
    parameters = {parameter["name"]: parameter for parameter in pipeline["parameters"]}
    assert "useSharedLiveTestPilot" not in parameters
    assert parameters["testQueueCount"]["default"] == 4
    assert parameters["testQueueCount"]["values"] == [1, 2, 3, 4]
    selection = parameters["selection"]["default"].split(";")
    assert selection == [
        "samples/agents/tools/sample_agent_mcp_with_project_connection.py",
        "samples/agents/tools/sample_agent_mcp_with_project_connection_async.py",
    ]
    stage = live_stages(pipeline)[0]
    assert "lockBehavior" not in stage
    assert all("environment" not in job and "deployment" not in job for job in stage["jobs"])
    admission = next(job for job in stage["jobs"] if job.get("job") == "AdmitTestQueues")
    steps = admission["steps"]
    preflight = next(step for step in steps if step.get("task") == "AzureCLI@2")
    assert "-BatchPlanDirectory" in preflight["inputs"]["inlineScript"]
    assert "-ResolvedPlanDirectory" in preflight["inputs"]["inlineScript"]
    assert admission["templateContext"]["outputs"][0]["artifactName"] == "resolved-sample-plan"
    assert "env" not in preflight
    job = worker(pipeline)
    download = next(step for step in job["steps"] if step.get("task") == "DownloadPipelineArtifact@2")
    assert download["inputs"]["artifactName"] == "resolved-sample-plan"
    assert job["dependsOn"] == "AdmitTestQueues"
    assert job["strategy"]["maxParallel"] == 4
    assert job["MaxParallel"] == 4
    assert job["CheckEnv"] == "whl"
    assert "CancelTimeoutInMinutes" not in job
    assert job["CloudConfig"]["ServiceConnection"] == "${{ variables.azureServiceConnection }}"
    assert "azure-sdk-tests-public" not in str(job)
    assert job["strategy"]["matrix"] == "stageDependencies.Plan.Plan.outputs['Plan.WorkerMatrix']"
    planning = next(stage for stage in pipeline["extends"]["parameters"]["stages"] if stage.get("stage") == "Plan")
    plan = next(step for step in planning["jobs"][0]["steps"] if step.get("name") == "Plan")
    plan_script = plan["inputs"]["inlineScript"]
    assert "--queue-count $env:SAMPLE_QUEUE_COUNT" in plan_script
    assert '"$queueName/selected-tests.json"' in plan_script
    assert "queue-matrix.json" in plan_script
    assert "variable=WorkerMatrix;isOutput=true" in plan_script
    assert "TestSamples = 'false'" in plan_script
    assert "Pool = 'azsdk-pool'" in plan_script
    artifact = next(step for step in job["steps"] if step.get("task") == "1ES.PublishPipelineArtifact@1")
    assert artifact["inputs"]["artifactName"] == "sample-results-$(QueueName)-$(System.JobAttempt)"
    for step in job["steps"]:
        if step.get("task") == "AzureCLI@2":
            assert step["env"]["SAMPLE_QUEUE_NAME"] == "$(QueueName)"
            assert "SYSTEM_ACCESSTOKEN" not in step["env"]
        if step.get("task") == "PublishTestResults@2":
            assert step["inputs"]["searchFolder"].endswith("/$(QueueName)")


def test_python_adapters_delegate_to_pulled_shared_scripts():
    directory = Path(__file__).resolve().parent
    adapter = (directory / "Invoke-SampleProvisioning.ps1").read_text(encoding="utf-8")
    assert "Assert-PythonSamplePartition -Plans $plans" in adapter
    assert "'shared/Invoke-ResourceProvisioning.ps1') @PSBoundParameters" in adapter
    plan = (directory / "New-SampleDeploymentPlan.ps1").read_text(encoding="utf-8")
    assert "'shared/New-ResourceDeploymentPlan.ps1')" in plan
    assert "Get-SampleEnvironmentNames" in plan
    assert "function-app.bicep" not in plan


def test_one_job_fetches_shared_resources_from_the_private_repository_at_the_requested_ref(pipeline):
    parameters = {parameter["name"]: parameter for parameter in pipeline["parameters"]}
    assert "testResourceBranch" not in parameters
    assert parameters["testResourceCommitOrBranch"]["type"] == "string"
    assert parameters["testResourceCommitOrBranch"]["default"] == "main"
    assert {"TEST_RESOURCE_REPO", "TEST_RESOURCE_REPO_FOLDER"}.isdisjoint(parameters)
    repositories = pipeline["resources"]["repositories"]
    assert repositories == [
        {
            "repository": "1ESPipelineTemplates",
            "type": "git",
            "name": "1ESPipelineTemplates/1ESPipelineTemplates",
            "ref": "refs/tags/release",
        },
        {
            "repository": "azure-sdk-build-tools",
            "type": "git",
            "name": "internal/azure-sdk-build-tools",
            "ref": "refs/tags/azure-sdk-build-tools_20260702.2",
        },
        {
            "repository": "TestResources",
            "type": "github",
            "name": "Azure/azure-sdk-pr",
            "endpoint": "Azure",
            "ref": "refs/heads/main",
        },
    ]
    assert pipeline["extends"]["template"] == "v1/1ES.Official.PipelineTemplate.yml@1ESPipelineTemplates"
    sdl_repositories = pipeline["extends"]["parameters"]["sdl"]["sourceRepositoriesToScan"]
    assert sdl_repositories["include"] == [{"repository": "TestResources"}]
    assert sdl_repositories["exclude"] == [{"repository": "azure-sdk-build-tools"}]
    stages = pipeline["extends"]["parameters"]["stages"]
    planning = next(stage for stage in stages if stage.get("stage") == "Plan")
    fetch = next(job for job in planning["jobs"] if job.get("job") == "FetchSharedTestResources")
    assert fetch["templateContext"]["outputs"][0]["artifactName"] == "shared-test-resources"
    checkouts = [step for step in fetch["steps"] if "checkout" in step]
    assert [step["checkout"] for step in checkouts] == ["self", "TestResources"]
    resources = checkouts[1]
    assert resources["path"] == "test-resources"
    assert resources["fetchDepth"] == 1
    assert resources["persistCredentials"] is True
    scripts = [step for step in fetch["steps"] if "pwsh" in step]
    assert len(scripts) == 2
    copy, remove = scripts
    assert "./Get-SharedTestResources.ps1 -RepositoryPath '$(Pipeline.Workspace)/test-resources'" in copy["pwsh"]
    assert "-CommitOrBranch $env:TEST_RESOURCE_COMMIT_OR_BRANCH" in copy["pwsh"]
    assert "${{" not in copy["pwsh"]
    assert copy["env"] == {
        "TEST_RESOURCE_REPO_FOLDER": "$(TEST_RESOURCE_REPO_FOLDER)",
        "TEST_RESOURCE_COMMIT_OR_BRANCH": "${{ parameters.testResourceCommitOrBranch }}",
    }
    assert remove["condition"] == "always()"
    assert "--unset-all" in remove["pwsh"] and "extraheader" in remove["pwsh"]
    assert fetch["steps"].index(remove) == len(fetch["steps"]) - 1
    assert "FetchSharedTestResources" == planning["jobs"][0]["dependsOn"]
    other_jobs = [job for job in planning["jobs"] if job is not fetch] + live_stages(pipeline)[0]["jobs"]
    assert "'checkout': 'TestResources'" not in str(other_jobs)


def test_every_job_downloads_the_fetched_shared_resources_before_use(pipeline):
    stages = pipeline["extends"]["parameters"]["stages"]
    planning = next(stage for stage in stages if stage.get("stage") == "Plan")["jobs"][0]["steps"]
    admission = next(job for job in live_stages(pipeline)[0]["jobs"] if job.get("job") == "AdmitTestQueues")["steps"]
    for steps in (planning, admission, worker(pipeline)["steps"]):
        assert "Get-SharedTestResources.ps1" not in str(steps)
        downloads = [
            index
            for index, step in enumerate(steps)
            if step.get("inputs", {}).get("artifactName") == "shared-test-resources"
        ]
        assert len(downloads) == 1
        download = steps[downloads[0]]
        assert download["task"] == "DownloadPipelineArtifact@2"
        assert download["inputs"]["targetPath"] == "$(packageRoot)/tests/samples/ci/shared"
        users = [index for index, step in enumerate(steps) if ".ps1" in str(step)]
        assert users and min(users) > downloads[0]