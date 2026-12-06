"""Compact review schemas and redacted diagnostics for the generation transport."""

import re

from agents import AgentOutputSchema
from openai import APIConnectionError, APIStatusError


class ReviewOutputSchema(AgentOutputSchema):
    """Send a simple JSON Schema while retaining the SDK's strict Pydantic parser."""

    def json_schema(self):
        schema = super().json_schema()
        definitions = schema.get("$defs", {})

        def project(node):
            if "$ref" in node:
                # These review models only use acyclic, local Pydantic definitions.
                return project(definitions[node["$ref"].removeprefix("#/$defs/")])
            result = {key: node[key] for key in ("type", "enum", "required", "additionalProperties")
                      if key in node}
            if "properties" in node:
                result["properties"] = {key: project(value) for key, value in node["properties"].items()}
            if "items" in node:
                result["items"] = project(node["items"])
            if "anyOf" in node:
                result["anyOf"] = [project(branch) for branch in node["anyOf"]]
            return result

        return project(schema)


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

    if isinstance(error.body, dict):
        body = error.body.get("error", error.body)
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
    """Return an allowlisted category without emitting a provider payload or message."""
    if isinstance(error, APIConnectionError):
        return "provider_connection"
    if isinstance(error, APIStatusError):
        status = error.status_code
        if status == 400:
            return _bad_request(error)
        return {
            401: "provider_authentication", 403: "provider_permission",
            404: "provider_model_or_endpoint", 429: "provider_rate_limit",
        }.get(status, "provider_server_error" if status >= 500 else "provider_status_error")
    return "runtime_failure"
