"""OpenAPI-only metadata for the public contract and interactive examples."""

from copy import deepcopy

from django.urls import reverse

from .api_errors import error_payload
from .openapi_examples import ACTION_RESPONSES, BINARY_SAMPLES, PAGE, RESPONSES
from .sprint4_schema import ERROR_SCHEMA


def json_response(description, schema, example):
    return {
        "description": description,
        "content": {"application/json": {"schema": schema, "example": example}},
    }


def add_success_example(media, schemas, method, path):
    if "example" in media or "examples" in media:
        return
    schema = media["schema"]
    name = schema.get("$ref", "").rsplit("/", 1)[-1]
    if (method, path) in ACTION_RESPONSES:
        value = ACTION_RESPONSES[method, path]
    elif name in RESPONSES:
        value = RESPONSES[name]
    elif schema.get("type") == "array":
        item_name = schema["items"].get("$ref", "").rsplit("/", 1)[-1]
        value = [RESPONSES[item_name]] if item_name in RESPONSES else []
    elif set(schemas.get(name, {}).get("properties", {})) == PAGE.keys():
        value = PAGE
    else:
        return
    media["example"] = deepcopy(value)


def complete_api_documentation(result, generator, request, public):
    paths = result["paths"]
    schemas = result["components"]["schemas"]
    # This plain Django view is outside drf-spectacular's DRF endpoint discovery.
    paths[reverse("health-check")] = {"get": {
        "operationId": "health_check", "tags": ["Health"], "summary": "Check API health",
        "security": [], "responses": {"200": json_response("Service is running.", {
            "type": "object", "required": ["status"], "properties": {"status": {"type": "string", "enum": ["ok"]}},
        }, {"status": "ok"})},
    }}

    # SerializerMethodField defaults to a string in the generated document.
    for name in ("MyProfile", "PublicWorkerProfile"):
        for field in ("active_tasks_count", "completed_tasks_count"):
            schemas[name]["properties"][field].update(type="integer", minimum=0)
    for name in ("MyProfile", "PublicWorkerProfile", "ProfileAvatarRead", "RatingEligibilityTarget", "RatingUserSummary"):
        for field in ("avatar_type", "avatar_id", "avatar_url"):
            schemas[name]["properties"][field]["nullable"] = True

    # The upload views require a file even though they also install form parsers.
    for path in ("/api/profile/me/avatar/", "/api/profile/me/verification/documents/"):
        body = paths[path]["post"]["requestBody"]
        body["content"] = {"multipart/form-data": body["content"]["multipart/form-data"]}

    token_verify = paths["/api/auth/token/verify/"]["post"]["responses"]["200"]
    token_verify.update(json_response("Token is valid.", {"type": "object", "maxProperties": 0}, {}))
    download = paths["/api/admin/worker-verifications/{executor_profile_id}/documents/{document_id}/download/"]
    download["get"]["responses"]["200"]["content"] = {
        mime: {"schema": {"type": "string", "format": "binary"}}
        for mime in ("image/jpeg", "image/png", "image/webp")
    }

    schemas["ApiErrorEnvelope"] = deepcopy(ERROR_SCHEMA)
    result["components"].setdefault("examples", {})["BadRequest"] = {
        "summary": "Invalid request", "value": error_payload(400),
    }
    for path, methods in paths.items():
        for method, operation in methods.items():
            responses = operation["responses"]
            bad_request = responses.setdefault("400", {"description": "Bad request."})
            error_media = bad_request.setdefault("content", {}).setdefault("application/json", {})
            error_media["schema"] = {"$ref": "#/components/schemas/ApiErrorEnvelope"}
            if "example" not in error_media and "examples" not in error_media:
                error_media["examples"] = {"BadRequest": {"$ref": "#/components/examples/BadRequest"}}

            if "requestBody" not in operation and "no request body" not in operation.get("description", "").lower():
                operation["description"] = (operation.get("description", "") + "\n\nNo request body.").strip()
            for status, response in responses.items():
                if status == "204":
                    response["description"] = "No Content. The response body is empty."
                elif status.startswith("2"):
                    content = response.get("content", {})
                    if "application/json" in content:
                        add_success_example(content["application/json"], schemas, method, path)
                    elif content and all(m["schema"].get("format") == "binary" for m in content.values()):
                        for mime, media in content.items():
                            media["examples"] = {"SampleFile": {
                                "summary": "Sample file",
                                "externalValue": f"data:{mime};base64,{BINARY_SAMPLES[mime]}",
                            }}
                        mime = next(iter(content))
                        response["description"] = (
                            f"Example response: HTTP 200 with Content-Type: {mime} and the original file bytes."
                        )
    return result
