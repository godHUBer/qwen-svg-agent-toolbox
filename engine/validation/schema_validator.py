"""JSON Schema plus Pydantic validation for project documents."""

from __future__ import annotations

from typing import Any
from jsonschema import Draft202012Validator
from jsonschema.exceptions import ValidationError as JsonSchemaValidationError
from pydantic import ValidationError as PydanticValidationError

from engine.core.schema import Project, load_schema

from .report import ValidationIssue


class SchemaValidationError(Exception):
    """Raised when a document does not satisfy the Phase 1 schema."""

    def __init__(self, issues: list[ValidationIssue]):
        self.issues = issues
        super().__init__("project document failed schema validation")

    def __str__(self) -> str:
        if not self.issues:
            return "project document failed schema validation"
        first = self.issues[0]
        return f"{first.code}: {first.message}"


def _json_pointer(parts: list) -> str:
    if not parts:
        return ""
    encoded = []
    for part in parts:
        token = str(part).replace("~", "~0").replace("/", "~1")
        encoded.append(token)
    return "/" + "/".join(encoded)


def _pydantic_issue(error: dict) -> ValidationIssue:
    location = ".".join(str(part) for part in error.get("loc", ()))
    message = error.get("msg", "invalid value")
    if location:
        message = f"{location}: {message}"
    return ValidationIssue(
        code="SCHEMA_VIOLATION",
        message=message,
        path=_json_pointer(list(error.get("loc", ()))),
    )


class SchemaValidator:
    """Validate raw JSON against both the committed JSON Schema and Pydantic.

    Pydantic provides precise, typed validation and useful error messages.  The
    committed JSON Schema is the published interoperability contract, so it is
    also checked.  The two are generated from the same model definitions; the
    second check catches accidental drift between the model and the committed
    schema file.
    """

    def __init__(self, schema: dict | None = None):
        self.schema = schema if schema is not None else load_schema("project")
        Draft202012Validator.check_schema(self.schema)

    def validate(self, data: Any) -> Project:
        try:
            project = Project.model_validate(data)
        except PydanticValidationError as exc:
            issues = [_pydantic_issue(error) for error in exc.errors()]
            raise SchemaValidationError(issues) from exc

        try:
            Draft202012Validator(self.schema).validate(data)
        except JsonSchemaValidationError as exc:
            path = _json_pointer(list(exc.absolute_path))
            raise SchemaValidationError(
                [
                    ValidationIssue(
                        code="SCHEMA_MISMATCH",
                        message=exc.message,
                        path=path,
                    )
                ]
            ) from exc

        return project


__all__ = ["SchemaValidationError", "SchemaValidator"]
