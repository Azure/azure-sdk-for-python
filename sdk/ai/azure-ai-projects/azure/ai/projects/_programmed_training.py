# ------------------------------------
# Copyright (c) Microsoft Corporation.
# Licensed under the MIT License.
# ------------------------------------
"""Programmed Training steps for Foundry pipelines.

Each function adds one Fine-Tuning Session operation as a ``programmed_training`` node of the
enclosing ``@pipeline``. The node sends one request to the session through a Programmed Training
project connection and does not run on compute. Every step returns a node whose
``outputs.session_id`` identifies the session, so later steps can take it as their ``session_id``.

Use :func:`create_session` as a context manager to skip the plumbing: steps inside the ``with``
block take ``session_id`` from the previous step and ``connection`` from the session, and the
session is closed after the last step when the block ends::

    from azure.ai.projects.dsl import pipeline
    from azure.ai.projects.dsl import programmed_training as pt

    @pipeline(default_compute=compute_id, user_assigned_identity_id=identity_id)
    def train_one_step():
        with pt.create_session(base_model="Qwen/Qwen3.8-27B", lora_rank=16, connection="loom") as session:
            pt.forward_backward(data=batch, loss_fn="cross_entropy")
            pt.optim_step(learning_rate=1e-4)
            pt.save_weights(path="step-1")
        return {"session_id": session.session_id}
"""

from contextvars import ContextVar, Token
from types import SimpleNamespace
from typing import Any, Dict, List, Mapping, Optional, Union

from .dsl import _ACTIVE_PIPELINE, _InputRef, _Node, _OutputRef

__all__ = [
    "close_session",
    "create_session",
    "forward",
    "forward_backward",
    "optim_step",
    "sample",
    "save_weights",
    "save_weights_for_sampler",
]

_API_VERSION = "v1"
_DEFAULT_TIMEOUT_SEC = 1800


class _Session(_Node):
    """The ``create_session`` node, usable as ``with pt.create_session(...) as session:``.

    Inside the block, steps default ``session_id`` to the previous step's output and ``connection``
    to the session's connection. Leaving the block adds ``close_session`` after the last step,
    unless the block already closed the session.
    """

    def __init__(self, context: Any, name: str, outputs: SimpleNamespace, connection: Any) -> None:
        super().__init__(context, name, outputs)
        self._connection = connection
        self._latest: _OutputRef = outputs.session_id
        self._closed = False
        self._token: Optional[Token] = None

    @property
    def session_id(self) -> _OutputRef:
        """The ``session_id`` output of the latest step in the session, including ``close_session``."""
        return self._latest

    def __enter__(self) -> "_Session":
        if self._token is not None:
            raise RuntimeError("This session is already open in a with block.")
        if _ACTIVE_PIPELINE.get() is not self._context:
            raise RuntimeError("Use 'with pt.create_session(...)' inside the @pipeline function that created it.")
        self._token = _ACTIVE_SESSION.set(self)
        return self

    def __exit__(self, exc_type: Any, exc_value: Any, traceback: Any) -> None:
        token, self._token = self._token, None
        if token is not None:
            _ACTIVE_SESSION.reset(token)
        if exc_type is None and not self._closed:
            self._latest = close_session(session_id=self._latest, connection=self._connection).outputs.session_id
            self._closed = True


_ACTIVE_SESSION: ContextVar[Optional[_Session]] = ContextVar("programmed_training_session", default=None)


def _binding(context: Any, value: Any, argument: str) -> str:
    if isinstance(value, _InputRef):
        if value.owner is not context or value.type != "string":
            raise ValueError(f"'{argument}' needs a string input of this pipeline.")
        return f"${{{{parent.inputs.{value.name}}}}}"
    if isinstance(value, _OutputRef):
        if value.owner is not context or value.type not in (None, "string"):
            raise ValueError(f"'{argument}' needs a string output of a step in this pipeline.")
        return f"${{{{parent.jobs.{value.node}.outputs.{value.name}}}}}"
    if isinstance(value, str) and value.strip():
        return value
    raise TypeError(f"'{argument}' needs a non-empty string, a pipeline input, or a step output.")


