"""Shared Pydantic v2 base models, PyObjectId type, and UTC timestamp utilities."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Annotated, Any, Mapping, Self

from bson import ObjectId
from pydantic import AfterValidator, AliasChoices, BaseModel, ConfigDict, Field
from pydantic_core import core_schema


def utc_now() -> datetime:
    """Return the current timezone-aware UTC datetime."""
    return datetime.now(timezone.utc)


def _ensure_utc(value: datetime) -> datetime:
    """Normalize datetimes to timezone-aware UTC (attaching UTC if naive)."""
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


UTCDatetime = Annotated[datetime, AfterValidator(_ensure_utc)]


class _ObjectIdPydanticAnnotation:
    """Pydantic v2 schema integration for `bson.ObjectId`."""

    @classmethod
    def __get_pydantic_core_schema__(
        cls,
        _source_type: Any,
        _handler: Any,
    ) -> core_schema.CoreSchema:
        def validate_from_value(value: Any) -> ObjectId:
            if isinstance(value, ObjectId):
                return value
            if isinstance(value, str):
                cleaned = value.strip()
                if ObjectId.is_valid(cleaned):
                    return ObjectId(cleaned)
            raise ValueError(f"Invalid ObjectId: {value!r}")

        from_any_schema = core_schema.chain_schema(
            [
                core_schema.no_info_plain_validator_function(validate_from_value),
            ]
        )

        return core_schema.json_or_python_schema(
            json_schema=core_schema.str_schema(pattern=r"^[0-9a-fA-F]{24}$"),
            python_schema=core_schema.union_schema(
                [
                    core_schema.is_instance_schema(ObjectId),
                    from_any_schema,
                ]
            ),
            serialization=core_schema.plain_serializer_function_ser_schema(
                lambda v: str(v), when_used="json"
            ),
        )


PyObjectId = Annotated[ObjectId, _ObjectIdPydanticAnnotation]


class BaseMongoModel(BaseModel):
    """Base Pydantic v2 model for MongoDB documents with UTC timestamps and demo flag."""

    model_config = ConfigDict(
        populate_by_name=True,
        arbitrary_types_allowed=True,
        str_strip_whitespace=True,
    )

    id: PyObjectId | None = Field(default=None, alias="_id")
    created_at: UTCDatetime = Field(default_factory=utc_now)
    updated_at: UTCDatetime = Field(default_factory=utc_now)
    is_demo: bool = Field(default=False)

    def to_mongo(self, exclude_none: bool = True) -> dict[str, Any]:
        """Serialize model to a PyMongo-ready dict using `_id` alias."""
        data = self.model_dump(by_alias=True, exclude_none=exclude_none)
        if data.get("_id") is None:
            data.pop("_id", None)
        return data

    @classmethod
    def from_mongo(cls, document: Mapping[str, Any]) -> Self:
        """Instantiate a validated model from a raw MongoDB document."""
        return cls.model_validate(dict(document))


class TenantScopedModel(BaseMongoModel):
    """Base model for tenant-owned documents requiring `organization_id` (also accepts `org_id`)."""

    organization_id: PyObjectId = Field(
        validation_alias=AliasChoices("organization_id", "org_id"),
        serialization_alias="organization_id",
    )

    @property
    def org_id(self) -> ObjectId:
        """Canonical alias for `organization_id`."""
        return self.organization_id
