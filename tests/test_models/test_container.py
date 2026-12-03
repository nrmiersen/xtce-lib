"""Tests for the `xtce_lib.xtce.container` module."""

import logging

import pytest
from constants import VERSION_MODULES, XtceTestVersions
from pydantic import ValidationError

from xtce_lib import (
    DowngradePolicy,
    XtceDowngradeError,
    XtcePath,
    XtceVersion,
    xtce,
)
from xtce_lib.generated import xtce_1_1, xtce_1_3
from xtce_lib.xtce._base import XtceBaseModel


def _check_conversion(
    model: XtceBaseModel, raw: object, version: XtceVersion, direction: str
) -> None:
    """Compare conversions with an independently constructed object."""
    if direction == "import":
        assert type(model).from_xsdata(raw, version) == model
    elif direction == "export":
        assert model.to_xsdata(version) == raw
    else:
        assert type(model).from_xsdata(model.to_xsdata(version), version) == model


def _raw_dimension(
    version: XtceVersion, start: int, end: int, *, argument: bool = False
) -> object:
    """Build a versioned dimension without using production conversion."""
    module = VERSION_MODULES[version]
    if version is XtceVersion.V1_1:
        raw_type = module.ArrayParameterRefEntryType.DimensionList.Dimension
        index_type = module.IntegerValueType
    elif argument:
        raw_type = module.ArgumentDimensionType
        index_type = module.ArgumentIntegerValueType
    else:
        raw_type = module.DimensionType
        index_type = module.IntegerValueType
    return raw_type(
        starting_index=index_type(choice=start), ending_index=index_type(choice=end)
    )


def _raw_dimension_list(version: XtceVersion, *, argument: bool = False) -> object:
    """Build two ordered dimensions with distinct bounds."""
    module = VERSION_MODULES[version]
    if version is XtceVersion.V1_1:
        raw_type = module.ArrayParameterRefEntryType.DimensionList
    elif argument:
        raw_type = module.ArgumentDimensionListType
    else:
        raw_type = module.DimensionListType
    return raw_type(
        dimension=[
            _raw_dimension(version, 1, 3, argument=argument),
            _raw_dimension(version, 4, 8, argument=argument),
        ]
    )


class TestRepeat:
    """Test `xtce.Repeat` and `xtce.ArgumentRepeat`."""

    @pytest.mark.parametrize("argument", [False, True], ids=["telemetry", "command"])
    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    @pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
    def test_fixed_values(
        self, argument: bool, version: XtceVersion, direction: str
    ) -> None:
        """Preserve distinct fixed count and offset values."""
        module = VERSION_MODULES[version]
        model = (
            xtce.ArgumentRepeat(count=4, offset=7)
            if argument
            else xtce.Repeat(count=4, offset=7)
        )
        if version is XtceVersion.V1_1:
            raw = module.RepeatType(
                count=module.IntegerValueType(choice=4),
                offset=module.RepeatType.Offset(choice=7),
            )
        elif argument:
            raw = module.ArgumentRepeatType(
                count=module.ArgumentIntegerValueType(choice=4),
                offset=module.ArgumentIntegerValueType(choice=7),
            )
        else:
            raw = module.RepeatType(
                count=module.IntegerValueType(choice=4),
                offset=module.IntegerValueType(choice=7),
            )
        _check_conversion(model, raw, version, direction)

    @pytest.mark.parametrize("argument", [False, True], ids=["telemetry", "command"])
    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_imports_absent_offset(self, argument: bool, version: XtceVersion) -> None:
        """Default an omitted optional offset to zero."""
        module = VERSION_MODULES[version]
        if argument and version is not XtceVersion.V1_1:
            raw = module.ArgumentRepeatType(
                count=module.ArgumentIntegerValueType(choice=2)
            )
            model_type = xtce.ArgumentRepeat
        else:
            raw = module.RepeatType(count=module.IntegerValueType(choice=2))
            model_type = xtce.ArgumentRepeat if argument else xtce.Repeat
        assert model_type.from_xsdata(raw, version) == model_type(count=2)

    @pytest.mark.parametrize("model_type", [xtce.Repeat, xtce.ArgumentRepeat])
    @pytest.mark.parametrize(
        ("field", "value"), [("count", 0), ("count", -1), ("offset", -1)]
    )
    def test_rejects_invalid_fixed_values(
        self,
        model_type: type[xtce.Repeat] | type[xtce.ArgumentRepeat],
        field: str,
        value: int,
    ) -> None:
        """Reject a nonpositive count or negative offset."""
        values = {"count": 1, "offset": 0}
        values[field] = value
        with pytest.raises(ValidationError) as error:
            model_type.model_validate(values)
        assert error.value.errors()[0]["loc"][0] == field

    @pytest.mark.parametrize("model_type", [xtce.Repeat, xtce.ArgumentRepeat])
    def test_accepts_fixed_boundaries(
        self, model_type: type[xtce.Repeat] | type[xtce.ArgumentRepeat]
    ) -> None:
        """Accept one repetition and zero spacing."""
        model = model_type(count=1, offset=0)
        assert (model.count, model.offset) == (1, 0)

    @pytest.mark.parametrize("argument", [False, True], ids=["telemetry", "command"])
    @pytest.mark.parametrize("field", ["count", "offset"])
    def test_accepts_dynamic_values(self, argument: bool, field: str) -> None:
        """Allow dynamic parameter references in count and offset."""
        instance = xtce.ParameterInstanceRef(ref=XtcePath("/System/Count"))
        dynamic = (
            xtce.ArgumentDynamicValue(instance=instance)
            if argument
            else xtce.DynamicValue(instance=instance)
        )
        model_type = xtce.ArgumentRepeat if argument else xtce.Repeat
        values: dict[str, object] = {"count": 1, field: dynamic}
        model = model_type.model_validate(values)
        assert getattr(model, field) == dynamic

    @pytest.mark.parametrize("argument", [False, True], ids=["telemetry", "command"])
    @pytest.mark.parametrize("field", ["count", "offset"])
    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    @pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
    def test_dynamic_parameter_conversion(
        self, argument: bool, field: str, version: XtceVersion, direction: str
    ) -> None:
        """Preserve parameter-backed repeat counts and offsets."""
        module = VERSION_MODULES[version]
        instance = xtce.ParameterInstanceRef(ref=XtcePath("/System/Count"))
        dynamic = (
            xtce.ArgumentDynamicValue(instance=instance)
            if argument
            else xtce.DynamicValue(instance=instance)
        )
        model_type = xtce.ArgumentRepeat if argument else xtce.Repeat
        model = model_type.model_validate(
            {
                "count": dynamic if field == "count" else 3,
                "offset": dynamic if field == "offset" else 4,
            }
        )
        parameter = module.ParameterInstanceRefType(parameter_ref="/System/Count")
        if version is XtceVersion.V1_1:
            dynamic_raw = module.IntegerValueType.DynamicValue(
                parameter_instance_ref=parameter
            )
            count_raw = module.IntegerValueType(
                choice=dynamic_raw if field == "count" else 3
            )
            offset_raw = module.RepeatType.Offset(
                choice=dynamic_raw if field == "offset" else 4
            )
            raw = module.RepeatType(count=count_raw, offset=offset_raw)
        elif argument:
            dynamic_raw = module.ArgumentDynamicValueType(choice=parameter)
            raw = module.ArgumentRepeatType(
                count=module.ArgumentIntegerValueType(
                    choice=dynamic_raw if field == "count" else 3
                ),
                offset=module.ArgumentIntegerValueType(
                    choice=dynamic_raw if field == "offset" else 4
                ),
            )
        else:
            dynamic_raw = module.DynamicValueType(parameter_instance_ref=parameter)
            raw = module.RepeatType(
                count=module.IntegerValueType(
                    choice=dynamic_raw if field == "count" else 3
                ),
                offset=module.IntegerValueType(
                    choice=dynamic_raw if field == "offset" else 4
                ),
            )
        _check_conversion(model, raw, version, direction)


