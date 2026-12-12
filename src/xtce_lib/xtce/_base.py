"""Base classes for the unified XTCE model."""

from __future__ import annotations

import logging
from abc import ABC
from dataclasses import asdict
from enum import Enum
from typing import (
    TYPE_CHECKING,
    Any,
    Callable,
    ClassVar,
    Iterator,
    Literal,
    Self,
    Sequence,
    TypeVar,
    assert_never,
    overload,
)

from pydantic import BaseModel, ConfigDict, GetCoreSchemaHandler
from pydantic_core import core_schema, to_jsonable_python

from xtce_lib.common.validation import (
    SemanticValidationContext,
    ValidationReport,
    XtceSemanticError,
)
from xtce_lib.common.xtce_path import XtcePath
from xtce_lib.common.xtce_version import XtceVersion
from xtce_lib.exceptions import (
    DowngradePolicy,
    XtceDowngradeError,
    XtceUnsupportedError,
)

if TYPE_CHECKING:
    from xtce_lib.common.xtce_registry import XtceRegistry


log = logging.getLogger(__name__)

T = TypeVar("T")
ItemT = TypeVar("ItemT")
SetT = TypeVar("SetT")


def _iter_models(value: Any) -> Iterator[XtceBaseModel]:
    """Yield XtceBaseModel instances from a value, descending into containers."""
    if isinstance(value, XtceBaseModel):
        yield value
    elif isinstance(value, (list, tuple, set, frozenset)):
        for item in value:  # type: ignore[reportUnknownVariableType]
            yield from _iter_models(item)
    elif isinstance(value, dict):
        for item in value.values():  # type: ignore[reportUnknownVariableType]
            yield from _iter_models(item)