def _add_step(
    operation: str,
    *,
    connection: Optional[Union[str, Any]],
    session_id: Optional[Any] = None,
    request: Optional[Dict[str, Any]] = None,
    display_name: Optional[str] = None,
    timeout_sec: int = _DEFAULT_TIMEOUT_SEC,
) -> SimpleNamespace:
    context = _ACTIVE_PIPELINE.get()
    if context is None:
        raise RuntimeError(f"Programmed Training step '{operation}' must be called inside a @pipeline function.")
    if not isinstance(timeout_sec, int) or isinstance(timeout_sec, bool) or timeout_sec < 1:
        raise ValueError("timeout_sec must be a positive integer.")
    session = _ACTIVE_SESSION.get()
    if session is not None and session._context is not context:  # pylint: disable=protected-access
        session = None
    if operation != "create_session":
        if session_id is None:
            if session is None:
                raise TypeError(f"'{operation}' needs session_id outside a 'with pt.create_session(...)' block.")
            session_id = session.session_id
        if connection is None:
            if session is None:
                raise TypeError(f"'{operation}' needs connection outside a 'with pt.create_session(...)' block.")
            connection = session._connection  # pylint: disable=protected-access

    name = operation
    suffix = 2
    while name in context.jobs:
        name = f"{operation}_{suffix}"
        suffix += 1

    component: Dict[str, Any] = {
        "name": operation,
        "version": "1",
        "type": "programmed_training",
        "operation": operation,
        "api_version": _API_VERSION,
        "timeout_sec": timeout_sec,
        "outputs": {"session_id": {"type": "string"}},
    }
    node: Dict[str, Any] = {"type": "programmed_training", "component": component, "outputs": {}}
    connection_value = _binding(context, connection, "connection")
    if isinstance(connection, str):
        component["project_connection"] = connection_value
    else:
        node["project_connection"] = connection_value
    if session_id is not None:
        component["inputs"] = {"session_id": {"type": "string", "optional": True}}
        node["inputs"] = {
            "session_id": {"job_input_type": "literal", "value": _binding(context, session_id, "session_id")}
        }
    if request is not None:
        component["request"] = request
    if display_name is not None:
        component["display_name"] = display_name
        node["display_name"] = display_name
    context.jobs[name] = node
    outputs = SimpleNamespace(session_id=_OutputRef(context, name, "session_id", "string", None))
    if operation == "create_session":
        return _Session(context, name, outputs, connection)
    if session is not None:
        session._latest = outputs.session_id  # pylint: disable=protected-access
        if operation == "close_session":
            session._closed = True  # pylint: disable=protected-access
    return _Node(context, name, outputs)


def create_session(
    *,
    base_model: str,
    lora_rank: int,
    connection: Union[str, Any],
    training_type: Optional[str] = None,
    user_metadata: Optional[Mapping[str, Any]] = None,
    ejectable: Optional[bool] = None,
    display_name: Optional[str] = None,
    timeout_sec: int = _DEFAULT_TIMEOUT_SEC,
) -> SimpleNamespace:
    """Open a training session on a base model with a LoRA adapter.

    :keyword base_model: The base model to fine-tune, for example ``"Qwen/Qwen3.8-27B"``.
    :paramtype base_model: str
    :keyword lora_rank: Rank of the LoRA adapter.
    :paramtype lora_rank: int
    :keyword connection: Name of the Programmed Training project connection, or a pipeline input.
    :paramtype connection: str
    :keyword training_type: ``"GlobalStandard"``, ``"DatazoneStandard"`` or ``"DeveloperTier"``.
    :paramtype training_type: str or None
    :keyword user_metadata: Metadata stored with the session.
    :paramtype user_metadata: dict or None
    :keyword ejectable: Whether the trained weights can be downloaded.
    :paramtype ejectable: bool or None
    :keyword display_name: Display name of the node.
    :paramtype display_name: str or None
    :keyword timeout_sec: How long the operation may take, in seconds.
    :paramtype timeout_sec: int
    :return: The node; ``outputs.session_id`` is the new session. Use it as a context manager to
        chain the steps in its block and close the session when the block ends.
    :rtype: ~types.SimpleNamespace
    """
    request: Dict[str, Any] = {"type": "training", "base_model": base_model, "lora_config": {"rank": lora_rank}}
    if training_type is not None:
        request["training_type"] = training_type
    if user_metadata is not None:
        request["user_metadata"] = dict(user_metadata)
    if ejectable is not None:
        request["ejectable"] = ejectable
    return _add_step(
        "create_session", connection=connection, request=request, display_name=display_name, timeout_sec=timeout_sec
    )


