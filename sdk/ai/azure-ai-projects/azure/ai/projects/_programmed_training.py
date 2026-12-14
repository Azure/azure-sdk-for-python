# ------------------------------------
# Copyright (c) Microsoft Corporation.
# Licensed under the MIT License.
# ------------------------------------
"""Programmed Training steps for Foundry pipelines.

Each function adds one Fine-Tuning Session operation as a ``programmed_training`` node of the
enclosing ``@pipeline``. The node sends one request to the session through a Programmed Training
project connection and does not run on compute. Every step returns a node whose
``outputs.session_id`` identifies the session, so later steps can take it as their ``session_id``.
``outputs.result`` is a ``uri_file`` holding the operation's JSON response; it is declared on the
node only when referenced.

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

For multi-round training, put one round in its own ``@pipeline`` function that attaches to the
session with :func:`resume_session`, and loop it with ``session.repeat``. Each round returns
``session_id`` for the next round and may return a boolean ``is_control`` output that stops the
loop when false; other outputs named like inputs, such as ``step`` below, also feed the next round.
``data`` of :func:`forward` and :func:`forward_backward` also takes a ``uri_file`` step output or
pipeline input holding a JSON array of datums::

    @pipeline(default_compute=compute_id, user_assigned_identity_id=identity_id)
    def train_round(session_id: str, step: int):
        batch = make_batch(step=step)
        with pt.resume_session(session_id, connection="loom") as round_session:
            pt.forward_backward(data=batch.outputs.batch, loss_fn="cross_entropy")
            pt.optim_step(learning_rate=1e-4)
        nxt = next_step(step=step, session_id=round_session.session_id)
        return {"session_id": nxt.outputs.session_id, "step": nxt.outputs.step, "keep_going": nxt.outputs.keep_going}

    @pipeline(default_compute=compute_id, user_assigned_identity_id=identity_id)
    def training():
        with pt.create_session(base_model="Qwen/Qwen3.8-27B", lora_rank=16, connection="loom") as session:
            session.repeat(train_round, step=0, condition="keep_going", max_iteration_count=100)
            pt.save_weights(path="final")
"""

import inspect
from contextvars import ContextVar, Token
from types import SimpleNamespace
from typing import Any, Callable, Dict, List, Mapping, Optional, Union

from .dsl import _ACTIVE_PIPELINE, _InputRef, _Node, _OutputRef, do_while
from .models import AssetTypes, InputOutputModes

__all__ = [
    "close_session",
    "create_session",
    "forward",
    "forward_backward",
    "optim_step",
    "resume_session",
    "sample",
    "save_weights",
    "save_weights_for_sampler",
]

_API_VERSION = "v1"
_DEFAULT_TIMEOUT_SEC = 1800


