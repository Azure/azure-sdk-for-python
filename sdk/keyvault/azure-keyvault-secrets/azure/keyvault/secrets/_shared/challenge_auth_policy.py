# ------------------------------------
# Copyright (c) Microsoft Corporation.
# Licensed under the MIT License.
# ------------------------------------
"""Policy implementing Key Vault's challenge authentication protocol.

Normally the protocol is only used for the client's first service request, upon which:
1. The challenge authentication policy sends a copy of the request, without authorization or content.
2. Key Vault responds 401 with a header (the 'challenge') detailing how the client should authenticate such a request.
3. The policy authenticates according to the challenge and sends the original request with authorization.

The policy caches the challenge and thus knows how to authenticate future requests. However, authentication
requirements can change. For example, a vault may move to a new tenant. In such a case the policy will attempt the
protocol again.
"""

from contextlib import contextmanager
from copy import deepcopy
import time
from typing import Any, Dict, Iterator, Optional, Tuple, Union
from urllib.parse import urljoin, urlparse

from azure.core.credentials import AccessToken, AccessTokenInfo, TokenProvider
from azure.core.exceptions import ServiceRequestError
from azure.core.pipeline import PipelineRequest, PipelineResponse
from azure.core.pipeline.policies import BearerTokenCredentialPolicy
from azure.core.rest import HttpRequest, HttpResponse

from .http_challenge import HttpChallenge
from . import http_challenge_cache as ChallengeCache


# Key under which the original request is stashed on the per-request pipeline context during the challenge flow.
# Storing this per-request (rather than on the policy instance) prevents the body of one request from leaking into a
# subsequent request made by the same client.
_REQUEST_COPY_KEY = "key_vault_request_copy"
_CHALLENGE_INFO_KEY = "key_vault_challenge_info"
_ChallengeInfo = Tuple[str, str, Optional[str]]
# Eviction identity is separate from the immutable accepted scope and tenant.
_CHALLENGE_CACHE_KEY = "key_vault_challenge_cache"
_ChallengeCacheEntry = Tuple[str, Optional[HttpChallenge]]
_PAGING_URL_ERROR = "Key Vault paging requests must target the configured HTTPS vault origin."


def _paging_origin(url: str) -> Tuple[str, int]:
    if not isinstance(url, str):
        raise ValueError(_PAGING_URL_ERROR)
    try:
        parsed = urlparse(url)
        port = parsed.port
    except ValueError:
        raise ValueError(_PAGING_URL_ERROR) from None
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or "@" in parsed.netloc
        or "\\" in parsed.netloc
        or parsed.netloc.endswith(":")
    ):
        raise ValueError(_PAGING_URL_ERROR)
    # Compare the entire host authority, including IPv6 brackets, rather than a DNS suffix.
    host = parsed.netloc.rsplit(":", 1)[0] if port is not None else parsed.netloc
    return host.lower() if host.isascii() else host, 443 if port is None else port


def _validate_continuation(vault_url: str, link: Optional[str]) -> None:
    origin = _paging_origin(vault_url)
    if link is None or link == "":
        return
    if not isinstance(link, str):
        raise ValueError(_PAGING_URL_ERROR)
    try:
        parsed = urlparse(link)
    except ValueError:
        raise ValueError(_PAGING_URL_ERROR) from None
    # The generated pager joins a link with its own path. Network-path references and a
    # path beginning with // can replace the authority during that join.
    if (parsed.netloc and not parsed.scheme) or parsed.path.startswith("//"):
        raise ValueError(_PAGING_URL_ERROR)
    resolved = urljoin(vault_url.rstrip("/") + "/", link) if not parsed.scheme else link
    if _paging_origin(resolved) != origin:
        raise ValueError(_PAGING_URL_ERROR)


def _validate_request_url(request: PipelineRequest) -> None:
    # Keep the originating vault on the request context, not on the shared policy. Redirects and
    # retries must recheck the resolved URL before looking up a challenge or using a credential.
    if "_paging_vault_url" in request.context.options:
        request.context["_paging_origin"] = _paging_origin(request.context.options.pop("_paging_vault_url"))
    expected = request.context.get("_paging_origin")
    if expected is not None and _paging_origin(request.http_request.url) != expected:
        raise ValueError(_PAGING_URL_ERROR)
    # URL parsers used by transports can interpret backslashes as authority delimiters.
    if "\\" in urlparse(request.http_request.url).netloc:
        raise ValueError("Key Vault request URL must not contain backslashes in its authority.")
    if not request.http_request.url.lower().startswith("https"):
        raise ServiceRequestError(
            "Bearer token authentication is not permitted for non-TLS protected (non-https) URLs."
        )