def _loss_request(
    key: str, data: List[Mapping[str, Any]], loss_fn: str, loss_fn_config: Optional[Mapping[str, Any]]
) -> Dict[str, Any]:
    body: Dict[str, Any] = {"data": [dict(item) for item in data], "loss_fn": loss_fn}
    if loss_fn_config is not None:
        body["loss_fn_config"] = dict(loss_fn_config)
    return {key: body}


def forward(
    *,
    session_id: Optional[Any] = None,
    data: List[Mapping[str, Any]],
    loss_fn: str,
    connection: Optional[Union[str, Any]] = None,
    loss_fn_config: Optional[Mapping[str, Any]] = None,
    display_name: Optional[str] = None,
    timeout_sec: int = _DEFAULT_TIMEOUT_SEC,
) -> SimpleNamespace:
    """Compute the loss on a batch without updating the weights.

    :keyword session_id: The session, usually ``outputs.session_id`` of an earlier step. Defaults to
        the previous step inside a ``with pt.create_session(...)`` block.
    :keyword data: The batch of training examples.
    :keyword loss_fn: ``"cross_entropy"``, ``"importance_sampling"``, ``"ppo"``, ``"cispo"`` or ``"sapo"``.
    :keyword connection: Name of the Programmed Training project connection, or a pipeline input.
        Defaults to the session's connection inside a ``with pt.create_session(...)`` block.
    :keyword loss_fn_config: Settings of the loss function.
    :keyword display_name: Display name of the node.
    :keyword timeout_sec: How long the operation may take, in seconds.
    :return: The node; ``outputs.session_id`` is the session.
    :rtype: ~types.SimpleNamespace
    """
    return _add_step(
        "forward",
        connection=connection,
        session_id=session_id,
        request=_loss_request("forward_input", data, loss_fn, loss_fn_config),
        display_name=display_name,
        timeout_sec=timeout_sec,
    )


def forward_backward(
    *,
    session_id: Optional[Any] = None,
    data: List[Mapping[str, Any]],
    loss_fn: str,
    connection: Optional[Union[str, Any]] = None,
    loss_fn_config: Optional[Mapping[str, Any]] = None,
    display_name: Optional[str] = None,
    timeout_sec: int = _DEFAULT_TIMEOUT_SEC,
) -> SimpleNamespace:
    """Compute the loss on a batch and accumulate its gradients.

    Arguments are the same as :func:`forward`.

    :return: The node; ``outputs.session_id`` is the session.
    :rtype: ~types.SimpleNamespace
    """
    return _add_step(
        "forward_backward",
        connection=connection,
        session_id=session_id,
        request=_loss_request("forward_backward_input", data, loss_fn, loss_fn_config),
        display_name=display_name,
        timeout_sec=timeout_sec,
    )


