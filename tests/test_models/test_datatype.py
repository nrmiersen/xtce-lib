"""Tests for the `xtce_lib.xtce.datatype` module."""

import datetime
import json
import logging
from decimal import Decimal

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
    """Check one direction against an independently constructed object."""
    if direction == "import":
        assert type(model).from_xsdata(raw, version) == model
    elif direction == "export":
        assert model.to_xsdata(version) == raw
    else:
        assert type(model).from_xsdata(model.to_xsdata(version), version) == model


def _unit_set(version: XtceVersion) -> object:
    """Build the required or empty unit wrapper."""
    if version is XtceVersion.V1_1:
        return xtce_1_1.BaseDataType.UnitSet(unit=[])
    return VERSION_MODULES[version].UnitSetType(unit=[])


def _number_format() -> xtce.NumberFormat:
    """Build a number format with distinct non-default fields."""
    return xtce.NumberFormat(
        number_base=xtce.Radix.HEXADECIMAL,
        minimum_fraction_digits=1,
        maximum_fraction_digits=3,
        minimum_integer_digits=2,
        maximum_integer_digits=5,
        negative_prefix="(",
        positive_prefix="+",
        negative_suffix=")",
        positive_suffix="!",
        show_thousands_grouping=True,
        notation=xtce.FloatingPointNotation.SCIENTIFIC,
    )


def _raw_number_format(version: XtceVersion) -> object:
    """Build the matching raw number format independently."""
    module = VERSION_MODULES[version]
    raw_type = (
        module.NumberToStringType.NumberFormat
        if version is XtceVersion.V1_1
        else module.NumberFormatType
    )
    notation_type = (
        module.NumberFormatNotation
        if version is XtceVersion.V1_1
        else module.FloatingPointNotationType
    )
    return raw_type(
        number_base=module.RadixType("Hexadecimal"),
        minimum_fraction_digits=1,
        maximum_fraction_digits=3,
        minimum_integer_digits=2,
        maximum_integer_digits=5,
        negative_prefix="(",
        positive_prefix="+",
        negative_suffix=")",
        positive_suffix="!",
        show_thousands_grouping=True,
        notation=notation_type("scientific"),
    )


def _raw_to_string(version: XtceVersion) -> object:
    """Build a raw to-string wrapper with a number format."""
    module = VERSION_MODULES[version]
    if version is XtceVersion.V1_1:
        return module.NumberToStringType(choice=[_raw_number_format(version)])
    return module.ToStringType(number_format=_raw_number_format(version))