def _has_claims(challenge: str) -> bool:
    """Check if a challenge header contains claims.

    :param challenge: The challenge header to check.
    :type challenge: str

    :returns: True if the challenge contains claims; False otherwise.
    :rtype: bool
    """
    # Split the challenge into its scheme and parameters, then check if any parameter contains claims
    parameters = challenge.strip().partition(" ")[2]
    return any("claims=" in item for item in parameters.split(","))


def _update_challenge(request: PipelineRequest, challenger: PipelineResponse) -> HttpChallenge:
    """Parse challenge from a challenge response and return it.

    :param request: The pipeline request that prompted the challenge response.
    :type request: ~azure.core.pipeline.PipelineRequest
    :param challenger: The pipeline response containing the authentication challenge.
    :type challenger: ~azure.core.pipeline.PipelineResponse

    :returns: An HttpChallenge object representing the authentication challenge.
    :rtype: HttpChallenge
    """

    challenge_header = challenger.http_response.headers.get("WWW-Authenticate")
    # HttpChallenge expects a scheme followed by a space and parameters.
    if not challenge_header or " " not in challenge_header.strip():
        raise ValueError("Invalid challenge header")
    challenge = HttpChallenge(
        request.http_request.url,
        challenge_header,
        response_headers=challenger.http_response.headers,
    )
    return challenge


def _request_origin(url: str) -> str:
    # Use the same authority equivalence as the cache, but don't share authentication across schemes.
    authority = ChallengeCache._get_cache_key(url).lower()  # pylint:disable=protected-access
    return urlparse(url).scheme.lower() + "://" + authority


def _get_challenge_info(
    request_url: str,
    previous: Optional[_ChallengeInfo],
    verify_resource: bool,
    expected_challenge: Optional[HttpChallenge],
) -> Tuple[Optional[str], Optional[str]]:
    try:
        if previous and previous[0] == _request_origin(request_url):
            scope, tenant = previous[1:]
        else:
            cached = ChallengeCache.get_challenge_for_url(request_url)
            if not cached or _request_origin(cached.source_uri) != _request_origin(request_url):
                return None, None
            expected_challenge = cached
            scope = cached.get_scope() or cached.get_resource() + "/.default"
            tenant = cached.tenant_id
        if verify_resource:
            _validate_challenge_resource(scope, request_url)
    except ValueError:
        ChallengeCache.remove_challenge_for_url_if_matches(request_url, expected_challenge)
        raise
    return scope, tenant


def _get_challenge_candidate(request: PipelineRequest) -> Optional[HttpChallenge]:
    entry: Optional[_ChallengeCacheEntry] = request.context.get(_CHALLENGE_CACHE_KEY)
    if entry and entry[0] == _request_origin(request.http_request.url):
        return entry[1]
    return None


def _remove_challenge_for_request(request: PipelineRequest) -> None:
    ChallengeCache.remove_challenge_for_url_if_matches(request.http_request.url, _get_challenge_candidate(request))


class _BoundToken(AccessTokenInfo):
    """Keep the token and the exact accepted challenge together in one policy cache slot."""

    def __init__(self, token: Union[AccessToken, AccessTokenInfo], info: _ChallengeInfo, claims: Optional[str]):
        super().__init__(
            token.token,
            token.expires_on,
            token_type=getattr(token, "token_type", "Bearer"),
            refresh_on=getattr(token, "refresh_on", None),
        )
        self._info = info
        self._claims = claims

    def matches(self, info: _ChallengeInfo, claims: Optional[str]) -> bool:
        now = time.time()
        return (
            self._info == info
            and self._claims == claims
            and self.expires_on - now >= 300
            and (self.refresh_on is None or self.refresh_on > now)
        )


@contextmanager
def _token_request(
    request: PipelineRequest, info: _ChallengeInfo, claims: Optional[str], *, fresh: bool
) -> Iterator[Dict[str, Any]]:
    _, _, tenant = info
    options: Dict[str, Any] = {}
    if fresh or claims is not None:
        options["claims"] = claims
    # AD FS challenges use "adfs" in place of a tenant ID.
    if not (tenant and tenant.lower().endswith("adfs")) and (fresh or tenant):
        options["tenant_id"] = tenant
    acquired = False
    try:
        yield options
        acquired = True
    finally:
        if not acquired:
            # Includes cancellation. Never evict a concurrent request's replacement.
            request.http_request.headers.pop("Authorization", None)
            request.context.pop(_CHALLENGE_INFO_KEY, None)
            _remove_challenge_for_request(request)


def _restore_request(request: PipelineRequest) -> None:
    request_copy = request.context.pop(_REQUEST_COPY_KEY, None)
    if request_copy and request_copy.method == request.http_request.method:
        # Preserve header changes made during discovery, including redirect cleanup.
        content_length = request_copy.headers.get("Content-Length")
        headers = deepcopy(request.http_request.headers)
        request_copy.headers.clear()
        request_copy.headers.update(headers)
        if content_length is None:
            request_copy.headers.pop("Content-Length", None)
        else:
            request_copy.headers["Content-Length"] = content_length
        request_copy.url = request.http_request.url
        request.http_request = request_copy


