"""Tests for the `xtce_lib.xtce.argument` module."""

import datetime
import json
import logging

import pytest
from constants import VERSION_MODULES, XtceTestVersions
from pydantic import ValidationError
from xsdata.models.datatype import XmlDateTime, XmlDuration

from xtce_lib import DowngradePolicy, XtceDowngradeError, XtcePath, XtceVersion, xtce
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


def _unit_set(version: XtceVersion) -> object:
    """Build the version-specific empty unit set."""
    if version is XtceVersion.V1_1:
        return xtce_1_1.BaseDataType.UnitSet()
    return VERSION_MODULES[version].UnitSetType()


_PRIMITIVE_ARGUMENTS = [
    xtce.IntegerArgument,
    xtce.FloatArgument,
    xtce.StringArgument,
    xtce.BinaryArgument,
    xtce.BooleanArgument,
    xtce.EnumeratedArgument,
]


def _primitive_pair(
    model_type: type[XtceBaseModel], version: XtceVersion, *, omit_units: bool = False
) -> tuple[XtceBaseModel, object]:
    """Build a concrete argument and its expected versioned representation."""
    module = VERSION_MODULES[version]
    kind = model_type.__name__.removesuffix("Argument")
    if version is XtceVersion.V1_1:
        raw_type = (
            getattr(module.ArgumentTypeSetType, f"{kind}ArgumentType")
            if kind in {"Integer", "Float"}
            else getattr(module, f"{kind}DataType")
        )
    else:
        raw_type = getattr(module, f"{kind}ArgumentType")

    fields: dict[str, object] = {
        "name": "Value",
        "short_description": "Command value",
        "encoding_type": None,
    }
    raw_fields: dict[str, object] = {
        "name": "Value",
        "short_description": "Command value",
        "unit_set": None if omit_units else _unit_set(version),
    }
    if kind in {"Integer", "Float", "Boolean", "Enumerated"}:
        fields["encoding_type"] = xtce.IntegerDataEncoding(size_in_bits=8)
        raw_fields["choice"] = module.IntegerDataEncodingType(size_in_bits=8)

    if kind in {"Integer", "Float"}:
        if kind == "Integer":
            fields.update(
                initial_value=6,
                size_in_bits=16,
                signed=False,
                valid_ranges=xtce.ValidIntegerRanges(
                    valid_ranges=[
                        xtce.IntegerRange(min_inclusive=-5, max_inclusive=1),
                        xtce.IntegerRange(min_inclusive=10, max_inclusive=20),
                    ],
                    applies_to_calibrated=False,
                ),
            )
            raw_fields.update(initial_value=6, size_in_bits=16, signed=False)
            raw_ranges = [
                module.IntegerRangeType(min_inclusive=-5, max_inclusive=1),
                module.IntegerRangeType(min_inclusive=10, max_inclusive=20),
            ]
            range_set = (
                module.ArgumentTypeSetType.IntegerArgumentType.ValidRangeSet
                if version is XtceVersion.V1_1
                else module.ValidIntegerRangeSetType
            )
            if version is XtceVersion.V1_1:
                fields["valid_range"] = xtce.ValidIntegerRange(
                    min_inclusive=-8, max_inclusive=30, applies_to_calibrated=False
                )
                raw_fields["valid_range"] = module.IntegerRangeType(
                    min_inclusive=-8, max_inclusive=30
                )
        else:
            fields.update(
                initial_value=1.5,
                size_in_bits=64,
                valid_ranges=xtce.ValidFloatRanges(
                    valid_ranges=[
                        xtce.FloatRange(min_inclusive=-1.5, max_inclusive=2.5),
                        xtce.FloatRange(min_exclusive=4.5, max_exclusive=9.5),
                    ],
                    applies_to_calibrated=False,
                ),
            )
            raw_fields.update(
                initial_value=1.5,
                size_in_bits=(
                    module.FloatDataTypeSizeInBits(64)
                    if version is XtceVersion.V1_1
                    else module.FloatSizeInBitsType(64)
                ),
            )
            raw_ranges = [
                module.FloatRangeType(min_inclusive=-1.5, max_inclusive=2.5),
                module.FloatRangeType(min_exclusive=4.5, max_exclusive=9.5),
            ]
            range_set = (
                module.ArgumentTypeSetType.FloatArgumentType.ValidRangeSet
                if version is XtceVersion.V1_1
                else module.ValidFloatRangeSetType
            )
            if version is XtceVersion.V1_1:
                fields["valid_range"] = xtce.ValidFloatRange(
                    min_inclusive=-2.5, max_inclusive=10.5, applies_to_calibrated=False
                )
                raw_fields["valid_range"] = module.FloatRangeType(
                    min_inclusive=-2.5, max_inclusive=10.5
                )
        if version is XtceVersion.V1_1:
            raw_fields["valid_range_applies_to_calibrated"] = False
        raw_fields["valid_range_set"] = range_set(
            valid_range=raw_ranges, valid_range_applies_to_calibrated=False
        )
    elif kind == "String":
        fields.update(
            encoding_type=xtce.ArgumentStringDataEncoding(allocation_size=64),
            initial_value="hello",
            restriction_pattern="[a-z]+",
            character_width=16,
        )
        if version is XtceVersion.V1_1:
            encoding = module.StringDataEncodingType(
                size_in_bits=module.StringDataEncodingType.SizeInBits(
                    choice=module.IntegerValueType(choice=64)
                )
            )
            width = module.StringDataTypeCharacterWidth(16)
        else:
            encoding = module.ArgumentStringDataEncodingType(
                choice=module.SizeInBitsType(
                    fixed=module.SizeInBitsType.Fixed(fixed_value=64)
                )
            )
            width = module.CharacterWidthType(16)
        raw_fields.update(
            choice=encoding,
            initial_value="hello",
            restriction_pattern="[a-z]+",
            character_width=width,
        )
    elif kind == "Binary":
        fields.update(
            encoding_type=xtce.ArgumentBinaryDataEncoding(size_in_bits=32),
            initial_value=b"\xab\x12",
        )
        if version is XtceVersion.V1_1:
            encoding = module.BinaryDataEncodingType(
                size_in_bits=module.IntegerValueType(choice=32)
            )
        else:
            encoding = module.ArgumentBinaryDataEncodingType(
                size_in_bits=module.ArgumentIntegerValueType(choice=32)
            )
        raw_fields.update(choice=encoding, initial_value=b"\xab\x12")
    elif kind == "Boolean":
        fields.update(
            initial_value="On", one_string_value="On", zero_string_value="Off"
        )
        raw_fields.update(
            initial_value="On", one_string_value="On", zero_string_value="Off"
        )
    else:
        fields.update(
            initial_value="On",
            enumerations=[
                xtce.ValueEnumeration(value=1, label="Off"),
                xtce.ValueEnumeration(value=4, label="On"),
            ],
        )
        enumeration_list = (
            module.EnumeratedDataType.EnumerationList
            if version is XtceVersion.V1_1
            else module.EnumerationListType
        )
        raw_fields.update(
            initial_value="On",
            enumeration_list=enumeration_list(
                enumeration=[
                    module.ValueEnumerationType(value=1, label="Off"),
                    module.ValueEnumerationType(value=4, label="On"),
                ]
            ),
        )
    return model_type.model_validate(fields), raw_type(**raw_fields)


