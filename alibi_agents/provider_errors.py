"""Allowlisted diagnostics for provider failures across the SDK runtimes."""

import re

import httpx
from google.auth.exceptions import DefaultCredentialsError, RefreshError, TransportError
from openai import APIConnectionError, APIStatusError

TRANSIENT_FAILURES = frozenset({"provider_connection", "provider_service_unavailable", "provider_server_error"})


_SCHEMA_FIELD = re.compile(r"\bresponse_?(?:json_?)?schema\b", re.I)
_SCHEMA_MESSAGE = re.compile(
    r"\bschema\b.{0,100}(?:too complex|too many states|invalid|could not be parsed|cannot be parsed)"
    r"|\b(?:invalid|malformed) (?:response |json |output )?schema\b"
    r"|\b(?:unsupported|unknown) schema (?:keyword|property|type)\b",
    re.I,
)
_UNSUPPORTED_CONFIG = re.compile(
    r"\b(?:not supported|unsupported|does not support|cannot be combined|incompatible with)\b",
    re.I,
)
_INVALID_PARAMETER = re.compile(
    r"\b(?:unknown|unrecognized) (?:name|field|parameter|argument)\b"
    r"|\b(?:invalid|missing) (?:value|parameter|field)\b",
    re.I,
)


def _provider_error_payload(error: APIStatusError) -> dict:
    # LiteLLM's outer exception can carry an empty synthetic response. The original
    # Vertex error is available on the chained HTTP exception in the pinned adapter.
    current = error
    for _ in range(5):
        response = getattr(current, "response", None)
        if response is not None and response.status_code == 400:
            try:
                payload = response.json() if len(response.content) <= 32_768 else None
            except (ValueError, RuntimeError):
                payload = None
            if isinstance(payload, dict):
                body = payload.get("error", payload)
                if isinstance(body, dict) and ("message" in body or "details" in body):
                    return body
        current = current.__cause__ or current.__context__
        if current is None:
            break

    payload = getattr(error, "body", None)
    if isinstance(payload, dict):
        body = payload.get("error", payload)
        if isinstance(body, dict):
            return body
    return {}


def _bad_request(error: APIStatusError) -> str:
    if type(error).__module__ == "litellm.exceptions":
        from litellm.exceptions import UnsupportedParamsError

        if isinstance(error, UnsupportedParamsError):
            return "provider_unsupported_configuration"
    body = _provider_error_payload(error)
    message = body.get("message")
    message = message[:4096] if isinstance(message, str) else ""
    violations = []
    details = body.get("details")
    if isinstance(details, list):
        for detail in details:
            if isinstance(detail, dict) and detail.get("@type") == "type.googleapis.com/google.rpc.BadRequest":
                fields = detail.get("fieldViolations")
                if isinstance(fields, list):
                    violations.extend(field for field in fields if isinstance(field, dict))
    schema_violation = any(isinstance(item.get("field"), str) and _SCHEMA_FIELD.search(item["field"])
                           for item in violations)
    descriptions = " ".join(item["description"][:512] for item in violations[:8]
                            if isinstance(item.get("description"), str))
    detail_text = message + "\n" + descriptions
    if schema_violation or _SCHEMA_MESSAGE.search(detail_text):
        return "provider_schema_rejected"
    if _UNSUPPORTED_CONFIG.search(detail_text):
        return "provider_unsupported_configuration"
    if violations or _INVALID_PARAMETER.search(message):
        return "provider_invalid_parameters"
    if _SCHEMA_FIELD.search(message):
        return "provider_schema_rejected"
    return "provider_bad_request"


def provider_failure(error: Exception) -> str:
    """Classify a bounded exception chain without emitting a payload or message."""
    fallback = "runtime_failure"
    current = error
    for _ in range(5):
        if isinstance(current, (DefaultCredentialsError, RefreshError)):
            return "provider_authentication"
        if isinstance(current, (APIStatusError, httpx.HTTPStatusError)):
            status = current.response.status_code
            if status == 400:
                return _bad_request(current)
            return {
                401: "provider_authentication", 403: "provider_permission",
                404: "provider_model_or_endpoint", 422: "provider_invalid_parameters", 429: "provider_rate_limit",
                501: "provider_unsupported_configuration", 503: "provider_service_unavailable",
            }.get(status, "provider_server_error" if status >= 500 else "provider_status_error")
        if isinstance(current, (APIConnectionError, httpx.TransportError, TransportError, ConnectionError)):
            fallback = "provider_connection"
        current = current.__cause__ or current.__context__
        if current is None:
            break
    return fallback