def optim_step(
    *,
    session_id: Optional[Any] = None,
    learning_rate: float,
    connection: Optional[Union[str, Any]] = None,
    beta1: float = 0.9,
    beta2: float = 0.999,
    eps: float = 1e-8,
    weight_decay: float = 0.0,
    display_name: Optional[str] = None,
    timeout_sec: int = _DEFAULT_TIMEOUT_SEC,
) -> SimpleNamespace:
    """Apply the accumulated gradients with the Adam optimizer.

    :keyword session_id: The session, usually ``outputs.session_id`` of an earlier step. Defaults to
        the previous step inside a ``with pt.create_session(...)`` block.
    :keyword learning_rate: Adam learning rate.
    :keyword connection: Name of the Programmed Training project connection, or a pipeline input.
        Defaults to the session's connection inside a ``with pt.create_session(...)`` block.
    :keyword beta1: Adam beta1.
    :keyword beta2: Adam beta2.
    :keyword eps: Adam epsilon.
    :keyword weight_decay: Weight decay.
    :keyword display_name: Display name of the node.
    :keyword timeout_sec: How long the operation may take, in seconds.
    :return: The node; ``outputs.session_id`` is the session.
    :rtype: ~types.SimpleNamespace
    """
    params = {"learning_rate": learning_rate, "beta1": beta1, "beta2": beta2, "eps": eps, "weight_decay": weight_decay}
    return _add_step(
        "optim_step",
        connection=connection,
        session_id=session_id,
        request={"adam_params": params},
        display_name=display_name,
        timeout_sec=timeout_sec,
    )


def save_weights(
    *,
    session_id: Optional[Any] = None,
    path: str,
    connection: Optional[Union[str, Any]] = None,
    step_number: Optional[int] = None,
    metrics: Optional[Mapping[str, Any]] = None,
    display_name: Optional[str] = None,
    timeout_sec: int = _DEFAULT_TIMEOUT_SEC,
) -> SimpleNamespace:
    """Save a training checkpoint.

    :keyword session_id: The session, usually ``outputs.session_id`` of an earlier step. Defaults to
        the previous step inside a ``with pt.create_session(...)`` block.
    :keyword path: Checkpoint name: letters, digits, ``_`` and ``-``.
    :keyword connection: Name of the Programmed Training project connection, or a pipeline input.
        Defaults to the session's connection inside a ``with pt.create_session(...)`` block.
    :keyword step_number: Training step recorded with the checkpoint.
    :keyword metrics: Metrics recorded with the checkpoint.
    :keyword display_name: Display name of the node.
    :keyword timeout_sec: How long the operation may take, in seconds.
    :return: The node; ``outputs.session_id`` is the session.
    :rtype: ~types.SimpleNamespace
    """
    request: Dict[str, Any] = {"path": path}
    if step_number is not None:
        request["step_number"] = step_number
    if metrics is not None:
        request["metrics"] = dict(metrics)
    return _add_step(
        "save_weights",
        connection=connection,
        session_id=session_id,
        request=request,
        display_name=display_name,
        timeout_sec=timeout_sec,
    )


def save_weights_for_sampler(
    *,
    session_id: Optional[Any] = None,
    seq_id: int,
    connection: Optional[Union[str, Any]] = None,
    path: Optional[str] = None,
    sampling_session_seq_id: Optional[int] = None,
    display_name: Optional[str] = None,
    timeout_sec: int = _DEFAULT_TIMEOUT_SEC,
) -> SimpleNamespace:
    """Save weights that a sampler can load.

    Pass exactly one of ``path``, to save a named sampler checkpoint, or ``sampling_session_seq_id``.

    :keyword session_id: The session, usually ``outputs.session_id`` of an earlier step. Defaults to
        the previous step inside a ``with pt.create_session(...)`` block.
    :keyword seq_id: Sequence number of the request in the session.
    :keyword connection: Name of the Programmed Training project connection, or a pipeline input.
        Defaults to the session's connection inside a ``with pt.create_session(...)`` block.
    :keyword path: Name of the sampler checkpoint.
    :keyword sampling_session_seq_id: Sequence number of the sampling session to update.
    :keyword display_name: Display name of the node.
    :keyword timeout_sec: How long the operation may take, in seconds.
    :return: The node; ``outputs.session_id`` is the session.
    :rtype: ~types.SimpleNamespace
    :raises ValueError: If both or neither of ``path`` and ``sampling_session_seq_id`` are given.
    """
    if (path is None) == (sampling_session_seq_id is None):
        raise ValueError("Pass exactly one of path and sampling_session_seq_id.")
    request: Dict[str, Any] = {"seq_id": seq_id}
    if path is not None:
        request["path"] = path
    else:
        request["sampling_session_seq_id"] = sampling_session_seq_id
    return _add_step(
        "save_weights_for_sampler",
        connection=connection,
        session_id=session_id,
        request=request,
        display_name=display_name,
        timeout_sec=timeout_sec,
    )


