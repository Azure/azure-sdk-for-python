# ------------------------------------
# Copyright (c) Microsoft Corporation.
# Licensed under the MIT License.
# ------------------------------------
"""Hand-written Test Proxy sanitizer conditions for traffic not covered by operation_uri_conditions.py.

The generated table only covers requests sent by the azure-ai-projects operations. Add keys here for
other hosts (ARM, Blob Storage, OpenAI client, ...). Keys must not collide with the generated keys.
"""

PATCH_URI_CONDITIONS = {
    # Every request. Use for rules that redact names or secrets that may appear in any traffic,
    # such as live resource names from .env, which recordings cannot reveal ahead of time.
    "all": {"uriRegex": r"^"},
    # OpenAI-client requests sent through `project_client.get_openai_client()`.
    "openai.conversations": {"uriRegex": r"/openai/(?:v1/)?conversations(?:[/?]|$)"},
    "openai.evals": {"uriRegex": r"/openai/(?:v1/)?evals(?:[/?]|$)"},
    "openai.files": {"uriRegex": r"/openai/(?:v1/)?files(?:[/?]|$)"},
    "openai.fine_tuning": {"uriRegex": r"/openai/(?:v1/)?fine_tuning(?:[/?]|$)"},
    "openai.responses": {"uriRegex": r"/openai/(?:v1/)?responses(?:[/?]|$)"},
    # Azure Resource Manager requests. The host is rewritten to `sanitized.azure.com` while recording,
    # and the proxy's default host sanitizer capitalizes it, so match both hosts case-insensitively.
    "arm": {"uriRegex": r"^(?i:https://(?:management|sanitized)\.azure\.com/)"},
    # Azure Blob Storage requests, such as uploads to the SAS URLs returned by `pending_upload`.
    "blob": {"uriRegex": r"^(?i:https://[^/]+\.blob\.core\.windows\.net/)"},
}
