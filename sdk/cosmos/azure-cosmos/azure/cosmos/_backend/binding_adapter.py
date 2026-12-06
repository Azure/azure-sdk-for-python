# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Run sync client operations through the compiled part of the SDK.

For example, when the customer app reads database "sales", BindingAdapter
passes the prepared read to azure.cosmos._rust, the compiled part of the
SDK. It sends the request to the service backend and turns the result into
Python values, or into a Python exception if the read failed::

    BindingAdapter: prepare the read for database "sales"
        -> azure.cosmos._rust: send the request to the service backend
        -> service backend: return the database properties
        -> azure.cosmos._rust: turn the response into Python values

If azure.cosmos._rust is missing, this module still imports, but creating a
client raises ImportError.
"""
from __future__ import annotations
import logging
from concurrent.futures import wait
from typing import TYPE_CHECKING, Any, Iterator, Optional

from azure.core.exceptions import ClientAuthenticationError
from .._operation_deadline import remaining_timeout
from .._telemetry import get_operation, log_error_diagnostics, log_response_diagnostics, record_failed_lookup
from ..runtime import CosmosRuntime

from .cosmos_adapter import CosmosAdapter
from .operations import (
    OP_TO_BINDING_FUNCTION_NAME,
    get_page_binding_function_name,
)
from .errors import BindingProtocolError, PagePreflightError
from .contracts import (
    BackendResponse, ContainerMetadata, PreparedClientConfig, PreparedPageRequest, PreparedRequest, BackendPage,
)
from ._binding_conversions import (
    build_backend_response, build_binding_request_from_page,
    build_container_metadata, response_exception_from_binding,
    build_backend_page, page_binding_call_arguments,
)
from ._binding_adapter_shared import (
    BindingAdapterShared,
    _binding_error_type,
    driver_transport_error_type,
    transport_exception_from_binding,
    driver_unsupported_query_error_type,
    finalize_adapter_resources,
    is_credential_error,
    operation_timeout_error,
    page_binding_call_errors,
    page_operation_is_traced,
    release_driver_handle_quietly,
    validate_page_request,
)
from .constants import BACKEND_NAME_RUST
from .request_settings import binding_settings_contract_error

if TYPE_CHECKING:
    from azure.cosmos._rust import _DriverHandle, _ItemFeedCursor

_LOGGER = logging.getLogger(__name__)

# Load once during normal use. Tests can replace this reference with a fake module.
_rust_module: Optional[Any] = None
try:
    from azure.cosmos import _rust  # type: ignore[attr-defined]
    _rust_module = _rust
except ImportError:
    _LOGGER.debug(
        "_rust module not available; BindingAdapter construction raises "
        "ImportError if the compiled part of the SDK (azure.cosmos._rust) cannot be loaded."
    )

# Save the exception classes from azure.cosmos._rust that are turned into public exceptions.
_DRIVER_TRANSPORT_ERROR = driver_transport_error_type(_rust_module)
_DRIVER_RESPONSE_ERROR = _binding_error_type(_rust_module, "_DriverResponseError")
_UNSUPPORTED_QUERY_ERROR = driver_unsupported_query_error_type(_rust_module)
_REQUEST_CONTRACT_ERROR = binding_settings_contract_error(_rust_module) if _rust_module is not None else None


# Look up functions per call so tests can install a stand-in module.
def _binding_function_for_op(op: str) -> Optional[Any]:
    """Look up the Rust function for a non-page operation.

    Return None if the extension, mapping, or export is missing. This lookup does not acquire a
    driver or validate the export.

    :param op: The SDK's operation name, from the prepared request.
    :type op: str
    :returns: The matching azure.cosmos._rust function, or ``None``.
    :rtype: typing.Callable or None
    """
    binding_function_name = OP_TO_BINDING_FUNCTION_NAME.get(op)
    if binding_function_name is None or _rust_module is None:
        return None
    return getattr(_rust_module, binding_function_name, None)


def _binding_function_by_name(binding_function_name: Optional[str]) -> Optional[Any]:
    """Look up a Rust function by its resolved name.

    Return None for a missing name, extension, or export.

    :param binding_function_name: A function name, or ``None`` if none applies.
    :type binding_function_name: str or None
    :returns: The matching azure.cosmos._rust function, or ``None``.
    :rtype: typing.Callable or None
    """
    if binding_function_name is None or _rust_module is None:
        return None
    return getattr(_rust_module, binding_function_name, None)


class BindingAdapter(BindingAdapterShared, CosmosAdapter):
    """Keep one client's settings and run its operations.

    The adapter connects to the service on first use and reuses that
    connection for later operations::

        create client -> save settings, not connected yet
        first operation -> connect -> run
        later operation -> reuse the connection -> run
        close -> release this client's hold on the connection

    BindingAdapterShared supplies the common setup and cleanup code, not
    shared settings.
    """

    name = BACKEND_NAME_RUST

    def __init__(
        self,
        endpoint: str,
        master_key: Optional[str] = None,
        client_config: Optional[PreparedClientConfig] = None,
        token_credential: Optional[Any] = None,
        runtime: Optional[CosmosRuntime] = None,
    ) -> None:
        """Save the client's inputs. This does not connect to the service.

        See BindingAdapterShared._init_shared for what is saved and which
        settings are rejected.
        """
        self._init_shared(endpoint, master_key, client_config, token_credential, runtime)

    def _ensure_driver_handle(self, *, deadline: Optional[float] = None) -> _DriverHandle:
        """Return the client's driver handle, getting one first if needed.

        The first request on a client gets the handle in a background thread.
        Requests that arrive while that is running wait for the same result.
        Each request waits only until its own deadline. If a request times out
        or the user presses Ctrl+C, only that request stops waiting; the
        background thread keeps going so later requests can use the handle.

        :keyword deadline: Time (from time.monotonic()) when this request stops waiting,
            or None to wait without a limit.
        :paramtype deadline: float or None
        :return: The client's driver handle.
        :rtype: ~azure.cosmos._rust._DriverHandle
        :raises RuntimeError: If the client is closed.
        :raises ~azure.cosmos.exceptions.CosmosClientTimeoutError: If the deadline passes before the handle is ready.
        :raises ~azure.cosmos.exceptions.CosmosHttpResponseError: If the service backend rejects the request
            to read the account's details, for example because the account key is wrong.
        :raises ~azure.core.exceptions.ServiceRequestError: If account discovery cannot establish a connection.
        :raises ~azure.core.exceptions.ServiceResponseError: If no response is available and delivery is uncertain.
        """
        if _REQUEST_CONTRACT_ERROR is not None:
            raise RuntimeError(_REQUEST_CONTRACT_ERROR)
        if _rust_module is None:
            raise ImportError(
                "A component needed to connect the client is unavailable. "
                "Reinstall the azure-cosmos package for your platform and Python version."
            )
        remaining_timeout(deadline)
        with self._driver_handle_lock:
            if self._closing:
                raise RuntimeError("CosmosClient is closed. Create a new client to send requests.")
            if self._driver_handle is not None:
                return self._driver_handle
            future = self._start_driver_acquisition(_rust_module, _LOGGER)
        while not future.done():
            remaining = remaining_timeout(deadline)
            # Short waits let Python process Ctrl+C on Windows as well as POSIX.
            wait((future,), timeout=0.1 if remaining is None else min(remaining, 0.1))
            remaining_timeout(deadline)
        driver_handle = future.result()
        remaining_timeout(deadline)
        return driver_handle

    def close(self) -> None:
        """Release this adapter's bridge and driver handle at most once.

        The caller owns the credential. Other clients and in-flight operations can keep using the
        driver.
        """
        with self._driver_handle_lock:
            self._closing = True
            driver_handle = self._driver_handle
            self._driver_handle = None
            self._runtime = None
        try:
            self._close_token_credential_bridge()
        finally:
            if driver_handle is not None:
                release_driver_handle_quietly(driver_handle, _rust_module)

    def __del__(self) -> None:
        """Hand abandoned resources to the cleanup helper without raising.

        Unclosed BindingAdapter -> detach its async credential bridge and driver handle
        -> finalize_adapter_resources. Explicit close remains the normal path.
        """
        try:
            with self._driver_handle_lock:
                self._closing = True
                driver_handle, self._driver_handle = self._driver_handle, None
            credential = self._take_token_credential_for_close()
            finalize_adapter_resources(credential, driver_handle, _rust_module)
        except Exception:  # pylint: disable=broad-except
            # Never raise from object finalization.
            pass

    def execute(
        self, prepared: PreparedRequest, *, deadline: Optional[float] = None
    ) -> BackendResponse:
        """Execute one prepared request and return the response with its body as bytes.

        Check function availability before acquiring a driver. Pass only the remaining time and
        propagate failures without retrying through another backend.

        :param prepared: Operation inputs to send.
        :type prepared: ~azure.cosmos._backend.contracts.PreparedRequest
        :keyword deadline: Absolute monotonic deadline, or None to compute one from the request settings.
        :paramtype deadline: float or None
        :return: Normalized backend response with unparsed body bytes.
        :rtype: ~azure.cosmos._backend.contracts.BackendResponse
        """
        if not isinstance(prepared, PreparedRequest):
            raise TypeError("execute requires a PreparedRequest")
        prepared = self._with_client_headers(prepared)
        deadline = self._request_deadline(deadline, prepared.settings.timeout_seconds)
        if _rust_module is None:
            raise ImportError(
                "BindingAdapter.execute: the compiled "
                "azure.cosmos._rust module is not present in "
                "this environment. Install an azure-cosmos wheel built for this "
                "operating system, processor, and Python version, or rebuild "
                "the extension from the current source.",
                name="azure.cosmos._rust",
            )

        binding_function = _binding_function_for_op(prepared.op)
        if not callable(binding_function):
            binding_name = OP_TO_BINDING_FUNCTION_NAME.get(prepared.op)
            if binding_name is not None:
                raise RuntimeError(
                    f"The compiled azure.cosmos._rust extension does not export a callable {binding_name}; "
                    "install a matching azure-cosmos wheel or rebuild the extension from the current source."
                )
            raise NotImplementedError("BindingAdapter.execute does not yet support op={!r}.".format(prepared.op))
        operation = get_operation(self, prepared.op)
        contribution = operation.begin_contribution() if operation is not None else None
        try:
            driver_handle = self._ensure_driver_handle(deadline=deadline)
        except Exception as exc:
            if contribution is not None:
                contribution.setup_error(exc)
            log_error_diagnostics(self, exc, prepared.op)
            raise
        # This records the chosen function, not proof that a request was sent.
        # Do not include the driver handle in logs.
        _LOGGER.debug(
            "cosmos backend=%s op=%s binding_function=%s",
            BACKEND_NAME_RUST,
            prepared.op,
            OP_TO_BINDING_FUNCTION_NAME.get(prepared.op),
        )
        raw_response = self._call_operation(binding_function, driver_handle, prepared, deadline, contribution)
        if raw_response is None:
            raise BindingProtocolError("No response was returned for this request.")
        if contribution is not None:
            raw_response = contribution.response(raw_response)
        response = build_backend_response(*raw_response)
        log_response_diagnostics(self, prepared.op, response)
        return response

    def _call_operation(
        self,
        binding_function: Any,
        driver_handle: _DriverHandle,
        prepared: PreparedRequest,
        deadline: Optional[float],
        contribution: Any,
    ) -> Any:
        """Call the Rust function and translate operation failures.

        :param binding_function: Callable export selected and validated before driver acquisition.
        :type binding_function: typing.Callable
        :param driver_handle: Acquired owning handle for this operation.
        :type driver_handle: ~azure.cosmos._rust._DriverHandle
        :param prepared: Operation inputs, including merged client headers.
        :type prepared: ~azure.cosmos._backend.contracts.PreparedRequest
        :param deadline: Absolute monotonic deadline, or None.
        :type deadline: float or None
        :param contribution: Operation diagnostics recorder, or None when tracing is inactive.
        :type contribution: typing.Any
        :return: Response tuple from azure.cosmos._rust, before conversion.
        :rtype: typing.Any
        """
        # A transport error does not prove the service backend did no work.
        try:
            binding_kwargs: dict[str, Any] = {}
            if deadline is not None:
                binding_kwargs["timeout_seconds"] = remaining_timeout(deadline)
            if contribution is not None:
                binding_kwargs["include_attempts"] = True
            raw_response = binding_function(driver_handle, prepared, **binding_kwargs)
        except TimeoutError as exc:
            if contribution is not None:
                contribution.error(exc)
            if deadline is None or is_credential_error(exc):
                raise
            raise operation_timeout_error(exc) from exc
        except ClientAuthenticationError as exc:
            if contribution is not None:
                contribution.error(exc)
            raise
        except _DRIVER_TRANSPORT_ERROR as exc:
            if contribution is not None:
                contribution.error(exc)
            raise transport_exception_from_binding(exc) from exc
        except _DRIVER_RESPONSE_ERROR as exc:
            if contribution is not None:
                contribution.error(exc)
            error = response_exception_from_binding(exc)
            log_error_diagnostics(self, error, prepared.op)
            raise error from exc
        except Exception as exc:
            # Only ValueError and errors that azure.cosmos._rust marks as credential
            # errors carry attempt diagnostics.
            if contribution is not None and (isinstance(exc, ValueError) or is_credential_error(exc)):
                contribution.error(exc)
            raise
        return raw_response

    def get_container_metadata(
        self, container_link: str, *, deadline: Optional[float] = None, op: Optional[str] = None
    ) -> ContainerMetadata:
        """Get the container's service-assigned resource ID and partition-key definition.

        Attribute lookup failures to the requesting operation when it is being traced.

        :param container_link: Container resource address.
        :type container_link: str
        :keyword deadline: Absolute monotonic deadline, or None to use the client timeout.
        :paramtype deadline: float or None
        :keyword op: Operation requiring metadata, or None when no operation owns the lookup.
        :paramtype op: str or None
        :return: Validated container identity and partition-key definition.
        :rtype: ~azure.cosmos._backend.contracts.ContainerMetadata
        """
        deadline = self._request_deadline(deadline)
        if _rust_module is None:
            raise ImportError(
                "A component needed to read container properties is unavailable. "
                "Reinstall the azure-cosmos package for your platform and Python version."
            )
        binding_function = getattr(_rust_module, "get_container_metadata", None)
        if not callable(binding_function):
            raise RuntimeError(
                "The installed azure-cosmos package cannot read container properties. "
                "Reinstall the package and try again."
            )
        operation = get_operation(self, op) if op is not None else None
        try:
            driver_handle = self._ensure_driver_handle(deadline=deadline)
        except Exception as exc:
            record_failed_lookup(operation, exc, setup=True)
            log_error_diagnostics(self, exc)
            raise
        binding_kwargs: dict[str, Any] = {}
        if deadline is not None:
            binding_kwargs["timeout_seconds"] = remaining_timeout(deadline)
        if operation is not None:
            binding_kwargs["include_attempts"] = True
        try:
            # The non-None export is a function from azure.cosmos._rust; pylint cannot inspect that module.
            # pylint: disable-next=not-callable
            raw_response = binding_function(driver_handle, container_link, **binding_kwargs)
        except TimeoutError as exc:
            record_failed_lookup(operation, exc)
            if deadline is None or is_credential_error(exc):
                raise
            raise operation_timeout_error(exc) from exc
        except ClientAuthenticationError as exc:
            record_failed_lookup(operation, exc)
            raise
        except _DRIVER_TRANSPORT_ERROR as exc:
            record_failed_lookup(operation, exc)
            raise transport_exception_from_binding(exc) from exc
        except _DRIVER_RESPONSE_ERROR as exc:
            record_failed_lookup(operation, exc)
            error = response_exception_from_binding(exc)
            log_error_diagnostics(self, error)
            raise error from exc
        except Exception as exc:
            # Only ValueError and errors that azure.cosmos._rust marks as credential
            # errors carry attempt diagnostics.
            if isinstance(exc, ValueError) or is_credential_error(exc):
                record_failed_lookup(operation, exc)
            raise
        return build_container_metadata(raw_response)

    def execute_pages(
        self, prepared: PreparedPageRequest, *, deadline: Optional[float] = None
    ) -> Iterator[BackendPage]:
        """Fetch and yield one page when iteration begins.

        Use the request's cursor if present. The caller initiates subsequent fetches.

        :param prepared: Inputs and optional retained cursor for one page fetch.
        :type prepared: ~azure.cosmos._backend.contracts.PreparedPageRequest
        :keyword deadline: Absolute monotonic deadline, or None to compute one from the request settings.
        :paramtype deadline: float or None
        :return: Iterator yielding one backend page.
        :rtype: typing.Iterator[azure.cosmos._backend.contracts.BackendPage]
        """
        self.validate_page_request(prepared)
        deadline = self._request_deadline(deadline, prepared.settings.timeout_seconds)
        binding_function_name = get_page_binding_function_name(
            prepared.op, uses_cursor=prepared.cursor is not None
        )
        binding_function = _binding_function_by_name(binding_function_name)
        if binding_function is None:
            raise BindingProtocolError(
                "The SDK could not fetch the requested page because a required component was unavailable."
            )
        operation = get_operation(self, prepared.op) if page_operation_is_traced(prepared) else None
        contribution = operation.begin_contribution() if operation is not None else None
        try:
            driver_handle = self._ensure_driver_handle(deadline=deadline)
        except Exception as exc:
            if contribution is not None:
                contribution.setup_error(exc)
            log_error_diagnostics(self, exc, prepared.op)
            raise
        binding_request = self._with_client_headers(build_binding_request_from_page(prepared))
        _LOGGER.debug(
            "cosmos backend=%s op=%s binding_function=%s",
            BACKEND_NAME_RUST,
            prepared.op,
            binding_function_name,
        )
        with page_binding_call_errors(deadline, _UNSUPPORTED_QUERY_ERROR, _DRIVER_TRANSPORT_ERROR):
            args, kwargs = page_binding_call_arguments(driver_handle, binding_request, prepared, deadline)
            if contribution is not None:
                kwargs["include_attempts"] = True
            try:
                result = binding_function(*args, **kwargs)
            except (TimeoutError, ClientAuthenticationError) as exc:
                if contribution is not None:
                    contribution.error(exc)
                raise
            except _DRIVER_TRANSPORT_ERROR as exc:
                if contribution is not None:
                    contribution.error(exc)
                raise
            except _UNSUPPORTED_QUERY_ERROR as exc:
                if contribution is not None:
                    contribution.error(exc)
                raise
            except Exception as exc:
                # Only ValueError and errors that azure.cosmos._rust marks as credential
                # errors carry attempt diagnostics.
                if contribution is not None and (isinstance(exc, ValueError) or is_credential_error(exc)):
                    contribution.error(exc)
                raise
            if contribution is not None:
                result = contribution.response(result)
            response = build_backend_response(*result)
        log_response_diagnostics(self, prepared.op, response)
        yield build_backend_page(prepared, response)

    def validate_page_request(self, prepared: PreparedPageRequest) -> None:
        """Check support for the operation and cursor mode before acquiring a driver or fetching
        data.

        :param prepared: Page request whose operation and cursor mode require validation.
        :type prepared: ~azure.cosmos._backend.contracts.PreparedPageRequest
        """
        validate_page_request(prepared, _rust_module, _binding_function_by_name, "BindingAdapter")

    def create_item_feed_cursor(self) -> _ItemFeedCursor:
        """Create an empty cursor for one iterator without acquiring a driver or fetching a page.

        :return: New empty item-feed cursor.
        :rtype: ~azure.cosmos._rust._ItemFeedCursor
        """
        if _rust_module is None:
            raise PagePreflightError(
                "The compiled azure.cosmos._rust module is not present."
            )
        if not hasattr(_rust_module, "_ItemFeedCursor"):
            raise RuntimeError(
                "The installed azure-cosmos package is missing a component needed to read item pages. "
                "Reinstall the package and try again."
            )
        # This private function from azure.cosmos._rust creates the item-feed cursor.
        return _rust_module._ItemFeedCursor()  # pylint: disable=protected-access