class XtceBaseModel(BaseModel, ABC):
    """Base model class for the unified XTCE model."""

    @classmethod
    def __get_pydantic_core_schema__(
        cls,
        source: type[BaseModel],
        handler: GetCoreSchemaHandler,
        /,
    ) -> core_schema.CoreSchema:
        """Stringify otherwise unsupported field examples for schema generation."""
        original_examples = [
            (field, field.examples)
            for field in cls.model_fields.values()
            if field.examples is not None
        ]
        try:
            for field, examples in original_examples:
                field.examples = to_jsonable_python(examples, fallback=str)
            return handler(source)
        finally:
            for field, examples in original_examples:
                field.examples = examples

    model_config = ConfigDict(
        validate_by_name=True,
        validate_assignment=True,
        from_attributes=True,
        extra="forbid",
    )

    # These define the corresponding xsdata types for each XTCE version
    # If None, the XTCE version is not supported for this model
    _v1_1_type: ClassVar[type | None] = None
    _v1_2_type: ClassVar[type | None] = None
    _v1_3_type: ClassVar[type | None] = None

    def _validate_semantics(
        self,
        context: SemanticValidationContext,
    ) -> None:
        """Validate this object's semantics."""
        for child in self._iter_child_models():
            child._run_semantic_validation(
                context.report,
                context.registry,
                self._child_scope(child, context.scope),
                context.source,
            )

    def _run_semantic_validation(
        self,
        report: ValidationReport[XtceSemanticError],
        registry: XtceRegistry,
        scope: XtcePath,
        source: tuple[str, ...] = (),
    ) -> None:
        """Run semantic validation with this model's source context."""
        source_name = type(self).__name__
        name = getattr(self, "name", None)
        if name:
            source_name = f"{source_name}({name})"

        source = (*source, source_name)
        context = SemanticValidationContext(
            report=report,
            registry=registry,
            scope=scope,
            source=source,
            logger=logging.getLogger(type(self).__module__),
        )
        if log.isEnabledFor(logging.DEBUG):
            log.debug("Starting semantic validation for %s", " > ".join(source))
        self._validate_semantics(context)
        if log.isEnabledFor(logging.DEBUG):
            log.debug("Completed semantic validation for %s", " > ".join(source))

    def _iter_child_models(self) -> Iterator[XtceBaseModel]:
        """Yield every model nested in this model's fields, including in containers."""
        for name in type(self).model_fields:
            yield from _iter_models(getattr(self, name))

    def _child_scope(self, child: XtceBaseModel, scope: XtcePath) -> XtcePath:
        """Get the scope used to validate a child model.

        Defaults to this scope.

        """
        return scope

    @classmethod
    def from_xsdata(cls: type[Self], raw_obj: Any, version: XtceVersion) -> Self:
        """Create this model from an xsdata-generated object."""
        match version:
            case XtceVersion.V1_1:
                return cls._from_v1_1(raw_obj)
            case XtceVersion.V1_2:
                return cls._from_v1_2(raw_obj)
            case XtceVersion.V1_3:
                return cls._from_v1_3(raw_obj)
            case _:
                assert_never(version)

    def to_xsdata(
        self,
        version: XtceVersion,
        policy: DowngradePolicy = DowngradePolicy.STRICT,
    ) -> Any:
        """Convert this model to the xsdata equivalent."""
        match version:
            case XtceVersion.V1_1:
                return self._to_v1_1(policy)
            case XtceVersion.V1_2:
                return self._to_v1_2(policy)
            case XtceVersion.V1_3:
                return self._to_v1_3(policy)
            case _:
                assert_never(version)

    @classmethod
    def _from_v1_1_kwargs(cls: type[Self], obj: Any) -> dict[str, Any]:
        return {}

    @classmethod
    def _from_v1_2_kwargs(cls: type[Self], obj: Any) -> dict[str, Any]:
        return {}

    @classmethod
    def _from_v1_3_kwargs(cls: type[Self], obj: Any) -> dict[str, Any]:
        return {}

    @classmethod
    def _from_versioned(
        cls: type[Self],
        obj: Any,
        version: XtceVersion,
        version_type: type[Any] | None,
        kwargs_builder: Callable[[Any], dict[str, Any]],
    ) -> dict[str, Any]:
        if version_type is None:
            raise XtceUnsupportedError(version, cls.__name__)
        if log.isEnabledFor(logging.DEBUG):
            log.debug(
                "Starting XTCE %s import for %s; source=%r",
                version.value.version,
                cls.__name__,
                asdict(obj),
            )
        kwargs = kwargs_builder(obj)
        log.debug(
            "Completed XTCE %s import for %s; kwargs=%r",
            version.value.version,
            cls.__name__,
            kwargs,
        )
        return kwargs

    @classmethod
    def _from_v1_1(cls: type[Self], obj: Any) -> Self:
        return cls(
            **cls._from_versioned(
                obj,
                XtceVersion.V1_1,
                cls._v1_1_type,
                cls._from_v1_1_kwargs,
            )
        )

    @classmethod
    def _from_v1_2(cls: type[Self], obj: Any) -> Self:
        return cls(
            **cls._from_versioned(
                obj,
                XtceVersion.V1_2,
                cls._v1_2_type,
                cls._from_v1_2_kwargs,
            )
        )

    @classmethod
    def _from_v1_3(cls: type[Self], obj: Any) -> Self:
        return cls(
            **cls._from_versioned(
                obj,
                XtceVersion.V1_3,
                cls._v1_3_type,
                cls._from_v1_3_kwargs,
            )
        )

    def _to_v1_1_kwargs(self, policy: DowngradePolicy) -> dict[str, Any]:
        return {}

    def _to_v1_2_kwargs(self, policy: DowngradePolicy) -> dict[str, Any]:
        return {}

    def _to_v1_3_kwargs(self, policy: DowngradePolicy) -> dict[str, Any]:
        return {}

    def _to_versioned(
        self,
        version: XtceVersion,
        version_type: type[Any] | None,
        kwargs_builder: Callable[[DowngradePolicy], dict[str, Any]],
        policy: DowngradePolicy,
    ) -> Any:
        if version_type is None:
            raise XtceUnsupportedError(version, self.__class__.__name__)
        if log.isEnabledFor(logging.DEBUG):
            log.debug(
                "Starting XTCE %s export for %s; source=%r",
                version.value.version,
                self.__class__.__name__,
                self.model_dump(),
            )
        kwargs = kwargs_builder(policy)
        log.debug(
            "Completed XTCE %s export for %s; kwargs=%r",
            version.value.version,
            self.__class__.__name__,
            kwargs,
        )
        return version_type(**kwargs)

    def _to_v1_1(self, policy: DowngradePolicy = DowngradePolicy.STRICT) -> Any:
        return self._to_versioned(
            XtceVersion.V1_1,
            self._v1_1_type,
            self._to_v1_1_kwargs,
            policy,
        )

    def _to_v1_2(self, policy: DowngradePolicy = DowngradePolicy.STRICT) -> Any:
        return self._to_versioned(
            XtceVersion.V1_2,
            self._v1_2_type,
            self._to_v1_2_kwargs,
            policy,
        )

    def _to_v1_3(self, policy: DowngradePolicy = DowngradePolicy.STRICT) -> Any:
        return self._to_versioned(
            XtceVersion.V1_3,
            self._v1_3_type,
            self._to_v1_3_kwargs,
            policy,
        )

    @staticmethod
    def _build_set(
        items: Sequence[ItemT] | None,
        set_class: type[SetT],
        kwarg_name: str,
        converter: Callable[[ItemT], Any] | None = None,
        required: bool = False,
    ) -> SetT | None:
        """Build an xsdata wrapper set, or None when there is nothing to wrap."""
        if (not items and not required) or items is None:
            return None

        values = [converter(item) for item in items] if converter else list(items)
        return set_class(**{kwarg_name: values})

    @staticmethod
    def _extract_mixed_field(content: list[Any]) -> str:
        """Extract the string content from a mixed type XML field."""
        if not content:
            return ""
        return "".join(str(item) for item in content if isinstance(item, str)).strip()

    @staticmethod
    def _handle_downgrade(message: str, policy: DowngradePolicy) -> None:
        """Handle downgrade reporting according to the specified policy."""
        match policy:
            case DowngradePolicy.STRICT:
                log.error(message)
                raise XtceDowngradeError(message)
            case DowngradePolicy.WARN:
                log.warning(message)
            case DowngradePolicy.IGNORE:
                pass

    def _enforce_unsupported_field(
        self,
        field_name: str,
        current_value: Any,
        target_version: XtceVersion,
        policy: DowngradePolicy,
        *,
        empty_value: Any = None,
    ) -> None:
        """Enforce when a field does not exist in the target version."""
        if current_value == empty_value:
            return

        message = (
            f"Data Loss Warning: The attribute '{field_name}' with value "
            f"'{current_value}' is not supported in XTCE version "
            f"{target_version.value} and will be lost during export."
        )
        self._handle_downgrade(message, policy)

    def _enforce_restricted_value(
        self,
        field_name: str,
        current_value: Any,
        allowed_values: set[Any],
        target_version: XtceVersion,
        policy: DowngradePolicy,
        *,
        fallback: Any = None,
    ) -> Any:
        """Return an allowed value, or a fallback if the policy permits it.

        Raise ValueError for an invalid value when no fallback is available.

        """
        if current_value in allowed_values:
            return current_value

        message = (
            f"Incompatible Value: The attribute '{field_name}' has value "
            f"'{current_value}' which is not allowed in XTCE version "
            f"{target_version.value}."
        )
        if fallback is not None:
            self._handle_downgrade(message + f" Using fallback '{fallback}'.", policy)
            return fallback

        log.error(message)
        raise ValueError(message)

    def _enforce_required_field(
        self,
        field_name: str,
        current_value: Any,
        target_version: XtceVersion,
        policy: DowngradePolicy,
        *,
        empty_value: Any = None,
        fallback: Any = None,
    ) -> Any:
        """Enforce when a field is required in the target version but is currently
        empty.
        """
        if current_value != empty_value:
            return current_value

        message = (
            f"Missing Required Field: The attribute '{field_name}' is required in "
            f"XTCE version {target_version.value} but is currently unset."
        )

        # If there is a fallback, can be treated normally
        if fallback is not None:
            self._handle_downgrade(message + f" Using fallback '{fallback}'.", policy)
            return fallback

        # If there is no fallback, this is an actual error
        log.error(message)
        raise ValueError(message)

    def _enforce_list_length(
        self,
        field_name: str,
        current_value: list[Any] | None,
        min_length: int,
        max_length: int,
        target_version: XtceVersion,
        policy: DowngradePolicy,
        *,
        fallback: Any,
    ) -> Any:
        """Enforce when a list field's length is not allowed in the target version."""
        if current_value is None or min_length <= len(current_value) <= max_length:
            return current_value

        message = (
            f"Incompatible List Length: The attribute '{field_name}' has length "
            f"{len(current_value)} which is not allowed in XTCE version "
            f"{target_version.value}."
        )

        # If there is a fallback, can be treated normally
        if fallback is not None:
            self._handle_downgrade(message + f" Using fallback '{fallback}'.", policy)
            return fallback

        # If there is no fallback, this is an actual error
        log.error(message)
        raise ValueError(message)

    @overload
    def _enforce_restricted_type(
        self,
        field_name: str,
        current_value: Any,
        allowed_types: tuple[type[T], ...],
        target_version: XtceVersion,
        policy: DowngradePolicy,
        *,
        require_match: Literal[True],
    ) -> T: ...

    @overload
    def _enforce_restricted_type(
        self,
        field_name: str,
        current_value: Any,
        allowed_types: tuple[type[Any], ...],
        target_version: XtceVersion,
        policy: DowngradePolicy,
        *,
        require_match: Literal[False] = False,
    ) -> Any: ...

    def _enforce_restricted_type(
        self,
        field_name: str,
        current_value: Any,
        allowed_types: tuple[type[Any], ...],
        target_version: XtceVersion,
        policy: DowngradePolicy,
        *,
        require_match: bool = False,
    ) -> Any:
        """Enforce when a field's type is not allowed in the target version."""
        if isinstance(current_value, allowed_types):
            return current_value

        message = (
            f"Incompatible Type Warning: The attribute '{field_name}' has type "
            f"'{type(current_value)}' which is not allowed in XTCE version "
            f"{target_version.value} and will be lost during export."
        )
        self._handle_downgrade(message, policy)

        if require_match:
            raise TypeError(
                f"attribute '{field_name}' must be one of {allowed_types}, "
                f"got {type(current_value)}"
            )

        return current_value