class _SessionScope:
    """Chains the steps of a ``with`` block on one session.

    Inside the block, steps default ``session_id`` to the previous step's output and ``connection``
    to the session's connection.
    """

    _auto_close = True
    _context: Any
    _connection: Any
    _latest: Any
    _closed: bool
    _token: Optional[Token]

    @property
    def session_id(self) -> Any:
        """The ``session_id`` output of the latest step in the session, including ``close_session``."""
        return self._latest

    def __enter__(self) -> Any:
        if self._token is not None:
            raise RuntimeError("This session is already open in a with block.")
        if _ACTIVE_PIPELINE.get() is not self._context:
            raise RuntimeError("Use the session in a with block inside the @pipeline function that created it.")
        self._token = _ACTIVE_SESSION.set(self)
        return self

    def __exit__(self, exc_type: Any, exc_value: Any, traceback: Any) -> None:
        token, self._token = self._token, None
        if token is not None:
            _ACTIVE_SESSION.reset(token)
        if exc_type is None and self._auto_close and not self._closed:
            self._latest = close_session(session_id=self._latest, connection=self._connection).outputs.session_id
            self._closed = True

    def repeat(
        self,
        body: Callable[..., Any],
        *,
        condition: Optional[str] = None,
        max_iteration_count: int,
        **inputs: Any,
    ) -> _Node:
        """Repeat a ``@pipeline`` function on this session with ``do_while``.

        The body is called with ``session_id`` set to the latest step of the session and the given
        ``inputs``. Every body output whose name matches a body input, at least ``session_id``,
        feeds that input in the next iteration. Steps after the loop continue from the session
        returned by its last iteration.

        :param body: A ``@pipeline`` function with a string input and output named ``session_id``,
            usually attaching to the session with :func:`resume_session`.
        :type body: callable
        :keyword condition: Name of a boolean ``is_control`` output of the body; a false value stops
            the loop. Omit to run until the iteration limit.
        :paramtype condition: str or None
        :keyword max_iteration_count: Maximum number of iterations, from 1 to 1000.
        :paramtype max_iteration_count: int
        :return: The body node; ``outputs`` holds the results of the last iteration.
        :rtype: ~types.SimpleNamespace
        :raises RuntimeError: If called outside this session's ``with`` block.
        :raises ValueError: If the body, its inputs and outputs, or the condition are invalid.
        """
        if self._token is None or _ACTIVE_PIPELINE.get() is not self._context:
            raise RuntimeError("Call repeat inside the session's with block.")
        if self._closed:
            raise RuntimeError("Cannot repeat steps on a closed session.")
        if "session_id" in inputs:
            raise ValueError("repeat passes session_id to the body; do not pass it as an input.")
        if "session_id" not in inspect.signature(body).parameters:
            raise ValueError("The repeat body needs a 'session_id' input.")
        node = body(session_id=self._latest, **inputs)
        if not isinstance(node, _Node) or node._graph_node["type"] != "pipeline":  # pylint: disable=protected-access
            raise ValueError("The repeat body must be a @pipeline function.")
        outputs = vars(node.outputs)
        if not isinstance(outputs.get("session_id"), _OutputRef):
            raise ValueError("The repeat body must return a 'session_id' output.")
        condition_ref = None
        if condition is not None:
            condition_ref = outputs.get(condition)
            if condition_ref is None:
                raise ValueError(f"The repeat body has no output named '{condition}'.")
        body_inputs = vars(node.inputs)
        do_while(
            body=node,
            condition=condition_ref,
            mapping={name: body_inputs[name] for name in outputs if name in body_inputs},
            max_iteration_count=max_iteration_count,
        )
        self._latest = outputs["session_id"]
        return node


class _Session(_Node, _SessionScope):
    """The ``create_session`` node, usable as ``with pt.create_session(...) as session:``.

    Leaving the block adds ``close_session`` after the last step, unless the block already closed
    the session.
    """

    def __init__(self, context: Any, name: str, outputs: Any, connection: Any) -> None:
        super().__init__(context, name, outputs)
        self._connection = connection
        self._latest = outputs.session_id
        self._closed = False
        self._token = None


class _ResumedSession(_SessionScope):
    """An existing session, usable as ``with pt.resume_session(session_id, connection=...) as session:``.

    It adds no node, and leaving the block does not close the session.
    """

    _auto_close = False

    def __init__(self, context: Any, session_id: Any, connection: Any) -> None:
        self._context = context
        self._connection = connection
        self._latest = session_id
        self._closed = False
        self._token = None


_ACTIVE_SESSION: ContextVar[Optional[_SessionScope]] = ContextVar("programmed_training_session", default=None)


class _StepOutputs:
    """Outputs of a step; ``result`` is declared on the node the first time it is referenced."""

    def __init__(self, context: Any, node: str) -> None:
        self._context = context
        self._node = node
        self.session_id = _OutputRef(context, node, "session_id", "string", None)

    def __getattr__(self, name: str) -> _OutputRef:
        if name != "result":
            raise AttributeError(name)
        graph_node = self._context.jobs[self._node]
        graph_node["component"]["outputs"]["result"] = {"type": AssetTypes.URI_FILE}
        graph_node["outputs"]["result"] = {
            "job_output_type": AssetTypes.URI_FILE,
            "mode": InputOutputModes.READ_WRITE_MOUNT,
        }
        self.result = _OutputRef(
            self._context, self._node, "result", AssetTypes.URI_FILE, InputOutputModes.READ_WRITE_MOUNT
        )
        return self.result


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


