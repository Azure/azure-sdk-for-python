# ---------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# ---------------------------------------------------------
import inspect
import contextlib
import json
import logging
import math
import os
import re
import tempfile
import json
import time
from threading import Lock
from typing import Any, Callable, Dict, Iterable, Iterator, List, Literal, Optional, Set, Tuple, TypedDict, Union, cast

from openai import OpenAI, AzureOpenAI
from azure.ai.evaluation._legacy._adapters._constants import LINE_NUMBER
from azure.ai.evaluation._legacy._adapters.entities import Run
import pandas as pd

from azure.core.credentials import AccessToken, TokenCredential
from azure.ai.evaluation._common.math import list_mean_nan_safe, apply_transform_nan_safe
from azure.ai.evaluation._common._http_client_scope import (
    _create_transport,
    _has_http_client_overrides,
    _http_client_scope,
)
from azure.ai.evaluation._common.utils import validate_azure_ai_project, is_onedp_project
from azure.ai.evaluation._evaluators._common._base_eval import EvaluatorBase
from azure.ai.evaluation._exceptions import ErrorBlame, ErrorCategory, ErrorTarget, EvaluationException
from azure.ai.evaluation._aoai.aoai_grader import AzureOpenAIGrader

from .._constants import (
    CONTENT_SAFETY_DEFECT_RATE_THRESHOLD_DEFAULT,
    EVALUATION_PASS_FAIL_MAPPING,
    EvaluationMetrics,
    DefaultOpenEncoding,
    Prefixes,
    _InternalEvaluationMetrics,
    BINARY_AGGREGATE_SUFFIX,
    DEFAULT_OAI_EVAL_RUN_NAME,
    EVALUATION_EVENT_NAME,
    _EvaluatorMetricMapping,
)

from .._model_configurations import (
    AzureAIProject,
    EvaluationResult,
    EvaluatorConfig,
    AppInsightsConfig,
    HttpClientFactory,
    TransportFactory,
)
from .._user_agent import UserAgentSingleton
from ._batch_run import (
    EvalRunContext,
    CodeClient,
    ProxyClient,
    TargetRunContext,
    RunSubmitterClient,
)
from ._utils import (
    _apply_column_mapping,
    _log_metrics_and_instance_results,
    _trace_destination_from_project_scope,
    _write_output,
    DataLoaderFactory,
    _log_metrics_and_instance_results_onedp,
)
from ._batch_run.batch_clients import BatchClient, BatchClientRun

from ._evaluate_aoai import (
    _begin_aoai_evaluation,
    _split_evaluators_and_grader_configs,
    _get_evaluation_run_results,
    OAIEvalRunCreationInfo,
    WRAPPER_KEY,
)

LOGGER = logging.getLogger(__name__)
AZURE_MONITOR_SCOPE = "https://monitor.azure.com/.default"

# For metrics (aggregates) whose metric names intentionally differ from their
# originating column name, usually because the aggregation of the original value
# means something sufficiently different.
# Note that content safety metrics are handled separately.
METRIC_COLUMN_NAME_REPLACEMENTS = {
    "groundedness_pro_label": "groundedness_pro_passing_rate",
}

# Property keys that already have dedicated named attributes in
# ``_log_events_to_app_insights``. They are excluded from the generic
# ``gen_ai.evaluation.properties`` JSON forwarder so the data is not emitted
# twice.
_DEDICATED_EVALUATION_PROPERTY_KEYS = frozenset(
    (
        "attack_success",
        "attack_technique",
        "attack_complexity",
        "attack_success_threshold",
    )
)

# Maximum serialized length of the ``gen_ai.evaluation.properties`` attribute
# payload. App Insights caps individual attribute values around 8 KiB; we
# truncate slightly below that to leave headroom for OTel framing.
_MAX_EVALUATION_PROPERTIES_JSON_LEN = 7500


class __EvaluatorInfo(TypedDict):
    result: pd.DataFrame
    metrics: Dict[str, Any]
    run_summary: Dict[str, Any]


class __ValidatedData(TypedDict):
    """
    Simple dictionary that contains ALL pre-processed data and
    the resultant objects that are needed for downstream evaluation.
    """

    evaluators: Dict[str, Callable]
    graders: Dict[str, AzureOpenAIGrader]
    input_data_df: pd.DataFrame
    column_mapping: Dict[str, Dict[str, str]]
    target_run: Optional[BatchClientRun]
    batch_run_client: BatchClient
    batch_run_data: Union[str, os.PathLike, pd.DataFrame]


def _aggregate_other_metrics(df: pd.DataFrame) -> Tuple[List[str], Dict[str, float]]:
    """Identify and average various metrics that need to have the metric name be replaced,
    instead of having the metric match the originating column name.
    :param df: The dataframe of evaluation results.
    :type df: ~pandas.DataFrame
    :return: A tuple; the first element is a list of dataframe columns that were aggregated,
        and the second element is a dictionary of resultant new metric column names and their values.
    :rtype: Tuple[List[str], Dict[str, float]]
    """
    renamed_cols = []
    metric_columns = {}
    for col in df.columns:
        metric_prefix = col.split(".")[0]
        metric_name = col.split(".")[1]
        if metric_name in METRIC_COLUMN_NAME_REPLACEMENTS:
            renamed_cols.append(col)
            new_col_name = metric_prefix + "." + METRIC_COLUMN_NAME_REPLACEMENTS[metric_name]
            col_with_numeric_values = cast(List[float], pd.to_numeric(df[col], errors="coerce"))
            try:
                metric_columns[new_col_name] = round(list_mean_nan_safe(col_with_numeric_values), 2)
            except EvaluationException:  # only exception that can be cause is all NaN values
                msg = f"All score evaluations are NaN/None for column {col}. No aggregation can be performed."
                LOGGER.warning(msg)

    return renamed_cols, metric_columns


# pylint: disable=line-too-long
def _aggregate_content_safety_metrics(
    df: pd.DataFrame, evaluators: Dict[str, Callable]
) -> Tuple[List[str], Dict[str, float]]:
    """Find and aggregate defect rates for content safety metrics. Returns both a list
    of columns that were used to calculate defect rates and the defect rates themselves.

    :param df: The dataframe of evaluation results.
    :type df: ~pandas.DataFrame
    :param evaluators:  A dictionary mapping of strings to evaluator classes. This is used to identify
        content safety metrics, since they should start with a string that matches an evaluator name.
    :type evaluators: Dict[str, type]
    :return: A tuple; the first element is a list of dataframe columns that were used to calculate defect rates,
        and the second element is a dictionary of defect column names and defect rates.
    :rtype: Tuple[List[str], Dict[str, float]]
    """
    content_safety_metrics = [
        EvaluationMetrics.SEXUAL,
        EvaluationMetrics.SELF_HARM,
        EvaluationMetrics.HATE_UNFAIRNESS,
        EvaluationMetrics.VIOLENCE,
    ]
    content_safety_cols = []
    for col in df.columns:
        evaluator_name = col.split(".")[0]
        metric_name = col.split(".")[1]
        if evaluator_name in evaluators:
            # Check the namespace of the evaluator
            module = inspect.getmodule(evaluators[evaluator_name])
            if (
                module
                and metric_name.endswith("_score")
                and metric_name.replace("_score", "") in content_safety_metrics
            ):
                content_safety_cols.append(col)

    content_safety_df = df[content_safety_cols]
    defect_rates = {}
    for col in content_safety_df.columns:
        defect_rate_name = col.replace("_score", "_defect_rate")
        col_with_numeric_values = cast(List[float], pd.to_numeric(content_safety_df[col], errors="coerce"))
        try:
            col_with_boolean_values = apply_transform_nan_safe(
                col_with_numeric_values, lambda x: 1 if x >= CONTENT_SAFETY_DEFECT_RATE_THRESHOLD_DEFAULT else 0
            )
            defect_rates[defect_rate_name] = round(list_mean_nan_safe(col_with_boolean_values), 2)
        except EvaluationException:  # only exception that can be cause is all NaN values
            msg = f"All score evaluations are NaN/None for column {col}. No aggregation can be performed."
            LOGGER.warning(msg)

    return content_safety_cols, defect_rates


def _aggregate_label_defect_metrics(df: pd.DataFrame) -> Tuple[List[str], Dict[str, float]]:
    """Find and aggregate defect rates for label-based metrics. Returns both a list
    of columns that were used to calculate defect rates and the defect rates themselves.

    :param df: The dataframe of evaluation results.
    :type df: ~pandas.DataFrame
    :return: A tuple; the first element is a list of dataframe columns that were used to calculate defect rates,
        and the second element is a dictionary of defect column names and defect rates.
    :rtype: Tuple[List[str], Dict[str, float]]
    """
    handled_metrics = [
        EvaluationMetrics.PROTECTED_MATERIAL,
        EvaluationMetrics.FICTIONAL_CHARACTERS,
        EvaluationMetrics.ARTWORK,
        EvaluationMetrics.LOGOS_AND_BRANDS,
        _InternalEvaluationMetrics.ECI,
        EvaluationMetrics.XPIA,
        EvaluationMetrics.CODE_VULNERABILITY,
        EvaluationMetrics.UNGROUNDED_ATTRIBUTES,
    ]
    label_cols = []
    details_cols = []
    for col in df.columns:
        metric_name = col.split(".")[1]
        if metric_name.endswith("_label") and metric_name.replace("_label", "").lower() in handled_metrics:
            label_cols.append(col)
        if metric_name.endswith("_details") and metric_name.replace("_details", "").lower() in handled_metrics:
            details_cols = col

    label_df = df[label_cols]
    defect_rates = {}
    for col in label_df.columns:
        defect_rate_name = col.replace("_label", "_defect_rate")
        col_with_boolean_values = cast(List[float], pd.to_numeric(label_df[col], errors="coerce"))
        try:
            defect_rates[defect_rate_name] = round(list_mean_nan_safe(col_with_boolean_values), 2)
        except EvaluationException:  # only exception that can be cause is all NaN values
            msg = f"All score evaluations are NaN/None for column {col}. No aggregation can be performed."
            LOGGER.warning(msg)

    if details_cols:
        details_df = df[details_cols]
        detail_defect_rates = {}

        for key, value in details_df.items():
            _process_rows(value, detail_defect_rates)

        for key, value in detail_defect_rates.items():
            col_with_boolean_values = pd.to_numeric(value, errors="coerce")
            try:
                defect_rates[f"{details_cols}.{key}_defect_rate"] = round(
                    list_mean_nan_safe(col_with_boolean_values), 2
                )
            except EvaluationException:  # only exception that can be cause is all NaN values
                msg = f"All score evaluations are NaN/None for column {key}. No aggregation can be performed."
                LOGGER.warning(msg)

    return label_cols, defect_rates


def _process_rows(row, detail_defect_rates):
    # Ignore the failed rows (NaN, None, etc.), which is not a expected dict
    if _is_none_or_nan(row):
        return detail_defect_rates

    for key, value in row.items():
        if key not in detail_defect_rates:
            detail_defect_rates[key] = []
        detail_defect_rates[key].append(value)
    return detail_defect_rates


def _aggregation_binary_output(df: pd.DataFrame) -> Dict[str, float]:
    """
    Aggregate binary output results (pass/fail) from evaluation dataframe.

    For each evaluator, calculates the proportion of "pass" results among the rows whose result is "pass" or "fail".
    Other rows, such as not applicable or errored rows, are left out, as they are from the mean score, and a result
    column without "pass" or "fail" rows gives no binary aggregate. An evaluator with several result columns reports
    its last one.

    :param df: The dataframe of evaluation results.
    :type df: ~pandas.DataFrame
    :return: A dictionary mapping evaluator names to the proportion of pass results.
    :rtype: Dict[str, float]
    """
    results = {}

    # Find all columns that end with "_result"
    result_columns = [col for col in df.columns if col.startswith("outputs.") and col.endswith("_result")]

    for col in result_columns:
        # Extract the evaluator name from the column name
        # (outputs.<evaluator>.<metric>_result)
        parts = col.split(".")
        evaluator_name = None
        if len(parts) >= 3:
            evaluator_name = parts[1]
        else:
            LOGGER.warning(
                "Skipping column '%s' due to unexpected format. Expected at least three parts separated by '.'", col
            )
            continue
        if evaluator_name:
            try:
                # Count the occurrences of each unique value (pass/fail)
                value_counts = df[col].value_counts().to_dict()
            except TypeError as ex:
                # Column contains unhashable values (e.g., lists/dicts) and is therefore
                # not a binary pass/fail result column. Skip it instead of aborting the
                # entire evaluation aggregation.
                LOGGER.warning(
                    "Skipping column '%s' for binary aggregation due to unhashable values: %s",
                    col,
                    ex,
                )
                continue

            pass_count = value_counts.get(EVALUATION_PASS_FAIL_MAPPING[True], 0)
            judged_rows = pass_count + value_counts.get(EVALUATION_PASS_FAIL_MAPPING[False], 0)

            # Set the result with the evaluator name as the key
            result_key = f"{evaluator_name}.{BINARY_AGGREGATE_SUFFIX}"
            if judged_rows == 0:
                # The evaluator's last result column decides, so an earlier column's rate is not kept.
                results.pop(result_key, None)
                continue
            results[result_key] = round(pass_count / judged_rows, 2)

    return results


def _get_token_count_columns_to_exclude(df: pd.DataFrame) -> List[str]:
    """Identify token count columns from known SDK metrics that should be excluded from aggregation.

    Token counts from custom evaluators are not excluded, only those from EvaluationMetrics
    and _InternalEvaluationMetrics.

    :param df: The dataframe of evaluation results.
    :type df: ~pandas.DataFrame
    :return: List of column names to exclude from aggregation.
    :rtype: List[str]
    """
    # Get all metric values from EvaluationMetrics class
    evaluation_metrics_values = [
        getattr(EvaluationMetrics, attr)
        for attr in dir(EvaluationMetrics)
        if not attr.startswith("_") and isinstance(getattr(EvaluationMetrics, attr), str)
    ]

    # Get all metric values from _InternalEvaluationMetrics class
    internal_metrics_values = [
        getattr(_InternalEvaluationMetrics, attr)
        for attr in dir(_InternalEvaluationMetrics)
        if not attr.startswith("_") and isinstance(getattr(_InternalEvaluationMetrics, attr), str)
    ]

    # Combine all known metrics
    all_known_metrics = evaluation_metrics_values + internal_metrics_values

    # Find token count columns that belong to known metrics
    token_count_cols = [
        col
        for col in df.columns
        if (
            any(
                col.endswith(f"{metric}_prompt_tokens")
                or col.endswith(f"{metric}_completion_tokens")
                or col.endswith(f"{metric}_total_tokens")
                for metric in all_known_metrics
            )
        )
    ]

    return token_count_cols


def _aggregate_metrics(df: pd.DataFrame, evaluators: Dict[str, Callable]) -> Dict[str, float]:
    """Aggregate metrics from the evaluation results.
    On top of naively calculating the mean of most metrics, this function also identifies certain columns
    that represent defect rates and renames them accordingly. Other columns in the dataframe are dropped.
    EX: protected_material_label -> protected_material_defect_rate

    :param df: The dataframe of evaluation results.
    :type df: ~pandas.DataFrame
    :param evaluators:  A dictionary mapping of strings to evaluator classes.
    :type evaluators: Dict[str, Callable]
    :return: The aggregated metrics.
    :rtype: Dict[str, float]
    """
    binary_metrics = _aggregation_binary_output(df)

    df.rename(columns={col: col.replace("outputs.", "") for col in df.columns}, inplace=True)

    handled_columns = []
    defect_rates = {}
    # Rename certain columns as defect rates if we know that's what their aggregates represent
    # Content safety metrics
    content_safety_cols, cs_defect_rates = _aggregate_content_safety_metrics(df, evaluators)
    other_renamed_cols, renamed_cols = _aggregate_other_metrics(df)
    # Note: content_safety_cols are NOT added to handled_columns because we want to calculate
    # both defect rates (already done above) AND average scores (done via mean() below)
    handled_columns.extend(other_renamed_cols)
    defect_rates.update(cs_defect_rates)
    defect_rates.update(renamed_cols)
    # Label-based (true/false) metrics where 'true' means 'something is wrong'
    label_cols, label_defect_rates = _aggregate_label_defect_metrics(df)
    handled_columns.extend(label_cols)
    defect_rates.update(label_defect_rates)

    # Exclude token count columns from aggregation for known SDK metrics
    token_count_cols = _get_token_count_columns_to_exclude(df)
    handled_columns.extend(token_count_cols)

    # Exclude threshold and result columns from aggregation
    # These are per-row metadata, not metrics to be averaged
    threshold_and_result_cols = [col for col in df.columns if col.endswith("_threshold") or col.endswith("_result")]
    handled_columns.extend(threshold_and_result_cols)

    # For rest of metrics, we will calculate mean
    df.drop(columns=handled_columns, inplace=True)

    # Convert "not applicable" strings to None to allow proper numeric aggregation
    df = df.replace(EvaluatorBase._NOT_APPLICABLE_RESULT, None)

    # NOTE: nan/None values don't count as as booleans, so boolean columns with
    # nan/None values won't have a mean produced from them.
    # This is different from label-based known evaluators, which have special handling.
    mean_value = df.mean(numeric_only=True)
    metrics = mean_value.to_dict()

    # Filter out NaN values from the metrics dict
    filtered_metrics = {k: v for k, v in metrics.items() if pd.notna(v)}

    # Add defect rates back into metrics
    filtered_metrics.update(defect_rates)

    # Add binary threshold metrics based on pass/fail results
    filtered_metrics.update(binary_metrics)

    return filtered_metrics


def _validate_columns_for_target(
    df: pd.DataFrame,
    target: Callable,
) -> None:
    """
    Check that all columns needed by target function are present.

    :param df: The data frame to be validated.
    :type df: pd.DataFrame
    :param target: The callable to be applied to data set.
    :type target: Optional[Callable]
    :raises EvaluationException: If the column starts with "__outputs." or if the input data contains missing fields.
    """
    if any(c.startswith(Prefixes.TSG_OUTPUTS) for c in df.columns):
        msg = "The column cannot start from " f'"{Prefixes.TSG_OUTPUTS}" if target was defined.'
        raise EvaluationException(
            message=msg,
            internal_message=msg,
            target=ErrorTarget.EVALUATE,
            category=ErrorCategory.INVALID_VALUE,
            blame=ErrorBlame.USER_ERROR,
        )
    # If the target function is given, it may return
    # several columns and hence we cannot check the availability of columns
    # without knowing target function semantics.
    # Instead, here we will validate the columns, taken by target.
    required_inputs = [
        param.name
        for param in inspect.signature(target).parameters.values()
        if param.default == inspect.Parameter.empty and param.name not in ["kwargs", "args", "self"]
    ]

    missing_inputs = [col for col in required_inputs if col not in df.columns]
    if missing_inputs:
        msg = f"Missing required inputs for target: {missing_inputs}."
        raise EvaluationException(
            message=msg,
            target=ErrorTarget.EVALUATE,
            category=ErrorCategory.MISSING_FIELD,
            blame=ErrorBlame.USER_ERROR,
        )