class XtceBaseEnum(str, Enum):
    """Base class for unified XTCE enumerations."""

    @classmethod
    def _from_v1_1(cls: type[Self], raw_obj: Any) -> Self:
        raise XtceUnsupportedError(XtceVersion.V1_1, cls.__name__)

    @classmethod
    def _from_v1_2(cls: type[Self], raw_obj: Any) -> Self:
        raise XtceUnsupportedError(XtceVersion.V1_2, cls.__name__)

    @classmethod
    def _from_v1_3(cls: type[Self], raw_obj: Any) -> Self:
        raise XtceUnsupportedError(XtceVersion.V1_3, cls.__name__)

    def _to_v1_1(self, policy: DowngradePolicy = DowngradePolicy.STRICT) -> Any:
        raise XtceUnsupportedError(XtceVersion.V1_1, self.__class__.__name__)

    def _to_v1_2(self, policy: DowngradePolicy = DowngradePolicy.STRICT) -> Any:
        raise XtceUnsupportedError(XtceVersion.V1_2, self.__class__.__name__)

    def _to_v1_3(self, policy: DowngradePolicy = DowngradePolicy.STRICT) -> Any:
        raise XtceUnsupportedError(XtceVersion.V1_3, self.__class__.__name__)

    @classmethod
    def from_xsdata(cls: type[Self], raw_obj: Any, version: XtceVersion) -> Self:
        """Factory method to create this model from an xsdata-generated object of any
        version.
        """
        match version:
            case XtceVersion.V1_1:
                return cls._from_v1_1(raw_obj)
            case XtceVersion.V1_2:
                return cls._from_v1_2(raw_obj)
            case XtceVersion.V1_3:
                return cls._from_v1_3(raw_obj)
            case _:
                assert_never(version)

    def to_xsdata(
        self,
        version: XtceVersion,
        policy: DowngradePolicy = DowngradePolicy.STRICT,
    ) -> Any:
        """Convert this model to the xsdata equivalent."""
        match version:
            case XtceVersion.V1_1:
                return self._to_v1_1(policy)
            case XtceVersion.V1_2:
                return self._to_v1_2(policy)
            case XtceVersion.V1_3:
                return self._to_v1_3(policy)
            case _:
                assert_never(version)

    def _handle_downgrade(self, message: str, policy: DowngradePolicy) -> None:
        """Handle downgrade reporting according to the specified policy."""
        match policy:
            case DowngradePolicy.STRICT:
                log.error(message)
                raise XtceDowngradeError(message)
            case DowngradePolicy.WARN:
                log.warning(message)
            case DowngradePolicy.IGNORE:
                pass

    def _enforce_unmapped_value(
        self,
        target_version: XtceVersion,
        policy: DowngradePolicy,
        fallback: Any = None,
    ) -> Any:
        """Handle an enum value that does not exist in the target XTCE version."""
        message = (
            f"Incompatible Value Warning: The enum value '{self.name}' in "
            f"{self.__class__.__name__} does not exist in XTCE version "
            f"{target_version.value.version} and will be lost during export."
        )
        self._handle_downgrade(message, policy)

        return fallback