def _data_binding(context: Any, value: Any) -> str:
    if isinstance(value, _InputRef):
        if value.owner is not context or value.type != AssetTypes.URI_FILE:
            raise ValueError("'data' needs a uri_file input of this pipeline.")
        return f"${{{{parent.inputs.{value.name}}}}}"
    if value.owner is not context or value.type not in (None, AssetTypes.URI_FILE):
        raise ValueError("'data' needs a uri_file output of a step in this pipeline.")
    if value.type is None:
        # A loaded component's output takes its type from the input it feeds.
        context.jobs[value.node]["outputs"].setdefault(
            value.name, {"job_output_type": AssetTypes.URI_FILE, "mode": InputOutputModes.READ_WRITE_MOUNT}
        )
    return f"${{{{parent.jobs.{value.node}.outputs.{value.name}}}}}"


def _add_step(
    operation: str,
    *,
    connection: Optional[Union[str, Any]],
    session_id: Optional[Any] = None,
    request: Optional[Dict[str, Any]] = None,
    data: Optional[Union[_InputRef, _OutputRef]] = None,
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
    if data is not None:
        component.setdefault("inputs", {})["data"] = {"type": AssetTypes.URI_FILE}
        node.setdefault("inputs", {})["data"] = {"job_input_type": "literal", "value": _data_binding(context, data)}
    if request is not None:
        component["request"] = request
    if display_name is not None:
        component["display_name"] = display_name
        node["display_name"] = display_name
    context.jobs[name] = node
    outputs = _StepOutputs(context, name)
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


def resume_session(session_id: Any, *, connection: Union[str, Any]) -> _ResumedSession:
    """Attach to an existing session, for ``with pt.resume_session(session_id, connection=...) as session:``.

    Steps inside the block chain on the session like in :func:`create_session`, but no node is added
    for the session itself and the session stays open when the block ends. Use it in a ``@pipeline``
    function that :meth:`repeat <_SessionScope.repeat>` runs as a loop body.

    :param session_id: The session: a string, a pipeline input, or a step output.
    :type session_id: str
    :keyword connection: Name of the Programmed Training project connection, or a pipeline input.
    :paramtype connection: str
    :return: The session; ``session_id`` is the latest step in the session.
    :rtype: ~types.SimpleNamespace
    :raises RuntimeError: If called outside a ``@pipeline`` function.
    """
    context = _ACTIVE_PIPELINE.get()
    if context is None:
        raise RuntimeError("pt.resume_session must be called inside a @pipeline function.")
    _binding(context, session_id, "session_id")
    _binding(context, connection, "connection")
    return _ResumedSession(context, session_id, connection)


def _loss_request(
    key: str, data: Any, loss_fn: str, loss_fn_config: Optional[Mapping[str, Any]]
) -> Dict[str, Any]:
    body: Dict[str, Any] = {}
    if not isinstance(data, (_InputRef, _OutputRef)):
        body["data"] = [dict(item) for item in data]
    body["loss_fn"] = loss_fn
    if loss_fn_config is not None:
        body["loss_fn_config"] = dict(loss_fn_config)
    return {key: body}


def _data_input(data: Any) -> Optional[Union[_InputRef, _OutputRef]]:
    return data if isinstance(data, (_InputRef, _OutputRef)) else None


def forward(
    *,
    session_id: Optional[Any] = None,
    data: Union[List[Mapping[str, Any]], Any],
    loss_fn: str,
    connection: Optional[Union[str, Any]] = None,
    loss_fn_config: Optional[Mapping[str, Any]] = None,
    display_name: Optional[str] = None,
    timeout_sec: int = _DEFAULT_TIMEOUT_SEC,
) -> SimpleNamespace:
    """Compute the loss on a batch without updating the weights.

    :keyword session_id: The session, usually ``outputs.session_id`` of an earlier step. Defaults to
        the previous step inside a ``with pt.create_session(...)`` block.
    :keyword data: The batch of training examples: a list of datums sent in the request, or a
        ``uri_file`` pipeline input or step output holding a JSON array of datums, bound as the
        node's ``data`` input.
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
        data=_data_input(data),
        display_name=display_name,
        timeout_sec=timeout_sec,
    )


def forward_backward(
    *,
    session_id: Optional[Any] = None,
    data: Union[List[Mapping[str, Any]], Any],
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
        data=_data_input(data),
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