class TestLocationInContainer:
    """Test container entry locations."""

    @pytest.mark.parametrize("argument", [False, True], ids=["telemetry", "command"])
    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    @pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
    def test_signed_offset(
        self, argument: bool, version: XtceVersion, direction: str
    ) -> None:
        """Preserve a signed bit offset and non-default reference location."""
        module = VERSION_MODULES[version]
        model_type = (
            xtce.ArgumentLocationInContainer if argument else xtce.LocationInContainer
        )
        model = model_type(
            offset=-5, reference_location=xtce.ReferenceLocation.CONTAINER_END
        )
        if version is XtceVersion.V1_1:
            raw_type = module.SequenceEntryType.LocationInContainerInBits
            reference = module.LocationInContainerInBitsReferenceLocation.CONTAINER_END
        else:
            raw_type = (
                module.ArgumentLocationInContainerInBitsType
                if argument
                else module.LocationInContainerInBitsType
            )
            reference = module.ReferenceLocationType.CONTAINER_END
        raw = raw_type(choice=-5, reference_location=reference)
        _check_conversion(model, raw, version, direction)

    @pytest.mark.parametrize("argument", [False, True], ids=["telemetry", "command"])
    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    @pytest.mark.parametrize("policy", tuple(DowngradePolicy))
    def test_empty_offset_cannot_export(
        self, argument: bool, version: XtceVersion, policy: DowngradePolicy
    ) -> None:
        """Reject a location element without its required integer value."""
        model_type = (
            xtce.ArgumentLocationInContainer if argument else xtce.LocationInContainer
        )
        with pytest.raises(ValueError, match="offset"):
            model_type().to_xsdata(version, policy)

    @pytest.mark.parametrize("argument", [False, True], ids=["telemetry", "command"])
    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_empty_offset_cannot_import(
        self, argument: bool, version: XtceVersion
    ) -> None:
        """Reject a raw location element missing its required integer choice."""
        module = VERSION_MODULES[version]
        model_type = (
            xtce.ArgumentLocationInContainer if argument else xtce.LocationInContainer
        )
        raw_type = (
            module.SequenceEntryType.LocationInContainerInBits
            if version is XtceVersion.V1_1
            else module.ArgumentLocationInContainerInBitsType
            if argument
            else module.LocationInContainerInBitsType
        )
        with pytest.raises(ValueError):
            model_type.from_xsdata(raw_type(), version)


_REFERENCE_ENTRIES = [
    (xtce.ParameterRefEntry, "parameter_ref", "/System/Parameter"),
    (xtce.ArgumentParameterRefEntry, "parameter_ref", "/System/Parameter"),
    (xtce.ContainerRefEntry, "container_ref", "/System/Container"),
    (xtce.ArgumentContainerRefEntry, "container_ref", "/System/Container"),
    (xtce.ArgumentArgumentRefEntry, "argument_ref", "CommandArg"),
]

_SEGMENT_ENTRIES = [
    (xtce.ParameterSegmentRefEntry, "parameter_ref", "/System/Parameter"),
    (xtce.ArgumentParameterSegmentRefEntry, "parameter_ref", "/System/Parameter"),
    (xtce.ContainerSegmentRefEntry, "container_ref", "/System/Container"),
    (xtce.ArgumentContainerSegmentRefEntry, "container_ref", "/System/Container"),
    (xtce.StreamSegmentEntry, "stream_ref", "/System/Stream"),
    (xtce.ArgumentStreamSegmentEntry, "stream_ref", "/System/Stream"),
]


def _entry_raw_type(model_type: type[XtceBaseModel], version: XtceVersion) -> type:
    """Select the schema's corresponding entry type."""
    module = VERSION_MODULES[version]
    name = model_type.__name__
    if version is XtceVersion.V1_1:
        if name == "ArgumentArgumentRefEntry":
            return module.CommandContainerEntryListType.ArgumentRefEntry
        name = name.removeprefix("Argument")
    return getattr(module, name + "Type")


@pytest.mark.parametrize(("model_type", "field", "reference"), _REFERENCE_ENTRIES)
@pytest.mark.parametrize("version", XtceTestVersions.ALL)
@pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
def test_reference_entry_conversion(
    model_type: type[XtceBaseModel],
    field: str,
    reference: str,
    version: XtceVersion,
    direction: str,
) -> None:
    """Preserve each reference-entry variant and its referenced path."""
    model = model_type.model_validate({field: reference})
    raw = _entry_raw_type(model_type, version)(**{field: reference})
    _check_conversion(model, raw, version, direction)