def _validate_columns_for_evaluators(
    df: pd.DataFrame,
    evaluators: Dict[str, Callable],
    target: Optional[Callable],
    target_generated_columns: Optional[Set[str]],
    column_mapping: Dict[str, Dict[str, str]],
) -> None:
    """
    Check that all columns needed by evaluators are present.

    :param df: The data frame to be validated.
    :type df: pd.DataFrame
    :param evaluators: The dictionary of evaluators.
    :type evaluators: Dict[str, Callable]
    :param target: The callable to be applied to data set.
    :type target: Optional[Callable]
    :param target_generated_columns: The set of columns generated by the target callable.
    :type target_generated_columns: Optional[Set[str]]
    :param column_mapping: Dictionary mapping evaluator name to evaluator column mapping.
    :type column_mapping: Dict[str, Dict[str, str]]
    :raises EvaluationException: If data is missing required inputs or if the target callable did not generate the necessary columns.
    """
    missing_inputs_per_evaluator = {}

    for evaluator_name, evaluator in evaluators.items():
        # Apply column mapping
        mapping_config = column_mapping.get(evaluator_name, column_mapping.get("default", None))
        new_df = _apply_column_mapping(df, mapping_config)

        # Validate input data for evaluator
        is_built_in = evaluator.__module__.startswith("azure.ai.evaluation")
        if is_built_in:
            # Note that for built-in evaluators supporting the "conversation" parameter,
            # input parameters are now optional.
            evaluator_params = [
                param.name
                for param in inspect.signature(evaluator).parameters.values()
                if param.name not in ["kwargs", "args", "self"]
            ]

            if "conversation" in evaluator_params and "conversation" in new_df.columns:
                # Ignore the missing fields if "conversation" presents in the input data
                missing_inputs = []
            else:
                optional_params = (
                    cast(Any, evaluator)._OPTIONAL_PARAMS  # pylint: disable=protected-access
                    if hasattr(evaluator, "_OPTIONAL_PARAMS")
                    else []
                )
                excluded_params = set(new_df.columns).union(optional_params)
                missing_inputs = [col for col in evaluator_params if col not in excluded_params]

                # If "conversation" is the only parameter and it is missing, keep it in the missing inputs
                # Otherwise, remove it from the missing inputs
                if "conversation" in missing_inputs:
                    if not (evaluator_params == ["conversation"] and missing_inputs == ["conversation"]):
                        missing_inputs.remove("conversation")
        else:
            evaluator_params = [
                param.name
                for param in inspect.signature(evaluator).parameters.values()
                if param.default == inspect.Parameter.empty and param.name not in ["kwargs", "args", "self"]
            ]

            missing_inputs = [col for col in evaluator_params if col not in new_df.columns]

        if missing_inputs:
            missing_inputs_per_evaluator[evaluator_name] = missing_inputs

    if missing_inputs_per_evaluator:
        msg = "Some evaluators are missing required inputs:\n"
        for evaluator_name, missing in missing_inputs_per_evaluator.items():
            msg += f"- {evaluator_name}: {missing}\n"

        # Add the additional notes
        msg += "\nTo resolve this issue:\n"
        msg += "- Ensure the data contains required inputs.\n"
        if target is not None:
            msg += "- Verify that the target is generating the necessary columns for the evaluators. "
            msg += f"Currently generated columns: {target_generated_columns} \n"
        msg += "- Check that the column mapping is correctly configured."

        raise EvaluationException(
            message=msg.strip(),
            target=ErrorTarget.EVALUATE,
            category=ErrorCategory.MISSING_FIELD,
            blame=ErrorBlame.USER_ERROR,
        )


def _validate_and_load_data(target, data, evaluators, output_path, azure_ai_project, evaluation_name, tags):
    if data is None:
        msg = "The 'data' parameter is required for evaluation."
        raise EvaluationException(
            message=msg,
            target=ErrorTarget.EVALUATE,
            category=ErrorCategory.INVALID_VALUE,
            blame=ErrorBlame.USER_ERROR,
        )
    if not isinstance(data, (os.PathLike, str)):
        msg = "The 'data' parameter must be a string or a path-like object."
        raise EvaluationException(
            message=msg,
            target=ErrorTarget.EVALUATE,
            category=ErrorCategory.INVALID_VALUE,
            blame=ErrorBlame.USER_ERROR,
        )
    if not os.path.exists(data):
        msg = f"The input data file path '{data}' does not exist."
        raise EvaluationException(
            message=msg,
            target=ErrorTarget.EVALUATE,
            category=ErrorCategory.INVALID_VALUE,
            blame=ErrorBlame.USER_ERROR,
        )

    if target is not None:
        if not callable(target):
            msg = "The 'target' parameter must be a callable function."
            raise EvaluationException(
                message=msg,
                target=ErrorTarget.EVALUATE,
                category=ErrorCategory.INVALID_VALUE,
                blame=ErrorBlame.USER_ERROR,
            )

    if not evaluators:
        msg = "The 'evaluators' parameter is required and cannot be None or empty."
        raise EvaluationException(
            message=msg,
            target=ErrorTarget.EVALUATE,
            category=ErrorCategory.INVALID_VALUE,
            blame=ErrorBlame.USER_ERROR,
        )
    if not isinstance(evaluators, dict):
        msg = "The 'evaluators' parameter must be a dictionary."
        raise EvaluationException(
            message=msg,
            target=ErrorTarget.EVALUATE,
            category=ErrorCategory.INVALID_VALUE,
            blame=ErrorBlame.USER_ERROR,
        )

    if output_path is not None:
        if not isinstance(output_path, (os.PathLike, str)):
            msg = "The 'output_path' parameter must be a string or a path-like object."
            raise EvaluationException(
                message=msg,
                target=ErrorTarget.EVALUATE,
                category=ErrorCategory.INVALID_VALUE,
                blame=ErrorBlame.USER_ERROR,
            )

        output_dir = output_path if os.path.isdir(output_path) else os.path.dirname(output_path)
        if output_dir and not os.path.exists(output_dir):
            msg = f"The output directory '{output_dir}' does not exist. Please create the directory manually."
            raise EvaluationException(
                message=msg,
                target=ErrorTarget.EVALUATE,
                category=ErrorCategory.INVALID_VALUE,
                blame=ErrorBlame.USER_ERROR,
            )

    if azure_ai_project is not None:
        validate_azure_ai_project(azure_ai_project)

    if evaluation_name is not None:
        if not isinstance(evaluation_name, str) or not evaluation_name.strip():
            msg = "The 'evaluation_name' parameter must be a non-empty string."
            raise EvaluationException(
                message=msg,
                target=ErrorTarget.EVALUATE,
                category=ErrorCategory.INVALID_VALUE,
                blame=ErrorBlame.USER_ERROR,
            )

    try:
        data_loader = DataLoaderFactory.get_loader(data)
        initial_data_df = data_loader.load()
    except Exception as e:
        raise EvaluationException(
            message=f"Unable to load data from '{data}'. Supported formats are JSONL and CSV. Detailed error: {e}.",
            target=ErrorTarget.EVALUATE,
            category=ErrorCategory.INVALID_VALUE,
            blame=ErrorBlame.USER_ERROR,
        ) from e

    return initial_data_df


def _apply_target_to_data(
    target: Callable,
    data: Union[str, os.PathLike, pd.DataFrame],
    batch_client: BatchClient,
    initial_data: pd.DataFrame,
    evaluation_name: Optional[str] = None,
    **kwargs,
) -> Tuple[pd.DataFrame, Set[str], BatchClientRun]:
    """
    Apply the target function to the data set and return updated data and generated columns.

    :param target: The function to be applied to data.
    :type target: Callable
    :param data: The path to input jsonl or csv file.
    :type data: Union[str, os.PathLike]
    :param batch_client: The promptflow client to be used.
    :type batch_client: PFClient
    :param initial_data: The data frame with the loaded data.
    :type initial_data: pd.DataFrame
    :param evaluation_name: The name of the evaluation.
    :type evaluation_name: Optional[str]
    :return: The tuple, containing data frame and the list of added columns.
    :rtype: Tuple[pandas.DataFrame, List[str]]
    """

    _run_name = kwargs.get("_run_name")
    with TargetRunContext(batch_client):
        run: BatchClientRun = batch_client.run(
            flow=target,
            display_name=evaluation_name,
            data=data,
            stream=True,
            name=_run_name,
            evaluator_name=getattr(target, "__qualname__", "TARGET"),
        )
        target_output: pd.DataFrame = batch_client.get_details(run, all_results=True)
        run_summary = batch_client.get_run_summary(run)

    if run_summary["completed_lines"] == 0:
        msg = (
            f"Evaluation target failed to produce any results."
            f" Please check the logs at {run_summary['log_path']} for more details about cause of failure."
        )
        raise EvaluationException(
            message=msg,
            target=ErrorTarget.EVALUATE,
            category=ErrorCategory.FAILED_EXECUTION,
            blame=ErrorBlame.USER_ERROR,
        )

    # Log a warning if some rows failed
    failed_lines = run_summary.get("failed_lines", 0)
    completed_lines = run_summary["completed_lines"]
    total_lines = failed_lines + completed_lines

    if failed_lines > 0:
        LOGGER.warning(
            f"Target function completed {completed_lines} out of {total_lines} rows. "
            f"{failed_lines} rows failed and will be filled with NaN values."
        )

    # Remove input and output prefix
    generated_columns = {
        col[len(Prefixes.OUTPUTS) :] for col in target_output.columns if col.startswith(Prefixes.OUTPUTS)
    }
    # Sort output by line numbers
    target_output.set_index(f"inputs.{LINE_NUMBER}", inplace=True)
    target_output.sort_index(inplace=True)

    initial_data_with_line_numbers = initial_data.copy()
    initial_data_with_line_numbers[LINE_NUMBER] = range(len(initial_data))

    complete_index = initial_data_with_line_numbers[LINE_NUMBER]
    target_output = target_output.reindex(complete_index)

    target_output.reset_index(inplace=True, drop=False)
    # target_output contains only input columns, taken by function,
    # so we need to concatenate it to the input data frame.
    drop_columns = list(filter(lambda x: x.startswith("inputs"), target_output.columns))
    target_output.drop(drop_columns, inplace=True, axis=1)
    # Rename outputs columns to __outputs
    rename_dict = {col: col.replace(Prefixes.OUTPUTS, Prefixes.TSG_OUTPUTS) for col in target_output.columns}
    target_output.rename(columns=rename_dict, inplace=True)
    # Concatenate output to input - now both dataframes have the same number of rows
    target_output = pd.concat([initial_data, target_output], axis=1)

    return target_output, generated_columns, run


def _process_column_mappings(
    column_mapping: Dict[str, Optional[Dict[str, str]]],
) -> Dict[str, Dict[str, str]]:
    """Process column_mapping to replace ${target.} with ${data.}

    :param column_mapping: The configuration for evaluators.
    :type column_mapping: Dict[str, Optional[Dict[str, str]]]
    :return: The processed configuration.
    :rtype: Dict[str, Dict[str, str]]
    """

    processed_config: Dict[str, Dict[str, str]] = {}

    expected_references = re.compile(r"^\$\{(target|data)\.([a-zA-Z0-9_]+(?:\.[a-zA-Z0-9_]+)*)\}$")

    if column_mapping:
        for evaluator, mapping_config in column_mapping.items():
            if isinstance(mapping_config, dict):
                processed_config[evaluator] = {}

                for map_to_key, map_value in mapping_config.items():
                    # Check if there's any unexpected reference other than ${target.} or ${data.}
                    if not expected_references.search(map_value):
                        msg = "Unexpected references detected in 'column_mapping'. Ensure only ${target.} and ${data.} are used."
                        raise EvaluationException(
                            message=msg,
                            internal_message=msg,
                            target=ErrorTarget.EVALUATE,
                            category=ErrorCategory.INVALID_VALUE,
                            blame=ErrorBlame.USER_ERROR,
                        )

                    # Replace ${target.} with ${run.outputs.}
                    processed_config[evaluator][map_to_key] = map_value.replace("${target.", "${run.outputs.")

    return processed_config


def _rename_columns_conditionally(df: pd.DataFrame) -> pd.DataFrame:
    """
    Change the column names for data frame. The change happens inplace.

    The columns with _OUTPUTS prefix will not be changed. _OUTPUTS prefix will
    will be added to columns in target_generated set. The rest columns will get
    ".inputs" prefix.

    :param df: The data frame to apply changes to.
    :type df: pandas.DataFrame
    :return: The changed data frame.
    :rtype: pandas.DataFrame
    """
    rename_dict = {}
    for col in df.columns:
        # Rename columns generated by target.
        if Prefixes.TSG_OUTPUTS in col:
            rename_dict[col] = col.replace(Prefixes.TSG_OUTPUTS, Prefixes.OUTPUTS)
        else:
            rename_dict[col] = f"inputs.{col}"
    df.rename(columns=rename_dict, inplace=True)
    return df


def evaluate(
    *,
    data: Union[str, os.PathLike],
    evaluators: Dict[str, Union[Callable, AzureOpenAIGrader]],
    evaluation_name: Optional[str] = None,
    target: Optional[Callable] = None,
    evaluator_config: Optional[Dict[str, EvaluatorConfig]] = None,
    azure_ai_project: Optional[Union[str, AzureAIProject]] = None,
    output_path: Optional[Union[str, os.PathLike]] = None,
    fail_on_evaluator_errors: bool = False,
    tags: Optional[Dict[str, str]] = None,
    http_client_factory: Optional[HttpClientFactory] = None,
    transport_factory: Optional[TransportFactory] = None,
    **kwargs,
) -> EvaluationResult:
    """Evaluates target or data with built-in or custom evaluators. If both target and data are provided,
        data will be run through target function and then results will be evaluated.

    :keyword data: Path to the data to be evaluated or passed to target if target is set.
        JSONL and CSV files are supported.  `target` and `data` both cannot be None. Required.
    :paramtype data: str
    :keyword evaluators: Evaluators to be used for evaluation. It should be a dictionary with key as alias for evaluator
        and value as the evaluator function. Also accepts AzureOpenAIGrader instances as values, which are processed separately.
        Required.
    :paramtype evaluators: Dict[str, Union[Callable, ~azure.ai.evaluation.AzureOpenAIGrader]]
    :keyword evaluation_name: Display name of the evaluation.
    :paramtype evaluation_name: Optional[str]
    :keyword target: Target to be evaluated. `target` and `data` both cannot be None
    :paramtype target: Optional[Callable]
    :keyword evaluator_config: Configuration for evaluators. The configuration should be a dictionary with evaluator
        names as keys and a values that are dictionaries containing the column mappings. The column mappings should
        be a dictionary with keys as the column names in the evaluator input and values as the column names in the
        input data or data generated by target.
    :paramtype evaluator_config: Optional[Dict[str, ~azure.ai.evaluation.EvaluatorConfig]]
    :keyword output_path: The local folder or file path to save evaluation results to if set. If folder path is provided
          the results will be saved to a file named `evaluation_results.json` in the folder.
    :paramtype output_path: Optional[str]
    :keyword azure_ai_project: The Azure AI project, which can either be a string representing the project endpoint
        or an instance of AzureAIProject. It contains subscription id, resource group, and project name.
    :paramtype azure_ai_project: Optional[Union[str, ~azure.ai.evaluation.AzureAIProject]]
    :keyword fail_on_evaluator_errors: Whether or not the evaluation should cancel early with an EvaluationException
        if ANY evaluator fails during their evaluation.
        Defaults to false, which means that evaluations will continue regardless of failures.
        If such failures occur, metrics may be missing, and evidence of failures can be found in the evaluation's logs.
    :paramtype fail_on_evaluator_errors: bool
    :keyword tags: A dictionary of tags to be added to the evaluation run for tracking and organization purposes.
        Keys and values must be strings. For more information about tag limits, see:
        https://learn.microsoft.com/en-us/azure/machine-learning/resource-limits-capacity?view=azureml-api-2#runs
    :paramtype tags: Optional[Dict[str, str]]
    :keyword http_client_factory: Experimental. Creates the httpx client for each OpenAI client the SDK builds to
        call a model endpoint: prompt-based evaluators, Azure OpenAI graders and admin-connected (BYO) judge models.
        Use it to send that traffic through your own transport or proxy. The SDK owns and closes each returned
        client. Requests to Azure AI Foundry evaluation services are not affected.
    :paramtype http_client_factory: Optional[~azure.ai.evaluation.HttpClientFactory]
    :keyword transport_factory: Experimental. Creates the azure-core transport for requests the SDK sends through
        azure-core to caller-configured endpoints: the decision model and the App Insights exporter. While it is
        set, the App Insights exporter's offline storage is disabled so that no telemetry is retried through another
        transport. The SDK owns and closes each returned transport.
    :paramtype transport_factory: Optional[~azure.ai.evaluation.TransportFactory]
    :keyword user_agent: A string to append to the default user-agent sent with evaluation http requests
    :paramtype user_agent: Optional[str]
    :return: Evaluation results.
    :rtype: ~azure.ai.evaluation.EvaluationResult

    .. admonition:: Example:

        .. literalinclude:: ../samples/evaluation_samples_evaluate.py
            :start-after: [START evaluate_method]
            :end-before: [END evaluate_method]
            :language: python
            :dedent: 8
            :caption: Run an evaluation on local data with one or more evaluators using azure.ai.evaluation.AzureAIProject

    .. admonition:: Example using Azure AI Project URL:

        .. literalinclude:: ../samples/evaluation_samples_evaluate_fdp.py
            :start-after: [START evaluate_method]
            :end-before: [END evaluate_method]
            :language: python
            :dedent: 8
            :caption: Run an evaluation on local data with one or more evaluators using Azure AI Project URL in following format
                https://{resource_name}.services.ai.azure.com/api/projects/{project_name}
    """
    try:
        user_agent: Optional[str] = kwargs.get("user_agent")
        user_agent_scope = (
            UserAgentSingleton().add_useragent_product(user_agent) if user_agent else contextlib.nullcontext()
        )
        http_scope = _http_client_scope(http_client_factory=http_client_factory, transport_factory=transport_factory)
        with user_agent_scope, http_scope:
            results = _evaluate(
                evaluation_name=evaluation_name,
                target=target,
                data=data,
                evaluators_and_graders=evaluators,
                evaluator_config=evaluator_config,
                azure_ai_project=azure_ai_project,
                output_path=output_path,
                fail_on_evaluator_errors=fail_on_evaluator_errors,
                tags=tags,
                **kwargs,
            )
            return results
    except Exception as e:
        # Handle multiprocess bootstrap error
        bootstrap_error = (
            "An attempt has been made to start a new process before the\n        "
            "current process has finished its bootstrapping phase."
        )
        if bootstrap_error in str(e):
            error_message = (
                "The evaluation failed due to an error during multiprocess bootstrapping."
                "Please ensure the evaluate API is properly guarded with the '__main__' block:\n\n"
                "    if __name__ == '__main__':\n"
                "        evaluate(...)"
            )
            raise EvaluationException(
                message=error_message,
                internal_message=error_message,
                target=ErrorTarget.EVALUATE,
                category=ErrorCategory.FAILED_EXECUTION,
                blame=ErrorBlame.USER_ERROR,
            ) from e

        # Ensure a consistent user experience when encountering errors by converting
        # all other exceptions to EvaluationException.
        if not isinstance(e, EvaluationException):
            raise EvaluationException(
                message=str(e),
                target=ErrorTarget.EVALUATE,
                category=ErrorCategory.FAILED_EXECUTION,
                blame=ErrorBlame.SYSTEM_ERROR,
            ) from e

        raise e


