"""Array models."""

from __future__ import annotations

from typing import Any, Self

from pydantic import model_validator

from xtce_lib.exceptions import DowngradePolicy
from xtce_lib.generated import xtce_1_1, xtce_1_2, xtce_1_3

from ._base import XtceBaseModel
from .codec import (
    ArgumentDynamicValue,
    DynamicValue,
    pack_argument_integer_value_v1_1,
    pack_argument_integer_value_v1_2,
    pack_argument_integer_value_v1_3,
    pack_integer_value_v1_1,
    pack_integer_value_v1_2,
    pack_integer_value_v1_3,
    parse_argument_integer_value_v1_1,
    parse_argument_integer_value_v1_2,
    parse_argument_integer_value_v1_3,
    parse_integer_value_v1_1,
    parse_integer_value_v1_2,
    parse_integer_value_v1_3,
)
from .condition import ArgumentDiscreteLookupList, DiscreteLookupList

_IndexValue = (
    int
    | DynamicValue
    | ArgumentDynamicValue
    | DiscreteLookupList
    | ArgumentDiscreteLookupList
)


def _known_index_values(value: _IndexValue) -> list[int]:
    """Return and validate the statically known values of an index."""
    if isinstance(value, int):
        values = [value]
    elif isinstance(value, (DiscreteLookupList, ArgumentDiscreteLookupList)):
        values = [lookup.value for lookup in value.lookups]
        if value.default_value is not None:
            values.append(value.default_value)
    else:
        return []

    if any(index < 0 for index in values):
        raise ValueError("array index must be greater than or equal to 0")
    return values


def _validate_dimension_indices(
    start_index: _IndexValue, end_index: _IndexValue
) -> None:
    """Validate known indices without assuming dynamic lookup outcomes coincide."""
    start_values = _known_index_values(start_index)
    end_values = _known_index_values(end_index)

    if isinstance(start_index, int) or isinstance(end_index, int):
        if not start_values or not end_values:
            return
        start, end = max(start_values), min(end_values)
    elif isinstance(start_index, (DiscreteLookupList, ArgumentDiscreteLookupList)) and (
        isinstance(end_index, (DiscreteLookupList, ArgumentDiscreteLookupList))
    ):
        start, end = start_index.default_value, end_index.default_value
        if start is None or end is None:
            return
    else:
        return

    if start > end:
        raise ValueError(
            f"start index ({start}) must be less than or equal to end index ({end})"
        )


class Dimension(XtceBaseModel):
    """Define a subset of an array.

    Known lookup values are checked against a fixed opposite bound. If both bounds are
    lookups, their defaults are compared when present. Lookup conditions may be
    correlated, so other combinations cannot be checked independently.

    """

    start_index: int | DynamicValue | DiscreteLookupList
    """The start index of the array.

    Must be less than or equal to the end index.

    Raises:
        ValueError: If the start index is negative or greater than the end index.

    """

    end_index: int | DynamicValue | DiscreteLookupList
    """The end index of the array.

    Must be greater than or equal to the start index.

    Raises:
        ValueError: If the end index is negative or less than the start index.

    """

    # TODO semantic validation

    _v1_1_type = xtce_1_1.ArrayParameterRefEntryType.DimensionList.Dimension
    _v1_2_type = xtce_1_2.DimensionType
    _v1_3_type = xtce_1_3.DimensionType

    @model_validator(mode="after")
    def _validate_indices(self) -> Self:
        """Validate that the start index is less than or equal to the end index."""
        _validate_dimension_indices(self.start_index, self.end_index)
        return self

    @classmethod
    def _from_v1_1_kwargs(
        cls, obj: xtce_1_1.ArrayParameterRefEntryType.DimensionList.Dimension
    ) -> dict[str, Any]:
        kwargs = super()._from_v1_1_kwargs(obj)
        kwargs["start_index"] = parse_integer_value_v1_1(obj.starting_index)
        kwargs["end_index"] = parse_integer_value_v1_1(obj.ending_index)
        return kwargs

    @classmethod
    def _from_v1_2_kwargs(cls, obj: xtce_1_2.DimensionType) -> dict[str, Any]:
        kwargs = super()._from_v1_2_kwargs(obj)
        kwargs["start_index"] = parse_integer_value_v1_2(obj.starting_index)
        kwargs["end_index"] = parse_integer_value_v1_2(obj.ending_index)
        return kwargs

    @classmethod
    def _from_v1_3_kwargs(cls, obj: xtce_1_3.DimensionType) -> dict[str, Any]:
        kwargs = super()._from_v1_3_kwargs(obj)
        kwargs["start_index"] = parse_integer_value_v1_3(obj.starting_index)
        kwargs["end_index"] = parse_integer_value_v1_3(obj.ending_index)
        return kwargs

    def _to_v1_1_kwargs(self, policy: DowngradePolicy) -> dict[str, Any]:
        kwargs = super()._to_v1_1_kwargs(policy)
        kwargs["starting_index"] = pack_integer_value_v1_1(self.start_index, policy)
        kwargs["ending_index"] = pack_integer_value_v1_1(self.end_index, policy)
        return kwargs

    def _to_v1_2_kwargs(self, policy: DowngradePolicy) -> dict[str, Any]:
        kwargs = super()._to_v1_2_kwargs(policy)
        kwargs["starting_index"] = pack_integer_value_v1_2(self.start_index, policy)
        kwargs["ending_index"] = pack_integer_value_v1_2(self.end_index, policy)
        return kwargs

    def _to_v1_3_kwargs(self, policy: DowngradePolicy) -> dict[str, Any]:
        kwargs = super()._to_v1_3_kwargs(policy)
        kwargs["starting_index"] = pack_integer_value_v1_3(self.start_index, policy)
        kwargs["ending_index"] = pack_integer_value_v1_3(self.end_index, policy)
        return kwargs