@pytest.mark.parametrize(("model_type", "field", "reference"), _SEGMENT_ENTRIES)
@pytest.mark.parametrize("version", XtceTestVersions.ALL)
@pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
@pytest.mark.parametrize("size", [13, -1], ids=["fixed", "runtime-sentinel"])
def test_segment_entry_conversion(
    model_type: type[XtceBaseModel],
    field: str,
    reference: str,
    version: XtceVersion,
    direction: str,
    size: int,
) -> None:
    """Preserve each segment's reference, order, and supported size."""
    values = {field: reference, "order": 3, "size_in_bits": size}
    model = model_type.model_validate(values)
    raw = _entry_raw_type(model_type, version)(**values)
    _check_conversion(model, raw, version, direction)


@pytest.mark.parametrize(("model_type", "field", "reference"), _SEGMENT_ENTRIES)
@pytest.mark.parametrize(
    ("attribute", "value"),
    [("order", 0), ("order", -1), ("size_in_bits", 0), ("size_in_bits", -2)],
)
def test_segment_entry_rejects_invalid_values(
    model_type: type[XtceBaseModel],
    field: str,
    reference: str,
    attribute: str,
    value: int,
) -> None:
    """Reject invalid segment order and size while allowing the -1 sentinel."""
    values: dict[str, object] = {field: reference, "size_in_bits": 8, attribute: value}
    with pytest.raises(ValidationError) as error:
        model_type.model_validate(values)
    assert any(e["loc"][0] == attribute for e in error.value.errors())


@pytest.mark.parametrize(
    "model_type",
    [xtce.IndirectParameterRefEntry, xtce.ArgumentIndirectParameterRefEntry],
)
@pytest.mark.parametrize("version", XtceTestVersions.ALL)
@pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
def test_indirect_parameter_entry(
    model_type: type[xtce.IndirectParameterRefEntry]
    | type[xtce.ArgumentIndirectParameterRefEntry],
    version: XtceVersion,
    direction: str,
) -> None:
    """Preserve the parameter instance and alias namespace."""
    module = VERSION_MODULES[version]
    model = model_type(
        parameter_instance=xtce.ParameterInstanceRef(
            ref=XtcePath("/System/Selector"), instance=-2, use_calibrated_value=False
        ),
        alias_name_space="ground",
    )
    raw = _entry_raw_type(model_type, version)(
        parameter_instance=module.ParameterInstanceRefType(
            parameter_ref="/System/Selector", instance=-2, use_calibrated_value=False
        ),
        alias_name_space="ground",
    )
    _check_conversion(model, raw, version, direction)


_ARRAY_ENTRIES = [
    xtce.ArrayParameterRefEntry,
    xtce.ArgumentArrayParameterRefEntry,
    xtce.ArgumentArrayArgumentRefEntry,
]


def _array_entry_pair(
    model_type: type[XtceBaseModel],
    version: XtceVersion,
    *,
    last_entry: bool = False,
    reference: str | None = None,
) -> tuple[XtceBaseModel, object]:
    """Build matching array entries and ordered dimension lists."""
    module = VERSION_MODULES[version]
    argument_array = model_type is xtce.ArgumentArrayArgumentRefEntry
    command = model_type is not xtce.ArrayParameterRefEntry
    dimensions = (
        [
            xtce.ArgumentDimension(start_index=1, end_index=3),
            xtce.ArgumentDimension(start_index=4, end_index=8),
        ]
        if argument_array
        else [
            xtce.Dimension(start_index=1, end_index=3),
            xtce.Dimension(start_index=4, end_index=8),
        ]
    )
    ref_field = "argument_ref" if argument_array else "parameter_ref"
    if reference is None:
        reference = "ArrayArg" if argument_array else "/System/Array"
    model_fields: dict[str, object] = {ref_field: reference, "dimensions": dimensions}
    if command or version is XtceVersion.V1_1:
        model_fields["last_entry"] = last_entry
    if version is XtceVersion.V1_1:
        raw_type = (
            module.CommandContainerEntryListType.ArrayArgumentRefEntry
            if argument_array
            else module.CommandContainerEntryListType.ArrayParameterRefEntry
            if command
            else module.ArrayParameterRefEntryType
        )
        raw_ref_field = "parameter_ref"
    else:
        raw_type = getattr(module, model_type.__name__ + "Type")
        raw_ref_field = ref_field
    raw_fields: dict[str, object] = {
        raw_ref_field: reference,
        "dimension_list": _raw_dimension_list(version, argument=argument_array),
    }
    if command or version is XtceVersion.V1_1:
        raw_fields["last_entry_for_this_array_instance"] = last_entry
    return model_type.model_validate(model_fields), raw_type(**raw_fields)


@pytest.mark.parametrize("model_type", _ARRAY_ENTRIES, ids=lambda c: c.__name__)
@pytest.mark.parametrize("version", XtceTestVersions.ALL)
@pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
def test_array_entry_conversion(
    model_type: type[XtceBaseModel], version: XtceVersion, direction: str
) -> None:
    """Preserve array references and distinct ordered dimension bounds."""
    model, raw = _array_entry_pair(model_type, version)
    _check_conversion(model, raw, version, direction)


@pytest.mark.parametrize(
    "model_type",
    [xtce.ArgumentArrayParameterRefEntry, xtce.ArgumentArrayArgumentRefEntry],
)
@pytest.mark.parametrize("version", XtceTestVersions.ALL)
@pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
def test_array_entry_last_entry(
    model_type: type[XtceBaseModel], version: XtceVersion, direction: str
) -> None:
    """Preserve the last-entry marker available in all supported schemas."""
    model, raw = _array_entry_pair(model_type, version, last_entry=True)
    _check_conversion(model, raw, version, direction)


@pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
def test_legacy_telemetry_array_last_entry(direction: str) -> None:
    """Preserve the telemetry array's legacy last-entry marker."""
    model, raw = _array_entry_pair(
        xtce.ArrayParameterRefEntry, XtceVersion.V1_1, last_entry=True
    )
    _check_conversion(model, raw, XtceVersion.V1_1, direction)


@pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
@pytest.mark.parametrize("policy", tuple(DowngradePolicy))
def test_telemetry_array_last_entry_downgrade(
    version: XtceVersion, policy: DowngradePolicy, caplog: pytest.LogCaptureFixture
) -> None:
    """Apply the downgrade policy when a modern telemetry array lacks the marker."""
    model, _ = _array_entry_pair(
        xtce.ArrayParameterRefEntry, XtceVersion.V1_1, last_entry=True
    )
    _, raw = _array_entry_pair(xtce.ArrayParameterRefEntry, version)
    if policy is DowngradePolicy.STRICT:
        with pytest.raises(XtceDowngradeError, match="last_entry"):
            model.to_xsdata(version, policy)
        return
    with caplog.at_level(logging.WARNING, logger="xtce_lib.xtce._base"):
        assert model.to_xsdata(version, policy) == raw
    warnings = [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING]
    assert len(warnings) == (1 if policy is DowngradePolicy.WARN else 0)
    if warnings:
        assert "last_entry" in warnings[0]


@pytest.mark.parametrize("model_type", _ARRAY_ENTRIES, ids=lambda c: c.__name__)
@pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
@pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
def test_array_entry_without_subset(
    model_type: type[XtceBaseModel], version: XtceVersion, direction: str
) -> None:
    """Represent the full array by omitting the optional dimension list."""
    module = VERSION_MODULES[version]
    argument_array = model_type is xtce.ArgumentArrayArgumentRefEntry
    field = "argument_ref" if argument_array else "parameter_ref"
    reference = "ArrayArg" if argument_array else "/System/Array"
    model = model_type.model_validate({field: reference})
    raw = getattr(module, model_type.__name__ + "Type")(**{field: reference})
    _check_conversion(model, raw, version, direction)


@pytest.mark.parametrize("model_type", _ARRAY_ENTRIES, ids=lambda c: c.__name__)
@pytest.mark.parametrize("policy", tuple(DowngradePolicy))
def test_array_entry_missing_legacy_dimensions(
    model_type: type[XtceBaseModel], policy: DowngradePolicy
) -> None:
    """Reject missing required legacy dimensions under every policy."""
    field = (
        "argument_ref"
        if model_type is xtce.ArgumentArrayArgumentRefEntry
        else "parameter_ref"
    )
    model = model_type.model_validate({field: "Array"})
    with pytest.raises(ValueError, match="dimensions"):
        model.to_xsdata(XtceVersion.V1_1, policy)


@pytest.mark.parametrize("version", XtceTestVersions.ALL)
@pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
def test_fixed_value_entry(version: XtceVersion, direction: str) -> None:
    """Preserve a fixed binary value and its bit length."""
    module = VERSION_MODULES[version]
    raw_type = (
        module.CommandContainerEntryListType.FixedValueEntry
        if version is XtceVersion.V1_1
        else module.ArgumentFixedValueEntryType
    )
    model = xtce.ArgumentFixedValueEntry(binary_value=b"\xaa\x55", size_in_bits=13)
    raw = raw_type(binary_value=b"\xaa\x55", size_in_bits=13)
    _check_conversion(model, raw, version, direction)


@pytest.mark.parametrize("policy", tuple(DowngradePolicy))
def test_fixed_value_name_downgrade(
    policy: DowngradePolicy, caplog: pytest.LogCaptureFixture
) -> None:
    """Apply downgrade policy to an entry name absent from XTCE 1.1."""
    model = xtce.ArgumentFixedValueEntry(
        name="Header", binary_value=b"\xaa", size_in_bits=8
    )
    with caplog.at_level(logging.WARNING, logger="xtce_lib.xtce._base"):
        if policy is DowngradePolicy.STRICT:
            with pytest.raises(XtceDowngradeError, match="name"):
                model.to_xsdata(XtceVersion.V1_1, policy)
        else:
            assert model.to_xsdata(XtceVersion.V1_1, policy) == (
                xtce_1_1.CommandContainerEntryListType.FixedValueEntry(
                    binary_value=b"\xaa", size_in_bits=8
                )
            )
    warnings = [
        record for record in caplog.records if record.levelno == logging.WARNING
    ]
    assert len(warnings) == (1 if policy is DowngradePolicy.WARN else 0)
    if warnings:
        assert "name" in warnings[0].message


@pytest.mark.parametrize(
    "model_type",
    [
        xtce.ParameterRefEntry,
        xtce.ArgumentParameterRefEntry,
        xtce.ParameterSegmentRefEntry,
        xtce.ArgumentParameterSegmentRefEntry,
        xtce.ArrayParameterRefEntry,
        xtce.ArgumentArrayParameterRefEntry,
    ],
)
@pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
def test_v1_1_expanded_parameter_reference(
    model_type: type[XtceBaseModel], direction: str
) -> None:
    """Preserve array-member references allowed by the XTCE 1.1 string type."""
    if model_type in _ARRAY_ENTRIES:
        model, raw = _array_entry_pair(
            model_type, XtceVersion.V1_1, reference="/System/Array[1]"
        )
    else:
        values: dict[str, object] = {"parameter_ref": "/System/Array[1]"}
        if "Segment" in model_type.__name__:
            values["size_in_bits"] = 8
        model = model_type.model_validate(values)
        raw = _entry_raw_type(model_type, XtceVersion.V1_1)(**values)
    _check_conversion(model, raw, XtceVersion.V1_1, direction)


def _restriction() -> xtce.RestrictionCriteria:
    """Build a restriction with a comparison and next-container reference."""
    return xtce.RestrictionCriteria(
        criteria=xtce.Comparison(ref=XtcePath("/System/Mode"), value=7),
        next_container=xtce.ContainerRef(ref=XtcePath("/System/Next")),
    )


def _raw_restriction(version: XtceVersion) -> object:
    """Build the corresponding versioned restriction."""
    module = VERSION_MODULES[version]
    raw_type = (
        module.SequenceContainerType.BaseContainer.RestrictionCriteria
        if version is XtceVersion.V1_1
        else module.RestrictionCriteriaType
    )
    return raw_type(
        choice=module.ComparisonType(parameter_ref="/System/Mode", value="7"),
        next_container=module.ContainerRefType(container_ref="/System/Next"),
    )


class TestRestrictionCriteria:
    """Test `xtce.RestrictionCriteria`."""

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    @pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
    def test_conversion(self, version: XtceVersion, direction: str) -> None:
        """Preserve both the comparison and next-container reference."""
        _check_conversion(_restriction(), _raw_restriction(version), version, direction)


