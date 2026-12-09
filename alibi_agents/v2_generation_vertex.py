"""Compact review schemas for the generation transport."""

from agents import AgentOutputSchema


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