class ArgumentDimension(XtceBaseModel):
    """Define a subset of an array using argument or parameter references.

    Known lookup values are checked against a fixed opposite bound. If both bounds are
    lookups, their defaults are compared when present. Lookup conditions may be
    correlated, so other combinations cannot be checked independently.

    """

    start_index: int | ArgumentDynamicValue | ArgumentDiscreteLookupList
    """The start index of the array.

    Must be less than or equal to the end index.

    """

    end_index: int | ArgumentDynamicValue | ArgumentDiscreteLookupList
    """The end index of the array.

    Must be greater than or equal to the start index.

    """

    # TODO semantic validation

    _v1_1_type = xtce_1_1.ArrayParameterRefEntryType.DimensionList.Dimension
    _v1_2_type = xtce_1_2.ArgumentDimensionType
    _v1_3_type = xtce_1_3.ArgumentDimensionType

    @model_validator(mode="after")
    def validate_indices(self) -> Self:
        """Validate that the start index is less than or equal to the end index."""
        _validate_dimension_indices(self.start_index, self.end_index)
        return self

    @classmethod
    def _from_v1_1_kwargs(
        cls, obj: xtce_1_1.ArrayParameterRefEntryType.DimensionList.Dimension
    ) -> dict[str, Any]:
        kwargs = super()._from_v1_1_kwargs(obj)
        kwargs["start_index"] = parse_argument_integer_value_v1_1(obj.starting_index)
        kwargs["end_index"] = parse_argument_integer_value_v1_1(obj.ending_index)
        return kwargs

    @classmethod
    def _from_v1_2_kwargs(cls, obj: xtce_1_2.ArgumentDimensionType) -> dict[str, Any]:
        kwargs = super()._from_v1_2_kwargs(obj)
        kwargs["start_index"] = parse_argument_integer_value_v1_2(obj.starting_index)
        kwargs["end_index"] = parse_argument_integer_value_v1_2(obj.ending_index)
        return kwargs

    @classmethod
    def _from_v1_3_kwargs(cls, obj: xtce_1_3.ArgumentDimensionType) -> dict[str, Any]:
        kwargs = super()._from_v1_3_kwargs(obj)
        kwargs["start_index"] = parse_argument_integer_value_v1_3(obj.starting_index)
        kwargs["end_index"] = parse_argument_integer_value_v1_3(obj.ending_index)
        return kwargs

    def _to_v1_1_kwargs(self, policy: DowngradePolicy) -> dict[str, Any]:
        kwargs = super()._to_v1_1_kwargs(policy)
        kwargs["starting_index"] = pack_argument_integer_value_v1_1(
            self.start_index, policy
        )
        kwargs["ending_index"] = pack_argument_integer_value_v1_1(
            self.end_index, policy
        )
        return kwargs

    def _to_v1_2_kwargs(self, policy: DowngradePolicy) -> dict[str, Any]:
        kwargs = super()._to_v1_2_kwargs(policy)
        kwargs["starting_index"] = pack_argument_integer_value_v1_2(
            self.start_index, policy
        )
        kwargs["ending_index"] = pack_argument_integer_value_v1_2(
            self.end_index, policy
        )
        return kwargs

    def _to_v1_3_kwargs(self, policy: DowngradePolicy) -> dict[str, Any]:
        kwargs = super()._to_v1_3_kwargs(policy)
        kwargs["starting_index"] = pack_argument_integer_value_v1_3(
            self.start_index, policy
        )
        kwargs["ending_index"] = pack_argument_integer_value_v1_3(
            self.end_index, policy
        )
        return kwargs