@pytest.mark.parametrize("model_type", _PRIMITIVE_ARGUMENTS, ids=lambda c: c.__name__)
@pytest.mark.parametrize("version", XtceTestVersions.ALL)
@pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
def test_primitive_argument_conversion(
    model_type: type[XtceBaseModel], version: XtceVersion, direction: str
) -> None:
    """Preserve each concrete primitive argument and its nested fields."""
    model, raw = _primitive_pair(model_type, version)
    _check_conversion(model, raw, version, direction)


@pytest.mark.parametrize("model_type", _PRIMITIVE_ARGUMENTS, ids=lambda c: c.__name__)
@pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
def test_primitive_argument_imports_absent_units(
    model_type: type[XtceBaseModel], version: XtceVersion
) -> None:
    """Import an argument without the optional unit set."""
    model, raw = _primitive_pair(model_type, version, omit_units=True)
    assert model_type.from_xsdata(raw, version) == model


@pytest.mark.parametrize("model_type", [xtce.IntegerArgument, xtce.FloatArgument])
@pytest.mark.parametrize("version", XtceTestVersions.ALL)
def test_numeric_argument_without_ranges(
    model_type: type[xtce.IntegerArgument] | type[xtce.FloatArgument],
    version: XtceVersion,
) -> None:
    """Preserve an absent argument-specific valid range set."""
    model = model_type(name="Value", encoding_type=None)
    raw = model.to_xsdata(version)
    assert raw.valid_range_set is None
    assert model_type.from_xsdata(raw, version) == model