class TestBaseContainer:
    """Test `xtce.BaseContainer`."""

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    @pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
    def test_conversion(self, version: XtceVersion, direction: str) -> None:
        """Preserve the base reference and restriction criteria."""
        module = VERSION_MODULES[version]
        raw_type = (
            module.SequenceContainerType.BaseContainer
            if version is XtceVersion.V1_1
            else module.BaseContainerType
        )
        model = xtce.BaseContainer(
            container_ref=XtcePath("/System/Base"), restriction_criteria=_restriction()
        )
        raw = raw_type(
            container_ref="/System/Base", restriction_criteria=_raw_restriction(version)
        )
        _check_conversion(model, raw, version, direction)

    @pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
    @pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
    def test_optional_restriction(self, version: XtceVersion, direction: str) -> None:
        """Allow the restriction to be omitted in modern schemas."""
        model = xtce.BaseContainer(container_ref=XtcePath("Base"))
        raw = VERSION_MODULES[version].BaseContainerType(container_ref="Base")
        _check_conversion(model, raw, version, direction)

    @pytest.mark.parametrize("policy", tuple(DowngradePolicy))
    def test_legacy_sequence_requires_restriction(
        self, policy: DowngradePolicy
    ) -> None:
        """Reject a missing legacy sequence-container restriction."""
        model = xtce.BaseContainer(container_ref=XtcePath("Base"))
        with pytest.raises(ValueError, match="restriction_criteria"):
            model.to_xsdata(XtceVersion.V1_1, policy)