def _validate_challenge_resource(scope: str, request_url: str) -> None:
    resource_domain = urlparse(scope).netloc
    if not resource_domain:
        raise ValueError(f"The challenge contains invalid scope '{scope}'.")

    request_domain = urlparse(request_url).netloc
    if request_domain.lower().endswith(f".{resource_domain.lower()}"):
        return

    # Preserve existing authority matches and HTTPS request default-port equivalence for all resource schemes.
    request_domain = ChallengeCache._get_cache_key(request_url)  # pylint:disable=protected-access
    resource_authority = ChallengeCache._get_cache_key("https://" + resource_domain)  # pylint:disable=protected-access
    if not request_domain.lower().endswith(f".{resource_authority.lower()}"):
        raise ValueError(
            f"The challenge resource '{resource_domain}' does not match the requested domain. Pass "
            "`verify_challenge_resource=False` to your client's constructor to disable this verification. "
            "See https://aka.ms/azsdk/blog/vault-uri for more information."
        )


class ChallengeAuthPolicy(BearerTokenCredentialPolicy):
    """Policy for handling HTTP authentication challenges.

    :param credential: An object which can provide an access token for the vault, such as a credential from
        :mod:`azure.identity`
    :type credential: ~azure.core.credentials.TokenProvider
    :param str scopes: Lets you specify the type of access needed.
    """

    def __init__(self, credential: TokenProvider, *scopes: str, **kwargs: Any) -> None:
        # Azure Core passes enable_cae to both credential interfaces.
        super(ChallengeAuthPolicy, self).__init__(credential, *scopes, enable_cae=True, **kwargs)
        self._credential: TokenProvider = credential
        self._token: Optional[Union["AccessToken", "AccessTokenInfo"]] = None
        self._verify_challenge_resource = kwargs.pop("verify_challenge_resource", True)

    def send(self, request: PipelineRequest[HttpRequest]) -> PipelineResponse[HttpRequest, HttpResponse]:
        """Authorize request with a bearer token and send it to the next policy.

        We implement this method to account for the valid scenario where a Key Vault authentication challenge is
        immediately followed by a CAE claims challenge. The base class's implementation would return the second 401 to
        the caller, but we should handle that second challenge as well (and only return any third 401 response).

        :param request: The pipeline request object
        :type request: ~azure.core.pipeline.PipelineRequest

        :return: The pipeline response object
        :rtype: ~azure.core.pipeline.PipelineResponse
        """
        self.on_request(request)
        try:
            response = self.next.send(request)
        except Exception:  # pylint:disable=broad-except
            self.on_exception(request)
            raise

        self.on_response(request, response)
        if response.http_response.status_code == 401:
            return self.handle_challenge_flow(request, response)
        return response

    def handle_challenge_flow(
        self,
        request: PipelineRequest[HttpRequest],
        response: PipelineResponse[HttpRequest, HttpResponse],
        consecutive_challenge: bool = False,
    ) -> PipelineResponse[HttpRequest, HttpResponse]:
        """Handle the challenge flow of Key Vault and CAE authentication.

        :param request: The pipeline request object
        :type request: ~azure.core.pipeline.PipelineRequest
        :param response: The pipeline response object
        :type response: ~azure.core.pipeline.PipelineResponse
        :param bool consecutive_challenge: Whether the challenge is arriving immediately after another challenge.
            Consecutive challenges can only be valid if a Key Vault challenge is followed by a CAE claims challenge.
            True if the preceding challenge was a Key Vault challenge; False otherwise.

        :return: The pipeline response object
        :rtype: ~azure.core.pipeline.PipelineResponse
        """
        self._token = None  # any cached token is invalid
        if "WWW-Authenticate" in response.http_response.headers:
            # If the previous challenge was a KV challenge and this one is too, return the 401
            claims_challenge = _has_claims(response.http_response.headers["WWW-Authenticate"])
            if consecutive_challenge and not claims_challenge:
                _remove_challenge_for_request(request)
                return response

            request_authorized = self.on_challenge(request, response)
            if request_authorized:
                # if we receive a challenge response, we retrieve a new token
                # which matches the new target. In this case, we don't want to remove
                # token from the request so clear the 'insecure_domain_change' tag
                request.context.options.pop("insecure_domain_change", False)
                try:
                    response = self.next.send(request)
                except Exception:  # pylint:disable=broad-except
                    self.on_exception(request)
                    raise

                # If consecutive_challenge == True, this could be a third consecutive 401
                if response.http_response.status_code == 401 and not consecutive_challenge:
                    # If the previous challenge wasn't from CAE, we can try this function one more time
                    if not claims_challenge:
                        return self.handle_challenge_flow(request, response, consecutive_challenge=True)
                self.on_response(request, response)
        if response.http_response.status_code == 401 and "WWW-Authenticate" not in response.http_response.headers:
            self._token = None
            _remove_challenge_for_request(request)
        return response

    def on_request(self, request: PipelineRequest) -> None:
        _validate_request_url(request)
        request.context.pop(_CHALLENGE_INFO_KEY, None)
        challenge = ChallengeCache.get_challenge_for_url(request.http_request.url)
        request.context[_CHALLENGE_CACHE_KEY] = (_request_origin(request.http_request.url), challenge)
        if challenge:
            try:
                # A shared cache entry may have been stored by a client that disabled resource verification.
                scope = challenge.get_scope() or challenge.get_resource() + "/.default"
                if self._verify_challenge_resource:
                    _validate_challenge_resource(scope, request.http_request.url)
            except ValueError:
                self._token = None
                request.http_request.headers.pop("Authorization", None)
                ChallengeCache.remove_challenge_for_url_if_matches(request.http_request.url, challenge)
                raise
            request.context[_CHALLENGE_INFO_KEY] = (
                _request_origin(request.http_request.url),
                scope,
                challenge.tenant_id,
            )
            token = self._get_kv_token(request, challenge, fresh=False)
            _restore_request(request)
            bearer_token = token.token
            request.http_request.headers["Authorization"] = f"Bearer {bearer_token}"
            return

        # else: discover authentication information by eliciting a challenge from Key Vault. Remove any request data,
        # saving it for later. Key Vault will reject the request as unauthorized and respond with a challenge.
        # on_challenge will parse that challenge, use the original request including the body, authorize the
        # request, and tell super to send it again.
        # The original request is stashed on the request's context (per-request), so it cannot leak into a later
        # request made by the same client. A restored request must be stripped again if the cache is evicted on retry.
        request.http_request.headers.pop("Authorization", None)
        if request.http_request.content:
            request.context[_REQUEST_COPY_KEY] = request.http_request
            bodiless_request = HttpRequest(
                method=request.http_request.method,
                url=request.http_request.url,
                headers=deepcopy(request.http_request.headers),
            )
            bodiless_request.headers["Content-Length"] = "0"
            request.http_request = bodiless_request

    def on_challenge(self, request: PipelineRequest, response: PipelineResponse) -> bool:
        _validate_request_url(request)
        previous_challenge = request.context.pop(_CHALLENGE_INFO_KEY, None)
        try:
            challenge = _update_challenge(request, response)
        except ValueError:
            self._token = None
            request.http_request.headers.pop("Authorization", None)
            _remove_challenge_for_request(request)
            return False

        if challenge.claims:
            # Another request may have evicted or replaced the cache while this request was in flight.
            try:
                old_scope, old_tenant = _get_challenge_info(
                    request.http_request.url,
                    previous_challenge,
                    self._verify_challenge_resource,
                    _get_challenge_candidate(request),
                )
            except ValueError:
                self._token = None
                request.http_request.headers.pop("Authorization", None)
                raise
            if old_scope:
                challenge._parameters["scope"] = old_scope  # pylint:disable=protected-access
                challenge.tenant_id = old_tenant
        # azure-identity credentials require an AADv2 scope but the challenge may specify an AADv1 resource
        try:
            scope = challenge.get_scope() or challenge.get_resource() + "/.default"
            if self._verify_challenge_resource:
                _validate_challenge_resource(scope, request.http_request.url)
        except ValueError:
            self._token = None
            request.http_request.headers.pop("Authorization", None)
            _remove_challenge_for_request(request)
            raise

        ChallengeCache.set_challenge_for_url(request.http_request.url, challenge)
        request.context[_CHALLENGE_CACHE_KEY] = (_request_origin(request.http_request.url), challenge)
        request.context[_CHALLENGE_INFO_KEY] = (_request_origin(request.http_request.url), scope, challenge.tenant_id)

        # If we stashed the original request in on_request, use it now to send along the original body content
        _restore_request(request)

        token = self._get_kv_token(request, challenge, fresh=True)
        self._update_headers(request.http_request.headers, token.token)
        return True

    def _get_kv_token(self, request: PipelineRequest, challenge: HttpChallenge, *, fresh: bool) -> _BoundToken:
        info: _ChallengeInfo = request.context[_CHALLENGE_INFO_KEY]
        claims = challenge.claims
        token = self._token
        if not fresh and isinstance(token, _BoundToken) and token.matches(info, claims):
            return token
        with _token_request(request, info, claims, fresh=fresh) as options:
            token = _BoundToken(self._get_token(info[1], **options), info, claims)
        # Another thread can replace the policy slot before the header is written.
        self._token = token
        return token