def sample(  # pylint: disable=too-many-arguments
    *,
    session_id: Optional[Any] = None,
    checkpoint_id: str,
    prompt: Mapping[str, Any],
    num_samples: int,
    max_tokens: int,
    temperature: float,
    top_p: float,
    top_k: int,
    connection: Optional[Union[str, Any]] = None,
    seed: Optional[int] = None,
    topk_prompt_logprobs: int = 0,
    display_name: Optional[str] = None,
    timeout_sec: int = _DEFAULT_TIMEOUT_SEC,
) -> SimpleNamespace:
    """Generate completions from a sampler checkpoint.

    :keyword session_id: The session, usually ``outputs.session_id`` of an earlier step. Defaults to
        the previous step inside a ``with pt.create_session(...)`` block.
    :keyword checkpoint_id: The sampler checkpoint to load.
    :keyword prompt: The prompt, as model input.
    :keyword num_samples: Number of completions to generate.
    :keyword max_tokens: Maximum tokens per completion.
    :keyword temperature: Sampling temperature.
    :keyword top_p: Nucleus sampling probability.
    :keyword top_k: Top-k sampling cutoff.
    :keyword connection: Name of the Programmed Training project connection, or a pipeline input.
        Defaults to the session's connection inside a ``with pt.create_session(...)`` block.
    :keyword seed: Random seed.
    :keyword topk_prompt_logprobs: Number of top prompt log probabilities to return, from 0 to 20.
    :keyword display_name: Display name of the node.
    :keyword timeout_sec: How long the operation may take, in seconds.
    :return: The node; ``outputs.session_id`` is the session.
    :rtype: ~types.SimpleNamespace
    """
    sampling_params: Dict[str, Any] = {
        "max_tokens": max_tokens,
        "temperature": temperature,
        "top_p": top_p,
        "top_k": top_k,
    }
    if seed is not None:
        sampling_params["seed"] = seed
    request = {
        "checkpoint_id": checkpoint_id,
        "num_samples": num_samples,
        "prompt": dict(prompt),
        "sampling_params": sampling_params,
        "topk_prompt_logprobs": topk_prompt_logprobs,
    }
    return _add_step(
        "sample",
        connection=connection,
        session_id=session_id,
        request=request,
        display_name=display_name,
        timeout_sec=timeout_sec,
    )


def close_session(
    *,
    session_id: Optional[Any] = None,
    connection: Optional[Union[str, Any]] = None,
    display_name: Optional[str] = None,
    timeout_sec: int = _DEFAULT_TIMEOUT_SEC,
) -> SimpleNamespace:
    """Close the session and release its capacity.

    :keyword session_id: The session, usually ``outputs.session_id`` of an earlier step. Defaults to
        the previous step inside a ``with pt.create_session(...)`` block.
    :keyword connection: Name of the Programmed Training project connection, or a pipeline input.
        Defaults to the session's connection inside a ``with pt.create_session(...)`` block.
    :keyword display_name: Display name of the node.
    :keyword timeout_sec: How long the operation may take, in seconds.
    :return: The node; ``outputs.session_id`` is the closed session.
    :rtype: ~types.SimpleNamespace
    """
    return _add_step(
        "close_session",
        connection=connection,
        session_id=session_id,
        display_name=display_name,
        timeout_sec=timeout_sec,
    )