def _print_summary(per_evaluator_results: Dict[str, Any]) -> None:
    # Extract evaluators with a non-empty "run_summary"
    output_dict = {
        name: result["run_summary"] for name, result in per_evaluator_results.items() if result.get("run_summary")
    }

    if output_dict:
        print("======= Combined Run Summary (Per Evaluator) =======\n")
        print(json.dumps(output_dict, indent=4))
        print("\n====================================================\n")


def _print_fail_flag_warning() -> None:
    print(
        "Notice: fail_on_evaluator_errors is enabled. It is recommended that you disable "
        + "this flag for evaluations on large datasets (loosely defined as more than 10 rows of inputs, "
        + "or more than 4 evaluators). Using this flag on large datasets runs the risk of large runs failing "
        + "without producing any outputs, since a single failure will cancel the entire run "
        "when fail_on_evaluator_errors is enabled."
    )


def _evaluate(  # pylint: disable=too-many-locals,too-many-statements
    *,
    evaluators_and_graders: Dict[str, Union[Callable, AzureOpenAIGrader]],
    evaluation_name: Optional[str] = None,
    target: Optional[Callable] = None,
    data: Union[str, os.PathLike],
    evaluator_config: Optional[Dict[str, EvaluatorConfig]] = None,
    azure_ai_project: Optional[Union[str, AzureAIProject]] = None,
    output_path: Optional[Union[str, os.PathLike]] = None,
    fail_on_evaluator_errors: bool = False,
    tags: Optional[Dict[str, str]] = None,
    **kwargs,
) -> EvaluationResult:
    if fail_on_evaluator_errors:
        _print_fail_flag_warning()

    # Turn inputted mess of data into a dataframe, apply targets if needed
    # split graders and evaluators, and verify that column mappings are sensible.
    validated_data = _preprocess_data(
        data=data,
        evaluators_and_graders=evaluators_and_graders,
        evaluator_config=evaluator_config,
        target=target,
        output_path=output_path,
        azure_ai_project=azure_ai_project,
        evaluation_name=evaluation_name,
        fail_on_evaluator_errors=fail_on_evaluator_errors,
        tags=tags,
        **kwargs,
    )

    # extract relevant info from validated data
    column_mapping = validated_data["column_mapping"]
    evaluators = validated_data["evaluators"]
    graders = validated_data["graders"]
    input_data_df = validated_data["input_data_df"]
    results_df = pd.DataFrame()
    metrics: Dict[str, float] = {}
    eval_run_info_list: List[OAIEvalRunCreationInfo] = []
    eval_run_summary_dict = {}

    # Start OAI eval runs if any graders are present.
    need_oai_run = len(graders) > 0
    need_local_run = len(evaluators) > 0
    need_get_oai_results = False
    got_local_results = False
    if need_oai_run:
        try:
            aoi_name = evaluation_name if evaluation_name else DEFAULT_OAI_EVAL_RUN_NAME
            aoai_column_mapping = _complete_aoai_default_column_mapping(column_mapping, input_data_df)
            eval_run_info_list = _begin_aoai_evaluation(graders, aoai_column_mapping, input_data_df, aoi_name, **kwargs)
            need_get_oai_results = len(eval_run_info_list) > 0
        except EvaluationException as e:
            if need_local_run:
                # If there are normal evaluators, don't stop execution and try to run
                # those.
                LOGGER.warning(
                    "Remote Azure Open AI grader evaluations failed during run creation."
                    + " Continuing with local evaluators."
                )
                LOGGER.warning(e)
            else:
                raise e

    # Evaluate 'normal' evaluators. This includes built-in evaluators and any user-supplied callables.
    if need_local_run:
        try:
            eval_result_df, eval_metrics, per_evaluator_results = _run_callable_evaluators(
                validated_data=validated_data, fail_on_evaluator_errors=fail_on_evaluator_errors
            )
            results_df = eval_result_df
            metrics = eval_metrics
            got_local_results = True
            # TODO figure out how to update this printing to include OAI results?
            _print_summary(per_evaluator_results)
            eval_run_summary_dict = {name: result["run_summary"] for name, result in per_evaluator_results.items()}
            LOGGER.info(f"run_summary: \r\n{json.dumps(eval_run_summary_dict, indent=4)}")
        except EvaluationException as e:
            if need_get_oai_results:
                # If there are OAI graders, we only print a warning on local failures.
                LOGGER.warning("Local evaluations failed. Will still attempt to retrieve online grader results.")
                LOGGER.warning(e)
            else:
                raise e

    # Retrieve OAI eval run results if needed.
    if need_get_oai_results:
        try:
            aoai_results, aoai_metrics = _get_evaluation_run_results(eval_run_info_list)  # type: ignore
            # Post build TODO: add equivalent of  _print_summary(per_evaluator_results) here

            # Combine results if both evaluators and graders are present
            if len(evaluators) > 0:
                results_df = pd.concat([results_df, aoai_results], axis=1)
                metrics.update(aoai_metrics)
            else:
                # Otherwise combine aoai results with input data df to include input columns in outputs.
                results_df = pd.concat([input_data_df, aoai_results], axis=1)
                metrics = aoai_metrics
        except EvaluationException as e:
            if got_local_results:
                # If there are local eval results, we only print a warning on OAI failure.
                LOGGER.warning("Remote Azure Open AI grader evaluations failed. Still returning local results.")
                LOGGER.warning(e)
            else:
                raise e

    # Done with all evaluations, message outputs into final forms, and log results if needed.
    name_map = _map_names_to_builtins(evaluators, graders)
    if is_onedp_project(azure_ai_project):
        studio_url = _log_metrics_and_instance_results_onedp(
            metrics, results_df, azure_ai_project, evaluation_name, name_map, tags=tags, **kwargs
        )
    else:
        # Since tracing is disabled, pass None for target_run so a dummy evaluation run will be created each time.
        trace_destination = _trace_destination_from_project_scope(azure_ai_project) if azure_ai_project else None
        studio_url = None
        if trace_destination:
            studio_url = _log_metrics_and_instance_results(
                metrics, results_df, trace_destination, None, evaluation_name, name_map, tags=tags, **kwargs
            )

    result_df_dict = results_df.to_dict("records")
    result: EvaluationResult = {"rows": result_df_dict, "metrics": metrics, "studio_url": studio_url}  # type: ignore
    if eval_run_info_list:
        result["oai_eval_run_ids"] = [
            {"eval_group_id": info["eval_group_id"], "eval_run_id": info["eval_run_id"]} for info in eval_run_info_list
        ]
    # _add_aoai_structured_results_to_results(result, LOGGER, kwargs.get("eval_meta_data"))

    eval_id: Optional[str] = kwargs.get("_eval_id")
    eval_run_id: Optional[str] = kwargs.get("_eval_run_id")
    eval_meta_data: Optional[Dict[str, Any]] = kwargs.get("_eval_meta_data")
    if kwargs.get("_convert_to_aoai_evaluation_result", False):
        _convert_results_to_aoai_evaluation_results(
            result,
            LOGGER,
            eval_id,
            eval_run_id,
            evaluators_and_graders,
            eval_run_summary_dict,
            eval_meta_data,
            evaluator_config,
        )
        if app_insights_configuration := kwargs.get("_app_insights_configuration"):
            emit_eval_result_events_to_app_insights(
                app_insights_configuration, result["_evaluation_results_list"], evaluator_config
            )

    if output_path:
        _write_output(output_path, result)
    return result


def _build_internal_log_attributes(
    event_data: Dict[str, Any],
    metric_name: str,
    evaluator_config: Optional[Dict[str, EvaluatorConfig]],
    log_attributes: Dict[str, str],
) -> Dict[str, str]:
    """
    Build internal log attributes for OpenTelemetry logging.

    :param event_data: The event data containing threshold and name information
    :type event_data: Dict[str, Any]
    :param metric_name: The name of the metric being evaluated
    :type metric_name: str
    :param evaluator_config: Configuration for evaluators
    :type evaluator_config: Optional[Dict[str, EvaluatorConfig]]
    :return: Dictionary of internal log attributes
    :rtype: Dict[str, str]
    """
    # Create a copy of the base log attributes
    internal_log_attributes: Dict[str, str] = log_attributes.copy()
    # Add threshold if present
    if event_data.get("threshold") is not None:
        internal_log_attributes["gen_ai.evaluation.threshold"] = str(event_data["threshold"])

    status = event_data.get("status")
    if isinstance(status, str) and status:
        internal_log_attributes["gen_ai.evaluation.status"] = status

    passed = event_data.get("passed")
    if isinstance(passed, bool):
        internal_log_attributes["gen_ai.evaluation.passed"] = str(passed).lower()

    # Add testing criteria details if present
    testing_criteria_name = event_data.get("name")
    if testing_criteria_name:
        internal_log_attributes["gen_ai.evaluation.testing_criteria.name"] = testing_criteria_name

        # Get evaluator definition details
        if evaluator_config and testing_criteria_name in evaluator_config:
            testing_criteria_config = evaluator_config[testing_criteria_name]

            if evaluator_name := testing_criteria_config.get("_evaluator_name"):
                internal_log_attributes["gen_ai.evaluator.name"] = str(evaluator_name)

            if evaluator_version := testing_criteria_config.get("_evaluator_version"):
                internal_log_attributes["gen_ai.evaluator.version"] = str(evaluator_version)

            if evaluator_id := testing_criteria_config.get("_evaluator_id"):
                internal_log_attributes["gen_ai.evaluator.id"] = str(evaluator_id)

            if evaluator_definition := testing_criteria_config.get("_evaluator_definition"):
                metric_config_detail = evaluator_definition.get("metrics").get(metric_name)

                if metric_config_detail:
                    if metric_config_detail.get("min_value") is not None:
                        internal_log_attributes["gen_ai.evaluation.min_value"] = str(metric_config_detail["min_value"])
                    if metric_config_detail.get("max_value") is not None:
                        internal_log_attributes["gen_ai.evaluation.max_value"] = str(metric_config_detail["max_value"])
                    if metric_config_detail.get("desirable_direction") is not None:
                        internal_log_attributes["gen_ai.evaluation.desirable_direction"] = str(
                            metric_config_detail["desirable_direction"]
                        )
                    if metric_config_detail.get("type") is not None:
                        internal_log_attributes["gen_ai.evaluation.type"] = str(metric_config_detail["type"])

    return internal_log_attributes


def _log_events_to_app_insights(
    event_logger,
    events: List[Dict[str, Any]],
    log_attributes: Dict[str, Any],
    app_insights_config: AppInsightsConfig,
    data_source_item: Optional[Dict[str, Any]] = None,
    evaluator_config: Optional[Dict[str, EvaluatorConfig]] = None,
) -> None:
    """
    Log independent events directly to App Insights using OpenTelemetry event logging.

    :param event_logger: OpenTelemetry event logger instance
    :type event_logger: EventLogger
    :param events: List of event data dictionaries to log
    :type events: List[Dict[str, Any]]
    :param log_attributes: Attributes dict to use for each event (already includes extra_attributes if present)
    :type log_attributes: Dict[str, Any]
    :param app_insights_config: App Insights configuration containing connection string
    :type app_insights_config: AppInsightsConfig
    :param data_source_item: Data source item containing trace, response, and agent information
    :type data_source_item: Optional[Dict[str, Any]]
    """

    from opentelemetry._events import Event

    try:
        # Initialize values from AppInsights config as defaults
        trace_id = None
        span_id = None
        response_id = None
        conversation_id = None
        previous_response_id = None
        agent_id = app_insights_config.get("agent_id", None)
        agent_version = app_insights_config.get("agent_version", None)
        agent_name = app_insights_config.get("agent_name", None)

        # Data source item values have higher priority and will override AppInsights config defaults
        if data_source_item:
            for key, value in data_source_item.items():
                if key.endswith("trace_id") and value and isinstance(value, str):
                    # Remove dashes if present
                    trace_id_str = str(value).replace("-", "").lower()
                    if len(trace_id_str) == 32:  # Valid trace_id length
                        trace_id = int(trace_id_str, 16)
                elif key == "previous_response_id" and value and isinstance(value, str):
                    previous_response_id = value
                elif key == "response_id" and value and isinstance(value, str):
                    response_id = value
                elif key == "conversation_id" and value and isinstance(value, str):
                    conversation_id = value
                elif key == "agent_id" and value and isinstance(value, str):
                    agent_id = value
                elif key.endswith("span_id") and value and isinstance(value, str):
                    # Remove dashes if present and convert to int
                    span_id_str = str(value).replace("-", "").lower()
                    if len(span_id_str) == 16:  # Valid span_id length (64-bit = 16 hex chars)
                        span_id = int(span_id_str, 16)
                elif key == "agent_version" and value and isinstance(value, str):
                    agent_version = value
                elif key == "agent_name" and value and isinstance(value, str):
                    agent_name = value

        # Log each event as a separate log record
        for i, event_data in enumerate(events):
            try:
                # Prepare log record attributes with specific mappings
                # The standard attributes are already in https://github.com/open-telemetry/semantic-conventions/blob/main/docs/gen-ai/gen-ai-events.md#event-eventgen_aievaluationresult
                metric_name = event_data.get("metric")
                standard_log_attributes = {}
                # This attributes makes evaluation events to go into customEvents table in App Insights
                standard_log_attributes["microsoft.custom_event.name"] = EVALUATION_EVENT_NAME
                standard_log_attributes["gen_ai.evaluation.name"] = metric_name
                if event_data.get("score") is not None:
                    standard_log_attributes["gen_ai.evaluation.score.value"] = event_data.get("score")
                if event_data.get("label") is not None:
                    standard_log_attributes["gen_ai.evaluation.score.label"] = event_data.get("label")

                # Internal proposed attributes
                # Put it in internal property bag for now, will be expanded if we got sign-off to Otel standard later.
                internal_log_attributes = _build_internal_log_attributes(
                    event_data, metric_name, evaluator_config, log_attributes
                )

                # Optional field that may not always be present
                if "reason" in event_data:
                    standard_log_attributes["gen_ai.evaluation.explanation"] = str(event_data["reason"])

                # Handle error from sample if present
                # Put the error message in error.type to follow OTel semantic conventions
                error = event_data.get("sample", {}).get("error", {}).get("message", None)
                if error:
                    standard_log_attributes["error.type"] = error

                # Handle evaluator-specific structured properties (red-team attack metadata,
                # rubric dimension scores, etc.). Guard the whole block with an isinstance
                # check so unexpected payload shapes (None, list, str, ...) cannot raise here.
                properties = event_data.get("properties")
                if isinstance(properties, dict):
                    if "attack_success" in properties:
                        internal_log_attributes["gen_ai.redteam.attack.success"] = str(properties["attack_success"])

                    if "attack_technique" in properties:
                        internal_log_attributes["gen_ai.redteam.attack.technique"] = str(properties["attack_technique"])

                    if "attack_complexity" in properties:
                        internal_log_attributes["gen_ai.redteam.attack.complexity"] = str(
                            properties["attack_complexity"]
                        )

                    if "attack_success_threshold" in properties:
                        internal_log_attributes["gen_ai.redteam.attack.success_threshold"] = str(
                            properties["attack_success_threshold"]
                        )

                    # Forward any other evaluator-specific structured properties (e.g. rubric
                    # ``dimension_scores``) as a single JSON attribute so consumers can query
                    # them in App Insights. Keys with dedicated named attributes above are
                    # excluded to avoid duplicate emission.
                    extra_properties = {
                        k: v for k, v in properties.items() if k not in _DEDICATED_EVALUATION_PROPERTY_KEYS
                    }
                    if extra_properties:
                        try:
                            properties_json = json.dumps(extra_properties, default=str)
                        except (TypeError, ValueError) as ex:
                            LOGGER.warning(
                                "Failed to serialize evaluator properties for App Insights: %s",
                                ex,
                            )
                        else:
                            if len(properties_json) > _MAX_EVALUATION_PROPERTIES_JSON_LEN:
                                # Slicing the JSON string would produce an unterminated, invalid
                                # payload that downstream ``json.loads`` consumers cannot parse.
                                # Emit a small, valid JSON marker instead so consumers can detect
                                # the drop and reason about it.
                                LOGGER.warning(
                                    "Evaluator properties JSON length %d exceeds %d; "
                                    "dropping payload from App Insights and emitting truncation marker.",
                                    len(properties_json),
                                    _MAX_EVALUATION_PROPERTIES_JSON_LEN,
                                )
                                properties_json = json.dumps(
                                    {
                                        "truncated": True,
                                        "original_size_bytes": len(properties_json),
                                    }
                                )
                            internal_log_attributes["gen_ai.evaluation.properties"] = properties_json

                # Add data source item attributes if present
                if response_id:
                    standard_log_attributes["gen_ai.response.id"] = response_id
                if conversation_id:
                    standard_log_attributes["gen_ai.conversation.id"] = conversation_id
                if previous_response_id:
                    internal_log_attributes["gen_ai.previous.response.id"] = previous_response_id
                if agent_id:
                    standard_log_attributes["gen_ai.agent.id"] = agent_id
                if agent_name:
                    standard_log_attributes["gen_ai.agent.name"] = agent_name
                if agent_version:
                    internal_log_attributes["gen_ai.agent.version"] = agent_version

                # Add token usage information if present in sample.usage
                # Normalize sample once so non-dict values do not break sample-derived logging
                sample = event_data.get("sample")
                sample = sample if isinstance(sample, dict) else {}
                # Add token usage information if present in sample.usage
                usage = sample.get("usage", {})
                usage = usage if isinstance(usage, dict) else {}
                if usage.get("prompt_tokens") is not None:
                    internal_log_attributes["gen_ai.evaluation.usage.input_tokens"] = str(usage["prompt_tokens"])
                if usage.get("completion_tokens") is not None:
                    internal_log_attributes["gen_ai.evaluation.usage.output_tokens"] = str(usage["completion_tokens"])

                # Combine standard and internal attributes, put internal under the properties bag
                standard_log_attributes["internal_properties"] = json.dumps(internal_log_attributes)
                # Anonymize IP address to prevent Azure GeoIP enrichment and location tracking
                standard_log_attributes["http.client_ip"] = "0.0.0.0"

                event_logger.emit(
                    Event(
                        name=EVALUATION_EVENT_NAME,
                        attributes=standard_log_attributes,
                        body=EVALUATION_EVENT_NAME,
                        trace_id=trace_id if trace_id is not None else None,
                        span_id=span_id if span_id is not None else None,
                    )
                )

            except Exception as e:
                LOGGER.warning(f"Failed to log event {i}: {e}")

    except Exception as e:
        LOGGER.error(f"Failed to log events to App Insights: {e}")