class TestArrayArgument:
    """Test `xtce.ArrayArgument`."""

    @pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
    @pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
    def test_ordered_dimensions(self, version: XtceVersion, direction: str) -> None:
        """Preserve distinct ordered dimensions and their index bounds."""
        module = VERSION_MODULES[version]
        model = xtce.ArrayArgument(
            name="Samples",
            array_type_ref=XtcePath("/Sys/Value"),
            dimensions=[
                xtce.ArgumentDimension(start_index=1, end_index=3),
                xtce.ArgumentDimension(start_index=4, end_index=8),
            ],
        )
        raw = module.ArrayArgumentType(
            name="Samples",
            array_type_ref="/Sys/Value",
            dimension_list=module.ArgumentDimensionListType(
                dimension=[
                    module.ArgumentDimensionType(
                        starting_index=module.ArgumentIntegerValueType(choice=1),
                        ending_index=module.ArgumentIntegerValueType(choice=3),
                    ),
                    module.ArgumentDimensionType(
                        starting_index=module.ArgumentIntegerValueType(choice=4),
                        ending_index=module.ArgumentIntegerValueType(choice=8),
                    ),
                ]
            ),
        )
        _check_conversion(model, raw, version, direction)

    @pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
    @pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
    def test_argument_dynamic_dimension(
        self, version: XtceVersion, direction: str
    ) -> None:
        """Preserve an argument-backed dynamic dimension bound."""
        module = VERSION_MODULES[version]
        model = xtce.ArrayArgument(
            name="Samples",
            array_type_ref=XtcePath("Value"),
            dimensions=[
                xtce.ArgumentDimension(
                    start_index=0,
                    end_index=xtce.ArgumentDynamicValue(
                        instance=xtce.ArgumentInstanceRef(
                            ref="Length", use_calibrated_value=False
                        ),
                        linear_adjustment=xtce.LinearAdjustment(slope=2, intercept=-3),
                    ),
                )
            ],
        )
        raw = module.ArrayArgumentType(
            name="Samples",
            array_type_ref="Value",
            dimension_list=module.ArgumentDimensionListType(
                dimension=[
                    module.ArgumentDimensionType(
                        starting_index=module.ArgumentIntegerValueType(choice=0),
                        ending_index=module.ArgumentIntegerValueType(
                            choice=module.ArgumentDynamicValueType(
                                choice=module.ArgumentInstanceRefType(
                                    argument_ref="Length", use_calibrated_value=False
                                ),
                                linear_adjustment=module.LinearAdjustmentType(
                                    slope=2, intercept=-3
                                ),
                            )
                        ),
                    )
                ]
            ),
        )
        _check_conversion(model, raw, version, direction)

    @pytest.mark.parametrize("dimensions", [None, []], ids=["missing", "empty"])
    def test_requires_dimensions(self, dimensions: list[object] | None) -> None:
        """Require at least one array dimension."""
        values: dict[str, object] = {"name": "Samples", "array_type_ref": "Value"}
        if dimensions is not None:
            values["dimensions"] = dimensions
        with pytest.raises(ValidationError) as error:
            xtce.ArrayArgument.model_validate(values)
        assert any(e["loc"] == ("dimensions",) for e in error.value.errors())

    @pytest.mark.parametrize("policy", tuple(DowngradePolicy))
    def test_round_trip_legacy_dimension_count(
        self, policy: DowngradePolicy, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Preserve unknown bounds and the count through an XTCE 1.1 round trip."""
        raw = xtce_1_1.ArrayDataTypeType(
            name="Samples", array_type_ref="Value", number_of_dimensions=2
        )
        model = xtce.ArrayArgument.from_xsdata(raw, XtceVersion.V1_1)
        assert model.name == "Samples"
        assert model.array_type_ref == XtcePath("Value")
        assert model.dimensions == [None, None]
        with caplog.at_level(logging.WARNING, logger="xtce_lib.xtce._base"):
            assert model.to_xsdata(XtceVersion.V1_1, policy) == raw
        assert not [r for r in caplog.records if r.levelno == logging.WARNING]

    @pytest.mark.parametrize("mixed", [False, True], ids=["known", "partly-unknown"])
    @pytest.mark.parametrize("policy", tuple(DowngradePolicy))
    def test_legacy_dimension_bounds_downgrade(
        self, mixed: bool, policy: DowngradePolicy, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Report bounds that cannot be represented in XTCE 1.1."""
        model = xtce.ArrayArgument(
            name="Samples",
            array_type_ref=XtcePath("Value"),
            dimensions=[
                xtce.ArgumentDimension(start_index=1, end_index=3),
                None if mixed else xtce.ArgumentDimension(start_index=4, end_index=8),
            ],
        )
        with caplog.at_level(logging.WARNING, logger="xtce_lib.xtce._base"):
            if policy is DowngradePolicy.STRICT:
                with pytest.raises(XtceDowngradeError, match="dimensions"):
                    model.to_xsdata(XtceVersion.V1_1, policy)
            else:
                assert model.to_xsdata(
                    XtceVersion.V1_1, policy
                ) == xtce_1_1.ArrayDataTypeType(
                    name="Samples", array_type_ref="Value", number_of_dimensions=2
                )
        warnings = [r for r in caplog.records if r.levelno == logging.WARNING]
        assert len(warnings) == (1 if policy is DowngradePolicy.WARN else 0)
        if warnings:
            assert "dimensions" in warnings[0].message

    @pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
    @pytest.mark.parametrize("policy", tuple(DowngradePolicy))
    @pytest.mark.parametrize("mixed", [False, True], ids=["unknown", "partly-unknown"])
    def test_export_requires_known_dimension_bounds(
        self, version: XtceVersion, policy: DowngradePolicy, mixed: bool
    ) -> None:
        """Reject newer-version exports when any dimension has unknown bounds."""
        model = xtce.ArrayArgument(
            name="Samples",
            array_type_ref=XtcePath("Value"),
            dimensions=[
                xtce.ArgumentDimension(start_index=1, end_index=3) if mixed else None,
                None,
            ],
        )
        with pytest.raises(ValueError, match="dimensions"):
            model.to_xsdata(version, policy)

    @pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
    def test_can_supply_legacy_dimension_bounds(self, version: XtceVersion) -> None:
        """Allow export to newer versions after supplying legacy unknown bounds."""
        raw = xtce_1_1.ArrayDataTypeType(
            name="Samples", array_type_ref="Value", number_of_dimensions=2
        )
        model = xtce.ArrayArgument.from_xsdata(raw, XtceVersion.V1_1)
        model.dimensions = [
            xtce.ArgumentDimension(start_index=0, end_index=3),
            xtce.ArgumentDimension(start_index=1, end_index=5),
        ]
        module = VERSION_MODULES[version]
        expected = module.ArrayArgumentType(
            name="Samples",
            array_type_ref="Value",
            dimension_list=module.ArgumentDimensionListType(
                dimension=[
                    module.ArgumentDimensionType(
                        starting_index=module.ArgumentIntegerValueType(choice=0),
                        ending_index=module.ArgumentIntegerValueType(choice=3),
                    ),
                    module.ArgumentDimensionType(
                        starting_index=module.ArgumentIntegerValueType(choice=1),
                        ending_index=module.ArgumentIntegerValueType(choice=5),
                    ),
                ]
            ),
        )
        assert model.to_xsdata(version) == expected

    def test_round_trip_legacy_nested_argument(self) -> None:
        """Preserve unknown bounds when nested in command metadata."""
        model = xtce.CommandMetadata(
            argument_types=[
                xtce.ArrayArgument(
                    name="Samples",
                    array_type_ref=XtcePath("Value"),
                    dimensions=[None, None],
                )
            ],
            meta_commands=[xtce.MetaCommand(name="Command")],
        )
        raw = model.to_xsdata(XtceVersion.V1_1)
        assert xtce.CommandMetadata.from_xsdata(raw, XtceVersion.V1_1) == model

    def test_nested_legacy_export_reports_lost_bounds(self) -> None:
        """Propagate the strict downgrade policy through command metadata."""
        model = xtce.CommandMetadata(
            argument_types=[
                xtce.ArrayArgument(
                    name="Samples",
                    array_type_ref=XtcePath("Value"),
                    dimensions=[xtce.ArgumentDimension(start_index=0, end_index=3)],
                )
            ],
            meta_commands=[xtce.MetaCommand(name="Command")],
        )
        with pytest.raises(XtceDowngradeError, match="dimensions"):
            model.to_xsdata(XtceVersion.V1_1)

    @pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
    def test_initial_value_v1_3(self, direction: str) -> None:
        """Preserve the XTCE 1.3 JSON initial value and dimensions."""
        model = xtce.ArrayArgument(
            name="Samples",
            array_type_ref=XtcePath("Value"),
            dimensions=[xtce.ArgumentDimension(start_index=0, end_index=1)],
            initial_value=[1, 2],
        )
        raw = xtce_1_3.ArrayArgumentType(
            name="Samples",
            array_type_ref="Value",
            initial_value="[1, 2]",
            dimension_list=xtce_1_3.ArgumentDimensionListType(
                dimension=[
                    xtce_1_3.ArgumentDimensionType(
                        starting_index=xtce_1_3.ArgumentIntegerValueType(choice=0),
                        ending_index=xtce_1_3.ArgumentIntegerValueType(choice=1),
                    )
                ]
            ),
        )
        _check_conversion(model, raw, XtceVersion.V1_3, direction)

    @pytest.mark.parametrize("policy", tuple(DowngradePolicy))
    def test_initial_value_v1_2_downgrade(
        self, policy: DowngradePolicy, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Report an array initial value unsupported by XTCE 1.2."""
        model = xtce.ArrayArgument(
            name="Samples",
            array_type_ref=XtcePath("Value"),
            dimensions=[xtce.ArgumentDimension(start_index=0, end_index=1)],
            initial_value=[1, 2],
        )
        with caplog.at_level(logging.WARNING, logger="xtce_lib.xtce._base"):
            if policy is DowngradePolicy.STRICT:
                with pytest.raises(XtceDowngradeError, match="initial_value"):
                    model.to_xsdata(XtceVersion.V1_2, policy)
            else:
                raw = model.to_xsdata(XtceVersion.V1_2, policy)
                assert raw.array_type_ref == "Value"
                assert len(raw.dimension_list.dimension) == 1
                assert not hasattr(raw, "initial_value")
        warnings = [r for r in caplog.records if r.levelno == logging.WARNING]
        assert len(warnings) == (1 if policy is DowngradePolicy.WARN else 0)
        if warnings:
            assert "initial_value" in warnings[0].message


class TestAggregateArgument:
    """Test `xtce.AggregateArgument`."""

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    @pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
    def test_ordered_members(self, version: XtceVersion, direction: str) -> None:
        """Preserve ordered members and their referenced types."""
        module = VERSION_MODULES[version]
        model = xtce.AggregateArgument(
            name="Status",
            members=[
                xtce.Member(name="voltage", type_ref=XtcePath("/Sys/Voltage")),
                xtce.Member(name="count", type_ref=XtcePath("Count")),
            ],
        )
        if version is XtceVersion.V1_1:
            raw_type = module.AggregateDataType
            list_type = module.AggregateDataType.MemberList
            member_type = module.AggregateDataType.MemberList.Member
        else:
            raw_type = module.AggregateArgumentType
            list_type = module.MemberListType
            member_type = module.MemberType
        raw = raw_type(
            name="Status",
            member_list=list_type(
                member=[
                    member_type(name="voltage", type_ref="/Sys/Voltage"),
                    member_type(name="count", type_ref="Count"),
                ]
            ),
        )
        _check_conversion(model, raw, version, direction)

    @pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
    def test_initial_value_v1_3(self, direction: str) -> None:
        """Preserve an aggregate argument's JSON initial value."""
        model = xtce.AggregateArgument(
            name="Status",
            members=[xtce.Member(name="count", type_ref=XtcePath("Count"))],
            initial_value={"count": 2},
        )
        raw = xtce_1_3.AggregateArgumentType(
            name="Status",
            member_list=xtce_1_3.MemberListType(
                member=[xtce_1_3.MemberType(name="count", type_ref="Count")]
            ),
            initial_value=json.dumps({"count": 2}),
        )
        _check_conversion(model, raw, XtceVersion.V1_3, direction)

    @pytest.mark.parametrize("version", (XtceVersion.V1_1, XtceVersion.V1_2))
    @pytest.mark.parametrize("policy", tuple(DowngradePolicy))
    def test_initial_value_downgrade(
        self,
        version: XtceVersion,
        policy: DowngradePolicy,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Report an aggregate initial value unsupported by older versions."""
        model = xtce.AggregateArgument(
            name="Status",
            members=[xtce.Member(name="count", type_ref=XtcePath("Count"))],
            initial_value={"count": 2},
        )
        with caplog.at_level(logging.WARNING, logger="xtce_lib.xtce._base"):
            if policy is DowngradePolicy.STRICT:
                with pytest.raises(XtceDowngradeError, match="initial_value"):
                    model.to_xsdata(version, policy)
            else:
                raw = model.to_xsdata(version, policy)
                assert raw.member_list.member[0].name == "count"
                assert not hasattr(raw, "initial_value")
        warnings = [r for r in caplog.records if r.levelno == logging.WARNING]
        assert len(warnings) == (1 if policy is DowngradePolicy.WARN else 0)
        if warnings:
            assert "initial_value" in warnings[0].message


@pytest.mark.parametrize(
    "model_type", [xtce.RelativeTimeArgument, xtce.AbsoluteTimeArgument]
)
@pytest.mark.parametrize("version", XtceTestVersions.ALL)
@pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
def test_time_argument_conversion(
    model_type: type[XtceBaseModel], version: XtceVersion, direction: str
) -> None:
    """Preserve time argument encoding, epoch, initial value, and base type."""
    module = VERSION_MODULES[version]
    relative = model_type is xtce.RelativeTimeArgument
    raw_name = "RelativeTime" if relative else "AbsoluteTime"
    if version is XtceVersion.V1_1:
        raw_type = getattr(module, raw_name + "DataType")
        encoding_type = module.BaseTimeDataType.Encoding
        epoch = module.EpochTypeValue.TAI
    else:
        raw_type = getattr(module, "Argument" + raw_name + "DataType")
        encoding_type = module.EncodingType
        epoch = module.EpochTimeEnumsType.TAI
    initial_value = (
        datetime.timedelta(days=1, seconds=5)
        if relative
        else datetime.datetime(2024, 1, 2, 3, 4, 5)
    )
    raw_initial_value = (
        XmlDuration("P1DT5S") if relative else XmlDateTime(2024, 1, 2, 3, 4, 5)
    )
    model_fields: dict[str, object] = {
        "name": "Time",
        "encoding": xtce.TimeEncoding(
            encoding_type=xtce.IntegerDataEncoding(size_in_bits=8),
            scale=2.5,
            offset=-1.0,
        ),
        "reference_time": xtce.ReferenceTime(epoch=xtce.EpochTime.TAI),
        "initial_value": initial_value,
    }
    raw_fields: dict[str, object] = {
        "name": "Time",
        "encoding": encoding_type(
            choice=module.IntegerDataEncodingType(size_in_bits=8),
            scale=2.5,
            offset=-1.0,
        ),
        "reference_time": module.ReferenceTimeType(choice=epoch),
        "initial_value": raw_initial_value,
    }
    if version is not XtceVersion.V1_1:
        model_fields["base_type"] = XtcePath("/Sys/Base")
        raw_fields["base_type"] = "/Sys/Base"
    _check_conversion(
        model_type.model_validate(model_fields),
        raw_type(**raw_fields),
        version,
        direction,
    )


@pytest.mark.parametrize(
    "model_type", [xtce.RelativeTimeArgument, xtce.AbsoluteTimeArgument]
)
@pytest.mark.parametrize("policy", tuple(DowngradePolicy))
def test_time_argument_base_type_v1_1_downgrade(
    model_type: type[xtce.RelativeTimeArgument] | type[xtce.AbsoluteTimeArgument],
    policy: DowngradePolicy,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Report a time argument base type unsupported by XTCE 1.1."""
    model = model_type(
        name="Time",
        encoding=xtce.TimeEncoding(
            encoding_type=xtce.IntegerDataEncoding(size_in_bits=8)
        ),
        base_type=XtcePath("/Sys/Base"),
    )
    with caplog.at_level(logging.WARNING, logger="xtce_lib.xtce._base"):
        if policy is DowngradePolicy.STRICT:
            with pytest.raises(XtceDowngradeError, match="base_type"):
                model.to_xsdata(XtceVersion.V1_1, policy)
        else:
            raw = model.to_xsdata(XtceVersion.V1_1, policy)
            assert raw.encoding is not None
            assert not hasattr(raw, "base_type")
    warnings = [r for r in caplog.records if r.levelno == logging.WARNING]
    assert len(warnings) == (1 if policy is DowngradePolicy.WARN else 0)
    if warnings:
        assert "base_type" in warnings[0].message
