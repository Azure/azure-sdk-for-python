# ------------------------------------
# Copyright (c) Microsoft Corporation.
# Licensed under the MIT License.
# ------------------------------------
"""Async components operations — fetch a registered component version as a pipeline step."""

from types import SimpleNamespace
from typing import Any, Callable

from azure.core.tracing.decorator_async import distributed_trace_async

from ._pipeline_component_registration_operations import (
    PipelineComponentRegistrationOperations as _GeneratedComponentRegistrationOperations,
)


class BetaComponentsOperations:
    """Operations for components registered in the project.

    .. warning::
        **DO NOT** instantiate this class directly.

        Instead, you should access the following operations through
        :class:`~azure.ai.projects.aio.AIProjectClient`'s
        :attr:`beta.components <azure.ai.projects.aio.operations.BetaOperations.components>` attribute.
    """

    def __init__(self, client: Any, config: Any, serializer: Any, deserializer: Any) -> None:
        self._registration = _GeneratedComponentRegistrationOperations(client, config, serializer, deserializer)

    @distributed_trace_async
    async def get(self, name: str, version: str, **kwargs: Any) -> Callable[..., SimpleNamespace]:
        """Get a registered command component version for use as a pipeline step.

        The returned callable is used inside a ``@pipeline`` function like a ``@component``. The
        node references the registered component by its ID, and its outputs carry the types
        declared by the component, so they can feed other steps or be returned as pipeline outputs.

        :param name: The component name.
        :type name: str
        :param version: The component version.
        :type version: str
        :return: A callable that adds the component as a pipeline step.
        :rtype: callable
        :raises ~azure.core.exceptions.ResourceNotFoundError: If the component version does not exist.
        :raises ValueError: If the component is not a command component.
        """
        from ...dsl import _step_from_component_resource  # pylint: disable=import-outside-toplevel

        resource = await self._registration._get_command_component(  # pylint: disable=protected-access
            name, version, **kwargs
        )
        return _step_from_component_resource(resource)