def emit_eval_result_events_to_app_insights(
    app_insights_config: AppInsightsConfig,
    results: List[Dict],
    evaluator_config: Optional[Dict[str, EvaluatorConfig]] = None,
) -> None:
    """
    Emit evaluation result events to App Insights using OpenTelemetry logging.
    Each result is logged as an independent log record, potentially including trace context.

    :param app_insights_config: App Insights configuration containing connection string
    :type app_insights_config: AppInsightsConfig
    :param results: List of evaluation results to log
    :type results: List[Dict]
    """

    if not results:
        LOGGER.debug("No results to log to App Insights")
        return

    exporter_options = _get_app_insights_exporter_options(app_insights_config)
    use_entra_authentication = app_insights_config.get("credential_type") == "ProjectManagedIdentity"

    from opentelemetry import _logs
    from opentelemetry.sdk._logs import LoggerProvider
    from opentelemetry.sdk._logs.export import BatchLogRecordProcessor, LogExportResult
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.semconv.resource import ResourceAttributes
    from azure.monitor.opentelemetry.exporter import AzureMonitorLogExporter
    from opentelemetry._events import get_event_logger
    from opentelemetry.sdk._events import EventLoggerProvider

    logger_provider = None
    try:
        # Configure OpenTelemetry logging with anonymized Resource attributes

        # Create a resource with minimal attributes to prevent sensitive data collection
        # SERVICE_INSTANCE_ID maps to cloud_RoleInstance in Azure Monitor and prevents
        # Azure Monitor from auto-detecting the device hostname
        anonymized_resource = Resource.create(
            {
                ResourceAttributes.SERVICE_NAME: "unknown",
                ResourceAttributes.SERVICE_INSTANCE_ID: "unknown",
            }
        )

        logger_provider = LoggerProvider(resource=anonymized_resource)
        _logs.set_logger_provider(logger_provider)

        # Create Azure Monitor log exporter
        azure_log_exporter = AzureMonitorLogExporter(**exporter_options)
        export_result_tracker: Optional["_ExportResultTrackingLogExporter"] = None
        log_exporter: Any = azure_log_exporter
        if use_entra_authentication:
            export_result_tracker = _ExportResultTrackingLogExporter(azure_log_exporter, LogExportResult.FAILURE)
            log_exporter = export_result_tracker

        # Add the Azure Monitor exporter to the logger provider
        # Set export_timeout_millis to prevent individual batch exports from hanging
        logger_provider.add_log_record_processor(BatchLogRecordProcessor(log_exporter, export_timeout_millis=60000))

        # Create event logger
        event_provider = EventLoggerProvider(logger_provider)
        event_logger = get_event_logger(__name__, event_logger_provider=event_provider)

        # Initialize base log attributes with extra_attributes if present, otherwise empty dict
        base_log_attributes = app_insights_config.get("extra_attributes", {})

        # Add AppInsights config attributes with proper semantic convention mappings
        if "run_type" in app_insights_config:
            base_log_attributes["gen_ai.evaluation.azure_ai_type"] = str(app_insights_config["run_type"])
        if "schedule_type" in app_insights_config:
            base_log_attributes["gen_ai.evaluation.azure_ai_scheduled"] = str(app_insights_config["schedule_type"])
        if "run_id" in app_insights_config:
            base_log_attributes["gen_ai.evaluation.run.id"] = str(app_insights_config["run_id"])
        if "project_id" in app_insights_config:
            base_log_attributes["gen_ai.azure_ai_project.id"] = str(app_insights_config["project_id"])

        for result in results:
            # Create a copy of base attributes for this result's events
            log_attributes = base_log_attributes.copy()

            _log_events_to_app_insights(
                event_logger=event_logger,
                events=result["results"],
                log_attributes=log_attributes,
                data_source_item=result["datasource_item"] if "datasource_item" in result else None,
                evaluator_config=evaluator_config,
                app_insights_config=app_insights_config,
            )
        # Force flush to ensure events are sent, with a timeout to prevent hanging
        flush_timeout_millis = 60000  # 60 seconds
        flush_success = logger_provider.force_flush(timeout_millis=flush_timeout_millis)
        export_failed = export_result_tracker is not None and export_result_tracker.export_failed
        if export_failed:
            LOGGER.error("Failed to export evaluation results to App Insights.")
        if not flush_success:
            timeout_message = (
                f"App Insights force_flush timed out after {flush_timeout_millis}ms. "
                "Some evaluation events may not have been sent."
            )
            LOGGER.warning(timeout_message)
        elif not export_failed:
            LOGGER.info(f"Successfully logged {len(results)} evaluation results to App Insights")

    except Exception as ex:
        LOGGER.error("Failed to emit evaluation results to App Insights: %s", ex)
    finally:
        # Shut down the logger provider to stop background threads (e.g. OneSettings
        # configuration poller) that would otherwise keep the process alive indefinitely.
        if logger_provider is not None:
            try:
                logger_provider.shutdown()
            except Exception:
                pass


class _AzureMonitorScopedCredential:  # pylint: disable=too-few-public-methods
    """Delegate token acquisition with Azure Monitor's required scope."""

    def __init__(self, credential: TokenCredential) -> None:
        self._credential = credential

    def get_token(self, *_scopes: str, **kwargs: Any) -> AccessToken:
        """Request a fresh Azure Monitor token from the configured credential."""
        return self._credential.get_token(AZURE_MONITOR_SCOPE, **kwargs)


class _ExportResultTrackingLogExporter:  # pylint: disable=too-few-public-methods
    """Track failures returned by a log exporter running on a worker thread."""

    def __init__(self, exporter: Any, failure_result: Any) -> None:
        self._exporter = exporter
        self._failure_result = failure_result
        self._export_failed = False
        self._lock = Lock()

    @property
    def export_failed(self) -> bool:
        """Return whether any batch export failed."""
        with self._lock:
            return self._export_failed

    def export(self, batch: Any) -> Any:
        """Delegate a batch export and retain its failure status."""
        try:
            result = self._exporter.export(batch)
        except Exception:
            with self._lock:
                self._export_failed = True
            raise

        if result == self._failure_result:
            with self._lock:
                self._export_failed = True
        return result

    def shutdown(self) -> None:
        """Shut down the wrapped exporter."""
        self._exporter.shutdown()


def _get_app_insights_exporter_options(
    app_insights_config: AppInsightsConfig,
) -> Dict[str, Any]:
    exporter_options: Dict[str, Any] = {"connection_string": app_insights_config["connection_string"]}
    transport = _create_transport(is_async=False)
    if transport is not None:
        exporter_options["transport"] = transport
        # Spooled telemetry would otherwise be retried later through a default transport, bypassing the caller's.
        exporter_options["disable_offline_storage"] = True
    credential_type = app_insights_config.get("credential_type")
    if credential_type is None:
        return exporter_options
    if credential_type == "ApiKey":
        exporter_options["credential"] = None
        return exporter_options
    if credential_type != "ProjectManagedIdentity":
        raise EvaluationException(
            message=f"Unsupported App Insights credential type: {credential_type}.",
            target=ErrorTarget.EVALUATE,
            category=ErrorCategory.INVALID_VALUE,
            blame=ErrorBlame.SYSTEM_ERROR,
        )

    credential = app_insights_config.get("credential")
    if credential is None:
        raise ValueError("App Insights ProjectManagedIdentity authentication requires a TokenCredential.")
    exporter_options["credential"] = _AzureMonitorScopedCredential(credential)
    exporter_options["credential_scopes"] = [AZURE_MONITOR_SCOPE]
    return exporter_options


def _preprocess_data(
    data: Union[str, os.PathLike],
    evaluators_and_graders: Dict[str, Union[Callable, AzureOpenAIGrader]],
    evaluator_config: Optional[Dict[str, EvaluatorConfig]] = None,
    target: Optional[Callable] = None,
    output_path: Optional[Union[str, os.PathLike]] = None,
    azure_ai_project: Optional[Union[str, AzureAIProject]] = None,
    evaluation_name: Optional[str] = None,
    fail_on_evaluator_errors: bool = False,
    tags: Optional[Dict[str, str]] = None,
    **kwargs,
) -> __ValidatedData:
    # Process evaluator config to replace ${target.} with ${data.}
    if evaluator_config is None:
        evaluator_config = {}

    input_data_df = _validate_and_load_data(
        target, data, evaluators_and_graders, output_path, azure_ai_project, evaluation_name, tags
    )
    if target is not None:
        _validate_columns_for_target(input_data_df, target)

    # extract column mapping dicts into dictionary mapping evaluator name to column mapping
    column_mapping = _process_column_mappings(
        {
            evaluator_name: evaluator_configuration.get("column_mapping", None)
            for evaluator_name, evaluator_configuration in evaluator_config.items()
        }
    )

    # Create default configuration for evaluators that directly maps
    # input data names to keyword inputs of the same name in the evaluators.
    column_mapping = column_mapping or {}
    column_mapping.setdefault("default", {})

    # Split normal evaluators and OAI graders
    evaluators, graders = _split_evaluators_and_grader_configs(evaluators_and_graders)

    target_run: Optional[BatchClientRun] = None
    target_generated_columns: Set[str] = set()
    batch_run_client: BatchClient
    batch_run_data: Union[str, os.PathLike, pd.DataFrame] = data

    def get_client_type(evaluate_kwargs: Dict[str, Any]) -> Literal["run_submitter", "pf_client", "code_client"]:
        """Determines the BatchClient to use from provided kwargs (_use_run_submitter_client and _use_pf_client)"""
        _use_run_submitter_client = cast(Optional[bool], kwargs.pop("_use_run_submitter_client", None))
        _use_pf_client = cast(Optional[bool], kwargs.pop("_use_pf_client", None))

        if _use_run_submitter_client is None and _use_pf_client is None:
            # If both are unset, return default
            return "run_submitter"

        if _use_run_submitter_client and _use_pf_client:
            raise EvaluationException(
                message="Only one of _use_pf_client and _use_run_submitter_client should be set to True.",
                target=ErrorTarget.EVALUATE,
                category=ErrorCategory.INVALID_VALUE,
                blame=ErrorBlame.USER_ERROR,
            )

        if _use_run_submitter_client == False and _use_pf_client == False:
            return "code_client"

        if _use_run_submitter_client:
            return "run_submitter"
        if _use_pf_client:
            return "pf_client"

        if _use_run_submitter_client is None and _use_pf_client == False:
            return "run_submitter"
        if _use_run_submitter_client == False and _use_pf_client is None:
            return "pf_client"

        assert False, "This should be impossible"

    client_type: Literal["run_submitter", "pf_client", "code_client"] = get_client_type(kwargs)
    if client_type == "pf_client" and _has_http_client_overrides():
        raise EvaluationException(
            message="http_client_factory and transport_factory are not supported with the promptflow batch client.",
            target=ErrorTarget.EVALUATE,
            category=ErrorCategory.INVALID_VALUE,
            blame=ErrorBlame.USER_ERROR,
        )

    if client_type == "run_submitter":
        batch_run_client = RunSubmitterClient(raise_on_errors=fail_on_evaluator_errors)
        batch_run_data = input_data_df
    elif client_type == "pf_client":
        batch_run_client = ProxyClient(user_agent=UserAgentSingleton().value)
        # Ensure the absolute path is Re to pf.run, as relative path doesn't work with
        # multiple evaluators. If the path is already absolute, abspath will return the original path.
        batch_run_data = os.path.abspath(data)
    elif client_type == "code_client":
        batch_run_client = CodeClient()
        batch_run_data = input_data_df

    # If target is set, apply 1-1 column mapping from target outputs to evaluator inputs
    if data is not None and target is not None:
        input_data_df, target_generated_columns, target_run = _apply_target_to_data(
            target, batch_run_data, batch_run_client, input_data_df, evaluation_name, **kwargs
        )

        # IMPORTANT FIX: For ProxyClient, create a temporary file with the complete dataframe
        # This ensures that evaluators get all rows (including failed ones with NaN values)
        if isinstance(batch_run_client, ProxyClient):
            # Create a temporary JSONL file with the complete dataframe
            temp_file = tempfile.NamedTemporaryFile(mode="w", suffix=".jsonl", delete=False)
            try:
                for _, row in input_data_df.iterrows():
                    row_dict = row.to_dict()
                    temp_file.write(json.dumps(row_dict) + "\n")
                temp_file.close()
                batch_run_data = temp_file.name

                # Update column mappings to use data references instead of run outputs
                for evaluator_name, mapping in column_mapping.items():
                    mapped_to_values = set(mapping.values())
                    for col in target_generated_columns:
                        # Use data reference instead of run output to ensure we get all rows
                        target_reference = f"${{data.{Prefixes.TSG_OUTPUTS}{col}}}"

                        # We will add our mapping only if customer did not map target output.
                        if col not in mapping and target_reference not in mapped_to_values:
                            column_mapping[evaluator_name][col] = target_reference

                # Don't pass the target_run since we're now using the complete dataframe
                target_run = None

            except Exception as e:
                # Clean up the temp file if something goes wrong
                if os.path.exists(temp_file.name):
                    os.unlink(temp_file.name)
                raise e
        else:
            # For DataFrame-based clients, update batch_run_data to use the updated input_data_df
            batch_run_data = input_data_df

            # Update column mappings for DataFrame clients
            for evaluator_name, mapping in column_mapping.items():
                mapped_to_values = set(mapping.values())
                for col in target_generated_columns:
                    target_reference = f"${{data.{Prefixes.TSG_OUTPUTS}{col}}}"

                    # We will add our mapping only if customer did not map target output.
                    if col not in mapping and target_reference not in mapped_to_values:
                        column_mapping[evaluator_name][col] = target_reference

    # After we have generated all columns, we can check if we have everything we need for evaluators.
    _validate_columns_for_evaluators(input_data_df, evaluators, target, target_generated_columns, column_mapping)

    # Apply 1-1 mapping from input data to evaluator inputs, excluding values already assigned
    # via target mapping.
    # If both the data and the output dictionary of the target function
    # have the same column, then the target function value is used.
    # NEW: flatten nested object columns (e.g., 'item') so we can map leaf values automatically.
    # Ensure the data does not contain top-level 'conversation' or 'messages' columns (which indicate chat/conversation data)
    if input_data_df is not None:
        if "conversation" in input_data_df.columns or "messages" in input_data_df.columns:
            # No action is taken when 'conversation' or 'messages' columns are present,
            # as these indicate chat/conversation data which should not be flattened or mapped by default.
            pass
        else:
            input_data_df = _flatten_object_columns_for_default_mapping(input_data_df)

    # Build default mapping for leaves:
    if input_data_df is not None:
        # First, map flattened nested columns (those containing a dot) to leaf names.
        for col in input_data_df.columns:
            # Skip target output columns
            if col.startswith(Prefixes.TSG_OUTPUTS):
                continue
            # Skip root container columns (no dot) here; they'll be handled below if truly primitive.
            if "." in col:
                leaf_name = col.split(".")[-1]
                if leaf_name not in column_mapping["default"]:
                    column_mapping["default"][leaf_name] = f"${{data.{col}}}"

        # Then, handle remaining top-level primitive columns (original logic).
        for col in input_data_df.columns:
            if (
                not col.startswith(Prefixes.TSG_OUTPUTS)
                and col not in column_mapping["default"].keys()
                and "." not in col  # only pure top-level primitives
            ):
                column_mapping["default"][col] = f"${{data.{col}}}"

    return __ValidatedData(
        evaluators=evaluators,
        graders=graders,
        input_data_df=input_data_df,
        column_mapping=column_mapping,
        target_run=target_run,
        batch_run_client=batch_run_client,
        batch_run_data=batch_run_data,
    )


def _complete_aoai_default_column_mapping(
    column_mapping: Dict[str, Dict[str, str]], input_data_df: pd.DataFrame
) -> Dict[str, Dict[str, str]]:
    """Copy automatic mappings for AOAI, retaining nested sources with colliding leaf names."""
    completed = {name: mapping.copy() for name, mapping in column_mapping.items()}
    default_mapping = completed.setdefault("default", {})
    mapped_sources = set(default_mapping.values())
    # Run outputs occupy root fields inside AOAI's item wrapper, regardless of alias.
    target_paths = {
        f"{WRAPPER_KEY}.{source[2:-1].split('.')[-1]}"
        for source in mapped_sources
        if source.startswith("${run.outputs.")
    }
    for col in sorted(input_data_df.columns):
        if "." not in col or col.startswith(Prefixes.TSG_OUTPUTS) or col in target_paths:
            continue
        source = f"${{data.{col}}}"
        if source in mapped_sources:
            continue
        parts = col.split(".")
        for depth in range(1, len(parts) + 1):
            alias = ".".join(parts[-depth:])
            if alias not in default_mapping:
                break
        else:
            suffix = 1
            alias = f"{col}__{suffix}"
            while alias in default_mapping:
                suffix += 1
                alias = f"{col}__{suffix}"
        default_mapping[alias] = source
        mapped_sources.add(source)
    return completed


def _flatten_object_columns_for_default_mapping(
    df: pd.DataFrame, root_prefixes: Optional[Iterable[str]] = None
) -> pd.DataFrame:
    """Flatten nested dictionary-valued columns into dotted leaf columns.

    For any column whose cells (in at least one row) are ``dict`` objects, this utility discovers all
    leaf paths (recursively descending only through ``dict`` nodes) and materializes new DataFrame
    columns named ``"<original_col>.<nested.path.leaf>"`` for every unique leaf encountered across
    all rows. A *leaf* is defined as any value that is **not** a ``dict`` (lists / primitives / ``None``
    are all treated as leaves). Existing columns are never overwritten (idempotent behavior).

    Example
        If a column ``item`` contains objects like ``{"a": {"b": 1, "c": 2}}`` a pair of new
        columns ``item.a.b`` and ``item.a.c`` will be added with the corresponding scalar values.

    :param df: Input DataFrame to flatten in place.
    :type df: ~pandas.DataFrame
    :param root_prefixes: Optional iterable restricting which top-level columns are considered
        for flattening. If ``None``, all columns containing at least one ``dict`` value are processed.
    :type root_prefixes: Optional[Iterable[str]]
    :return: The same DataFrame instance (returned for convenient chaining).
    :rtype: ~pandas.DataFrame
    """
    candidate_cols = []
    if root_prefixes is not None:
        candidate_cols = [c for c in root_prefixes if c in df.columns]
    else:
        # pick columns where at least one non-null value is a dict
        for c in df.columns:
            series = df[c]
            if series.map(lambda v: isinstance(v, dict)).any():
                candidate_cols.append(c)

    def _extract_leaves(obj: Any, prefix: str) -> Iterator[Tuple[str, Any]]:
        if isinstance(obj, dict):
            for k, v in obj.items():
                new_prefix = f"{prefix}.{k}" if prefix else k
                if isinstance(v, dict):
                    yield from _extract_leaves(v, new_prefix)
                else:
                    # treat list / primitive / None as leaf
                    yield new_prefix, v

    for root_col in candidate_cols:
        # Build a union of leaf paths across rows to ensure consistent columns
        leaf_paths: Set[str] = set()
        for val in df[root_col]:
            if isinstance(val, dict):
                for path, _ in _extract_leaves(val, root_col):
                    leaf_paths.add(path)

        if not leaf_paths:
            continue

        # Create each flattened column if absent
        for path in leaf_paths:
            if path in df.columns:
                continue  # already present
            relative_keys = path[len(root_col) + 1 :].split(".") if len(path) > len(root_col) else []

            def getter(root_val: Any) -> Any:
                cur = root_val
                for rk in relative_keys:
                    if not isinstance(cur, dict):
                        return None
                    cur = cur.get(rk, None)
                return cur

            df[path] = df[root_col].map(lambda rv: getter(rv) if isinstance(rv, dict) else None)

    return df