class TestUnit:
    """Test `xtce.Unit`."""

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    @pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
    def test_conversion(self, version: XtceVersion, direction: str) -> None:
        """Preserve the symbol, scaling, and description."""
        model = xtce.Unit(symbol="m/s", factor="2", power=-2, description="speed")
        raw = VERSION_MODULES[version].UnitType(
            content=["m/s"],
            factor="2",
            power=Decimal("-2") if version is XtceVersion.V1_1 else -2.0,
            description="speed",
        )
        _check_conversion(model, raw, version, direction)

    @pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
    @pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
    def test_raw_form(self, version: XtceVersion, direction: str) -> None:
        """Preserve a raw rather than calibrated unit form."""
        model = xtce.Unit(symbol="V", form=xtce.UnitForm.RAW)
        module = VERSION_MODULES[version]
        raw = module.UnitType(content=["V"], form=module.UnitFormType.RAW)
        _check_conversion(model, raw, version, direction)

    @pytest.mark.parametrize("policy", tuple(DowngradePolicy))
    def test_v1_1_form_policy(
        self, policy: DowngradePolicy, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Apply the downgrade policy when the unit form cannot be exported."""
        model = xtce.Unit(symbol="V", form=xtce.UnitForm.RAW)
        with caplog.at_level(logging.WARNING, logger="xtce_lib.xtce._base"):
            if policy is DowngradePolicy.STRICT:
                with pytest.raises(XtceDowngradeError, match="form"):
                    model.to_xsdata(XtceVersion.V1_1, policy)
            else:
                assert model.to_xsdata(XtceVersion.V1_1, policy) == xtce_1_1.UnitType(
                    content=["V"]
                )
        warnings = [r for r in caplog.records if r.levelno == logging.WARNING]
        assert len(warnings) == (1 if policy is DowngradePolicy.WARN else 0)
        if warnings:
            assert "form" in warnings[0].message

    def test_requires_symbol(self) -> None:
        """Require a unit symbol."""
        with pytest.raises(ValidationError) as error:
            xtce.Unit.model_validate({})
        assert error.value.errors()[0]["loc"] == ("symbol",)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_imports_mixed_content(self, version: XtceVersion) -> None:
        """Join text fragments and ignore non-text mixed content."""
        raw = VERSION_MODULES[version].UnitType(content=[" m", object(), "/s "])
        assert xtce.Unit.from_xsdata(raw, version).symbol == "m/s"


class TestValueEnumeration:
    """Test `xtce.ValueEnumeration`."""

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    @pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
    def test_conversion(self, version: XtceVersion, direction: str) -> None:
        """Preserve a value and label."""
        model = xtce.ValueEnumeration(value=3, label="Active")
        raw = VERSION_MODULES[version].ValueEnumerationType(value=3, label="Active")
        _check_conversion(model, raw, version, direction)

    @pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
    @pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
    def test_range_and_description(self, version: XtceVersion, direction: str) -> None:
        """Preserve a non-default range endpoint and description."""
        model = xtce.ValueEnumeration(
            value=3, max_value=8, label="Active", short_description="enabled"
        )
        raw = VERSION_MODULES[version].ValueEnumerationType(
            value=3, max_value=8, label="Active", short_description="enabled"
        )
        _check_conversion(model, raw, version, direction)

    @pytest.mark.parametrize("field", ["max_value", "short_description"])
    @pytest.mark.parametrize("policy", tuple(DowngradePolicy))
    def test_v1_1_field_policy(
        self, field: str, policy: DowngradePolicy, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Report each field that XTCE 1.1 cannot represent."""
        values: dict[str, object] = {"value": 3, "label": "Active"}
        values[field] = 8 if field == "max_value" else "enabled"
        model = xtce.ValueEnumeration.model_validate(values)
        with caplog.at_level(logging.WARNING, logger="xtce_lib.xtce._base"):
            if policy is DowngradePolicy.STRICT:
                with pytest.raises(XtceDowngradeError, match=field):
                    model.to_xsdata(XtceVersion.V1_1, policy)
            else:
                assert model.to_xsdata(XtceVersion.V1_1, policy) == (
                    xtce_1_1.ValueEnumerationType(value=3, label="Active")
                )
        warnings = [r for r in caplog.records if r.levelno == logging.WARNING]
        assert len(warnings) == (1 if policy is DowngradePolicy.WARN else 0)
        if warnings:
            assert field in warnings[0].message

    @pytest.mark.parametrize("field", ["value", "label"])
    def test_requires_value_and_label(self, field: str) -> None:
        """Require both the value and label."""
        data: dict[str, object] = {"value": 3, "label": "Active"}
        del data[field]
        with pytest.raises(ValidationError) as error:
            xtce.ValueEnumeration.model_validate(data)
        assert error.value.errors()[0]["loc"] == (field,)

    def test_rejects_reversed_range(self) -> None:
        """Reject a maximum smaller than the enumeration value."""
        with pytest.raises(ValidationError):
            xtce.ValueEnumeration(value=8, max_value=3, label="Active")


class TestNumberFormat:
    """Test `xtce.NumberFormat`."""

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    @pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
    def test_conversion(self, version: XtceVersion, direction: str) -> None:
        """Preserve distinct formatting options."""
        _check_conversion(
            _number_format(), _raw_number_format(version), version, direction
        )

    @pytest.mark.parametrize(
        "field",
        [
            "minimum_fraction_digits",
            "maximum_fraction_digits",
            "minimum_integer_digits",
            "maximum_integer_digits",
        ],
    )
    def test_digit_limits(self, field: str) -> None:
        """Accept zero and reject negative digit counts."""
        assert getattr(xtce.NumberFormat.model_validate({field: 0}), field) == 0
        with pytest.raises(ValidationError) as error:
            xtce.NumberFormat.model_validate({field: -1})
        assert error.value.errors()[0]["loc"] == (field,)

    def test_imports_v1_1_optional_format_fields(self) -> None:
        """Import a legacy number format with optional attributes omitted."""
        raw = xtce_1_1.NumberToStringType.NumberFormat()
        model = xtce.NumberFormat.from_xsdata(raw, XtceVersion.V1_1)
        assert model.show_thousands_grouping is True
        assert model.to_xsdata(XtceVersion.V1_1) == raw

    @pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
    def test_exports_unspecified_legacy_fields_with_version_defaults(
        self, version: XtceVersion
    ) -> None:
        """Use the target schema defaults for unspecified legacy format fields."""
        raw = xtce_1_1.NumberToStringType.NumberFormat()
        model = xtce.NumberFormat.from_xsdata(raw, XtceVersion.V1_1)
        expected = VERSION_MODULES[version].NumberFormatType(
            show_thousands_grouping=True
        )
        assert model.to_xsdata(version) == expected


class TestToString:
    """Test `xtce.ToString`."""

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    @pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
    def test_number_format(self, version: XtceVersion, direction: str) -> None:
        """Preserve a nested number format."""
        _check_conversion(
            xtce.ToString(number_format=_number_format()),
            _raw_to_string(version),
            version,
            direction,
        )

    @pytest.mark.parametrize("choice", ["enumeration", "range"])
    @pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
    def test_v1_1_alternatives(self, choice: str, direction: str) -> None:
        """Preserve legacy enumeration and floating-point range choices."""
        if choice == "enumeration":
            model = xtce.ToString(
                number_format=xtce.ValueEnumeration(value=3, label="Active")
            )
            raw_choice = xtce_1_1.ValueEnumerationType(value=3, label="Active")
        else:
            model = xtce.ToString(
                number_format=xtce.FloatRange(min_inclusive=1.5, max_inclusive=3.5)
            )
            raw_choice = xtce_1_1.FloatRangeType(min_inclusive=1.5, max_inclusive=3.5)
        _check_conversion(
            model,
            xtce_1_1.NumberToStringType(choice=[raw_choice]),
            XtceVersion.V1_1,
            direction,
        )

    @pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
    @pytest.mark.parametrize("policy", tuple(DowngradePolicy))
    @pytest.mark.parametrize("choice", ["enumeration", "range", "list"])
    def test_legacy_choice_not_representable(
        self, version: XtceVersion, policy: DowngradePolicy, choice: str
    ) -> None:
        """Reject legacy choices where no supported fallback exists."""
        if choice == "enumeration":
            value = xtce.ValueEnumeration(value=3, label="Active")
        elif choice == "range":
            value = xtce.FloatRange(min_inclusive=1.5)
        else:
            value = [
                xtce.ValueEnumeration(value=1, label="Off"),
                xtce.ValueEnumeration(value=2, label="On"),
            ]
        model = xtce.ToString.model_validate({"number_format": value})
        error = XtceDowngradeError if policy is DowngradePolicy.STRICT else TypeError
        with pytest.raises(error, match="number_format"):
            model.to_xsdata(version, policy)

    def test_v1_1_preserves_multiple_choices(self) -> None:
        """Preserve all entries in a legacy enumeration list."""
        raw = xtce_1_1.NumberToStringType(
            choice=[
                xtce_1_1.ValueEnumerationType(value=1, label="Off"),
                xtce_1_1.ValueEnumerationType(value=2, label="On"),
            ]
        )
        model = xtce.ToString.from_xsdata(raw, XtceVersion.V1_1)
        assert model.to_xsdata(XtceVersion.V1_1) == raw

    def test_v1_1_preserves_mixed_enumeration_and_range(self) -> None:
        """Preserve the order and types of legacy enumeration entries."""
        model = xtce.ToString(
            number_format=[
                xtce.ValueEnumeration(value=1, label="On"),
                xtce.FloatRange(min_inclusive=2.5, max_inclusive=4.5),
            ]
        )
        raw = xtce_1_1.NumberToStringType(
            choice=[
                xtce_1_1.ValueEnumerationType(value=1, label="On"),
                xtce_1_1.FloatRangeType(min_inclusive=2.5, max_inclusive=4.5),
            ]
        )
        assert model.to_xsdata(XtceVersion.V1_1) == raw
        assert xtce.ToString.from_xsdata(raw, XtceVersion.V1_1) == model

    def test_v1_1_normalizes_single_entry_list(self) -> None:
        """Import a single legacy list entry as the existing scalar representation."""
        value = xtce.ValueEnumeration(value=1, label="On")
        model = xtce.ToString(number_format=[value])
        raw = model.to_xsdata(XtceVersion.V1_1)
        assert xtce.ToString.from_xsdata(raw, XtceVersion.V1_1).number_format == value

    def test_rejects_empty_legacy_list(self) -> None:
        """Require at least one entry in a legacy enumeration list."""
        with pytest.raises(ValidationError):
            xtce.ToString(number_format=[])

    def test_rejects_legacy_number_format_mixed_with_enumeration(self) -> None:
        """Reject a legacy choice that combines incompatible schema alternatives."""
        raw = xtce_1_1.NumberToStringType(
            choice=[
                xtce_1_1.ValueEnumerationType(value=1, label="On"),
                xtce_1_1.NumberToStringType.NumberFormat(),
            ]
        )
        with pytest.raises(ValueError, match="cannot be combined"):
            xtce.ToString.from_xsdata(raw, XtceVersion.V1_1)

    @pytest.mark.parametrize(
        ("field", "value"),
        [
            ("name", "Display"),
            ("short_description", "A display"),
            ("long_description", "Detailed display"),
            ("aliases", [xtce.Alias(namespace="ground", alias="display")]),
            ("ancillary_data", [xtce.AncillaryData(name="source", value="test")]),
        ],
    )
    @pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
    @pytest.mark.parametrize("policy", tuple(DowngradePolicy))
    def test_legacy_metadata_policy(
        self,
        field: str,
        value: object,
        version: XtceVersion,
        policy: DowngradePolicy,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Report legacy metadata absent from newer ToString elements."""
        model = xtce.ToString.model_validate(
            {"number_format": _number_format(), field: value}
        )
        with caplog.at_level(logging.WARNING, logger="xtce_lib.xtce._base"):
            if policy is DowngradePolicy.STRICT:
                with pytest.raises(XtceDowngradeError, match=field):
                    model.to_xsdata(version, policy)
            else:
                assert model.to_xsdata(version, policy) == _raw_to_string(version)
        warnings = [
            record for record in caplog.records if record.levelno == logging.WARNING
        ]
        assert len(warnings) == (1 if policy is DowngradePolicy.WARN else 0)
        if warnings:
            assert field in warnings[0].message

    def test_v1_1_preserves_metadata(self) -> None:
        """Preserve the legacy number-to-string name and description."""
        raw = xtce_1_1.NumberToStringType(
            name="Display",
            short_description="Status labels",
            choice=[xtce_1_1.ValueEnumerationType(value=1, label="On")],
        )
        model = xtce.ToString.from_xsdata(raw, XtceVersion.V1_1)
        assert model.to_xsdata(XtceVersion.V1_1) == raw


@pytest.mark.parametrize("model_type", [xtce.BaseData, xtce.ArgumentBaseData])
@pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
def test_base_data_imports_absent_unit_set(
    model_type: type[xtce.BaseData] | type[xtce.ArgumentBaseData], version: XtceVersion
) -> None:
    """Import an absent optional unit set as an empty unit list."""
    module = VERSION_MODULES[version]
    raw_type = (
        module.ArgumentBaseDataType
        if model_type is xtce.ArgumentBaseData
        else module.BaseDataType
    )
    raw = raw_type(name="Data", unit_set=None)
    assert model_type.from_xsdata(raw, version) == model_type(
        name="Data", encoding_type=None
    )


@pytest.mark.parametrize("model_type", [xtce.BaseData, xtce.ArgumentBaseData])
@pytest.mark.parametrize("version", XtceTestVersions.ALL)
@pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
def test_base_data_units_and_base_type(
    model_type: type[xtce.BaseData] | type[xtce.ArgumentBaseData],
    version: XtceVersion,
    direction: str,
) -> None:
    """Preserve ordered units and a local base type."""
    module = VERSION_MODULES[version]
    raw_type = (
        module.ArgumentBaseDataType
        if model_type is xtce.ArgumentBaseData and version is not XtceVersion.V1_1
        else module.BaseDataType
    )
    unit_set_type = (
        module.BaseDataType.UnitSet
        if version is XtceVersion.V1_1
        else module.UnitSetType
    )
    model = model_type(
        name="Data",
        encoding_type=None,
        units=[xtce.Unit(symbol="V"), xtce.Unit(symbol="s", power=-1)],
        base_type=XtcePath("Parent"),
    )
    raw = raw_type(
        name="Data",
        unit_set=unit_set_type(
            unit=[
                module.UnitType(content=["V"]),
                module.UnitType(
                    content=["s"],
                    power=Decimal("-1") if version is XtceVersion.V1_1 else -1.0,
                ),
            ]
        ),
        base_type="Parent",
    )
    _check_conversion(model, raw, version, direction)


@pytest.mark.parametrize("model_type", [xtce.BaseData, xtce.ArgumentBaseData])
@pytest.mark.parametrize("version", XtceTestVersions.ALL)
@pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
def test_base_data_preserves_path(
    model_type: type[xtce.BaseData] | type[xtce.ArgumentBaseData],
    version: XtceVersion,
    direction: str,
) -> None:
    """Preserve a path-qualified base type allowed by each version's schema."""
    model = model_type(name="Data", encoding_type=None, base_type=XtcePath("/Sys/Base"))
    module = VERSION_MODULES[version]
    raw_type = (
        module.ArgumentBaseDataType
        if model_type is xtce.ArgumentBaseData and version is not XtceVersion.V1_1
        else module.BaseDataType
    )
    raw = raw_type(name="Data", unit_set=_unit_set(version), base_type="/Sys/Base")
    _check_conversion(model, raw, version, direction)


def _encoding_pair(
    version: XtceVersion, *, kind: str, argument: bool
) -> tuple[XtceBaseModel, object]:
    """Build matching encoding objects independently."""
    module = VERSION_MODULES[version]
    if kind == "integer":
        return xtce.IntegerDataEncoding(size_in_bits=8), module.IntegerDataEncodingType(
            size_in_bits=8
        )
    if kind == "float":
        byte_order = [3, 2, 1, 0]
        model = xtce.FloatDataEncoding(size_in_bits=32, byte_order=byte_order)
        if version is XtceVersion.V1_1:
            raw = module.FloatDataEncodingType(
                byte_order_list=module.ByteOrderType(
                    byte=[
                        module.ByteOrderType.Byte(byte_significance=i)
                        for i in byte_order
                    ]
                )
            )
        else:
            raw = module.FloatDataEncodingType(byte_order="3,2,1,0")
        return model, raw
    if kind == "string":
        model = (
            xtce.ArgumentStringDataEncoding(allocation_size=64)
            if argument
            else xtce.StringDataEncoding(allocation_size=64)
        )
        if version is XtceVersion.V1_1:
            raw = module.StringDataEncodingType(
                size_in_bits=module.StringDataEncodingType.SizeInBits(
                    choice=module.IntegerValueType(choice=64)
                )
            )
        else:
            raw_type = (
                module.ArgumentStringDataEncodingType
                if argument
                else module.StringDataEncodingType
            )
            raw = raw_type(
                choice=module.SizeInBitsType(
                    fixed=module.SizeInBitsType.Fixed(fixed_value=64)
                )
            )
        return model, raw
    model = (
        xtce.ArgumentBinaryDataEncoding(size_in_bits=32)
        if argument
        else xtce.BinaryDataEncoding(size_in_bits=32)
    )
    if argument and version is not XtceVersion.V1_1:
        raw = module.ArgumentBinaryDataEncodingType(
            size_in_bits=module.ArgumentIntegerValueType(choice=32)
        )
    else:
        raw = module.BinaryDataEncodingType(
            size_in_bits=module.IntegerValueType(choice=32)
        )
    return model, raw


@pytest.mark.parametrize("kind", ["integer", "float", "string", "binary"])
@pytest.mark.parametrize("argument", [False, True], ids=["parameter", "argument"])
@pytest.mark.parametrize("version", XtceTestVersions.ALL)
@pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
def test_base_data_encoding_choices(
    kind: str, argument: bool, version: XtceVersion, direction: str
) -> None:
    """Preserve each parameter and argument encoding variant."""
    model_type = xtce.ArgumentBaseData if argument else xtce.BaseData
    module = VERSION_MODULES[version]
    raw_type = (
        module.ArgumentBaseDataType
        if argument and version is not XtceVersion.V1_1
        else module.BaseDataType
    )
    encoding, raw_encoding = _encoding_pair(version, kind=kind, argument=argument)
    model = model_type.model_validate({"name": "Data", "encoding_type": encoding})
    raw = raw_type(name="Data", unit_set=_unit_set(version), choice=raw_encoding)
    _check_conversion(model, raw, version, direction)


@pytest.mark.parametrize("kind", ["string", "binary"])
def test_v1_1_argument_encoding_with_dynamic_size(kind: str) -> None:
    """Import legacy parameter-backed dynamic sizes as argument encoding models."""
    dynamic = xtce_1_1.IntegerValueType.DynamicValue(
        parameter_instance_ref=xtce_1_1.ParameterInstanceRefType(parameter_ref="Length")
    )
    size = xtce_1_1.IntegerValueType(choice=dynamic)
    if kind == "string":
        raw_encoding = xtce_1_1.StringDataEncodingType(
            size_in_bits=xtce_1_1.StringDataEncodingType.SizeInBits(choice=size)
        )
    else:
        raw_encoding = xtce_1_1.BinaryDataEncodingType(size_in_bits=size)
    raw = xtce_1_1.BaseDataType(
        name="Data", unit_set=xtce_1_1.BaseDataType.UnitSet(), choice=raw_encoding
    )
    model = xtce.ArgumentBaseData.from_xsdata(raw, XtceVersion.V1_1)
    expected_size = xtce.ArgumentDynamicValue(
        instance=xtce.ParameterInstanceRef(ref=XtcePath("Length"))
    )
    if kind == "string":
        assert isinstance(model.encoding_type, xtce.ArgumentStringDataEncoding)
        assert model.encoding_type.allocation_size == expected_size
    else:
        assert isinstance(model.encoding_type, xtce.ArgumentBinaryDataEncoding)
        assert model.encoding_type.size_in_bits == expected_size


_PRIMITIVE_TYPES = [
    xtce.IntegerData,
    xtce.ArgumentIntegerData,
    xtce.FloatData,
    xtce.ArgumentFloatData,
    xtce.StringData,
    xtce.ArgumentStringData,
    xtce.BinaryData,
    xtce.ArgumentBinaryData,
    xtce.BooleanData,
    xtce.ArgumentBooleanData,
    xtce.EnumeratedData,
    xtce.ArgumentEnumeratedData,
]


def _primitive_pair(
    model_type: type[XtceBaseModel], version: XtceVersion
) -> tuple[XtceBaseModel, object]:
    """Build matching primitive model and raw objects without conversion."""
    module = VERSION_MODULES[version]
    name = model_type.__name__
    argument = name.startswith("Argument")
    kind = name.removeprefix("Argument").removesuffix("Data")
    raw_name = f"{'' if version is XtceVersion.V1_1 else 'Argument' if argument else ''}{kind}DataType"
    raw_type = getattr(module, raw_name)
    model_fields: dict[str, object] = {"name": "Data", "encoding_type": None}
    raw_fields: dict[str, object] = {"name": "Data", "unit_set": _unit_set(version)}

    if kind in {"Integer", "Float"}:
        model_fields["to_string"] = xtce.ToString(number_format=_number_format())
        raw_fields["to_string"] = _raw_to_string(version)
        if kind == "Integer":
            model_fields.update(initial_value=6, size_in_bits=16, signed=False)
            raw_fields.update(initial_value=6, size_in_bits=16, signed=False)
        else:
            model_fields.update(initial_value=1.5, size_in_bits=64)
            raw_fields.update(
                initial_value=1.5,
                size_in_bits=(
                    module.FloatDataTypeSizeInBits(64)
                    if version is XtceVersion.V1_1
                    else module.FloatSizeInBitsType(64)
                ),
            )
        if not argument or version is XtceVersion.V1_1:
            if kind == "Integer":
                model_fields["valid_range"] = xtce.ValidIntegerRange(
                    min_inclusive=-3, max_inclusive=20, applies_to_calibrated=False
                )
                raw_range_type = (
                    module.IntegerRangeType
                    if version is XtceVersion.V1_1
                    else module.IntegerDataType.ValidRange
                )
                bounds = {"min_inclusive": -3, "max_inclusive": 20}
            else:
                model_fields["valid_range"] = xtce.ValidFloatRange(
                    min_inclusive=-1.5, max_inclusive=3.5, applies_to_calibrated=False
                )
                raw_range_type = (
                    module.FloatRangeType
                    if version is XtceVersion.V1_1
                    else module.FloatDataType.ValidRange
                )
                bounds = {"min_inclusive": -1.5, "max_inclusive": 3.5}
            if version is XtceVersion.V1_1:
                raw_fields["valid_range_applies_to_calibrated"] = False
            else:
                bounds["valid_range_applies_to_calibrated"] = False
            raw_fields["valid_range"] = raw_range_type(**bounds)
    elif kind == "String":
        model_fields.update(
            size_range_in_characters=xtce.IntegerRange(
                min_inclusive=2, max_inclusive=9
            ),
            initial_value="hello",
            restriction_pattern="[a-z]+",
            character_width=16,
        )
        raw_fields.update(
            size_range_in_characters=module.IntegerRangeType(
                min_inclusive=2, max_inclusive=9
            ),
            initial_value="hello",
            restriction_pattern="[a-z]+",
            character_width=(
                module.StringDataTypeCharacterWidth(16)
                if version is XtceVersion.V1_1
                else module.CharacterWidthType(16)
            ),
        )
    elif kind == "Binary":
        model_fields["initial_value"] = b"\xab\x12"
        raw_fields["initial_value"] = b"\xab\x12"
    elif kind == "Boolean":
        model_fields.update(
            initial_value="On", one_string_value="On", zero_string_value="Off"
        )
        raw_fields.update(
            initial_value="On", one_string_value="On", zero_string_value="Off"
        )
    elif kind == "Enumerated":
        model_fields.update(
            enumerations=[
                xtce.ValueEnumeration(value=1, label="Off"),
                xtce.ValueEnumeration(value=4, label="On"),
            ],
            initial_value="On",
        )
        enumeration_type = (
            module.EnumeratedDataType.EnumerationList
            if version is XtceVersion.V1_1
            else module.EnumerationListType
        )
        raw_fields.update(
            enumeration_list=enumeration_type(
                enumeration=[
                    module.ValueEnumerationType(value=1, label="Off"),
                    module.ValueEnumerationType(value=4, label="On"),
                ]
            ),
            initial_value="On",
        )
    return model_type.model_validate(model_fields), raw_type(**raw_fields)


@pytest.mark.parametrize("model_type", _PRIMITIVE_TYPES, ids=lambda c: c.__name__)
@pytest.mark.parametrize("version", XtceTestVersions.ALL)
@pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
def test_primitive_data_conversion(
    model_type: type[XtceBaseModel], version: XtceVersion, direction: str
) -> None:
    """Preserve the fields of each primitive data type."""
    model, raw = _primitive_pair(model_type, version)
    _check_conversion(model, raw, version, direction)


@pytest.mark.parametrize(
    "model_type",
    [
        xtce.IntegerData,
        xtce.ArgumentIntegerData,
        xtce.FloatData,
        xtce.ArgumentFloatData,
    ],
    ids=lambda model_type: model_type.__name__,
)
def test_legacy_numeric_data_preserves_to_string_entries(
    model_type: type[xtce.IntegerData]
    | type[xtce.ArgumentIntegerData]
    | type[xtce.FloatData]
    | type[xtce.ArgumentFloatData],
) -> None:
    """Preserve multiple legacy entries and their metadata within numeric types."""
    raw_to_string = xtce_1_1.NumberToStringType(
        name="Display",
        choice=[
            xtce_1_1.ValueEnumerationType(value=1, label="Off"),
            xtce_1_1.ValueEnumerationType(value=2, label="On"),
        ],
    )
    expected = xtce.ToString(
        name="Display",
        number_format=[
            xtce.ValueEnumeration(value=1, label="Off"),
            xtce.ValueEnumeration(value=2, label="On"),
        ],
    )
    raw_type = (
        xtce_1_1.FloatDataType
        if "Float" in model_type.__name__
        else xtce_1_1.IntegerDataType
    )
    raw = raw_type(
        name="Data", unit_set=xtce_1_1.BaseDataType.UnitSet(), to_string=raw_to_string
    )
    imported = model_type.from_xsdata(raw, XtceVersion.V1_1)
    assert imported.to_string == expected

    model = model_type.model_validate(
        {"name": "Data", "encoding_type": None, "to_string": expected}
    )
    assert model.to_xsdata(XtceVersion.V1_1).to_string == raw_to_string


@pytest.mark.parametrize("model_type", [xtce.IntegerData, xtce.ArgumentIntegerData])
@pytest.mark.parametrize("version", XtceTestVersions.ALL)
@pytest.mark.parametrize("size", [-1, 1, 32])
def test_integer_data_size_boundaries(
    model_type: type[xtce.IntegerData] | type[xtce.ArgumentIntegerData],
    version: XtceVersion,
    size: int,
) -> None:
    """Preserve supported integer size boundaries, including the runtime sentinel."""
    model = model_type(name="Data", encoding_type=None, size_in_bits=size)
    raw = model.to_xsdata(version)
    assert raw.size_in_bits == size
    assert model_type.from_xsdata(raw, version) == model


@pytest.mark.parametrize("model_type", [xtce.IntegerData, xtce.ArgumentIntegerData])
@pytest.mark.parametrize("size", [0, -2])
def test_integer_data_rejects_invalid_size(
    model_type: type[xtce.IntegerData] | type[xtce.ArgumentIntegerData], size: int
) -> None:
    """Reject zero and unsupported negative engineering sizes."""
    with pytest.raises(ValidationError):
        model_type(name="Data", encoding_type=None, size_in_bits=size)


@pytest.mark.parametrize("model_type", [xtce.FloatData, xtce.ArgumentFloatData])
@pytest.mark.parametrize("size", [32, 64, 128])
def test_float_data_size_boundaries(
    model_type: type[xtce.FloatData] | type[xtce.ArgumentFloatData], size: int
) -> None:
    """Accept each documented engineering float width."""
    assert (
        model_type.model_validate(
            {"name": "Data", "encoding_type": None, "size_in_bits": size}
        ).size_in_bits
        == size
    )


@pytest.mark.parametrize("model_type", [xtce.FloatData, xtce.ArgumentFloatData])
@pytest.mark.parametrize("size", [16, 33, 80])
def test_float_data_rejects_invalid_size(
    model_type: type[xtce.FloatData] | type[xtce.ArgumentFloatData], size: int
) -> None:
    """Reject unsupported engineering float widths."""
    with pytest.raises(ValidationError):
        model_type.model_validate(
            {"name": "Data", "encoding_type": None, "size_in_bits": size}
        )


@pytest.mark.parametrize(
    "model_type", [xtce.EnumeratedData, xtce.ArgumentEnumeratedData]
)
def test_enumerated_data_requires_entries(
    model_type: type[xtce.EnumeratedData] | type[xtce.ArgumentEnumeratedData],
) -> None:
    """Require at least one enumeration."""
    with pytest.raises(ValidationError) as error:
        model_type(name="Data", encoding_type=None, enumerations=[])
    assert error.value.errors()[0]["loc"] == ("enumerations",)


@pytest.mark.parametrize(
    "model_type", [xtce.ArgumentIntegerData, xtce.ArgumentFloatData]
)
@pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
@pytest.mark.parametrize("policy", tuple(DowngradePolicy))
def test_argument_numeric_range_downgrade(
    model_type: type[xtce.ArgumentIntegerData] | type[xtce.ArgumentFloatData],
    version: XtceVersion,
    policy: DowngradePolicy,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Apply the policy when a legacy argument valid range cannot be represented."""
    valid_range = (
        xtce.ValidIntegerRange(min_inclusive=1, max_inclusive=5)
        if model_type is xtce.ArgumentIntegerData
        else xtce.ValidFloatRange(min_inclusive=1.5, max_inclusive=5.5)
    )
    model = model_type.model_validate(
        {"name": "Data", "encoding_type": None, "valid_range": valid_range}
    )
    with caplog.at_level(logging.WARNING, logger="xtce_lib.xtce._base"):
        if policy is DowngradePolicy.STRICT:
            with pytest.raises(XtceDowngradeError, match="valid_range"):
                model.to_xsdata(version, policy)
        else:
            raw = model.to_xsdata(version, policy)
            assert raw.name == "Data"
            assert not hasattr(raw, "valid_range")
    warnings = [
        record for record in caplog.records if record.levelno == logging.WARNING
    ]
    assert len(warnings) == (1 if policy is DowngradePolicy.WARN else 0)
    if warnings:
        assert "valid_range" in warnings[0].message


@pytest.mark.parametrize("model_type", [xtce.IntegerData, xtce.ArgumentIntegerData])
@pytest.mark.parametrize("version", XtceTestVersions.ALL)
def test_integer_hex_initial_value_export(
    model_type: type[xtce.IntegerData] | type[xtce.ArgumentIntegerData],
    version: XtceVersion,
) -> None:
    """Export a hexadecimal integer with its numeric value intact."""
    model = model_type(name="Data", encoding_type=None, initial_value="0x2a")
    raw = model.to_xsdata(version)
    assert int(str(raw.initial_value), 0) == 42


@pytest.mark.parametrize("model_type", [xtce.StringData, xtce.ArgumentStringData])
@pytest.mark.parametrize("width", [8, 16, 32])
def test_string_character_width(
    model_type: type[xtce.StringData] | type[xtce.ArgumentStringData], width: int
) -> None:
    """Accept each character width defined by the schema."""
    assert (
        model_type.model_validate(
            {"name": "Text", "encoding_type": None, "character_width": width}
        ).character_width
        == width
    )


@pytest.mark.parametrize("model_type", [xtce.StringData, xtce.ArgumentStringData])
@pytest.mark.parametrize("width", [0, 7, 64])
def test_string_rejects_invalid_character_width(
    model_type: type[xtce.StringData] | type[xtce.ArgumentStringData], width: int
) -> None:
    """Reject character widths outside the supported enumeration."""
    with pytest.raises(ValidationError):
        model_type.model_validate(
            {"name": "Text", "encoding_type": None, "character_width": width}
        )


class _ArrayDataForTest(xtce.ArrayData):
    """Supply the legacy dimension count normally supplied by a concrete subtype."""

    def _to_v1_1_kwargs(self, policy: DowngradePolicy) -> dict[str, object]:
        return super()._to_v1_1_kwargs(policy, number_of_dimensions=1)


class TestArrayData:
    """Test `xtce.ArrayData`."""

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    @pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
    def test_conversion(self, version: XtceVersion, direction: str) -> None:
        """Preserve path-qualified element type references."""
        model = _ArrayDataForTest(name="Samples", array_type_ref=XtcePath("/Sys/Value"))
        raw_type = VERSION_MODULES[version].ArrayDataTypeType
        fields: dict[str, object] = {"name": "Samples", "array_type_ref": "/Sys/Value"}
        if version is XtceVersion.V1_1:
            fields["number_of_dimensions"] = 1
        raw = raw_type(**fields)
        _check_conversion(model, raw, version, direction)

    @pytest.mark.parametrize("version", (XtceVersion.V1_1, XtceVersion.V1_2))
    @pytest.mark.parametrize("policy", tuple(DowngradePolicy))
    def test_initial_value_downgrade(
        self,
        version: XtceVersion,
        policy: DowngradePolicy,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Report an initial value unsupported by older versions."""
        model = _ArrayDataForTest(
            name="Samples", array_type_ref=XtcePath("Value"), initial_value=[1, 2]
        )
        with caplog.at_level(logging.WARNING, logger="xtce_lib.xtce._base"):
            if policy is DowngradePolicy.STRICT:
                with pytest.raises(XtceDowngradeError, match="initial_value"):
                    model.to_xsdata(version, policy)
            else:
                raw = model.to_xsdata(version, policy)
                assert raw.array_type_ref == "Value"
                assert not hasattr(raw, "initial_value")
        warnings = [r for r in caplog.records if r.levelno == logging.WARNING]
        assert len(warnings) == (1 if policy is DowngradePolicy.WARN else 0)
        if warnings:
            assert "initial_value" in warnings[0].message

    def test_imports_json_numbers(self) -> None:
        """Import the schema's numeric JSON array example."""
        raw = xtce_1_3.ArrayDataTypeType(
            name="Samples", array_type_ref="Value", initial_value="[1, 2, 3]"
        )
        assert _ArrayDataForTest.from_xsdata(raw, XtceVersion.V1_3).initial_value == [
            1,
            2,
            3,
        ]

    def test_imports_json_string_without_coercing_it(self) -> None:
        """Preserve a quoted numeric string as a string."""
        raw = xtce_1_3.ArrayDataTypeType(
            name="Samples", array_type_ref="Value", initial_value='["123"]'
        )
        model = _ArrayDataForTest.from_xsdata(raw, XtceVersion.V1_3)
        assert model.initial_value == ["123"]

    def test_imports_multidimensional_initial_value(self) -> None:
        """Import multidimensional arrays allowed by XTCE 1.3."""
        raw = xtce_1_3.ArrayDataTypeType(
            name="Samples", array_type_ref="Value", initial_value="[[1, 2], [3, 4]]"
        )
        model = _ArrayDataForTest.from_xsdata(raw, XtceVersion.V1_3)
        assert model.initial_value == [[1, 2], [3, 4]]

    @pytest.mark.parametrize("value", ["null", "{}", "1"])
    def test_rejects_non_array_json(self, value: str) -> None:
        """Reject JSON values that are not arrays."""
        raw = xtce_1_3.ArrayDataTypeType(
            name="Samples", array_type_ref="Value", initial_value=value
        )
        with pytest.raises(ValueError, match="JSON array"):
            _ArrayDataForTest.from_xsdata(raw, XtceVersion.V1_3)

    def test_exports_numeric_json(self) -> None:
        """Export numeric elements as JSON numbers, not quoted strings."""
        model = _ArrayDataForTest(
            name="Samples", array_type_ref=XtcePath("Value"), initial_value=[2, 3.5]
        )
        raw = model.to_xsdata(XtceVersion.V1_3)
        assert raw.initial_value is not None
        assert json.loads(raw.initial_value) == [2, 3.5]


def _raw_member(version: XtceVersion, name: str, type_ref: str) -> object:
    """Build the appropriate version's aggregate member."""
    module = VERSION_MODULES[version]
    raw_type = (
        module.AggregateDataType.MemberList.Member
        if version is XtceVersion.V1_1
        else module.MemberType
    )
    return raw_type(name=name, type_ref=type_ref)


class TestMember:
    """Test `xtce.Member`."""

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    @pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
    def test_conversion(self, version: XtceVersion, direction: str) -> None:
        """Preserve a path-qualified member type reference."""
        model = xtce.Member(name="voltage", type_ref=XtcePath("/Sys/Voltage"))
        raw = _raw_member(version, "voltage", "/Sys/Voltage")
        _check_conversion(model, raw, version, direction)

    @pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
    @pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
    def test_initial_value_and_metadata(
        self, version: XtceVersion, direction: str
    ) -> None:
        """Preserve member metadata and its initial value."""
        model = xtce.Member(
            name="voltage",
            type_ref=XtcePath("Voltage"),
            initial_value=1.5,
            short_description="Supply",
        )
        raw = VERSION_MODULES[version].MemberType(
            name="voltage",
            type_ref="Voltage",
            initial_value="1.5",
            short_description="Supply",
        )
        _check_conversion(model, raw, version, direction)

    @pytest.mark.parametrize(
        ("field", "value"),
        [
            ("initial_value", 1.5),
            ("short_description", "Supply"),
            ("long_description", "Supply voltage"),
            ("aliases", [xtce.Alias(namespace="ground", alias="supply")]),
            ("ancillary_data", [xtce.AncillaryData(name="source", value="test")]),
        ],
    )
    @pytest.mark.parametrize("policy", tuple(DowngradePolicy))
    def test_v1_1_metadata_downgrade(
        self,
        field: str,
        value: object,
        policy: DowngradePolicy,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Report member fields absent from XTCE 1.1."""
        model = xtce.Member.model_validate(
            {"name": "voltage", "type_ref": "Voltage", field: value}
        )
        with caplog.at_level(logging.WARNING, logger="xtce_lib.xtce._base"):
            if policy is DowngradePolicy.STRICT:
                with pytest.raises(XtceDowngradeError, match=field):
                    model.to_xsdata(XtceVersion.V1_1, policy)
            else:
                assert model.to_xsdata(XtceVersion.V1_1, policy) == _raw_member(
                    XtceVersion.V1_1, "voltage", "Voltage"
                )
        warnings = [r for r in caplog.records if r.levelno == logging.WARNING]
        assert len(warnings) == (1 if policy is DowngradePolicy.WARN else 0)
        if warnings:
            assert field in warnings[0].message


class TestAggregateData:
    """Test `xtce.AggregateData`."""

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    @pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
    def test_ordered_members(self, version: XtceVersion, direction: str) -> None:
        """Preserve member order and type references."""
        model = xtce.AggregateData(
            name="Status",
            members=[
                xtce.Member(name="voltage", type_ref=XtcePath("Voltage")),
                xtce.Member(name="count", type_ref=XtcePath("Count")),
            ],
        )
        module = VERSION_MODULES[version]
        list_type = (
            module.AggregateDataType.MemberList
            if version is XtceVersion.V1_1
            else module.MemberListType
        )
        raw = module.AggregateDataType(
            name="Status",
            member_list=list_type(
                member=[
                    _raw_member(version, "voltage", "Voltage"),
                    _raw_member(version, "count", "Count"),
                ]
            ),
        )
        _check_conversion(model, raw, version, direction)

    def test_requires_members(self) -> None:
        """Require at least one member."""
        with pytest.raises(ValidationError) as error:
            xtce.AggregateData(name="Status", members=[])
        assert error.value.errors()[0]["loc"] == ("members",)

    @pytest.mark.parametrize("version", (XtceVersion.V1_1, XtceVersion.V1_2))
    @pytest.mark.parametrize("policy", tuple(DowngradePolicy))
    def test_initial_value_downgrade(
        self,
        version: XtceVersion,
        policy: DowngradePolicy,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Report aggregate initial values unsupported by older versions."""
        model = xtce.AggregateData(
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

    def test_imports_recursive_initial_value(self) -> None:
        """Import nested aggregate values permitted by XTCE 1.3."""
        raw = xtce_1_3.AggregateDataType(
            name="Status",
            member_list=xtce_1_3.MemberListType(
                member=[xtce_1_3.MemberType(name="inner", type_ref="Inner")]
            ),
            initial_value='{"inner": {"count": 2}}',
        )
        model = xtce.AggregateData.from_xsdata(raw, XtceVersion.V1_3)
        assert model.initial_value == {"inner": {"count": 2}}

    def test_imports_json_member_values(self) -> None:
        """Import the schema's numeric and string JSON member examples."""
        raw = xtce_1_3.AggregateDataType(
            name="Status",
            member_list=xtce_1_3.MemberListType(
                member=[
                    xtce_1_3.MemberType(name="count", type_ref="Count"),
                    xtce_1_3.MemberType(name="label", type_ref="Label"),
                ]
            ),
            initial_value='{"count": 2, "label": "foo"}',
        )
        model = xtce.AggregateData.from_xsdata(raw, XtceVersion.V1_3)
        assert model.initial_value == {"count": 2, "label": "foo"}

    @pytest.mark.parametrize("value", ["null", "[]", "1"])
    def test_rejects_non_object_json(self, value: str) -> None:
        """Reject JSON values that are not objects."""
        raw = xtce_1_3.AggregateDataType(
            name="Status",
            member_list=xtce_1_3.MemberListType(
                member=[xtce_1_3.MemberType(name="count", type_ref="Count")]
            ),
            initial_value=value,
        )
        with pytest.raises(ValueError, match="JSON object"):
            xtce.AggregateData.from_xsdata(raw, XtceVersion.V1_3)

    def test_exports_numeric_json(self) -> None:
        """Export numeric member values as JSON numbers."""
        model = xtce.AggregateData(
            name="Status",
            members=[xtce.Member(name="count", type_ref=XtcePath("Count"))],
            initial_value={"count": 2},
        )
        raw = model.to_xsdata(XtceVersion.V1_3)
        assert raw.initial_value is not None
        assert json.loads(raw.initial_value) == {"count": 2}

    def test_exports_non_native_values_as_json_strings(self) -> None:
        """Encode bytes and time values as strings without changing JSON strings."""
        model = xtce.AggregateData(
            name="Status",
            members=[xtce.Member(name="inner", type_ref=XtcePath("Inner"))],
            initial_value={
                "inner": {
                    "data": b"\x12\xab",
                    "time": datetime.datetime(2024, 1, 2, 3, 4, 5),
                    "duration": datetime.timedelta(seconds=5),
                    "text": "123",
                }
            },
        )
        raw = model.to_xsdata(XtceVersion.V1_3)
        assert raw.initial_value is not None
        assert json.loads(raw.initial_value) == {
            "inner": {
                "data": "12ab",
                "time": "2024-01-02T03:04:05",
                "duration": "PT5S",
                "text": "123",
            }
        }
        assert xtce.AggregateData.from_xsdata(raw, XtceVersion.V1_3).initial_value == (
            json.loads(raw.initial_value)
        )


_TIME_TYPES = [
    xtce.BaseTimeData,
    xtce.ArgumentBaseTimeData,
    xtce.RelativeTimeData,
    xtce.ArgumentRelativeTimeData,
    xtce.AbsoluteTimeData,
    xtce.ArgumentAbsoluteTimeData,
]


def _time_pair(
    model_type: type[XtceBaseModel], version: XtceVersion
) -> tuple[XtceBaseModel, object]:
    """Build matching time models and raw nested objects independently."""
    module = VERSION_MODULES[version]
    name = model_type.__name__
    raw_name = name.removeprefix("Argument") if version is XtceVersion.V1_1 else name
    raw_type = getattr(module, raw_name + "Type")
    raw_encoding_type = (
        module.BaseTimeDataType.Encoding
        if version is XtceVersion.V1_1
        else module.EncodingType
    )
    raw_epoch = (
        module.EpochTypeValue.TAI
        if version is XtceVersion.V1_1
        else module.EpochTimeEnumsType.TAI
    )
    model_fields: dict[str, object] = {
        "name": "Time",
        "encoding": xtce.TimeEncoding(
            encoding_type=xtce.IntegerDataEncoding(size_in_bits=8),
            scale=2.5,
            offset=-1.0,
        ),
        "reference_time": xtce.ReferenceTime(epoch=xtce.EpochTime.TAI),
    }
    raw_fields: dict[str, object] = {
        "name": "Time",
        "encoding": raw_encoding_type(
            choice=module.IntegerDataEncodingType(size_in_bits=8),
            scale=2.5,
            offset=-1.0,
        ),
        "reference_time": module.ReferenceTimeType(choice=raw_epoch),
    }
    if "Relative" in name:
        model_fields["initial_value"] = datetime.timedelta(days=1, seconds=5)
        raw_fields["initial_value"] = XmlDuration("P1DT5S")
    elif "Absolute" in name:
        model_fields["initial_value"] = datetime.datetime(2024, 1, 2, 3, 4, 5)
        raw_fields["initial_value"] = XmlDateTime(2024, 1, 2, 3, 4, 5)
    if version is not XtceVersion.V1_1:
        model_fields["base_type"] = XtcePath("/Sys/Base")
        raw_fields["base_type"] = "/Sys/Base"
    return model_type.model_validate(model_fields), raw_type(**raw_fields)


@pytest.mark.parametrize("model_type", _TIME_TYPES, ids=lambda c: c.__name__)
@pytest.mark.parametrize("version", XtceTestVersions.ALL)
@pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
def test_time_data_conversion(
    model_type: type[XtceBaseModel], version: XtceVersion, direction: str
) -> None:
    """Preserve encoding, reference, initial value, and supported base type."""
    model, raw = _time_pair(model_type, version)
    _check_conversion(model, raw, version, direction)


@pytest.mark.parametrize("model_type", _TIME_TYPES, ids=lambda c: c.__name__)
def test_time_data_requires_encoding(model_type: type[XtceBaseModel]) -> None:
    """Require the documented encoding when constructing a time data type."""
    with pytest.raises(ValidationError) as error:
        model_type.model_validate({"name": "Time"})
    assert error.value.errors()[0]["loc"] == ("encoding",)


@pytest.mark.parametrize("model_type", [xtce.BaseTimeData, xtce.ArgumentBaseTimeData])
@pytest.mark.parametrize("policy", tuple(DowngradePolicy))
def test_time_base_type_v1_1_downgrade(
    model_type: type[xtce.BaseTimeData] | type[xtce.ArgumentBaseTimeData],
    policy: DowngradePolicy,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Apply the downgrade policy for a legacy time base type."""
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
            assert raw.name == "Time"
            assert raw.encoding is not None
            assert not hasattr(raw, "base_type")
    warnings = [r for r in caplog.records if r.levelno == logging.WARNING]
    assert len(warnings) == (1 if policy is DowngradePolicy.WARN else 0)
    if warnings:
        assert "base_type" in warnings[0].message