class TestContainerBinaryDataEncoding:
    """Test `xtce.ContainerBinaryDataEncoding`."""

    @pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
    def test_v1_3_conversion(self, direction: str) -> None:
        """Preserve error detection, size, and both transform algorithms."""
        model = xtce.ContainerBinaryDataEncoding(
            error_detect_correct=[
                xtce.Checksum(name=xtce.ChecksumType.SUM8),
                xtce.XOR(),
            ],
            size_in_bits=32,
            from_binary_transform_algorithm=xtce.InputAlgorithm(name="Decode"),
            to_binary_transform_algorithm=xtce.InputAlgorithm(name="Encode"),
        )
        raw = xtce_1_3.ContainerBinaryDataEncodingType(
            error_detect_correct=xtce_1_3.ErrorDetectCorrectType(
                choice=[
                    xtce_1_3.ChecksumType(
                        name=xtce_1_3.ChecksumTypeName("sum8"), bits_from_reference=0
                    ),
                    xtce_1_3.Xortype(bits_from_reference=0),
                ]
            ),
            size_in_bits=xtce_1_3.IntegerValueType(choice=32),
            from_binary_transform_algorithm=xtce_1_3.InputAlgorithmType(name="Decode"),
            to_binary_transform_algorithm=xtce_1_3.InputAlgorithmType(name="Encode"),
        )
        _check_conversion(model, raw, XtceVersion.V1_3, direction)

    @pytest.mark.parametrize(
        "version", XtceTestVersions.PRE_V1_2 + XtceTestVersions.V1_2
    )
    @pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
    def test_legacy_conversion(self, version: XtceVersion, direction: str) -> None:
        """Preserve legacy byte and bit order, size, and transform algorithms."""
        module = VERSION_MODULES[version]
        model = xtce.ContainerBinaryDataEncoding(
            size_in_bits=32,
            bit_order=xtce.BitOrder.LEAST_SIGNIFICANT_BIT_FIRST,
            byte_order=[0, 1, 2, 3],
            from_binary_transform_algorithm=xtce.InputAlgorithm(name="Decode"),
            to_binary_transform_algorithm=xtce.InputAlgorithm(name="Encode"),
        )
        if version is XtceVersion.V1_1:
            raw = module.BinaryDataEncodingType(
                size_in_bits=module.IntegerValueType(choice=32),
                bit_order=module.DataEncodingTypeBitOrder.LEAST_SIGNIFICANT_BIT_FIRST,
                byte_order_list=module.ByteOrderType(
                    byte=[
                        module.ByteOrderType.Byte(byte_significance=i)
                        for i in [0, 1, 2, 3]
                    ]
                ),
                from_binary_transform_algorithm=module.InputAlgorithmType(
                    name="Decode"
                ),
                to_binary_transform_algorithm=module.InputAlgorithmType(name="Encode"),
            )
        else:
            raw = module.BinaryDataEncodingType(
                size_in_bits=module.IntegerValueType(choice=32),
                bit_order=module.BitOrderType.LEAST_SIGNIFICANT_BIT_FIRST,
                byte_order="0,1,2,3",
                from_binary_transform_algorithm=module.InputAlgorithmType(
                    name="Decode"
                ),
                to_binary_transform_algorithm=module.InputAlgorithmType(name="Encode"),
            )
        _check_conversion(model, raw, version, direction)

    @pytest.mark.parametrize(
        "version", XtceTestVersions.PRE_V1_2 + XtceTestVersions.V1_2
    )
    @pytest.mark.parametrize("policy", tuple(DowngradePolicy))
    def test_legacy_requires_size(
        self, version: XtceVersion, policy: DowngradePolicy
    ) -> None:
        """Reject legacy binary encoding without the required size."""
        with pytest.raises(ValueError, match="size_in_bits"):
            xtce.ContainerBinaryDataEncoding().to_xsdata(version, policy)

    @pytest.mark.parametrize(
        ("field", "value"),
        [
            ("bit_order", xtce.BitOrder.LEAST_SIGNIFICANT_BIT_FIRST),
            ("byte_order", xtce.Endian.LITTLE),
        ],
    )
    @pytest.mark.parametrize("policy", tuple(DowngradePolicy))
    def test_v1_3_legacy_order_policy(
        self,
        field: str,
        value: xtce.BitOrder | xtce.Endian,
        policy: DowngradePolicy,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Apply the downgrade policy when modern container encoding lacks order."""
        model = xtce.ContainerBinaryDataEncoding.model_validate(
            {"size_in_bits": 32, field: value}
        )
        if policy is DowngradePolicy.STRICT:
            with pytest.raises(XtceDowngradeError, match=field):
                model.to_xsdata(XtceVersion.V1_3, policy)
            return
        with caplog.at_level(logging.WARNING, logger="xtce_lib.xtce._base"):
            raw = model.to_xsdata(XtceVersion.V1_3, policy)
        assert raw == xtce_1_3.ContainerBinaryDataEncodingType(
            size_in_bits=xtce_1_3.IntegerValueType(choice=32)
        )
        warnings = [
            r.getMessage() for r in caplog.records if r.levelno == logging.WARNING
        ]
        assert len(warnings) == (1 if policy is DowngradePolicy.WARN else 0)
        if warnings:
            assert field in warnings[0]


@pytest.mark.parametrize("command", [False, True], ids=["sequence", "command"])
@pytest.mark.parametrize("version", XtceTestVersions.ALL)
@pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
def test_container_empty_entry_list(
    command: bool, version: XtceVersion, direction: str
) -> None:
    """Keep the required entry-list element even when it contains no entries."""
    module = VERSION_MODULES[version]
    if command:
        model = xtce.CommandContainer(name="Empty")
        raw = module.CommandContainerType(
            name="Empty", entry_list=module.CommandContainerEntryListType(choice=[])
        )
    else:
        model = xtce.SequenceContainer(name="Empty")
        raw = module.SequenceContainerType(
            name="Empty",
            entry_list=module.EntryListType(choice=[]),
            abstract=False,
            idle_pattern=0,
        )
    _check_conversion(model, raw, version, direction)


def test_v1_1_sequence_imports_absent_abstract() -> None:
    """Treat the optional XTCE 1.1 abstract attribute as false when omitted."""
    raw = xtce_1_1.SequenceContainerType(
        name="Telemetry",
        entry_list=xtce_1_1.EntryListType(choice=[]),
        abstract=None,
        idle_pattern=0,
    )
    assert xtce.SequenceContainer.from_xsdata(raw, XtceVersion.V1_1) == (
        xtce.SequenceContainer(name="Telemetry")
    )


@pytest.mark.parametrize("version", XtceTestVersions.ALL)
@pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
def test_sequence_container_entry_order(version: XtceVersion, direction: str) -> None:
    """Preserve distinct ordered telemetry entries and container attributes."""
    module = VERSION_MODULES[version]
    model = xtce.SequenceContainer(
        name="Telemetry",
        entries=[
            xtce.ParameterRefEntry(parameter_ref=XtcePath("/System/Pressure")),
            xtce.ContainerSegmentRefEntry(
                container_ref=XtcePath("/System/Sub"), order=2, size_in_bits=12
            ),
            xtce.StreamSegmentEntry(
                stream_ref=XtcePath("/System/Link"), size_in_bits=24
            ),
        ],
        abstract=True,
        idle_pattern=0xAA,
    )
    raw = module.SequenceContainerType(
        name="Telemetry",
        entry_list=module.EntryListType(
            choice=[
                module.ParameterRefEntryType(parameter_ref="/System/Pressure"),
                module.ContainerSegmentRefEntryType(
                    container_ref="/System/Sub", order=2, size_in_bits=12
                ),
                module.StreamSegmentEntryType(
                    stream_ref="/System/Link", size_in_bits=24
                ),
            ]
        ),
        abstract=True,
        idle_pattern=0xAA,
    )
    _check_conversion(model, raw, version, direction)


@pytest.mark.parametrize("version", XtceTestVersions.ALL)
@pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
def test_command_container_entry_order(version: XtceVersion, direction: str) -> None:
    """Preserve ordered command argument, parameter, and fixed-value entries."""
    module = VERSION_MODULES[version]
    arg_ref_type = (
        module.CommandContainerEntryListType.ArgumentRefEntry
        if version is XtceVersion.V1_1
        else module.ArgumentArgumentRefEntryType
    )
    param_type = (
        module.ParameterRefEntryType
        if version is XtceVersion.V1_1
        else module.ArgumentParameterRefEntryType
    )
    fixed_type = (
        module.CommandContainerEntryListType.FixedValueEntry
        if version is XtceVersion.V1_1
        else module.ArgumentFixedValueEntryType
    )
    model = xtce.CommandContainer(
        name="Command",
        entries=[
            xtce.ArgumentArgumentRefEntry(argument_ref=XtcePath("Target")),
            xtce.ArgumentParameterRefEntry(parameter_ref=XtcePath("/System/Mode")),
            xtce.ArgumentFixedValueEntry(binary_value=b"\xaa\x55", size_in_bits=13),
        ],
    )
    raw = module.CommandContainerType(
        name="Command",
        entry_list=module.CommandContainerEntryListType(
            choice=[
                arg_ref_type(argument_ref="Target"),
                param_type(parameter_ref="/System/Mode"),
                fixed_type(binary_value=b"\xaa\x55", size_in_bits=13),
            ]
        ),
    )
    _check_conversion(model, raw, version, direction)


@pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
@pytest.mark.parametrize("with_restriction", [False, True])
def test_v1_1_command_container_base_restriction(
    direction: str, with_restriction: bool
) -> None:
    """Preserve a legacy command base with or without a restriction."""
    restriction = _restriction() if with_restriction else None
    raw_restriction = (
        xtce_1_1.CommandContainerType.BaseContainer.RestrictionCriteria(
            choice=xtce_1_1.ComparisonType(parameter_ref="/System/Mode", value="7"),
            next_container=xtce_1_1.ContainerRefType(container_ref="/System/Next"),
        )
        if with_restriction
        else None
    )
    model = xtce.CommandContainer(
        name="Command",
        entries=[xtce.ArgumentArgumentRefEntry(argument_ref=XtcePath("Target"))],
        base_container=xtce.BaseContainer(
            container_ref=XtcePath("/System/Base"), restriction_criteria=restriction
        ),
    )
    raw = xtce_1_1.CommandContainerType(
        name="Command",
        entry_list=xtce_1_1.CommandContainerEntryListType(
            choice=[
                xtce_1_1.CommandContainerEntryListType.ArgumentRefEntry(
                    argument_ref="Target"
                )
            ]
        ),
        base_container=xtce_1_1.CommandContainerType.BaseContainer(
            container_ref="/System/Base", restriction_criteria=raw_restriction
        ),
    )
    _check_conversion(model, raw, XtceVersion.V1_1, direction)


@pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
@pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
def test_telemetry_entry_shared_fields(version: XtceVersion, direction: str) -> None:
    """Preserve location, repeat, condition, timing, and metadata on an entry."""
    module = VERSION_MODULES[version]
    model = xtce.ParameterRefEntry(
        parameter_ref=XtcePath("/System/Pressure"),
        location_in_container=xtce.LocationInContainer(offset=12),
        repeat_entry=xtce.Repeat(count=3, offset=8),
        include_condition=xtce.MatchCriteria(
            criteria=xtce.Comparison(ref=XtcePath("/System/Mode"), value=7)
        ),
        time_association=xtce.TimeAssociation(ref=XtcePath("/System/Clock")),
        ancillary_data=[xtce.AncillaryData(name="source", value="sensor")],
        short_description="Pressure entry",
    )
    raw = module.ParameterRefEntryType(
        parameter_ref="/System/Pressure",
        location_in_container_in_bits=module.LocationInContainerInBitsType(choice=12),
        repeat_entry=module.RepeatType(
            count=module.IntegerValueType(choice=3),
            offset=module.IntegerValueType(choice=8),
        ),
        include_condition=module.MatchCriteriaType(
            choice=module.ComparisonType(parameter_ref="/System/Mode", value="7")
        ),
        time_association=module.TimeAssociationType(parameter_ref="/System/Clock"),
        ancillary_data_set=module.AncillaryDataSetType(
            ancillary_data=[module.AncillaryDataType(name="source", value="sensor")]
        ),
        short_description="Pressure entry",
    )
    _check_conversion(model, raw, version, direction)


@pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
@pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
def test_command_entry_shared_fields(version: XtceVersion, direction: str) -> None:
    """Preserve location, repeat, condition, and metadata on a command entry."""
    module = VERSION_MODULES[version]
    model = xtce.ArgumentArgumentRefEntry(
        argument_ref=XtcePath("Target"),
        location_in_container=xtce.ArgumentLocationInContainer(offset=12),
        repeat_entry=xtce.ArgumentRepeat(count=3, offset=8),
        include_condition=xtce.ArgumentMatchCriteria(
            criteria=xtce.ArgumentComparison(
                instance_ref=xtce.ArgumentInstanceRef(ref="Mode"), value=7
            )
        ),
        ancillary_data=[xtce.AncillaryData(name="source", value="operator")],
        short_description="Target entry",
    )
    raw = module.ArgumentArgumentRefEntryType(
        argument_ref="Target",
        location_in_container_in_bits=module.ArgumentLocationInContainerInBitsType(
            choice=12
        ),
        repeat_entry=module.ArgumentRepeatType(
            count=module.ArgumentIntegerValueType(choice=3),
            offset=module.ArgumentIntegerValueType(choice=8),
        ),
        include_condition=module.ArgumentMatchCriteriaType(
            choice=module.ArgumentComparisonType(
                choice=module.ArgumentInstanceRefType(argument_ref="Mode"), value="7"
            )
        ),
        ancillary_data_set=module.AncillaryDataSetType(
            ancillary_data=[module.AncillaryDataType(name="source", value="operator")]
        ),
        short_description="Target entry",
    )
    _check_conversion(model, raw, version, direction)


@pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
@pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
def test_argument_location_dynamic_value(version: XtceVersion, direction: str) -> None:
    """Preserve an argument-backed command entry location."""
    module = VERSION_MODULES[version]
    model = xtce.ArgumentLocationInContainer(
        offset=xtce.ArgumentDynamicValue(
            instance=xtce.ArgumentInstanceRef(ref="Position")
        )
    )
    raw = module.ArgumentLocationInContainerInBitsType(
        choice=module.ArgumentDynamicValueType(
            choice=module.ArgumentInstanceRefType(argument_ref="Position")
        )
    )
    _check_conversion(model, raw, version, direction)


@pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
@pytest.mark.parametrize("field", ["count", "offset"])
@pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
def test_argument_repeat_dynamic_value(
    version: XtceVersion, field: str, direction: str
) -> None:
    """Preserve an argument-backed command repeat count or offset."""
    module = VERSION_MODULES[version]
    dynamic = xtce.ArgumentDynamicValue(instance=xtce.ArgumentInstanceRef(ref="Length"))
    raw_dynamic = module.ArgumentIntegerValueType(
        choice=module.ArgumentDynamicValueType(
            choice=module.ArgumentInstanceRefType(argument_ref="Length")
        )
    )
    if field == "count":
        raw = module.ArgumentRepeatType(
            count=raw_dynamic, offset=module.ArgumentIntegerValueType(choice=4)
        )
    else:
        raw = module.ArgumentRepeatType(
            count=module.ArgumentIntegerValueType(choice=3), offset=raw_dynamic
        )
    if direction == "import":
        imported = xtce.ArgumentRepeat.from_xsdata(raw, version)
        assert getattr(imported, field) == dynamic
        if field == "count":
            assert imported.offset == 4
        else:
            assert imported.count == 3
        return
    model = (
        xtce.ArgumentRepeat(count=dynamic, offset=4)
        if field == "count"
        else xtce.ArgumentRepeat(count=3, offset=dynamic)
    )
    _check_conversion(model, raw, version, direction)


@pytest.mark.parametrize("command", [False, True], ids=["sequence", "command"])
@pytest.mark.parametrize("field", ["ancillary_data", "short_description"])
@pytest.mark.parametrize("policy", tuple(DowngradePolicy))
def test_legacy_entry_metadata_downgrade(
    command: bool, field: str, policy: DowngradePolicy, caplog: pytest.LogCaptureFixture
) -> None:
    """Apply the downgrade policy when a legacy entry cannot carry metadata."""
    metadata = (
        {"ancillary_data": [xtce.AncillaryData(name="source", value="sensor")]}
        if field == "ancillary_data"
        else {"short_description": "Entry"}
    )
    model_type = xtce.ArgumentParameterRefEntry if command else xtce.ParameterRefEntry
    model = model_type.model_validate({"parameter_ref": "/System/P", **metadata})
    expected = xtce_1_1.ParameterRefEntryType(parameter_ref="/System/P")
    if policy is DowngradePolicy.STRICT:
        with pytest.raises(XtceDowngradeError, match=field):
            model.to_xsdata(XtceVersion.V1_1, policy)
        return
    with caplog.at_level(logging.WARNING, logger="xtce_lib.xtce._base"):
        assert model.to_xsdata(XtceVersion.V1_1, policy) == expected
    warnings = [
        record.getMessage()
        for record in caplog.records
        if record.levelno == logging.WARNING
    ]
    assert len(warnings) == (1 if policy is DowngradePolicy.WARN else 0)
    if warnings:
        assert field in warnings[0]


@pytest.mark.parametrize("policy", tuple(DowngradePolicy))
def test_legacy_telemetry_time_association_downgrade(
    policy: DowngradePolicy, caplog: pytest.LogCaptureFixture
) -> None:
    """Apply the downgrade policy when a legacy entry cannot carry timing."""
    model = xtce.ParameterRefEntry(
        parameter_ref=XtcePath("/System/P"),
        time_association=xtce.TimeAssociation(ref=XtcePath("/System/Clock")),
    )
    if policy is DowngradePolicy.STRICT:
        with pytest.raises(XtceDowngradeError, match="time_association"):
            model.to_xsdata(XtceVersion.V1_1, policy)
        return
    with caplog.at_level(logging.WARNING, logger="xtce_lib.xtce._base"):
        assert model.to_xsdata(XtceVersion.V1_1, policy) == (
            xtce_1_1.ParameterRefEntryType(parameter_ref="/System/P")
        )
    warnings = [
        record.getMessage()
        for record in caplog.records
        if record.levelno == logging.WARNING
    ]
    assert len(warnings) == (1 if policy is DowngradePolicy.WARN else 0)
    if warnings:
        assert "time_association" in warnings[0]


@pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
def test_v1_1_container_rate_with_stream_ref(direction: str) -> None:
    """Preserve the stream reference in an inline legacy rate."""
    model = xtce.SequenceContainer(
        name="Telemetry",
        entries=[xtce.ParameterRefEntry(parameter_ref=XtcePath("/System/P"))],
        rate_in_streams=[
            xtce.RateInStreamWithStreamName(
                stream_ref=XtcePath("/System/Stream"),
                minimum_value=2.0,
                maximum_value=5.0,
            )
        ],
    )
    raw = xtce_1_1.SequenceContainerType(
        name="Telemetry",
        entry_list=xtce_1_1.EntryListType(
            choice=[xtce_1_1.ParameterRefEntryType(parameter_ref="/System/P")]
        ),
        rate_in_stream_set=xtce_1_1.ContainerType.RateInStreamSet(
            rate_in_stream=[
                xtce_1_1.ContainerType.RateInStreamSet.RateInStream(
                    stream_ref="/System/Stream", minimum_value=2.0, maximum_value=5.0
                )
            ]
        ),
        abstract=False,
        idle_pattern=0,
    )
    _check_conversion(model, raw, XtceVersion.V1_1, direction)


@pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
@pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
def test_container_stream_rates(version: XtceVersion, direction: str) -> None:
    """Preserve default and stream-specific rates in modern containers."""
    module = VERSION_MODULES[version]
    model = xtce.SequenceContainer(
        name="Telemetry",
        entries=[xtce.ParameterRefEntry(parameter_ref=XtcePath("/System/P"))],
        default_rate_in_stream=xtce.RateInStream(minimum_value=1.0, maximum_value=3.0),
        rate_in_streams=[
            xtce.RateInStreamWithStreamName(
                stream_ref=XtcePath("/System/Stream"),
                minimum_value=2.0,
                maximum_value=5.0,
            )
        ],
    )
    raw = module.SequenceContainerType(
        name="Telemetry",
        entry_list=module.EntryListType(
            choice=[module.ParameterRefEntryType(parameter_ref="/System/P")]
        ),
        default_rate_in_stream=module.RateInStreamType(
            minimum_value=1.0, maximum_value=3.0
        ),
        rate_in_stream_set=module.RateInStreamSetType(
            rate_in_stream=[
                module.RateInStreamWithStreamNameType(
                    stream_ref="/System/Stream", minimum_value=2.0, maximum_value=5.0
                )
            ]
        ),
        abstract=False,
        idle_pattern=0,
    )
    _check_conversion(model, raw, version, direction)


@pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
def test_v1_3_container_binary_encoding(direction: str) -> None:
    """Preserve the container's binary encoding."""
    model = xtce.SequenceContainer(
        name="Telemetry",
        entries=[xtce.ParameterRefEntry(parameter_ref=XtcePath("/System/P"))],
        binary_encoding=xtce.ContainerBinaryDataEncoding(size_in_bits=48),
    )
    raw = xtce_1_3.SequenceContainerType(
        name="Telemetry",
        entry_list=xtce_1_3.EntryListType(
            choice=[xtce_1_3.ParameterRefEntryType(parameter_ref="/System/P")]
        ),
        binary_encoding=xtce_1_3.ContainerBinaryDataEncodingType(
            size_in_bits=xtce_1_3.IntegerValueType(choice=48)
        ),
        abstract=False,
        idle_pattern=0,
    )
    _check_conversion(model, raw, XtceVersion.V1_3, direction)


@pytest.mark.parametrize("version", XtceTestVersions.PRE_V1_2 + XtceTestVersions.V1_2)
@pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
def test_legacy_container_binary_encoding(version: XtceVersion, direction: str) -> None:
    """Preserve a legacy binary encoding's fixed size in a container."""
    module = VERSION_MODULES[version]
    raw = module.SequenceContainerType(
        name="Telemetry",
        entry_list=module.EntryListType(
            choice=[module.ParameterRefEntryType(parameter_ref="/System/P")]
        ),
        binary_encoding=module.BinaryDataEncodingType(
            size_in_bits=module.IntegerValueType(choice=48)
        ),
        abstract=False,
        idle_pattern=0,
    )
    expected = xtce.SequenceContainer(
        name="Telemetry",
        entries=[xtce.ParameterRefEntry(parameter_ref=XtcePath("/System/P"))],
        binary_encoding=xtce.ContainerBinaryDataEncoding(size_in_bits=48),
    )
    _check_conversion(expected, raw, version, direction)


@pytest.mark.parametrize(
    "model_type", [xtce.ArgumentArgumentRefEntry, xtce.ArgumentArrayArgumentRefEntry]
)
@pytest.mark.parametrize("policy", tuple(DowngradePolicy))
def test_v1_3_argument_reference_cannot_include_path(
    model_type: type[xtce.ArgumentArgumentRefEntry]
    | type[xtce.ArgumentArrayArgumentRefEntry],
    policy: DowngradePolicy,
) -> None:
    """Reject paths in XTCE 1.3 argument entry references."""
    model = model_type(argument_ref=XtcePath("/System/Target"))
    with pytest.raises(ValueError):
        model.to_xsdata(XtceVersion.V1_3, policy)