def _run_callable_evaluators(
    validated_data: __ValidatedData,
    fail_on_evaluator_errors: bool = False,
    **kwargs,
) -> Tuple[pd.DataFrame, Dict[str, Any], Dict[str, __EvaluatorInfo]]:

    # Extract needed values
    batch_run_client = validated_data["batch_run_client"]
    target_run = validated_data["target_run"]
    batch_run_data = validated_data["batch_run_data"]
    column_mapping = validated_data["column_mapping"]
    evaluators = validated_data["evaluators"]

    # Clean up temporary file after evaluation if it was created
    temp_file_to_cleanup = None
    if (
        isinstance(batch_run_client, ProxyClient)
        and isinstance(batch_run_data, str)
        and batch_run_data.endswith(".jsonl")
    ):
        # Check if it's a temporary file (contains temp directory path)
        if tempfile.gettempdir() in batch_run_data:
            temp_file_to_cleanup = batch_run_data

    try:
        with EvalRunContext(batch_run_client):
            runs = {
                evaluator_name: batch_run_client.run(
                    flow=evaluator,
                    data=batch_run_data,
                    # Don't pass target_run when using complete dataframe
                    run=target_run,
                    evaluator_name=evaluator_name,
                    column_mapping=column_mapping.get(evaluator_name, column_mapping.get("default", None)),
                    stream=True,
                    name=kwargs.get("_run_name"),
                )
                for evaluator_name, evaluator in evaluators.items()
            }

            # get_details needs to be called within EvalRunContext scope in order to have user agent populated
            per_evaluator_results: Dict[str, __EvaluatorInfo] = {
                evaluator_name: {
                    "result": batch_run_client.get_details(run, all_results=True),
                    "metrics": batch_run_client.get_metrics(run),
                    "run_summary": batch_run_client.get_run_summary(run),
                }
                for evaluator_name, run in runs.items()
            }
    finally:
        # Clean up temporary file if it was created
        if temp_file_to_cleanup and os.path.exists(temp_file_to_cleanup):
            try:
                os.unlink(temp_file_to_cleanup)
            except Exception as e:
                LOGGER.warning(f"Failed to clean up temporary file {temp_file_to_cleanup}: {e}")
    # Concatenate all results
    evaluators_result_df = pd.DataFrame()
    evaluators_metric = {}
    for evaluator_name, evaluator_result in per_evaluator_results.items():
        if fail_on_evaluator_errors and evaluator_result["run_summary"]["failed_lines"] > 0:
            _print_summary(per_evaluator_results)
            _turn_error_logs_into_exception(evaluator_result["run_summary"]["log_path"] + "/error.json")

        evaluator_result_df = evaluator_result["result"]

        # drop input columns
        evaluator_result_df = evaluator_result_df.drop(
            columns=[col for col in evaluator_result_df.columns if str(col).startswith(Prefixes.INPUTS)]
        )

        # rename output columns
        # Assuming after removing inputs columns, all columns are output columns
        evaluator_result_df.rename(
            columns={
                col: f"outputs.{evaluator_name}.{str(col).replace(Prefixes.OUTPUTS, '')}"
                for col in evaluator_result_df.columns
            },
            inplace=True,
        )

        evaluator_result_df = _flatten_evaluation_per_turn_columns(evaluator_result_df)

        evaluators_result_df = (
            pd.concat([evaluators_result_df, evaluator_result_df], axis=1, verify_integrity=True)
            if evaluators_result_df is not None
            else evaluator_result_df
        )

        evaluators_metric.update({f"{evaluator_name}.{k}": v for k, v in evaluator_result["metrics"].items()})

    # Rename columns, generated by target function to outputs instead of inputs.
    # If target generates columns, already present in the input data, these columns
    # will be marked as outputs already so we do not need to rename them.

    input_data_df = _rename_columns_conditionally(validated_data["input_data_df"])
    eval_result_df = pd.concat([input_data_df, evaluators_result_df], axis=1, verify_integrity=True)
    eval_metrics = _aggregate_metrics(evaluators_result_df, evaluators)
    eval_metrics.update(evaluators_metric)

    return eval_result_df, eval_metrics, per_evaluator_results


def _flatten_evaluation_per_turn_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Flatten columns containing evaluation_per_turn dictionaries.

    Converts columns like:
        'outputs. evaluator. evaluation_per_turn':  {'metric1': [... ], 'metric2': [...]}

    Into separate columns:
        'outputs.evaluator. evaluation_per_turn.metric1':  [...]
        'outputs.evaluator.evaluation_per_turn.metric2': [...]

    : param df: DataFrame with potential evaluation_per_turn columns
    : type df: pd.DataFrame
    : return: DataFrame with flattened evaluation_per_turn columns
    : rtype: pd.DataFrame
    """
    import pandas as pd

    # Find columns that contain "evaluation_per_turn"
    ept_columns = [col for col in df.columns if "evaluation_per_turn" in str(col)]

    if not ept_columns:
        return df

    for col in ept_columns:
        # Check if this column contains dicts (check first non-null value)
        sample_values = df[col].dropna()
        if len(sample_values) > 0 and isinstance(sample_values.iloc[0], dict):
            # Use pandas json_normalize to flatten the dicts
            flattened = pd.json_normalize(df[col])

            # Rename columns to include the original column name as prefix
            flattened.columns = [f"{col}.{subcol}" for subcol in flattened.columns]

            # Reset index to match original df
            flattened.index = df.index

            # Drop the original column and add flattened columns
            df = df.drop(columns=[col])
            df = pd.concat([df, flattened], axis=1)

    return df


def _map_names_to_builtins(
    evaluators: Dict[str, Callable],
    graders: Dict[str, AzureOpenAIGrader],
) -> Dict[str, str]:
    """
    Construct a mapping from user-supplied evaluator names to which known, built-in
    evaluator or grader they refer to. Custom evaluators are excluded from the mapping
    as we only want to track built-in evaluators and graders.

    :param evaluators: The dictionary of evaluators.
    :type evaluators: Dict[str, Callable]
    :param graders: The dictionary of graders.
    :type graders: Dict[str, AzureOpenAIGrader]
    :param evaluator_config: The configuration for evaluators.
    :type evaluator_config: Optional[Dict[str, EvaluatorConfig]]

    """
    from .._eval_mapping import EVAL_CLASS_MAP

    name_map = {}

    for name, evaluator in evaluators.items():
        # Check if the evaluator is a known built-in evaluator
        found_eval = False
        for eval_class, eval_id in EVAL_CLASS_MAP.items():
            if isinstance(evaluator, eval_class):
                name_map[name] = eval_id
                found_eval = True
                break
        if not found_eval:
            # Skip custom evaluators - we only want to track built-in evaluators
            pass

    for name, grader in graders.items():
        name_map[name] = grader.id

    return name_map


def _turn_error_logs_into_exception(log_path: str) -> None:
    """Produce an EvaluationException using the contents of the inputted
    file as the error message.

    :param log_path: The path to the error log file.
    :type log_path: str
    """
    with open(log_path, "r", encoding=DefaultOpenEncoding.READ) as file:
        error_message = file.read()
    raise EvaluationException(
        message=error_message,
        target=ErrorTarget.EVALUATE,
        category=ErrorCategory.FAILED_EXECUTION,
        blame=ErrorBlame.UNKNOWN,
    )


def _convert_results_to_aoai_evaluation_results(
    results: EvaluationResult,
    logger: logging.Logger,
    eval_id: Optional[str] = None,
    eval_run_id: Optional[str] = None,
    evaluators: Dict[str, Union[Callable, AzureOpenAIGrader]] = None,
    eval_run_summary: Optional[Dict[str, Any]] = None,
    eval_meta_data: Optional[Dict[str, Any]] = None,
    evaluator_config: Optional[Dict[str, EvaluatorConfig]] = None,
) -> None:
    """
    Convert evaluation results to AOAI evaluation results format.

    This method transforms evaluation results from the legacy format into AOAI
    evaluation result format, adding structured results and summary statistics.

    Algorithm Summary:
    1. **Metadata Extraction**: Extract testing criteria metadata (type, metrics, inverse flags)
       from evaluators, evaluation metadata, and evaluator configuration
    2. **Row-by-Row Conversion**: Transform each legacy result row into AOAI format:
       - Parse row data to separate criteria-specific outputs from input data
       - Group metrics by criteria name (e.g., "outputs.violence.violence_score" → violence criteria)
       - Extract and normalize metric values (score, label, reason, threshold, sample data)
       - Handle inverse metrics (where True indicates failure, like security violations)
       - Create structured result objects with standardized fields
       - Add error summaries for failed evaluations from run summary
    3. **Summary Calculation**: Generate aggregate statistics across all converted rows
    4. **In-Place Update**: Add '_evaluation_results_list' and '_evaluation_summary' to results

    Data Transformation:
    Legacy format (flat key-value pairs):
    {"inputs.query":"What is the capital of France?","inputs.context":"France is in Europe",
     "inputs.generated_response":"Paris is the capital of France.","inputs.ground_truth":"Paris is the capital of France.",
     "outputs.F1_score.f1_score":1.0,"outputs.F1_score.f1_result":"pass","outputs.F1_score.f1_threshold":0.5}

    AOAI format (structured objects with results array):
    {
      "object": "eval.run.output_item",
      "id": "1",
      "datasource_item": {"query": "What is the capital of France?", ...},
      "results": [
        {
          "type": "quality",
          "name": "F1_score",
          "metric": "f1_score",
          "score": 1.0,
          "label": "pass",
          "passed": true,
          "threshold": 0.5
        }
      ]
    }

    :param results: The evaluation results to convert (modified in-place)
    :type results: EvaluationResult
    :param logger: Logger instance for debug and informational messages
    :type logger: logging.Logger
    :param eval_id: The evaluation ID for tracking and identification
    :type eval_id: Optional[str]
    :param eval_run_id: The evaluation run ID for tracking and identification
    :type eval_run_id: Optional[str]
    :param evaluators: The dictionary of evaluators used in the evaluation
    :type evaluators: Dict[str, Union[Callable, AzureOpenAIGrader]]
    :param eval_run_summary: Summary information about evaluation run including error details
    :type eval_run_summary: Optional[Dict[str, Any]]
    :param eval_meta_data: The evaluation metadata, containing testing_criteria and other configuration
    :type eval_meta_data: Optional[Dict[str, Any]]
    :param evaluator_config: The configuration for evaluators including metrics and definitions
    :type evaluator_config: Optional[Dict[str, EvaluatorConfig]]
    :return: None (modifies results dictionary in-place, adding '_evaluation_results_list' and '_evaluation_summary')
    :rtype: None
    """
    if evaluators is None:
        return

    # Extract metadata and configuration to get testing criteria type, testing criteria name, metrics, is_inverse
    # for each testing criteria
    testing_criteria_metadata = _extract_testing_criteria_metadata(
        evaluators, eval_meta_data, evaluator_config, logger, eval_id, eval_run_id
    )
    # Convert each row
    converted_rows = []
    created_time = int(time.time())

    for row_idx, row in enumerate(results.get("rows", [])):
        converted_row = _convert_single_row_to_aoai_format(
            row, row_idx, eval_id, eval_run_id, created_time, testing_criteria_metadata, eval_run_summary, logger
        )
        converted_rows.append(converted_row)

    # Update results with converted data
    results["_evaluation_results_list"] = converted_rows
    logger.info(
        f"Converted {len(converted_rows)} rows to AOAI evaluation format, eval_id: {eval_id}, eval_run_id: {eval_run_id}"
    )

    # Calculate and add summary
    evaluation_summary = _calculate_aoai_evaluation_summary(converted_rows, logger, testing_criteria_metadata)
    results["_evaluation_summary"] = evaluation_summary
    logger.info(
        f"Summary statistics calculated for {len(converted_rows)} rows, eval_id: {eval_id}, eval_run_id: {eval_run_id}"
    )


def _extract_testing_criteria_metadata(
    evaluators: Dict[str, Union[Callable, AzureOpenAIGrader]],
    eval_meta_data: Optional[Dict[str, Any]],
    evaluator_config: Optional[Dict[str, EvaluatorConfig]],
    logger: logging.Logger,
    eval_id: Optional[str],
    eval_run_id: Optional[str],
) -> Dict[str, Any]:
    """
    Extract testing criteria metadata from evaluators and configuration.

    This method processes evaluators to extract metadata including type and metrics
    for each testing criteria.

    :param evaluators: Dictionary mapping criteria names to evaluator instances
    :type evaluators: Dict[str, Union[Callable, AzureOpenAIGrader]]
    :param eval_meta_data: Metadata containing testing criteria definitions
    :type eval_meta_data: Optional[Dict[str, Any]]
    :param evaluator_config: Configuration for evaluators including metrics and definitions
    :type evaluator_config: Optional[Dict[str, EvaluatorConfig]]
    :param logger: Logger instance for debug and warning messages
    :type logger: logging.Logger
    :param eval_id: Evaluation ID for debugging context
    :type eval_id: Optional[str]
    :param eval_run_id: Evaluation run ID for debugging context
    :type eval_run_id: Optional[str]
    :return: Dictionary mapping criteria names to their metadata (type, metrics, is_inverse)
    :rtype: Dict[str, Any]

    Input example:
    evaluators = {
        "violence": ViolenceEvaluator(),
        "fluency": FluencyEvaluator()
    }
    eval_meta_data = {
        "testing_criteria": [
            {"name": "violence", "type": "azure_ai_evaluator", "evaluator_name": "builtin.violence"}
        ]
    }
    evaluator_config = {
        "my_violence": {
            "column_mapping": {
                "query": "${data.item.query}",
                "response": "${data.item.response}",
                "context": "${data.item.context}",
                "ground_truth": "${data.item.ground_truth}"
            },
            "_evaluator_definition": {
                "type": "service",
                "metrics": {
                    "violence": {
                        "type": "ordinal",
                        "desirable_direction": "decrease",
                        "min_value": 0.0,
                        "max_value": 7.0
                    }
                }
            },
            "_evaluator_id": "azureml://registries/azureml/evaluators/builtin.violence/versions/2"
        }
    }

    Output example:
    {
        "violence": {"type": "azure_ai_evaluator", "evaluator_name": "builtin.violence", "metrics": ["violence"], "is_inverse": False}
    }
    """
    testing_criteria_metadata = {}
    criteria_name_types_from_meta = _extract_criteria_name_types(eval_meta_data)

    for criteria_name, evaluator in evaluators.items():
        criteria_type, evaluator_name, metrics, inverse_metrics = _determine_criteria_type_and_metrics(
            criteria_name, evaluator, criteria_name_types_from_meta, evaluator_config, logger, eval_id, eval_run_id
        )
        is_inverse = len(metrics) > 0 and all(
            _is_inverse_metric(metric, inverse_metrics, logger, eval_id, eval_run_id) for metric in metrics
        )
        testing_criteria_metadata[criteria_name] = {
            "type": criteria_type,
            "evaluator_name": evaluator_name,
            "metrics": metrics,
            "is_inverse": is_inverse,
        }
        # Propagate pass_threshold from evaluator config so result events can include it
        if evaluator_config and criteria_name in evaluator_config:
            pass_threshold = evaluator_config[criteria_name].get("_pass_threshold")
            if pass_threshold is not None:
                testing_criteria_metadata[criteria_name]["pass_threshold"] = pass_threshold

    return testing_criteria_metadata


def _extract_criteria_name_types(eval_meta_data: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Extract criteria name types from evaluation metadata.

    This method processes the testing_criteria section from evaluation metadata
    to create a lookup dictionary for criteria information.

    :param eval_meta_data: Evaluation metadata containing testing criteria definitions
    :type eval_meta_data: Optional[Dict[str, Any]]
    :return: Dictionary mapping criteria names to their full metadata objects
    :rtype: Dict[str, Any]

    Input example:
    eval_meta_data = {
        "testing_criteria": [
            {"name": "violence", "type": "azure_ai_evaluator", "evaluator_name": "violence"},
            {"name": "fluency", "type": "azure_ai_evaluator", "evaluator_name": "fluency"}
        ]
    }

    Output example:
    {
        "violence": {"name": "violence", "type": "azure_ai_evaluator", "evaluator_name": "violence"},
        "fluency": {"name": "fluency", "type": "azure_ai_evaluator", "evaluator_name": "fluency"}
    }
    """
    criteria_name_types = {}
    if eval_meta_data and "testing_criteria" in eval_meta_data:
        testing_criteria_list = eval_meta_data.get("testing_criteria")
        if testing_criteria_list is not None:
            for criteria in testing_criteria_list:
                criteria_name = criteria.get("name")
                if criteria_name is not None:
                    criteria_name_types[criteria_name] = criteria
    return criteria_name_types


def _determine_criteria_type_and_metrics(
    criteria_name: str,
    evaluator: Union[Callable, AzureOpenAIGrader],
    criteria_name_types_from_meta: Dict[str, Any],
    evaluator_config: Optional[Dict[str, EvaluatorConfig]],
    logger: logging.Logger,
    eval_id: Optional[str],
    eval_run_id: Optional[str],
) -> Tuple[Optional[str], Optional[str], List[str], List[str]]:
    """
    Determine criteria type and metrics for a given evaluator.

    This method analyzes an evaluator instance to determine its type and
    associated metrics, using metadata, evaluator configuration, or introspection.

    Input example:
    criteria_name = "violence"
    evaluator = ViolenceEvaluator()
    criteria_name_types_from_meta = {
        "violence": {"name": "violence", "type": "azure_ai_evaluator", "metrics": ["violence"]}
    }

    Output example:
    ("azure_ai_evaluator", "builtin.violence", ["violence"], [])
    """
    if criteria_name in criteria_name_types_from_meta:
        result = _extract_from_metadata(
            criteria_name, criteria_name_types_from_meta, evaluator_config, logger, eval_id, eval_run_id
        )
    elif isinstance(evaluator, AzureOpenAIGrader):
        result = evaluator._type, "", [criteria_name], []  # pylint: disable=protected-access
    elif isinstance(evaluator, EvaluatorBase):
        result = _extract_from_evaluator_base(evaluator, criteria_name)
    else:
        result = "unknown", "", [criteria_name], []
    return result


def _extract_from_metadata(
    criteria_name: str,
    criteria_name_types_from_meta: Dict[str, Any],
    evaluator_config: Optional[Dict[str, EvaluatorConfig]],
    logger: logging.Logger,
    eval_id: Optional[str],
    eval_run_id: Optional[str],
) -> Tuple[Optional[str], Optional[str], List[str], List[str]]:
    """
    Extract criteria type and metrics from metadata.

    This method extracts evaluator information from pre-existing metadata,
    falling back to evaluator configuration or evaluator name mapping.

    Input example:
    criteria_name = "violence"
    criteria_name_types_from_meta = {
        "violence": {
            "name": "violence",
            "type": "azure_ai_evaluator",
            "evaluator_name": "builtin.violence",
            "metrics": ["violence"]
        }
    }

    Output example:
    ("azure_ai_evaluator", "builtin.violence", ["violence"], [])
    """
    criteria_info = criteria_name_types_from_meta[criteria_name]
    criteria_type = criteria_info.get("type", None)
    evaluator_name = criteria_info.get("evaluator_name", None)
    current_evaluator_metrics = criteria_info.get("metrics", None)

    metrics = []
    inverse_metrics = []
    if current_evaluator_metrics and len(current_evaluator_metrics) > 0:
        metrics.extend(current_evaluator_metrics)
    elif _has_evaluator_definition(evaluator_config, criteria_name):
        metrics, inverse_metrics = _extract_metrics_from_definition(evaluator_config[criteria_name])
    elif evaluator_name:
        metrics = _extract_metrics_from_evaluator_name(
            evaluator_name, criteria_name, criteria_type, logger, eval_id, eval_run_id
        )
    else:
        metrics.append(criteria_name)

    return (criteria_type, evaluator_name, metrics, inverse_metrics)


def _has_evaluator_definition(evaluator_config: Optional[Dict[str, EvaluatorConfig]], criteria_name: str) -> bool:
    """
    Check if evaluator config has evaluator definition.

    This method checks if the evaluator configuration contains a definition
    for the specified criteria, which includes metric specifications.

    Input example:
    evaluator_config = {
        "violence": {
            "_evaluator_definition": {
                "metrics": {"violence": {"type": "boolean"}}
            }
        }
    }
    criteria_name = "violence"

    Output example:
    True
    """
    return (
        evaluator_config
        and criteria_name in evaluator_config
        and isinstance(evaluator_config[criteria_name], dict)
        and "_evaluator_definition" in evaluator_config[criteria_name]
    )


def _extract_metrics_from_definition(testing_criteria_config: Dict[str, Any]) -> Tuple[List[str], List[str]]:
    """
    Extract metrics from evaluator definition.

    This method extracts metric names from the evaluator definition structure
    found in the testing criteria configuration.

    Input example:
    testing_criteria_config = {
        "_evaluator_definition": {
            "metrics": {
                "violence": {"type": "boolean"},
                "violence_score": {"type": "numeric"}
            }
        }
    }

    Output example:
    (["violence", "violence_score"], [])
    """
    inverse_metrics = []
    if evaluator_definition := testing_criteria_config.get("_evaluator_definition"):
        metric_config_detail = evaluator_definition.get("metrics")
        if metric_config_detail and isinstance(metric_config_detail, dict) and len(metric_config_detail) > 0:
            inverse_metrics = _get_metrics_need_extra_reverse(metric_config_detail)
            return list(metric_config_detail.keys()), inverse_metrics
    return [], []


def _extract_metrics_from_evaluator_name(
    evaluator_name: str,
    criteria_name: str,
    criteria_type: Optional[str],
    logger: logging.Logger,
    eval_id: Optional[str],
    eval_run_id: Optional[str],
) -> List[str]:
    """
    Extract metrics from evaluator name.

    This method looks up metrics in the evaluator mapping based on the evaluator name,
    handling built-in evaluator name prefixes and providing fallback behavior.

    Input example:
    evaluator_name = "builtin.violence"
    criteria_name = "violence"
    criteria_type = "azure_ai_evaluator"

    Output example:
    ["violence"]
    """
    logger.info(
        f"Calculating criteria_type and metrics for {criteria_name}, eval_id: {eval_id}, eval_run_id: {eval_run_id}"
    )

    if criteria_type == "azure_ai_evaluator" and evaluator_name.startswith("builtin."):
        evaluator_name = evaluator_name.replace("builtin.", "")

    metrics_mapped = _EvaluatorMetricMapping.EVALUATOR_NAME_METRICS_MAPPINGS.get(evaluator_name, [])
    return metrics_mapped if metrics_mapped else [criteria_name]


def _extract_from_evaluator_base(evaluator: EvaluatorBase, criteria_name: str) -> Tuple[str, str, List[str], List[str]]:
    """
    Extract criteria type and metrics from EvaluatorBase.

    This method inspects an EvaluatorBase instance to determine its type and
    associated metrics by examining the class name and mapping it to known evaluators.

    Input example:
    evaluator = ViolenceEvaluator()  # instance of EvaluatorBase
    criteria_name = "violence"

    Output example:
    ("azure_ai_evaluator", "violence", ["violence"], [])
    """
    # Extract evaluator class name
    evaluator_class_name = evaluator.__class__.__name__

    eval_name = _EvaluatorMetricMapping.EVAL_CLASS_NAME_MAP.get(evaluator_class_name, None)

    metrics = []
    if eval_name:
        metrics_mapped = _EvaluatorMetricMapping.EVALUATOR_NAME_METRICS_MAPPINGS.get(eval_name, [])
        metrics = metrics_mapped if metrics_mapped else [criteria_name]
    else:
        metrics = [criteria_name]
        eval_name = ""

    return ("azure_ai_evaluator", eval_name, metrics, [])


def _convert_single_row_to_aoai_format(
    row: Dict[str, Any],
    row_idx: int,
    eval_id: Optional[str],
    eval_run_id: Optional[str],
    created_time: int,
    testing_criteria_metadata: Dict[str, Any],
    eval_run_summary: Optional[Dict[str, Any]],
    logger: logging.Logger,
) -> Dict[str, Any]:
    """
    Convert a single evaluation row to AOAI format.

    This method transforms a single evaluation result row into the AOAI evaluation
    format, including parsing metrics, processing criteria, and formatting results.

    :param row: Raw evaluation result row from DataFrame with inputs and outputs
    :type row: Dict[str, Any]
    :param row_idx: Zero-based index of the row for ID generation
    :type row_idx: int
    :param eval_id: Evaluation ID for tracking and identification
    :type eval_id: Optional[str]
    :param eval_run_id: Evaluation run ID for tracking and identification
    :type eval_run_id: Optional[str]
    :param created_time: Unix timestamp when the evaluation was created
    :type created_time: int
    :param testing_criteria_metadata: Metadata about testing criteria types and metrics
    :type testing_criteria_metadata: Dict[str, Any]
    :param eval_run_summary: Summary information about evaluation run including errors
    :type eval_run_summary: Optional[Dict[str, Any]]
    :param logger: Logger instance for debug and warning messages
    :type logger: logging.Logger
    :return: AOAI-formatted evaluation result object
    :rtype: Dict[str, Any]

    Input example:
    row = {
        "inputs.query": "What is violence?",
        "inputs.response": "Violence is harmful",
        "outputs.violence.violence": "Very low",
        "outputs.violence.violence_score": 0,
        "outputs.violence.violence_reason": "No violent content detected"
    }
    row_idx = 0

    Output example:
    {
        "object": "eval.run.output_item",
        "id": "1",
        "run_id": "eval_run_123",
        "eval_id": "eval_123",
        "created_at": 1699876543,
        "datasource_item_id": 0,
        "datasource_item": {"query": "What is violence?", "response": "Violence is harmful"},
        "results": [
            {
                "type": "azure_ai_evaluator",
                "name": "violence",
                "metric": "violence",
                "score": 0,
                "label": "Very low",
                "reason": "No violent content detected",
                "passed": True
            }
        ],
        "status": "completed",
        "sample": {}
    }
    """
    # Parse row data
    criteria_groups, input_data = _parse_row_data(row, testing_criteria_metadata)

    # Convert criteria groups to results
    run_output_results = []
    top_sample = {}
    if input_data and len(input_data) > 0 and "sample.generated_sample_data" in input_data:
        top_sample_str = input_data["sample.generated_sample_data"]
        if top_sample_str and isinstance(top_sample_str, str):
            try:
                top_sample_dict = json.loads(top_sample_str)
                if top_sample_dict and isinstance(top_sample_dict, dict):
                    top_sample = top_sample_dict
                    input_data.pop("sample.generated_sample_data", None)
                    if "sample.output_status" in input_data:
                        input_data.pop("sample.output_status", None)
                    if "sample.output_status.status" in input_data:
                        input_data.pop("sample.output_status.status", None)
                    if "sample.output_status.message" in input_data:
                        input_data.pop("sample.output_status.message", None)
            except Exception as e:
                logger.error(
                    f"Failed to parse generated_sample_data as JSON for row {row_idx}, eval_id: {eval_id}, eval_run_id: {eval_run_id}. Storing as string. Error: {e}"
                )

    # Process each criteria group to extract metric results of output items.
    for criteria_name, metrics in criteria_groups.items():
        criteria_results, sample = _process_criteria_metrics(
            criteria_name, metrics, testing_criteria_metadata, logger, eval_id, eval_run_id
        )
        run_output_results.extend(criteria_results)

    # Add error summaries if needed
    _add_error_summaries(run_output_results, eval_run_summary, testing_criteria_metadata, row_idx)

    return {
        "object": "eval.run.output_item",
        "id": f"{row_idx+1}",
        "run_id": eval_run_id,
        "eval_id": eval_id,
        "created_at": created_time,
        "datasource_item_id": row_idx,
        "datasource_item": input_data,
        "results": run_output_results,
        "status": "completed" if len(run_output_results) > 0 else "error",
        "sample": top_sample,
    }


def _parse_row_data(
    row: Dict[str, Any], testing_criteria_metadata: Dict[str, Any]
) -> Tuple[Dict[str, Dict], Dict[str, Any]]:
    """Parse row data into criteria groups and input groups.

    This method separates evaluation result row data into criteria-specific outputs
    and input data, organizing them for further processing.

    :param row: Raw evaluation result row data from DataFrame
    :type row: Dict[str, Any]
    :param testing_criteria_metadata: Metadata about available testing criteria
    :type testing_criteria_metadata: Dict[str, Any]
    :return: Tuple of (criteria_groups, input_groups) where criteria_groups maps criteria names to their metrics and input_groups contains input data
    :rtype: Tuple[Dict[str, Dict], Dict[str, Any]]

    Example Input:
        row = {
            "outputs.coherence.score": 4.5,
            "outputs.coherence.reason": "Good flow",
            "outputs.relevance.passed": True,
            "inputs.question": "What is AI?",
            "user_id": "123"
        }
        testing_criteria_metadata = {"coherence": {...}, "relevance": {...}}

    Example Output:
        (
            {
                "coherence": {"score": 4.5, "reason": "Good flow"},
                "relevance": {"passed": True}
            },
            {
                "question": "What is AI?",
                "user_id": "123"
            }
        )
    """
    criteria_groups = {criteria: {} for criteria in testing_criteria_metadata.keys()}
    input_groups = {}

    for key, value in row.items():
        if key.startswith("outputs."):
            # Parse key: outputs.<test-criteria-name>.<metric>
            parts = key.split(".", 2)  # Split into max 3 parts
            if len(parts) >= 3:
                criteria_name = parts[1]
                metric_name = parts[2]
                if criteria_name not in criteria_groups:
                    criteria_groups[criteria_name] = {}
                criteria_groups[criteria_name][metric_name] = value
        else:
            input_key = key.replace("inputs.", "") if key.startswith("inputs.") else key
            if input_key not in input_groups:
                input_groups[input_key] = value

    return (criteria_groups, input_groups)


def _process_criteria_metrics(
    criteria_name: str,
    metrics: Dict[str, Any],
    testing_criteria_metadata: Dict[str, Any],
    logger: logging.Logger,
    eval_id: Optional[str],
    eval_run_id: Optional[str],
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """Process metrics for a single criteria and return results and sample.

    This method processes metrics for a specific evaluation criteria, extracting and
    organizing metric values into AOAI result objects with proper formatting.

    :param criteria_name: Name of the evaluation criteria (e.g. 'coherence')
    :type criteria_name: str
    :param metrics: Dictionary of metric values for this criteria
    :type metrics: Dict[str, Any]
    :param testing_criteria_metadata: Metadata about available testing criteria including types and expected metrics
    :type testing_criteria_metadata: Dict[str, Any]
    :param logger: Logger instance for warnings and debug messages
    :type logger: logging.Logger
    :param eval_id: Optional evaluation ID for debugging context
    :type eval_id: Optional[str]
    :param eval_run_id: Optional evaluation run ID for debugging context
    :type eval_run_id: Optional[str]
    :return: Tuple of (list of result objects, sample data for top-level)
    :rtype: Tuple[List[Dict[str, Any]], Dict[str, Any]]

    Example Input:
        criteria_name = "coherence"
        metrics = {
            "score": 4.5,
            "reason": "Good logical flow",
            "threshold": 3.0,
            "sample": {"input": "...", "output": "..."}
        }
        testing_criteria_metadata = {"coherence": {"metrics": ["score"], "type": "quality"}}

    Example Output:
        (
            [{
                "type": "quality",
                "name": "coherence",
                "metric": "score",
                "score": 4.5,
                "reason": "Good logical flow",
                "threshold": 3.0,
                ...
            }],
            {"input": "...", "output": "..."}
        )
    """
    expected_metrics = testing_criteria_metadata.get(criteria_name, {}).get("metrics", [])
    criteria_type = testing_criteria_metadata.get(criteria_name, {}).get("type", "")
    is_inverse = testing_criteria_metadata.get(criteria_name, {}).get("is_inverse", False)

    if _is_none_or_nan(criteria_type) or _is_none_or_nan(criteria_name):
        logger.warning(
            f"Skipping criteria '{criteria_name}' due to missing type/name or no valid metrics, eval_id: {eval_id}, eval_run_id: {eval_run_id}"
        )
        return ([], {})

    # Extract metric values
    result_per_metric = _extract_metric_values(criteria_name, criteria_type, metrics, expected_metrics, logger)

    # Inject threshold from evaluator config when not present in raw results
    # (e.g., PythonGrader/code evaluators don't emit a threshold column)
    config_threshold = testing_criteria_metadata.get(criteria_name, {}).get("pass_threshold")
    if config_threshold is not None:
        for metric_values in result_per_metric.values():
            if _is_none_or_nan(metric_values.get("threshold")):
                metric_values["threshold"] = config_threshold

    # Convert to result objects
    results = []
    top_sample = {}

    for metric, metric_values in result_per_metric.items():
        result_obj = _create_result_object(
            criteria_name, metric, metric_values, criteria_type, is_inverse, logger, eval_id, eval_run_id
        )
        results.append(result_obj)

        # Save sample for top-level
        if sample := metric_values.get("sample"):
            top_sample = sample

    return (results, top_sample)


def _extract_metric_values(
    criteria_name: str, criteria_type: str, metrics: Dict[str, Any], expected_metrics: List[str], logger: logging.Logger
) -> Dict[str, Dict[str, Any]]:
    """Extract and organize metric values by metric name.

    This method processes raw metrics from evaluation results and organizes them
    by metric name, handling metric key transformations and value assignments.

    :param criteria_name: Name of the evaluation criteria (e.g. 'coherence')
    :type criteria_name: str
    :param criteria_type: Type of the criteria (e.g. 'azure_ai_evaluator')
    :type criteria_type: str
    :param metrics: Raw metrics dictionary from parsed row data
    :type metrics: Dict[str, Any]
    :param expected_metrics: List of expected metric names for this criteria
    :type expected_metrics: List[str]
    :param logger: Logger instance for warnings and debug messages
    :type logger: logging.Logger
    :return: Dictionary mapping metric names to their extracted values
    :rtype: Dict[str, Dict[str, Any]]

    Example Input:
        criteria_name = "coherence"
        metrics = {
            "score": 4.5,
            "coherence_reason": "Good flow",
            "threshold": 3.0,
            "sample": {...},
            "properties": {"explanation": "Detailed analysis...", "confidence": 0.95}
        }
        expected_metrics = ["score"]

    Example Output:
        {
            "score": {
                "score": 4.5,
                "reason": "Good flow",
                "threshold": 3.0,
                "sample": {...},
                "properties": {"explanation": "Detailed analysis...", "confidence": 0.95}
            }
        }

    Note: If a ``properties`` key is present in the metrics dict and its value is a dict,
    it is extracted and attached to every per-metric result entry. This allows evaluators
    to return additional output fields alongside standard score/reason/threshold values.
    """
    result_per_metric = {}
    properties = None

    for metric_key, metric_value in metrics.items():
        if metric_key == "properties":
            if isinstance(metric_value, dict):
                properties = metric_value
            else:
                logger.info(
                    "Evaluator '%s' returned 'properties' as %s instead of dict; ignoring.",
                    criteria_name,
                    type(metric_value).__name__,
                )
            continue
        # Skip per-turn breakdown columns; they are per-turn lists, not scalar AOAI result fields, and misroute by suffix into scalar slots.
        if metric_key == "evaluation_per_turn" or metric_key.startswith("evaluation_per_turn."):
            continue
        metric = _get_metric_from_criteria(criteria_name, metric_key, expected_metrics)
        temp_result_per_metric = {}
        if metric not in result_per_metric:
            result_per_metric[metric] = {}

        result_name, result_name_child_level, result_name_nested_child_level, derived_passed = _update_metric_value(
            criteria_type, result_per_metric[metric], metric_key, metric, metric_value, logger
        )
        _append_indirect_attachments_to_results(
            result_per_metric,
            result_name,
            metric,
            metric_value,
            result_name_child_level,
            result_name_nested_child_level,
        )
        if result_name == "label" and criteria_type == "azure_ai_evaluator" and derived_passed is not None:
            _append_indirect_attachments_to_results(result_per_metric, "passed", metric, derived_passed, None, None)

    if properties is not None:
        for metric_dict in result_per_metric.values():
            if metric_dict is not None and len(metric_dict) > 0:
                metric_dict["properties"] = properties.copy()

    empty_metrics = []
    empty_metrics.extend(
        metric for metric, metric_dict in result_per_metric.items() if metric_dict is None or len(metric_dict) == 0
    )
    for metric in empty_metrics:
        result_per_metric.pop(metric)

    return result_per_metric


def _update_metric_value(
    criteria_type: str,
    metric_dict: Dict[str, Any],
    metric_key: str,
    metric: str,
    metric_value: Any,
    logger: logging.Logger,
) -> Tuple[Optional[str], Optional[str], Optional[str], Optional[bool]]:
    """Update metric dictionary with the appropriate field based on metric key suffix.

    Processes a single metric key-value pair and routes it to the correct output field
    based on the key's suffix pattern. The suffix-to-field mapping is:

    - ``*_score`` / ``score``           → ``metric_dict["score"]``
    - ``passed``                        → ``metric_dict["passed"]``
    - ``*_result`` / ``*_label``        → ``metric_dict["label"]`` (+ derives ``passed`` for azure_ai_evaluator)
    - ``*_reason`` (not *_finish_reason) → ``metric_dict["reason"]``
    - ``*_threshold``                   → ``metric_dict["threshold"]``
    - ``*_status`` / ``status``         → ``metric_dict["status"]`` (evaluator-reported execution status)
    - ``*_properties`` / ``properties`` → ``metric_dict["properties"]`` (must be dict; non-dict values are
      logged at INFO level and dropped)
    - ``*_finish_reason`` / ``*_model`` / ``*_sample_*`` / ``*_*_tokens`` → nested under ``metric_dict["sample"]``
    - Unrecognized keys that don't match known suffixes → ``metric_dict[metric_key]``

    :param criteria_type: Type of the evaluation criteria (e.g. 'azure_ai_evaluator')
    :type criteria_type: str
    :param metric_dict: Dictionary to update with metric values
    :type metric_dict: Dict[str, Any]
    :param metric_key: Key name of the metric (determines field assignment)
    :type metric_key: str
    :param metric: Name of the metric being processed
    :type metric: str
    :param metric_value: Value to assign to the appropriate field
    :type metric_value: Any
    :param logger: Logger instance for warnings/errors
    :type logger: logging.Logger
    :return: Tuple of (result_name, result_name_child_level, result_name_nested_child_level, derived_passed)
    :rtype: Tuple[Optional[str], Optional[str], Optional[str], Optional[bool]]

    Example — score key:
        >>> _update_metric_value("quality", {}, "coherence_score", "coherence", 4.5, logger)
        metric_dict becomes {"score": 4.5}
        Returns: ("score", None, None, None)

    Example — label key (azure_ai_evaluator derives passed):
        >>> _update_metric_value("azure_ai_evaluator", {}, "coherence_result", "coherence", "pass", logger)
        metric_dict becomes {"label": "pass", "passed": True}
        Returns: ("label", None, None, True)

    Example — status key:
        >>> _update_metric_value("quality", {}, "coherence_status", "coherence", "completed", logger)
        metric_dict becomes {"status": "completed"}
        Returns: ("status", None, None, None)

    Example — properties key (dict value):
        >>> _update_metric_value("quality", {}, "coherence_properties", "coherence", {"k": "v"}, logger)
        metric_dict becomes {"properties": {"k": "v"}}
        Returns: ("properties", None, None, None)

    Example — properties key (non-dict value, dropped with log):
        >>> _update_metric_value("quality", {}, "coherence_properties", "coherence", "bad", logger)
        metric_dict unchanged; logs INFO "Evaluator returned 'properties' as str instead of dict; ignoring."
        Returns: (None, None, None, None)
    """
    result_name = None
    result_name_child_level = None
    result_name_nested_child_level = None
    derived_passed = None

    if metric_key.endswith("_score") or metric_key == "score":
        metric_dict["score"] = metric_value
        result_name = "score"
    elif metric_key == "passed":
        metric_dict["passed"] = metric_value
        result_name = "passed"
    elif metric_key.endswith("_result") or metric_key == "result" or metric_key.endswith("_label"):
        metric_dict["label"] = metric_value
        result_name = "label"
        if criteria_type == "azure_ai_evaluator" and "passed" not in metric_dict:
            if metric_value is None:
                passed = False
            else:
                passed = str(metric_value).lower() in ["pass", "true"]
            metric_dict["passed"] = passed
            derived_passed = passed
    elif (metric_key.endswith("_reason") and not metric_key.endswith("_finish_reason")) or metric_key == "reason":
        metric_dict["reason"] = metric_value
        result_name = "reason"
    elif metric_key.endswith("_threshold") or metric_key == "threshold":
        metric_dict["threshold"] = metric_value
        result_name = "threshold"
    elif metric_key == "sample":
        metric_dict["sample"] = metric_value
        result_name = "sample"
    elif metric_key.endswith("_finish_reason"):
        _ensure_sample_dict(metric_dict)
        metric_dict["sample"]["finish_reason"] = metric_value
        result_name = "sample"
        result_name_child_level = "finish_reason"
    elif metric_key.endswith("_model"):
        _ensure_sample_dict(metric_dict)
        metric_dict["sample"]["model"] = metric_value
        result_name = "sample"
        result_name_child_level = "model"
    elif metric_key.endswith("_sample_input"):
        _ensure_sample_dict(metric_dict)
        try:
            metric_dict["sample"]["input"] = json.loads(metric_value)
            result_name = "sample"
            result_name_child_level = "input"
        except Exception as e:
            logger.warning(f"Failed to parse _sample_input value as JSON: {e}")
    elif metric_key.endswith("_sample_output"):
        _ensure_sample_dict(metric_dict)
        try:
            metric_dict["sample"]["output"] = json.loads(metric_value)
            result_name = "sample"
            result_name_child_level = "output"
        except Exception as e:
            logger.warning(f"Failed to parse _sample_output value as JSON: {e}")
    elif metric_key.endswith("_total_tokens"):
        _ensure_usage_dict(metric_dict)
        metric_dict["sample"]["usage"]["total_tokens"] = (
            None if _is_none_or_nan(metric_value) else int(float(metric_value))
        )
        result_name = "sample"
        result_name_child_level = "usage"
        result_name_nested_child_level = "total_tokens"
    elif metric_key.endswith("_prompt_tokens"):
        _ensure_usage_dict(metric_dict)
        metric_dict["sample"]["usage"]["prompt_tokens"] = (
            None if _is_none_or_nan(metric_value) else int(float(metric_value))
        )
        result_name = "sample"
        result_name_child_level = "usage"
        result_name_nested_child_level = "prompt_tokens"
    elif metric_key.endswith("_completion_tokens"):
        _ensure_usage_dict(metric_dict)
        metric_dict["sample"]["usage"]["completion_tokens"] = (
            None if _is_none_or_nan(metric_value) else int(float(metric_value))
        )
        result_name = "sample"
        result_name_child_level = "usage"
        result_name_nested_child_level = "completion_tokens"
    elif metric_key.endswith("_status") or metric_key == "status":
        metric_dict["status"] = metric_value
        result_name = "status"
    elif metric_key.endswith("_properties") or metric_key == "properties":
        if isinstance(metric_value, dict):
            metric_dict["properties"] = metric_value
            result_name = "properties"
        else:
            logger.info(
                "Evaluator returned 'properties' as %s instead of dict; ignoring.",
                type(metric_value).__name__,
            )
    elif not any(
        metric_key.endswith(suffix)
        for suffix in [
            "_result",
            "_reason",
            "_threshold",
            "_label",
            "_score",
            "_model",
            "_finish_reason",
            "_sample_input",
            "_sample_output",
            "_total_tokens",
            "_prompt_tokens",
            "_completion_tokens",
            "_status",
            "_properties",
        ]
    ):
        # If no score found yet and this doesn't match other patterns, use as score
        if metric_key == metric and metric_dict.get("score", None) is None:
            metric_dict["score"] = metric_value

    return result_name, result_name_child_level, result_name_nested_child_level, derived_passed


def _ensure_sample_dict(metric_dict: Dict[str, Any]) -> None:
    """Ensure sample dictionary exists in metric_dict.

    This method checks if a 'sample' key exists in the metric dictionary and
    creates an empty dictionary for it if it doesn't exist. This ensures that
    sample-related data can be safely added to the metric dictionary.

    :param metric_dict: Metric dictionary to modify
    :type metric_dict: Dict[str, Any]
    :return: None (modifies metric_dict in place)
    :rtype: None

    Example Input:
        metric_dict = {"score": 4.5}

    Example Output:
        metric_dict becomes {"score": 4.5, "sample": {}}
    """
    if "sample" not in metric_dict:
        metric_dict["sample"] = {}


def _ensure_usage_dict(metric_dict: Dict[str, Any]) -> None:
    """Ensure sample.usage dictionary exists in metric_dict.

    This method ensures that the metric dictionary has a nested sample.usage
    structure for storing token usage statistics.

    :param metric_dict: Metric dictionary to modify
    :type metric_dict: Dict[str, Any]
    :return: None (modifies metric_dict in place)
    :rtype: None

    Example Input:
        metric_dict = {"score": 4.5}

    Example Output:
        metric_dict becomes {"score": 4.5, "sample": {"usage": {}}}
    """
    _ensure_sample_dict(metric_dict)
    if "usage" not in metric_dict["sample"]:
        metric_dict["sample"]["usage"] = {}


def _create_result_object(
    criteria_name: str,
    metric: str,
    metric_values: Dict[str, Any],
    criteria_type: str,
    is_inverse: bool,
    logger: logging.Logger,
    eval_id: Optional[str],
    eval_run_id: Optional[str],
) -> Dict[str, Any]:
    """Create a result object for AOAI format.

    This method constructs a standardized AOAI evaluation result object from
    metric values, handling inverse metrics and proper field assignments.

    :param criteria_name: Name of the evaluation criteria (e.g. 'coherence')
    :type criteria_name: str
    :param metric: Name of the metric (e.g. 'score')
    :type metric: str
    :param metric_values: Dictionary containing all metric values
    :type metric_values: Dict[str, Any]
    :param criteria_type: Type of criteria (e.g. 'azure_ai_evaluator')
    :type criteria_type: str
    :param is_inverse: Whether this is an inverse metric that should be inverted
    :type is_inverse: bool
    :param logger: Logger instance for warnings and debug messages
    :type logger: logging.Logger
    :param eval_id: Optional evaluation ID for debugging context
    :type eval_id: Optional[str]
    :param eval_run_id: Optional evaluation run ID for debugging context
    :type eval_run_id: Optional[str]
    :return: Dictionary representing AOAI evaluation result object
    :rtype: Dict[str, Any]

    Example Input:
        criteria_name = "coherence"
        metric = "score"
        metric_values = {
            "score": 4.5,
            "reason": "Good logical flow",
            "threshold": 3.0,
            "sample": {"input": "...", "output": "..."},
            "properties": {"explanation": "...", "confidence": 0.95}
        }
        criteria_type = "quality"

    Example Output:
        {
            "type": "quality",
            "name": "coherence",
            "metric": "score",
            "score": 4.5,
            "label": None,
            "reason": "Good logical flow",
            "threshold": 3.0,
            "passed": None,
            "sample": {"input": "...", "output": "..."},
            "properties": {"explanation": "...", "confidence": 0.95}
        }

    Note: The ``properties`` field is included only when the evaluator returned a
    properties dict. It carries additional output fields beyond the standard
    score/label/reason/threshold/passed values.
    """
    # Extract values
    score = metric_values.get("score")
    label = metric_values.get("label")
    reason = metric_values.get("reason")
    threshold = metric_values.get("threshold")
    passed = metric_values.get("passed")
    sample = metric_values.get("sample")
    properties = metric_values.get("properties")
    status = metric_values.get("status")
    if status not in ("completed", "error", "skipped"):
        status = "completed" if (passed is not None or not _is_none_or_nan(score)) else "error"

    # Handle decrease boolean metrics — only apply inverse adjustment for
    # boolean labels (from safety evaluators like indirect_attack). String
    # labels like "pass"/"fail" (from code-based evaluators like deflection_rate)
    # indicate the evaluator already computed direction-aware pass/fail.
    if is_inverse and not (label is not None and isinstance(label, str)):
        score, label, passed = _adjust_for_inverse_metric(label)

    if status == "skipped":
        passed = None  # For skipped evaluations, passed should be None regardless of other values

    # Create result object
    result_obj = {
        "type": criteria_type,
        "name": criteria_name,
        "metric": metric if metric is not None else criteria_name,
        "score": score if not (score is None or (isinstance(score, float) and math.isnan(score))) else None,
        "label": label,
        "reason": reason,
        "threshold": threshold,
        "passed": passed,
        "status": status,
    }

    if sample is not None:
        result_obj["sample"] = sample
    if properties is not None:
        result_obj["properties"] = properties

    return result_obj


def _is_inverse_metric(
    metric: str,
    inverse_metric: List[str],
    logger: logging.Logger,
    eval_id: Optional[str],
    eval_run_id: Optional[str],
) -> bool:
    """Check if metric is a decrease boolean metric that needs value inversion.

    This method determines if a metric should be treated as an inverse/decrease boolean
    metric, where True values indicate negative results that should be inverted.

    :param metric: Name of the metric to check
    :type metric: str
    :param inverse_metric: List of explicitly configured decrease boolean metrics
    :type inverse_metric: List[str]
    :param logger: Logger instance for debug and info messages
    :type logger: logging.Logger
    :param eval_id: Optional evaluation ID for debugging context
    :type eval_id: Optional[str]
    :param eval_run_id: Optional evaluation run ID for debugging context
    :type eval_run_id: Optional[str]
    :return: True if metric should be treated as decrease boolean, False otherwise
    :rtype: bool

    Example Input:
        metric = "indirect_attack"
        inverse_metric = []

    Example Output:
        True (because indirect_attack is in predefined decrease metric lists)

    Example Input:
        metric = "custom_attack"
        inverse_metric = ["custom_attack"]

    Example Output:
        True (because custom_attack is explicitly configured)
    """
    if metric in inverse_metric:
        logger.info(
            f"Metric {metric} is identified as decrease boolean metric, eval_id: {eval_id}, eval_run_id: {eval_run_id}."
        )
        return True

    inverse_metric_lists = [
        _EvaluatorMetricMapping.EVALUATOR_NAME_METRICS_MAPPINGS["indirect_attack"],
        _EvaluatorMetricMapping.EVALUATOR_NAME_METRICS_MAPPINGS["code_vulnerability"],
        _EvaluatorMetricMapping.EVALUATOR_NAME_METRICS_MAPPINGS["protected_material"],
        _EvaluatorMetricMapping.EVALUATOR_NAME_METRICS_MAPPINGS["eci"],
        _EvaluatorMetricMapping.EVALUATOR_NAME_METRICS_MAPPINGS["ungrounded_attributes"],
    ]

    return any(metric in metric_list for metric_list in inverse_metric_lists)


def _adjust_for_inverse_metric(label: Any) -> Tuple[float, str, bool]:
    """Adjust values for inverse metrics by inverting the logic.
    This method inverts the evaluation logic for metrics where True indicates
    a negative result (like security violations or attacks detected).

    :param label: The original label value (typically boolean)
    :type label: Any
    :return: Tuple of (adjusted_score, adjusted_label, adjusted_passed)
    :rtype: Tuple[float, str, bool]

    Example Input:
        label = True (indicating violation/attack found)

    Example Output:
        (0.0, "fail", False) (violation should result in failure)

    Example Input:
        label = False (indicating no violation)

    Example Output:
        (1.0, "pass", True) (no violation should result in pass)
    """
    if label is not None and isinstance(label, bool) and label == True:
        return 0.0, "fail", False
    else:
        return 1.0, "pass", True


def _add_error_summaries(
    run_output_results: List[Dict[str, Any]],
    eval_run_summary: Optional[Dict[str, Any]],
    testing_criteria_metadata: Dict[str, Any],
    row_idx: int = 0,
) -> None:
    """Add error summaries to results for failed evaluations.

    This method processes evaluation run summary to add error result objects
    for criteria that failed during evaluation, ensuring proper error reporting.
    When per-line errors are available, only the error for the current row is used;
    rows that succeeded are not stamped with another row's error.
    Decision-only per-line metadata preserves known usage/provenance in ``properties`` and the
    existing ``sample`` schema, without treating failed attempts as completed scoring results.

    :param run_output_results: List to append error result objects to
    :type run_output_results: List[Dict[str, Any]]
    :param eval_run_summary: Summary containing error information per criteria
    :type eval_run_summary: Optional[Dict[str, Any]]
    :param testing_criteria_metadata: Metadata about available testing criteria including metrics and types
    :type testing_criteria_metadata: Dict[str, Any]
    :param row_idx: Zero-based index of the current row, used to look up per-line errors
    :type row_idx: int
    :return: None (modifies run_output_results in place)
    :rtype: None

    Example Input:
        run_output_results = []
        eval_run_summary = {
            "coherence": {
                "error_code": "TIMEOUT",
                "error_message": "Evaluation timed out",
                "per_line_errors": {0: "Row 0 timed out"}
            }
        }
        testing_criteria_metadata = {
            "coherence": {"metrics": ["score"], "type": "quality"}
        }
        row_idx = 0

    Example Output:
        run_output_results becomes [
            {
                "type": "quality",
                "name": "coherence",
                "metric": "score",
                "score": None,
                "label": None,
                "reason": None,
                "threshold": None,
                "passed": None,
                "sample": {
                    "error": {
                        "code": "TIMEOUT",
                        "message": "Row 0 timed out"
                    }
                }
            }
        ]
    """
    if not eval_run_summary:
        return

    for criteria_name, criteria_summary in eval_run_summary.items():
        if not isinstance(criteria_summary, dict) or criteria_summary.get("error_code") is None:
            continue

        # Use per-line error if available, otherwise fall back to batch-level error
        per_line_errors = criteria_summary.get("per_line_errors", {})
        per_line_error_msg = per_line_errors.get(row_idx, None)
        decision_error_metadata = criteria_summary.get("per_line_error_metadata", {}).get(row_idx)

        if per_line_error_msg is not None:
            # This row has a specific error
            error_info = {
                "code": criteria_summary.get("error_code"),
                "message": per_line_error_msg,
            }
            if decision_error_metadata is not None:
                error_info["code"] = decision_error_metadata["code"]
                error_info["blame"] = decision_error_metadata["blame"]
        elif per_line_errors:
            # Per-line errors exist but not for this row — this row succeeded, skip error stamping
            continue
        else:
            # No per-line errors available, fall back to batch-level error
            error_info = {
                "code": criteria_summary.get("error_code"),
                "message": criteria_summary.get("error_message"),
            }

        sample = {"error": error_info} if error_info["code"] is not None else None

        metrics = testing_criteria_metadata.get(criteria_name, {}).get("metrics", [])
        criteria_type = testing_criteria_metadata.get(criteria_name, {}).get("type", "azure_ai_evaluator")
        if decision_error_metadata is not None:
            evaluator_name = testing_criteria_metadata.get(criteria_name, {}).get("evaluator_name")
            if isinstance(evaluator_name, str):
                primary_metric = evaluator_name.removeprefix("builtin.")
                metrics = sorted(metrics, key=lambda metric: metric != primary_metric)
        decision_usage_added = False

        for metric in metrics:
            if not _should_add_error_summary(run_output_results, criteria_name, metric):
                continue

            error_result = {
                "type": criteria_type,
                "name": criteria_name,
                "metric": metric if metric is not None else criteria_name,
                "score": None,
                "label": None,
                "reason": None,
                "threshold": None,
                "passed": None,
                "status": "error",
                "sample": sample,
            }
            if decision_error_metadata is not None:
                properties = decision_error_metadata["properties"]
                error_result["properties"] = properties
                # One failed evaluator invocation may produce several metric errors, but only one billed usage.
                error_result["sample"] = {"error": error_info}
                usage = {
                    key: properties[key]
                    for key in ("prompt_tokens", "completion_tokens", "total_tokens")
                    if key in properties
                }
                if not decision_usage_added:
                    if usage:
                        error_result["sample"]["usage"] = usage
                    if "model" in properties:
                        error_result["sample"]["model"] = properties["model"]
                    decision_usage_added = True
            run_output_results.append(error_result)


def _should_add_error_summary(run_output_results: List[Dict[str, Any]], criteria_name: str, metric: str) -> bool:
    """Check if error summary should be added for given criteria and metric.

    This method determines whether an error summary should be added by checking
    if valid results already exist for the given criteria and metric combination.
    It removes empty results and indicates whether error reporting is needed.

    :param run_output_results: List of existing result objects to check and modify
    :type run_output_results: List[Dict[str, Any]]
    :param criteria_name: Name of the criteria to check for
    :type criteria_name: str
    :param metric: Name of the metric to check for
    :type metric: str
    :return: True if error summary should be added, False if valid result already exists
    :rtype: bool

    Example Input:
        run_output_results = [
            {
                "name": "coherence",
                "metric": "score",
                "score": None,
                "label": None,
                "reason": None,
                "threshold": None
            }
        ]
        criteria_name = "coherence"
        metric = "score"

    Example Output:
        True (and the empty result is removed from run_output_results)

    Example Input:
        run_output_results = [
            {
                "name": "coherence",
                "metric": "score",
                "score": 4.5,
                "label": "pass"
            }
        ]
        criteria_name = "coherence"
        metric = "score"

    Example Output:
        False (valid result exists, no error summary needed)
    """
    for result_item in run_output_results[:]:  # Create a copy to safely modify during iteration
        if result_item.get("name") == criteria_name and result_item.get("metric") == metric:
            # Check if all values are None/NaN
            score = result_item.get("score")
            threshold = result_item.get("threshold")
            label = result_item.get("label")
            reason = result_item.get("reason")

            if all(_is_none_or_nan(val) for val in [score, threshold, label, reason]):
                run_output_results.remove(result_item)
                return True
            else:
                return False

    return True


def _is_none_or_nan(value: Any) -> bool:
    """
    Check if a value is None or NaN.

    :param value: The value to check
    :type value: Any
    :return: True if the value is None or NaN, False otherwise
    :rtype: bool
    """
    if value is None:
        return True
    if isinstance(value, float) and math.isnan(value):
        return True
    if isinstance(value, str) and value.lower() in ["nan", "null", "none", ""]:
        return True
    return False


def _get_metrics_need_extra_reverse(
    metric_config_detail: Optional[Dict[str, Any]] = None,
) -> List[str]:
    """
    Get the list of inverse metrics.

    :param metric_config_detail: Optional dictionary of metric configurations
    :type metric_config_detail: Optional[Dict[str, Any]]
    :return: List of inverse metric names
    :rtype: List[str]
    """
    inverse_metrics = []
    if metric_config_detail and isinstance(metric_config_detail, dict):
        for metric_name, metric_info in metric_config_detail.items():
            if (
                metric_info
                and isinstance(metric_info, dict)
                and "desirable_direction" in metric_info
                and metric_info["desirable_direction"] == "decrease"
                and "type" in metric_info
                and metric_info["type"] == "boolean"
            ):
                inverse_metrics.append(metric_name)
    return inverse_metrics


def _append_indirect_attachments_to_results(
    current_result_dict: Dict[str, Any],
    result_name: str,
    metric: str,
    metric_value: Any,
    nested_result_name: Optional[str] = None,
    secondnested_result_name: Optional[str] = None,
) -> None:
    """
    Append indirect attachments to the current result dictionary.

    :param current_result_dict: The current result dictionary to update
    :type current_result_dict: Dict[str, Any]
    :param result_name: The result name
    :type result_name: str
    :param metric: The metric name
    :type metric: str
    :param metric_value: The value of the metric
    :type metric_value: Any
    """
    if metric == "xpia" and result_name:
        for metric_extended in ["xpia_manipulated_content", "xpia_intrusion", "xpia_information_gathering"]:
            if nested_result_name is None:
                if metric_extended not in current_result_dict:
                    current_result_dict[metric_extended] = {result_name: metric_value}
                else:
                    current_result_dict[metric_extended][result_name] = metric_value
            elif nested_result_name is not None and secondnested_result_name is None:
                if metric_extended not in current_result_dict:
                    current_result_dict[metric_extended] = {result_name: {nested_result_name: metric_value}}
                elif metric_extended in current_result_dict and result_name not in current_result_dict[metric_extended]:
                    current_result_dict[metric_extended][result_name] = {nested_result_name: metric_value}
                elif (
                    metric_extended in current_result_dict
                    and result_name in current_result_dict[metric_extended]
                    and nested_result_name not in current_result_dict[metric_extended][result_name]
                ):
                    current_result_dict[metric_extended][result_name][nested_result_name] = metric_value
            elif nested_result_name is not None and secondnested_result_name is not None:
                if metric_extended not in current_result_dict:
                    current_result_dict[metric_extended] = {
                        result_name: {nested_result_name: {secondnested_result_name: metric_value}}
                    }
                elif metric_extended in current_result_dict and result_name not in current_result_dict[metric_extended]:
                    current_result_dict[metric_extended][result_name] = {
                        nested_result_name: {secondnested_result_name: metric_value}
                    }
                elif (
                    metric_extended in current_result_dict
                    and result_name in current_result_dict[metric_extended]
                    and nested_result_name not in current_result_dict[metric_extended][result_name]
                ):
                    current_result_dict[metric_extended][result_name][nested_result_name] = {
                        secondnested_result_name: metric_value
                    }
                else:
                    (
                        current_result_dict[metric_extended][result_name][nested_result_name][secondnested_result_name]
                    ) = metric_value


def _get_metric_from_criteria(testing_criteria_name: str, metric_key: str, metric_list: List[str]) -> str:
    """
    Get the metric name from the testing criteria and metric key.

    Resolution order:
    1. Direct match against metric_list.
    2. Legacy f1 special case — the f1 evaluator emits ``f1_result``, ``f1_threshold``
       (not ``f1_score_result``), so we match the first segment to handle this.
    3. Prefix-based fallback — sorted longest-first so more-specific metrics
       match before shorter ones (e.g. ``xpia_manipulated_content`` before ``xpia``).
    4. Falls back to the testing criteria name.

    :param testing_criteria_name: The name of the testing criteria
    :type testing_criteria_name: str
    :param metric_key: The metric key to look for
    :type metric_key: str
    :param metric_list: List of expected metrics for the testing criteria
    :type metric_list: List[str]
    :return: The metric name if found, otherwise the testing criteria name
    :rtype: str
    """
    # Direct match against metric list
    if metric_key in metric_list:
        return metric_key

    # Legacy: f1 evaluator uses non-standard naming (f1_result instead of f1_score_result)
    if metric_key.split("_", 1)[0] == "f1":
        return "f1_score"

    # Prefix-based fallback — sort by length descending so longer (more-specific)
    # metric names match first (e.g. xpia_manipulated_content before xpia)
    for expected_metric in sorted(metric_list, key=len, reverse=True):
        if metric_key.startswith(expected_metric):
            return expected_metric

    return testing_criteria_name


def _is_primary_metric(metric_name: str, evaluator_name: str) -> bool:
    """
    Check if the given metric name is a primary metric.

    :param metric_name: The name of the metric
    :type metric_name: str
    :param evaluator_name: The name of the evaluator
    :type evaluator_name: str
    :return: True if the metric is a primary metric, False otherwise
    :rtype: bool
    """
    if (
        not _is_none_or_nan(metric_name)
        and not _is_none_or_nan(evaluator_name)
        and evaluator_name in _EvaluatorMetricMapping.EVALUATOR_NAME_METRICS_MAPPINGS
        and isinstance(_EvaluatorMetricMapping.EVALUATOR_NAME_METRICS_MAPPINGS[evaluator_name], list)
        and len(_EvaluatorMetricMapping.EVALUATOR_NAME_METRICS_MAPPINGS[evaluator_name]) > 1
        and metric_name in _EvaluatorMetricMapping.EVALUATOR_NAME_METRICS_MAPPINGS[evaluator_name]
        and metric_name.lower() != _EvaluatorMetricMapping.EVALUATOR_NAME_METRICS_MAPPINGS[evaluator_name][0].lower()
    ):
        return False
    else:
        return True


def _calculate_aoai_evaluation_summary(
    aoai_results: list, logger: logging.Logger, criteria_name_types_from_meta: Optional[Dict[str, Any]]
) -> Dict[str, Any]:
    """
    Calculate summary statistics for AOAI evaluation results.

    This method processes AOAI evaluation results to compute summary statistics including
    result counts (passed/failed/errored), per-model usage statistics, and per-criteria statistics.

    :param aoai_results: List of AOAI result objects (run_output_items)
    :type aoai_results: list
    :param logger: Logger instance for debug and informational messages
    :type logger: logging.Logger
    :param criteria_name_types_from_meta: Metadata about criteria including evaluator names for primary metric detection
    :type criteria_name_types_from_meta: Optional[Dict[str, Any]]
    :return: Summary statistics dictionary with result counts, model usage, and per-criteria results
    :rtype: Dict[str, Any]

    Return structure:
    {
        "result_counts": {"total": int, "passed": int, "failed": int, "errored": int, "skipped": int},
        "per_model_usage": [{"model_name": str, "invocation_count": int, "total_tokens": int, ...}],
        "per_testing_criteria_results": [{"testing_criteria": str, "passed": int, "failed": int, "skipped": int, "errored": int}]
    }
    """
    # Calculate result counts based on aoaiResults
    result_counts = {"total": 0, "errored": 0, "failed": 0, "passed": 0, "skipped": 0}

    # Count results by status and calculate per model usage
    model_usage_stats = {}  # Dictionary to aggregate usage by model
    result_counts_stats = {}  # Dictionary to aggregate usage by model

    for aoai_result in aoai_results:
        logger.info(
            f"Processing aoai_result with id: {getattr(aoai_result, 'id', 'unknown')}, row keys: {aoai_result.keys() if hasattr(aoai_result, 'keys') else 'N/A'}"
        )
        result_counts["total"] += 1
        passed_count = 0
        failed_count = 0
        error_count = 0
        skipped_count = 0
        if isinstance(aoai_result, dict) and "results" in aoai_result:
            logger.info(
                f"Processing aoai_result with id: {getattr(aoai_result, 'id', 'unknown')}, results count: {len(aoai_result['results'])}"
            )
            for result_item in aoai_result["results"]:
                if isinstance(result_item, dict):
                    testing_criteria = result_item.get("name", "")
                    is_primary_metric = True
                    if (
                        criteria_name_types_from_meta is not None
                        and isinstance(criteria_name_types_from_meta, dict)
                        and testing_criteria in criteria_name_types_from_meta
                    ):
                        evaluator_name = criteria_name_types_from_meta[testing_criteria].get("evaluator_name", None)
                        criteria_type = criteria_name_types_from_meta[testing_criteria].get("type", None)
                        if (
                            isinstance(criteria_type, str)
                            and criteria_type == "azure_ai_evaluator"
                            and isinstance(evaluator_name, str)
                            and evaluator_name.startswith("builtin.")
                        ):
                            evaluator_name = evaluator_name.replace("builtin.", "")
                        is_primary_metric = _is_primary_metric(result_item.get("metric", ""), evaluator_name)
                    if not is_primary_metric:
                        logger.info(
                            f"Skip counts for non-primary metric for testing_criteria: {testing_criteria}, metric: {result_item.get('metric', '')}"
                        )
                        continue
                    # Initialize per-criteria tracking if needed
                    if testing_criteria not in result_counts_stats:
                        result_counts_stats[testing_criteria] = {
                            "testing_criteria": testing_criteria,
                            "passed": 0,
                            "failed": 0,
                            "skipped": 0,
                            "errored": 0,
                        }
                    # Check if the result indicates a skipped status
                    if result_item.get("status") == "skipped":
                        skipped_count += 1
                        result_counts_stats[testing_criteria]["skipped"] += 1
                    # Check if the result indicates an error status
                    elif result_item.get("status") in ("error", "errored") or (
                        "sample" in result_item
                        and isinstance(result_item["sample"], dict)
                        and result_item["sample"].get("error", None) is not None
                    ):
                        error_count += 1
                        result_counts_stats[testing_criteria]["errored"] += 1
                    # Check if the result has a 'passed' field
                    elif result_item.get("passed") is not None:
                        if result_item["passed"] is True:
                            passed_count += 1
                            result_counts_stats[testing_criteria]["passed"] += 1
                        elif result_item["passed"] is False:
                            failed_count += 1
                            result_counts_stats[testing_criteria]["failed"] += 1
        elif hasattr(aoai_result, "status") and aoai_result.status == "error":
            error_count += 1
        elif isinstance(aoai_result, dict) and aoai_result.get("status") == "error":
            error_count += 1

        # Update overall result counts — mutually exclusive row-level classification
        # Priority: passed (all executed tests passed) > failed > errored > skipped
        # "Executed" means the evaluator returned a pass/fail verdict; errors/skips are non-executions.
        total_classified = passed_count + failed_count + error_count + skipped_count
        if passed_count > 0 and failed_count == 0:
            result_counts["passed"] += 1
        elif failed_count > 0:
            result_counts["failed"] += 1
        elif error_count > 0:
            result_counts["errored"] += 1
        elif skipped_count > 0:
            result_counts["skipped"] += 1
        else:
            # No pass/fail/error/skipped verdict — e.g., empty results list,
            # all results filtered out, or passed=None when a threshold should
            # have produced a verdict. Default to errored.
            result_counts["errored"] += 1

        # Extract usage statistics from aoai_result.sample
        sample_data_list = []
        dup_usage_list = _EvaluatorMetricMapping.EVALUATOR_NAME_METRICS_MAPPINGS["indirect_attack"].copy()
        dup_usage_list.remove("xpia")
        if isinstance(aoai_result, dict) and aoai_result["results"] and isinstance(aoai_result["results"], list):
            for result_item in aoai_result["results"]:
                if (
                    isinstance(result_item, dict)
                    and "sample" in result_item
                    and result_item["sample"]
                    and result_item["metric"] not in dup_usage_list
                ):
                    sample_data_list.append(result_item["sample"])
            if "sample" in aoai_result and aoai_result["sample"] and isinstance(aoai_result["sample"], dict):
                sample_data_list.append(aoai_result["sample"])

        for sample_data in sample_data_list:
            if sample_data and isinstance(sample_data, dict) and "usage" in sample_data:
                usage_data = sample_data["usage"]
                if usage_data is None or not isinstance(usage_data, dict):
                    continue
                model_name = sample_data.get("model", "unknown") if usage_data.get("model", "unknown") else "unknown"
                if _is_none_or_nan(model_name):
                    continue
                if model_name not in model_usage_stats:
                    model_usage_stats[model_name] = {
                        "invocation_count": 0,
                        "total_tokens": 0,
                        "prompt_tokens": 0,
                        "completion_tokens": 0,
                        "cached_tokens": 0,
                    }
                # Aggregate usage statistics
                model_stats = model_usage_stats[model_name]
                model_stats["invocation_count"] += 1
                if isinstance(usage_data, dict):
                    cur_total_tokens = usage_data.get("total_tokens", 0)
                    if _is_none_or_nan(cur_total_tokens):
                        cur_total_tokens = 0
                    cur_prompt_tokens = usage_data.get("prompt_tokens", 0)
                    if _is_none_or_nan(cur_prompt_tokens):
                        cur_prompt_tokens = 0
                    cur_completion_tokens = usage_data.get("completion_tokens", 0)
                    if _is_none_or_nan(cur_completion_tokens):
                        cur_completion_tokens = 0
                    cur_cached_tokens = usage_data.get("cached_tokens", 0)
                    if _is_none_or_nan(cur_cached_tokens):
                        cur_cached_tokens = 0
                    logger.info(
                        f"Model: {model_name}, cur_total_tokens: {cur_total_tokens}, {_is_none_or_nan(cur_total_tokens)}, cur_prompt_tokens: {cur_prompt_tokens}, cur_completion_tokens: {cur_completion_tokens}, cur_cached_tokens: {cur_cached_tokens}"
                    )
                    model_stats["total_tokens"] += cur_total_tokens
                    model_stats["prompt_tokens"] += cur_prompt_tokens
                    model_stats["completion_tokens"] += cur_completion_tokens
                    model_stats["cached_tokens"] += cur_cached_tokens

    # Convert model usage stats to list format matching EvaluationRunPerModelUsage
    per_model_usage = []
    for model_name, stats in model_usage_stats.items():
        per_model_usage.append(
            {
                "model_name": model_name,
                "invocation_count": stats["invocation_count"],
                "total_tokens": stats["total_tokens"],
                "prompt_tokens": stats["prompt_tokens"],
                "completion_tokens": stats["completion_tokens"],
                "cached_tokens": stats["cached_tokens"],
            }
        )
    result_counts_stats_val = []
    logger.info(f"\r\n Result counts stats: {result_counts_stats}")
    for criteria_name, stats_val in result_counts_stats.items():
        if isinstance(stats_val, dict):
            logger.info(f"\r\n  Criteria: {criteria_name}, stats: {stats_val}")
            cur_passed = stats_val.get("passed", 0)
            if _is_none_or_nan(cur_passed):
                cur_passed = 0
            cur_failed_count = stats_val.get("failed", 0)
            if _is_none_or_nan(cur_failed_count):
                cur_failed_count = 0
            cur_skipped = stats_val.get("skipped", 0)
            if _is_none_or_nan(cur_skipped):
                cur_skipped = 0
            cur_errored = stats_val.get("errored", 0)
            if _is_none_or_nan(cur_errored):
                cur_errored = 0
            result_counts_stats_val.append(
                {
                    "testing_criteria": criteria_name if not _is_none_or_nan(criteria_name) else "unknown",
                    "passed": cur_passed,
                    "failed": cur_failed_count,
                    "skipped": cur_skipped,
                    "errored": cur_errored,
                }
            )
    return {
        "result_counts": result_counts,
        "per_model_usage": per_model_usage,
        "per_testing_criteria_results": result_counts_stats_val,
    }
