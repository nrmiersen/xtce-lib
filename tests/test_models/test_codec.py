"""Tests for the `xtce_lib.xtce.codec` module."""

import logging
import xml.etree.ElementTree as ET
from collections.abc import Callable

import pytest
from _versioned_model_tests import VersionedModelTestMixin
from constants import VERSION_MODULES, XtceTestVersions
from pydantic import ValidationError
from xsdata.formats.dataclass.parsers import XmlParser
from xsdata.formats.dataclass.serializers import XmlSerializer

from xtce_lib import (
    DowngradePolicy,
    XtceDowngradeError,
    XtcePath,
    XtceUnsupportedError,
    XtceVersion,
    xtce,
)
from xtce_lib.generated import xtce_1_1, xtce_1_2, xtce_1_3
from xtce_lib.xtce import codec


def _parameter_ref() -> xtce.ParameterInstanceRef:
    """Build a non-default parameter reference."""
    return xtce.ParameterInstanceRef(
        ref=XtcePath("/System/Length"), instance=-2, use_calibrated_value=False
    )


def _raw_parameter_ref(version: XtceVersion) -> object:
    """Build the corresponding raw parameter reference."""
    return VERSION_MODULES[version].ParameterInstanceRefType(
        parameter_ref="/System/Length", instance=-2, use_calibrated_value=False
    )


def _dynamic() -> xtce.DynamicValue:
    """Build a dynamic value with a linear adjustment."""
    return xtce.DynamicValue(
        instance=_parameter_ref(),
        linear_adjustment=xtce.LinearAdjustment(slope=2, intercept=-3),
    )


def _raw_dynamic(version: XtceVersion, *, argument: bool = False) -> object:
    """Build a version-specific parameter-backed dynamic value."""
    module = VERSION_MODULES[version]
    if version is XtceVersion.V1_1:
        return xtce_1_1.IntegerValueType.DynamicValue(
            parameter_instance_ref=xtce_1_1.ParameterInstanceRefType(
                parameter_ref="/System/Length", instance=-2, use_calibrated_value=False
            ),
            linear_adjustment=xtce_1_1.IntegerValueType.DynamicValue.LinearAdjustment(
                slope=2, intercept=-3
            ),
        )
    adjustment = module.LinearAdjustmentType(slope=2, intercept=-3)
    if argument:
        return module.ArgumentDynamicValueType(
            choice=_raw_parameter_ref(version), linear_adjustment=adjustment
        )
    return module.DynamicValueType(
        parameter_instance_ref=_raw_parameter_ref(version), linear_adjustment=adjustment
    )


def _argument_dynamic() -> xtce.ArgumentDynamicValue:
    """Build a parameter-backed argument dynamic value."""
    return xtce.ArgumentDynamicValue(
        instance=_parameter_ref(),
        linear_adjustment=xtce.LinearAdjustment(slope=2, intercept=-3),
    )


def _leading_raw(version: XtceVersion) -> object:
    """Build a raw eight-bit leading size."""
    if version is XtceVersion.V1_1:
        return xtce_1_1.StringDataEncodingType.SizeInBits.LeadingSize(
            size_in_bits_of_size_tag=8
        )
    return VERSION_MODULES[version].LeadingSizeType(size_in_bits_of_size_tag=8)


def _raw_byte_order(version: XtceVersion, order: list[int]) -> dict[str, object]:
    """Build the raw representation of an explicit byte order."""
    if version is XtceVersion.V1_1:
        return {
            "byte_order_list": xtce_1_1.ByteOrderType(
                byte=[
                    xtce_1_1.ByteOrderType.Byte(byte_significance=value)
                    for value in order
                ]
            )
        }
    return {"byte_order": ",".join(str(value) for value in order)}


def _raw_integer(version: XtceVersion) -> object:
    """Build a raw integer encoding with non-default fields."""
    module = VERSION_MODULES[version]
    encoding_type = (
        module.IntegerDataEncodingTypeEncoding
        if version is XtceVersion.V1_1
        else module.IntegerEncodingType
    )
    bit_type = (
        module.DataEncodingTypeBitOrder
        if version is XtceVersion.V1_1
        else module.BitOrderType
    )
    return module.IntegerDataEncodingType(
        size_in_bits=16,
        encoding=encoding_type(
            "twosCompliment" if version is XtceVersion.V1_1 else "twosComplement"
        ),
        bit_order=bit_type("leastSignificantBitFirst"),
        **_raw_byte_order(version, [0, 1]),
    )


def _integer() -> xtce.IntegerDataEncoding:
    """Build the corresponding integer encoding."""
    return xtce.IntegerDataEncoding(
        size_in_bits=16,
        encoding=xtce.IntegerEncoding.TWOS_COMPLEMENT,
        bit_order=xtce.BitOrder.LEAST_SIGNIFICANT_BIT_FIRST,
        byte_order=[0, 1],
    )


def _raw_float(version: XtceVersion) -> object:
    """Build a raw float encoding with an explicit byte order."""
    module = VERSION_MODULES[version]
    size_type = (
        module.FloatDataEncodingTypeSizeInBits
        if version is XtceVersion.V1_1
        else module.FloatEncodingSizeInBitsType
    )
    return module.FloatDataEncodingType(
        size_in_bits=size_type(64), **_raw_byte_order(version, [7, 6, 5, 4, 3, 2, 1, 0])
    )


def _float() -> xtce.FloatDataEncoding:
    """Build the corresponding float encoding."""
    return xtce.FloatDataEncoding(size_in_bits=64, byte_order=[7, 6, 5, 4, 3, 2, 1, 0])


def _raw_fixed_string(version: XtceVersion, *, argument: bool = False) -> object:
    """Build a raw fixed-size string encoding."""
    module = VERSION_MODULES[version]
    if version is XtceVersion.V1_1:
        return xtce_1_1.StringDataEncodingType(
            size_in_bits=xtce_1_1.StringDataEncodingType.SizeInBits(
                choice=xtce_1_1.IntegerValueType(choice=64)
            )
        )
    raw_type = (
        module.ArgumentStringDataEncodingType
        if argument
        else module.StringDataEncodingType
    )
    return raw_type(
        choice=module.SizeInBitsType(fixed=module.SizeInBitsType.Fixed(fixed_value=64))
    )


def _raw_binary(version: XtceVersion, *, argument: bool = False) -> object:
    """Build a raw binary encoding with two distinct transform algorithms."""
    module = VERSION_MODULES[version]
    raw_type = (
        module.ArgumentBinaryDataEncodingType
        if argument and version is not XtceVersion.V1_1
        else module.BinaryDataEncodingType
    )
    value_type = (
        module.ArgumentIntegerValueType
        if argument and version is not XtceVersion.V1_1
        else module.IntegerValueType
    )
    algorithm_type = (
        module.ArgumentInputAlgorithmType
        if argument and version is not XtceVersion.V1_1
        else module.InputAlgorithmType
    )
    return raw_type(
        size_in_bits=value_type(choice=32),
        from_binary_transform_algorithm=algorithm_type(name="Decode"),
        to_binary_transform_algorithm=algorithm_type(name="Encode"),
    )


def _warnings(caplog: pytest.LogCaptureFixture) -> list[str]:
    """Return downgrade warnings."""
    return [
        record.getMessage()
        for record in caplog.records
        if record.levelno == logging.WARNING
        and record.name.startswith("xtce_lib.xtce.")
    ]


class TestDynamicValue(VersionedModelTestMixin[xtce.DynamicValue]):
    """Test `xtce.DynamicValue`."""

    def _make_model(self) -> xtce.DynamicValue:
        """Build a parameter-backed value."""
        return _dynamic()

    def _make_raw_model(self, version: XtceVersion) -> object:
        """Build the corresponding raw value."""
        return _raw_dynamic(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import a reference and adjustment."""
        self._assert_from_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export a reference and adjustment."""
        self._assert_to_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_round_trip_without_adjustment(self, version: XtceVersion) -> None:
        """Preserve an absent adjustment."""
        model = xtce.DynamicValue(instance=_parameter_ref())
        assert xtce.DynamicValue.from_xsdata(model.to_xsdata(version), version) == model

    def test_requires_instance(self) -> None:
        """Require a parameter reference."""
        with pytest.raises(ValidationError) as error:
            xtce.DynamicValue()  # type: ignore[reportCallIssue]
        assert error.value.errors()[0]["loc"] == ("instance",)

    def test_v1_1_serializes_integer_adjustment(self) -> None:
        """Serialize XTCE 1.1 integer adjustments with integer lexical values."""
        raw = self._make_model().to_xsdata(XtceVersion.V1_1)
        document = XmlSerializer().render(raw)  # type: ignore[reportUnknownMemberType]
        root = ET.fromstring(document)
        adjustment = root.find("{http://www.omg.org/space/xtce}LinearAdjustment")
        assert adjustment is not None
        assert adjustment.attrib == {"slope": "2", "intercept": "-3"}

    @pytest.mark.parametrize("policy", tuple(DowngradePolicy))
    @pytest.mark.parametrize(("slope", "intercept"), [(1.5, 0), (1, -2.5)])
    def test_v1_1_rejects_fractional_adjustment(
        self, slope: float, intercept: float, policy: DowngradePolicy
    ) -> None:
        """Reject fractional adjustments where XTCE 1.1 requires integers."""
        model = xtce.DynamicValue(
            instance=_parameter_ref(),
            linear_adjustment=xtce.LinearAdjustment(slope=slope, intercept=intercept),
        )
        with pytest.raises(ValueError, match="slope|intercept"):
            model.to_xsdata(XtceVersion.V1_1, policy)


class TestArgumentDynamicValue(VersionedModelTestMixin[xtce.ArgumentDynamicValue]):
    """Test `xtce.ArgumentDynamicValue`."""

    def _make_model(self) -> xtce.ArgumentDynamicValue:
        """Build a parameter-backed argument value."""
        return _argument_dynamic()

    def _make_raw_model(self, version: XtceVersion) -> object:
        """Build the corresponding raw value."""
        return _raw_dynamic(version, argument=True)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import a parameter reference and adjustment."""
        self._assert_from_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export a parameter reference and adjustment."""
        self._assert_to_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
    def test_argument_reference_conversion(self, version: XtceVersion) -> None:
        """Preserve an argument-backed dynamic value."""
        module = VERSION_MODULES[version]
        model = xtce.ArgumentDynamicValue(
            instance=xtce.ArgumentInstanceRef(ref="Length", use_calibrated_value=False)
        )
        raw = module.ArgumentDynamicValueType(
            choice=module.ArgumentInstanceRefType(
                argument_ref="Length", use_calibrated_value=False
            )
        )
        assert xtce.ArgumentDynamicValue.from_xsdata(raw, version) == model
        assert model.to_xsdata(version) == raw
        assert (
            xtce.ArgumentDynamicValue.from_xsdata(model.to_xsdata(version), version)
            == model
        )

    @pytest.mark.parametrize("policy", tuple(DowngradePolicy))
    def test_v1_1_rejects_argument_reference(self, policy: DowngradePolicy) -> None:
        """Reject an argument reference with no XTCE 1.1 representation."""
        model = xtce.ArgumentDynamicValue(
            instance=xtce.ArgumentInstanceRef(ref="Length")
        )
        error = XtceDowngradeError if policy is DowngradePolicy.STRICT else TypeError
        with pytest.raises(error, match="instance"):
            model.to_xsdata(XtceVersion.V1_1, policy)


class TestLeadingSize(VersionedModelTestMixin[xtce.LeadingSize]):
    """Test `xtce.LeadingSize`."""

    def _make_model(self) -> xtce.LeadingSize:
        """Build a leading size."""
        return xtce.LeadingSize(size_in_bits=8)

    def _make_raw_model(self, version: XtceVersion) -> object:
        """Build the corresponding raw leading size."""
        return _leading_raw(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import the size tag width."""
        self._assert_from_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export the size tag width."""
        self._assert_to_xsdata(version)

    def test_default_and_boundary(self) -> None:
        """Default to sixteen bits and accept a one-bit tag."""
        assert xtce.LeadingSize().size_in_bits == 16
        assert xtce.LeadingSize(size_in_bits=1).size_in_bits == 1

    @pytest.mark.parametrize("size", [0, -1])
    def test_rejects_non_positive_size(self, size: int) -> None:
        """Reject non-positive size tag widths."""
        with pytest.raises(ValidationError) as error:
            xtce.LeadingSize(size_in_bits=size)
        assert error.value.errors()[0]["loc"] == ("size_in_bits",)


class TestIntegerDataEncoding(VersionedModelTestMixin[xtce.IntegerDataEncoding]):
    """Test `xtce.IntegerDataEncoding` and shared encoding fields."""

    def _make_model(self) -> xtce.IntegerDataEncoding:
        """Build a non-default integer encoding."""
        return _integer()

    def _make_raw_model(self, version: XtceVersion) -> object:
        """Build the corresponding raw encoding."""
        return _raw_integer(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import encoding and byte-order fields."""
        self._assert_from_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export encoding and byte-order fields."""
        self._assert_to_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_round_trip(self, version: XtceVersion) -> None:
        """Preserve the integer encoding."""
        model = self._make_model()
        assert (
            xtce.IntegerDataEncoding.from_xsdata(model.to_xsdata(version), version)
            == model
        )

    @pytest.mark.parametrize("size", [0, -2])
    def test_rejects_invalid_size(self, size: int) -> None:
        """Reject sizes other than positive values or the external-size sentinel."""
        with pytest.raises(ValidationError):
            xtce.IntegerDataEncoding(size_in_bits=size)

    @pytest.mark.parametrize("size", [-1, 1, 8])
    def test_accepts_size_boundaries(self, size: int) -> None:
        """Accept positive sizes and the external-size sentinel."""
        assert xtce.IntegerDataEncoding(size_in_bits=size).size_in_bits == size

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    @pytest.mark.parametrize("size", [0, -2])
    def test_rejects_invalid_raw_size(self, version: XtceVersion, size: int) -> None:
        """Reject raw sizes other than positive values or the runtime-size sentinel."""
        raw = VERSION_MODULES[version].IntegerDataEncodingType(size_in_bits=size)
        with pytest.raises(ValueError, match="size_in_bits"):
            xtce.IntegerDataEncoding.from_xsdata(raw, version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    @pytest.mark.parametrize("policy", tuple(DowngradePolicy))
    def test_runtime_size_conversion(
        self, version: XtceVersion, policy: DowngradePolicy
    ) -> None:
        """Import and export the runtime-size sentinel without changing it."""
        model = xtce.IntegerDataEncoding(size_in_bits=-1)
        raw = VERSION_MODULES[version].IntegerDataEncodingType(size_in_bits=-1)
        assert xtce.IntegerDataEncoding.from_xsdata(raw, version) == model
        assert model.to_xsdata(version, policy) == raw

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_runtime_size_xml_round_trip(self, version: XtceVersion) -> None:
        """Preserve the runtime-size sentinel through XML serialization and parsing."""
        model = xtce.IntegerDataEncoding(size_in_bits=-1)
        document = XmlSerializer().render(model.to_xsdata(version))  # type: ignore[reportUnknownMemberType]
        assert 'sizeInBits="-1"' in document
        parser = XmlParser()
        if version is XtceVersion.V1_1:
            raw = parser.from_string(document, xtce_1_1.IntegerDataEncodingType)
        elif version is XtceVersion.V1_2:
            raw = parser.from_string(document, xtce_1_2.IntegerDataEncodingType)
        else:
            raw = parser.from_string(document, xtce_1_3.IntegerDataEncodingType)
        assert xtce.IntegerDataEncoding.from_xsdata(raw, version) == model

    @pytest.mark.parametrize("policy", tuple(DowngradePolicy))
    def test_v1_1_runtime_size_little_endian_policy(
        self, policy: DowngradePolicy, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Apply the downgrade policy when runtime size prevents expanding byte order."""
        model = xtce.IntegerDataEncoding(size_in_bits=-1, byte_order=xtce.Endian.LITTLE)
        if policy is DowngradePolicy.STRICT:
            with pytest.raises(XtceDowngradeError, match="byte_order"):
                model.to_xsdata(XtceVersion.V1_1, policy)
            return
        with caplog.at_level(logging.WARNING):
            raw = model.to_xsdata(XtceVersion.V1_1, policy)
        assert raw.size_in_bits == -1
        assert raw.byte_order_list is None
        warnings = _warnings(caplog)
        assert len(warnings) == (1 if policy is DowngradePolicy.WARN else 0)
        if warnings:
            assert "byte_order" in warnings[0]

    def test_v1_1_runtime_size_explicit_byte_order(self) -> None:
        """Preserve an explicit byte order when the integer size is determined later."""
        model = xtce.IntegerDataEncoding(size_in_bits=-1, byte_order=[0, 1])
        raw = xtce_1_1.IntegerDataEncodingType(
            size_in_bits=-1,
            byte_order_list=xtce_1_1.ByteOrderType(
                byte=[
                    xtce_1_1.ByteOrderType.Byte(byte_significance=0),
                    xtce_1_1.ByteOrderType.Byte(byte_significance=1),
                ]
            ),
        )
        assert xtce.IntegerDataEncoding.from_xsdata(raw, XtceVersion.V1_1) == model
        assert model.to_xsdata(XtceVersion.V1_1) == raw

    def test_rejects_negative_threshold(self) -> None:
        """Reject negative change thresholds."""
        with pytest.raises(ValidationError) as error:
            xtce.IntegerDataEncoding(change_threshold=-1)
        assert error.value.errors()[0]["loc"] == ("change_threshold",)

    @pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
    def test_change_threshold(self, version: XtceVersion) -> None:
        """Preserve a non-default change threshold."""
        model = xtce.IntegerDataEncoding(size_in_bits=16, change_threshold=5)
        raw = VERSION_MODULES[version].IntegerDataEncodingType(
            size_in_bits=16, change_threshold=5
        )
        assert xtce.IntegerDataEncoding.from_xsdata(raw, version) == model
        assert model.to_xsdata(version) == raw

    @pytest.mark.parametrize(
        "order, expected",
        [(xtce.Endian.BIG, [3, 2, 1, 0]), (xtce.Endian.LITTLE, [0, 1, 2, 3])],
    )
    def test_v1_1_expands_endian(self, order: xtce.Endian, expected: list[int]) -> None:
        """Expand endian byte order to explicit byte significances."""
        model = xtce.IntegerDataEncoding(size_in_bits=32, byte_order=order)
        raw = model.to_xsdata(XtceVersion.V1_1)
        assert (
            raw.byte_order_list
            == _raw_byte_order(XtceVersion.V1_1, expected)["byte_order_list"]
        )

    @pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
    @pytest.mark.parametrize("order", [xtce.Endian.BIG, xtce.Endian.LITTLE])
    def test_endian_round_trip(self, version: XtceVersion, order: xtce.Endian) -> None:
        """Preserve endian shortcuts in newer versions."""
        model = xtce.IntegerDataEncoding(size_in_bits=32, byte_order=order)
        assert (
            xtce.IntegerDataEncoding.from_xsdata(model.to_xsdata(version), version)
            == model
        )


class TestFloatDataEncoding(VersionedModelTestMixin[xtce.FloatDataEncoding]):
    """Test `xtce.FloatDataEncoding`."""

    def _make_model(self) -> xtce.FloatDataEncoding:
        """Build a float encoding."""
        return _float()

    def _make_raw_model(self, version: XtceVersion) -> object:
        """Build the corresponding raw encoding."""
        return _raw_float(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import a float encoding."""
        self._assert_from_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export a float encoding."""
        self._assert_to_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_round_trip(self, version: XtceVersion) -> None:
        """Preserve float encoding fields."""
        model = self._make_model()
        assert (
            xtce.FloatDataEncoding.from_xsdata(model.to_xsdata(version), version)
            == model
        )

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_xml_round_trip(self, version: XtceVersion) -> None:
        """Preserve float size through XML serialization and parsing."""
        model = self._make_model()
        document = XmlSerializer().render(model.to_xsdata(version))  # type: ignore[reportUnknownMemberType]
        parser = XmlParser()
        if version is XtceVersion.V1_1:
            raw = parser.from_string(document, xtce_1_1.FloatDataEncodingType)
        elif version is XtceVersion.V1_2:
            raw = parser.from_string(document, xtce_1_2.FloatDataEncodingType)
        else:
            raw = parser.from_string(document, xtce_1_3.FloatDataEncodingType)
        assert xtce.FloatDataEncoding.from_xsdata(raw, version) == model

    @pytest.mark.parametrize("size", [16, 32, 40, 48, 64, 80, 128])
    def test_accepts_supported_sizes(self, size: int) -> None:
        """Accept documented float widths."""
        assert (
            xtce.FloatDataEncoding.model_validate({"size_in_bits": size}).size_in_bits
            == size
        )

    @pytest.mark.parametrize("size", [0, 8, 33, 129])
    def test_rejects_unsupported_sizes(self, size: int) -> None:
        """Reject unsupported float widths."""
        with pytest.raises(ValidationError) as error:
            xtce.FloatDataEncoding.model_validate({"size_in_bits": size})
        assert error.value.errors()[0]["loc"] == ("size_in_bits",)

    @pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
    def test_change_threshold(self, version: XtceVersion) -> None:
        """Preserve a non-default float threshold."""
        model = xtce.FloatDataEncoding(change_threshold=0.5)
        raw = VERSION_MODULES[version].FloatDataEncodingType(change_threshold=0.5)
        assert xtce.FloatDataEncoding.from_xsdata(raw, version) == model
        assert model.to_xsdata(version) == raw

    @pytest.mark.parametrize("size", [32, 64, 128])
    def test_v1_1_exports_supported_width(self, size: int) -> None:
        """Export each width supported by XTCE 1.1."""
        model = xtce.FloatDataEncoding.model_validate({"size_in_bits": size})
        raw = model.to_xsdata(XtceVersion.V1_1)
        assert raw.size_in_bits == xtce_1_1.FloatDataEncodingTypeSizeInBits(size)

    @pytest.mark.parametrize("size", [16, 40, 48, 80])
    @pytest.mark.parametrize("policy", tuple(DowngradePolicy))
    def test_v1_1_rejects_unsupported_width(
        self, size: int, policy: DowngradePolicy, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Reject widths not representable by the XTCE 1.1 schema."""
        model = xtce.FloatDataEncoding.model_validate({"size_in_bits": size})
        with caplog.at_level(logging.WARNING, logger="xtce_lib.xtce._base"):
            with pytest.raises(ValueError, match="size_in_bits") as error:
                model.to_xsdata(XtceVersion.V1_1, policy)
        assert type(error.value) is ValueError
        assert len(caplog.records) == 1
        assert caplog.records[0].levelno == logging.ERROR

    @pytest.mark.parametrize("policy", tuple(DowngradePolicy))
    def test_v1_1_unmapped_encoding_policy(
        self, policy: DowngradePolicy, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Apply the downgrade policy to an unsupported float encoding."""
        model = xtce.FloatDataEncoding(encoding=xtce.FloatEncoding.IEEE754)
        if policy is DowngradePolicy.STRICT:
            with pytest.raises(XtceDowngradeError):
                model.to_xsdata(XtceVersion.V1_1, policy)
            return
        with caplog.at_level(logging.WARNING):
            raw = model.to_xsdata(XtceVersion.V1_1, policy)
        assert raw.encoding == xtce_1_1.FloatDataEncodingTypeEncoding.IEEE754_1985
        warnings = _warnings(caplog)
        assert len(warnings) == (1 if policy is DowngradePolicy.WARN else 0)


class TestStringDataEncoding(VersionedModelTestMixin[xtce.StringDataEncoding]):
    """Test `xtce.StringDataEncoding`."""

    def _make_model(self) -> xtce.StringDataEncoding:
        """Build a fixed-size string encoding."""
        return xtce.StringDataEncoding(allocation_size=64)

    def _make_raw_model(self, version: XtceVersion) -> object:
        """Build the corresponding raw encoding."""
        return _raw_fixed_string(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import a fixed-size string."""
        self._assert_from_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export a fixed-size string."""
        self._assert_to_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_round_trip(self, version: XtceVersion) -> None:
        """Preserve a fixed-size string."""
        model = self._make_model()
        assert (
            xtce.StringDataEncoding.from_xsdata(model.to_xsdata(version), version)
            == model
        )


class TestArgumentStringDataEncoding(
    VersionedModelTestMixin[xtce.ArgumentStringDataEncoding]
):
    """Test `xtce.ArgumentStringDataEncoding`."""

    def _make_model(self) -> xtce.ArgumentStringDataEncoding:
        """Build a fixed-size argument string encoding."""
        return xtce.ArgumentStringDataEncoding(allocation_size=64)

    def _make_raw_model(self, version: XtceVersion) -> object:
        """Build the corresponding raw encoding."""
        return _raw_fixed_string(version, argument=True)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import a fixed-size argument string."""
        self._assert_from_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export a fixed-size argument string."""
        self._assert_to_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_round_trip(self, version: XtceVersion) -> None:
        """Preserve a fixed-size argument string."""
        model = self._make_model()
        assert (
            xtce.ArgumentStringDataEncoding.from_xsdata(
                model.to_xsdata(version), version
            )
            == model
        )


class TestBinaryDataEncoding(VersionedModelTestMixin[xtce.BinaryDataEncoding]):
    """Test `xtce.BinaryDataEncoding`."""

    def _make_model(self) -> xtce.BinaryDataEncoding:
        """Build an encoding with distinct transform algorithms."""
        return xtce.BinaryDataEncoding(
            size_in_bits=32,
            from_binary_transform_algorithm=xtce.InputAlgorithm(name="Decode"),
            to_binary_transform_algorithm=xtce.InputAlgorithm(name="Encode"),
        )

    def _make_raw_model(self, version: XtceVersion) -> object:
        """Build the corresponding raw encoding."""
        return _raw_binary(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import both transform algorithms."""
        self._assert_from_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export both transform algorithms."""
        self._assert_to_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_round_trip(self, version: XtceVersion) -> None:
        """Preserve both transform algorithms."""
        model = self._make_model()
        assert (
            xtce.BinaryDataEncoding.from_xsdata(model.to_xsdata(version), version)
            == model
        )


class TestArgumentBinaryDataEncoding(
    VersionedModelTestMixin[xtce.ArgumentBinaryDataEncoding]
):
    """Test `xtce.ArgumentBinaryDataEncoding`."""

    def _make_model(self) -> xtce.ArgumentBinaryDataEncoding:
        """Build an encoding with distinct argument transform algorithms."""
        return xtce.ArgumentBinaryDataEncoding(
            size_in_bits=32,
            from_binary_transform_algorithm=xtce.ArgumentInputAlgorithm(name="Decode"),
            to_binary_transform_algorithm=xtce.ArgumentInputAlgorithm(name="Encode"),
        )

    def _make_raw_model(self, version: XtceVersion) -> object:
        """Build the corresponding raw argument encoding."""
        return _raw_binary(version, argument=True)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import both argument transform algorithms."""
        self._assert_from_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export both argument transform algorithms."""
        self._assert_to_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_round_trip(self, version: XtceVersion) -> None:
        """Preserve both argument transform algorithms."""
        model = self._make_model()
        assert (
            xtce.ArgumentBinaryDataEncoding.from_xsdata(
                model.to_xsdata(version), version
            )
            == model
        )


class TestTimeEncoding(VersionedModelTestMixin[xtce.TimeEncoding]):
    """Test `xtce.TimeEncoding`."""

    def _make_model(self) -> xtce.TimeEncoding:
        """Build a time encoding with non-default scale and offset."""
        return xtce.TimeEncoding(
            encoding_type=_integer(), units=xtce.TimeUnits.DAYS, scale=2.5, offset=-3
        )

    def _make_raw_model(self, version: XtceVersion) -> object:
        """Build the corresponding raw time encoding."""
        module = VERSION_MODULES[version]
        raw_type = (
            module.BaseTimeDataType.Encoding
            if version is XtceVersion.V1_1
            else module.EncodingType
        )
        units_type = (
            module.TimeUnits if version is XtceVersion.V1_1 else module.TimeUnitsType
        )
        return raw_type(
            choice=_raw_integer(version), units=units_type("days"), scale=2.5, offset=-3
        )

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import an integer time encoding."""
        self._assert_from_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export an integer time encoding."""
        self._assert_to_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_round_trip(self, version: XtceVersion) -> None:
        """Preserve a time encoding."""
        model = self._make_model()
        assert xtce.TimeEncoding.from_xsdata(model.to_xsdata(version), version) == model


@pytest.mark.parametrize(
    "encoding_type", [xtce.IntegerDataEncoding, xtce.FloatDataEncoding]
)
class TestNumericEncodingBehavior:
    """Test behavior shared by integer and float encodings."""

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_nested_calibrators(
        self,
        encoding_type: type[xtce.IntegerDataEncoding] | type[xtce.FloatDataEncoding],
        version: XtceVersion,
    ) -> None:
        """Preserve distinct default and context calibrators."""
        default = xtce.Calibrator(
            calibrator_type=xtce.PolynomialCalibrator(
                terms=[xtce.Term(coefficient=2, exponent=1)]
            )
        )
        context = xtce.ContextCalibrator(
            context_match=xtce.ContextMatch(
                criteria=xtce.Comparison(
                    ref=XtcePath("/System/Mode"),
                    comparison_operator=xtce.ComparisonOperator.EQ,
                    value=1,
                )
            ),
            calibrator=xtce.Calibrator(
                calibrator_type=xtce.PolynomialCalibrator(
                    terms=[xtce.Term(coefficient=7, exponent=0)]
                )
            ),
        )
        order = [1, 0] if encoding_type is xtce.IntegerDataEncoding else [3, 2, 1, 0]
        size = 16 if encoding_type is xtce.IntegerDataEncoding else 32
        model = encoding_type.model_validate(
            {
                "size_in_bits": size,
                "byte_order": order,
                "default_calibrator": default,
                "context_calibrators": [context],
            }
        )
        assert encoding_type.from_xsdata(model.to_xsdata(version), version) == model

    @pytest.mark.parametrize("policy", tuple(DowngradePolicy))
    def test_v1_1_threshold_policy(
        self,
        encoding_type: type[xtce.IntegerDataEncoding] | type[xtce.FloatDataEncoding],
        policy: DowngradePolicy,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Apply the downgrade policy to unsupported change thresholds."""
        model = encoding_type(change_threshold=1)
        if policy is DowngradePolicy.STRICT:
            with pytest.raises(XtceDowngradeError, match="change_threshold"):
                model.to_xsdata(XtceVersion.V1_1, policy)
            return
        with caplog.at_level(logging.WARNING):
            raw = model.to_xsdata(XtceVersion.V1_1, policy)
        assert not hasattr(raw, "change_threshold")
        warnings = _warnings(caplog)
        assert len(warnings) == (1 if policy is DowngradePolicy.WARN else 0)
        if warnings:
            assert "change_threshold" in warnings[0]


class TestEncodingErrorDetection:
    """Test error-detection conversion on the shared encoding base."""

    def test_v1_1_checksum_is_unsupported(self) -> None:
        """Reject a checksum encoding without XTCE 1.1 support."""
        model = xtce.IntegerDataEncoding(
            error_detect_correct=[xtce.Checksum(name=xtce.ChecksumType.SUM8)]
        )
        with pytest.raises(XtceUnsupportedError):
            model.to_xsdata(XtceVersion.V1_1)

    @pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
    def test_single_checksum(self, version: XtceVersion) -> None:
        """Import and export a checksum."""
        module = VERSION_MODULES[version]
        checksum = xtce.Checksum(name=xtce.ChecksumType.SUM8)
        raw_checksum = module.ChecksumType(
            name=module.ChecksumTypeName("sum8"),
            bits_from_reference=0,
        )
        raw_set = module.ErrorDetectCorrectType(
            choice=[raw_checksum] if version is XtceVersion.V1_3 else raw_checksum
        )
        raw = module.IntegerDataEncodingType(error_detect_correct=raw_set)
        model = xtce.IntegerDataEncoding(error_detect_correct=[checksum])
        assert xtce.IntegerDataEncoding.from_xsdata(raw, version) == model
        assert model.to_xsdata(version) == raw

    def test_v1_3_multiple_types(self) -> None:
        """Preserve multiple distinct error-detection types."""
        model = xtce.IntegerDataEncoding(
            error_detect_correct=[
                xtce.Checksum(name=xtce.ChecksumType.SUM8),
                xtce.CRC(polynomial=b"\x07", width=8),
                xtce.Parity(parity_form=xtce.ParityForm.EVEN),
                xtce.XOR(),
            ]
        )
        raw = xtce_1_3.IntegerDataEncodingType(
            error_detect_correct=xtce_1_3.ErrorDetectCorrectType(
                choice=[
                    xtce_1_3.ChecksumType(
                        name=xtce_1_3.ChecksumTypeName("sum8"), bits_from_reference=0
                    ),
                    xtce_1_3.Crctype(polynomial=b"\x07", width=8),
                    xtce_1_3.ParityType(
                        type_value=xtce_1_3.ParityFormType("Even"),
                        bits_from_reference=0,
                    ),
                    xtce_1_3.Xortype(bits_from_reference=0),
                ]
            )
        )
        assert xtce.IntegerDataEncoding.from_xsdata(raw, XtceVersion.V1_3) == model
        assert model.to_xsdata(XtceVersion.V1_3) == raw

    @pytest.mark.parametrize("policy", tuple(DowngradePolicy))
    def test_v1_2_multiple_types_policy(
        self, policy: DowngradePolicy, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Apply the policy when XTCE 1.2 can hold only one entry."""
        model = xtce.IntegerDataEncoding(
            error_detect_correct=[
                xtce.Checksum(name=xtce.ChecksumType.SUM8),
                xtce.Parity(parity_form=xtce.ParityForm.EVEN),
            ]
        )
        if policy is DowngradePolicy.STRICT:
            with pytest.raises(XtceDowngradeError, match="error_detect_correct"):
                model.to_xsdata(XtceVersion.V1_2, policy)
            return
        with caplog.at_level(logging.WARNING):
            raw = model.to_xsdata(XtceVersion.V1_2, policy)
        assert raw.error_detect_correct == xtce_1_2.ErrorDetectCorrectType(
            choice=xtce_1_2.ChecksumType(
                name=xtce_1_2.ChecksumTypeName("sum8"), bits_from_reference=0
            )
        )
        warnings = _warnings(caplog)
        assert len(warnings) == (1 if policy is DowngradePolicy.WARN else 0)
        if warnings:
            assert "error_detect_correct" in warnings[0]

    @pytest.mark.parametrize("policy", tuple(DowngradePolicy))
    def test_v1_2_rejects_xor(self, policy: DowngradePolicy) -> None:
        """Reject XOR when the target cannot represent it."""
        model = xtce.IntegerDataEncoding(error_detect_correct=[xtce.XOR()])
        error = XtceDowngradeError if policy is DowngradePolicy.STRICT else TypeError
        with pytest.raises(error, match="error_detect_correct"):
            model.to_xsdata(XtceVersion.V1_2, policy)


@pytest.mark.parametrize(
    "encoding_type", [xtce.StringDataEncoding, xtce.ArgumentStringDataEncoding]
)
class TestStringEncodingVariants:
    """Test common string encoding variants and downgrade behavior."""

    @pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
    @pytest.mark.parametrize("marker", ["termination", "leading"])
    def test_fixed_size_markers(
        self,
        encoding_type: type[xtce.StringDataEncoding]
        | type[xtce.ArgumentStringDataEncoding],
        version: XtceVersion,
        marker: str,
    ) -> None:
        """Import and export fixed allocation with a content marker."""
        module = VERSION_MODULES[version]
        leading = marker == "leading"
        model = encoding_type(
            allocation_size=64,
            leading_size=xtce.LeadingSize(size_in_bits=8) if leading else None,
            termination_character=None if leading else b"\xff",
        )
        raw_type = (
            module.ArgumentStringDataEncodingType
            if encoding_type is xtce.ArgumentStringDataEncoding
            else module.StringDataEncodingType
        )
        raw = raw_type(
            choice=module.SizeInBitsType(
                fixed=module.SizeInBitsType.Fixed(fixed_value=64),
                leading_size=module.LeadingSizeType(size_in_bits_of_size_tag=8)
                if leading
                else None,
                termination_char=None if leading else b"\xff",
            )
        )
        assert encoding_type.from_xsdata(raw, version) == model
        assert model.to_xsdata(version) == raw

    @pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
    @pytest.mark.parametrize("marker", ["termination", "leading"])
    def test_dynamic_allocation(
        self,
        encoding_type: type[xtce.StringDataEncoding]
        | type[xtce.ArgumentStringDataEncoding],
        version: XtceVersion,
        marker: str,
    ) -> None:
        """Import and export dynamic allocation with a content marker."""
        module = VERSION_MODULES[version]
        is_argument = encoding_type is xtce.ArgumentStringDataEncoding
        value = _argument_dynamic() if is_argument else _dynamic()
        leading = marker == "leading"
        model = encoding_type.model_validate(
            {
                "allocation_size": value,
                "max_size_in_bits": 2048,
                "leading_size": xtce.LeadingSize(size_in_bits=8) if leading else None,
                "termination_character": None if leading else b"\xff",
            }
        )
        variable_type = (
            module.ArgumentVariableStringType
            if is_argument
            else module.VariableStringType
        )
        raw_type = (
            module.ArgumentStringDataEncodingType
            if is_argument
            else module.StringDataEncodingType
        )
        choice = _raw_dynamic(version, argument=is_argument)
        if version is XtceVersion.V1_2:
            content = {
                "leading_size": module.LeadingSizeType(size_in_bits_of_size_tag=8)
                if leading
                else None,
                "termination_char": None if leading else b"\xff",
            }
        else:
            content = {
                "choice_1": module.LeadingSizeType(size_in_bits_of_size_tag=8)
                if leading
                else b"\xff"
            }
        raw = raw_type(
            choice=variable_type(choice=choice, max_size_in_bits=2048, **content)
        )
        assert encoding_type.from_xsdata(raw, version) == model
        assert model.to_xsdata(version) == raw

    @pytest.mark.parametrize("marker", ["termination", "leading"])
    def test_v1_1_variable_content_marker(
        self,
        encoding_type: type[xtce.StringDataEncoding]
        | type[xtce.ArgumentStringDataEncoding],
        marker: str,
    ) -> None:
        """Preserve a variable string marker in XTCE 1.1."""
        leading = marker == "leading"
        model = encoding_type(
            leading_size=xtce.LeadingSize(size_in_bits=8) if leading else None,
            termination_character=None if leading else b"\xff",
        )
        raw = xtce_1_1.StringDataEncodingType(
            size_in_bits=xtce_1_1.StringDataEncodingType.SizeInBits(
                choice=xtce_1_1.StringDataEncodingType.SizeInBits.LeadingSize(
                    size_in_bits_of_size_tag=8
                )
                if leading
                else b"\xff"
            )
        )
        assert encoding_type.from_xsdata(raw, XtceVersion.V1_1) == model
        assert model.to_xsdata(XtceVersion.V1_1) == raw

    def test_rejects_both_markers(
        self,
        encoding_type: type[xtce.StringDataEncoding]
        | type[xtce.ArgumentStringDataEncoding],
    ) -> None:
        """Reject simultaneous termination and leading-size markers."""
        with pytest.raises(ValidationError, match="cannot have both"):
            encoding_type(
                allocation_size=64,
                termination_character=b"\x00",
                leading_size=xtce.LeadingSize(),
            )

    def test_rejects_variable_without_marker(
        self,
        encoding_type: type[xtce.StringDataEncoding]
        | type[xtce.ArgumentStringDataEncoding],
    ) -> None:
        """Require a marker for variable strings."""
        with pytest.raises(ValidationError, match="variable strings"):
            encoding_type(allocation_size=None, max_size_in_bits=1024)

    @pytest.mark.parametrize("marker", ["termination", "leading"])
    @pytest.mark.parametrize("policy", tuple(DowngradePolicy))
    def test_v1_1_fixed_marker_policy(
        self,
        encoding_type: type[xtce.StringDataEncoding]
        | type[xtce.ArgumentStringDataEncoding],
        marker: str,
        policy: DowngradePolicy,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Apply the policy to fixed-size markers unsupported by XTCE 1.1."""
        leading = marker == "leading"
        field = "leading_size" if leading else "termination_character"
        model = encoding_type(
            allocation_size=64,
            leading_size=xtce.LeadingSize(size_in_bits=8) if leading else None,
            termination_character=None if leading else b"\xff",
        )
        if policy is DowngradePolicy.STRICT:
            with pytest.raises(XtceDowngradeError, match=field):
                model.to_xsdata(XtceVersion.V1_1, policy)
            return
        with caplog.at_level(logging.WARNING):
            raw = model.to_xsdata(XtceVersion.V1_1, policy)
        assert raw == _raw_fixed_string(XtceVersion.V1_1)
        warnings = _warnings(caplog)
        assert len(warnings) == (1 if policy is DowngradePolicy.WARN else 0)
        if warnings:
            assert field in warnings[0]

    @pytest.mark.parametrize("policy", tuple(DowngradePolicy))
    def test_v1_1_maximum_size_policy(
        self,
        encoding_type: type[xtce.StringDataEncoding]
        | type[xtce.ArgumentStringDataEncoding],
        policy: DowngradePolicy,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Apply the policy when a maximum size cannot be represented."""
        model = encoding_type(termination_character=b"\xff", max_size_in_bits=1024)
        if policy is DowngradePolicy.STRICT:
            with pytest.raises(XtceDowngradeError, match="max_size_in_bits"):
                model.to_xsdata(XtceVersion.V1_1, policy)
            return
        with caplog.at_level(logging.WARNING):
            raw = model.to_xsdata(XtceVersion.V1_1, policy)
        assert raw.size_in_bits.choice == b"\xff"
        warnings = _warnings(caplog)
        assert len(warnings) == (1 if policy is DowngradePolicy.WARN else 0)
        if warnings:
            assert "max_size_in_bits" in warnings[0]

    @pytest.mark.parametrize("policy", tuple(DowngradePolicy))
    def test_v1_2_requires_allocation(
        self,
        encoding_type: type[xtce.StringDataEncoding]
        | type[xtce.ArgumentStringDataEncoding],
        policy: DowngradePolicy,
    ) -> None:
        """Reject missing allocation in XTCE 1.2 without inventing a value."""
        model = encoding_type(termination_character=b"\xff", max_size_in_bits=1024)
        error = XtceDowngradeError if policy is DowngradePolicy.STRICT else TypeError
        with pytest.raises(error, match="allocation_size"):
            model.to_xsdata(XtceVersion.V1_2, policy)

    @pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
    @pytest.mark.parametrize("policy", tuple(DowngradePolicy))
    def test_variable_requires_maximum_on_export(
        self,
        encoding_type: type[xtce.StringDataEncoding]
        | type[xtce.ArgumentStringDataEncoding],
        version: XtceVersion,
        policy: DowngradePolicy,
    ) -> None:
        """Reject a missing maximum size where the schema requires it."""
        value = (
            _argument_dynamic()
            if encoding_type is xtce.ArgumentStringDataEncoding
            else _dynamic()
        )
        model = encoding_type.model_validate(
            {"allocation_size": value, "leading_size": xtce.LeadingSize()}
        )
        with pytest.raises(ValueError, match="max_size_in_bits"):
            model.to_xsdata(version, policy)


@pytest.mark.parametrize(
    "encoding_type", [xtce.BinaryDataEncoding, xtce.ArgumentBinaryDataEncoding]
)
class TestBinaryEncodingVariants:
    """Test common binary encoding sizes and nested values."""

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    @pytest.mark.parametrize("size", [-1, 1, 64])
    def test_fixed_and_external_size(
        self,
        encoding_type: type[xtce.BinaryDataEncoding]
        | type[xtce.ArgumentBinaryDataEncoding],
        version: XtceVersion,
        size: int,
    ) -> None:
        """Import and export fixed and externally supplied sizes."""
        module = VERSION_MODULES[version]
        argument = encoding_type is xtce.ArgumentBinaryDataEncoding
        model = encoding_type(size_in_bits=size)
        raw_type = (
            module.ArgumentBinaryDataEncodingType
            if argument and version is not XtceVersion.V1_1
            else module.BinaryDataEncodingType
        )
        value_type = (
            module.ArgumentIntegerValueType
            if argument and version is not XtceVersion.V1_1
            else module.IntegerValueType
        )
        raw = raw_type(size_in_bits=value_type(choice=size))
        assert encoding_type.from_xsdata(raw, version) == model
        assert model.to_xsdata(version) == raw
        assert encoding_type.from_xsdata(model.to_xsdata(version), version) == model

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_parameter_backed_dynamic_size(
        self,
        encoding_type: type[xtce.BinaryDataEncoding]
        | type[xtce.ArgumentBinaryDataEncoding],
        version: XtceVersion,
    ) -> None:
        """Import and export a parameter-backed dynamic size."""
        module = VERSION_MODULES[version]
        argument = encoding_type is xtce.ArgumentBinaryDataEncoding
        model = encoding_type.model_validate(
            {"size_in_bits": _argument_dynamic() if argument else _dynamic()}
        )
        raw_type = (
            module.ArgumentBinaryDataEncodingType
            if argument and version is not XtceVersion.V1_1
            else module.BinaryDataEncodingType
        )
        value_type = (
            module.ArgumentIntegerValueType
            if argument and version is not XtceVersion.V1_1
            else module.IntegerValueType
        )
        raw = raw_type(
            size_in_bits=value_type(choice=_raw_dynamic(version, argument=argument))
        )
        assert encoding_type.from_xsdata(raw, version) == model
        assert model.to_xsdata(version) == raw

    @pytest.mark.parametrize("size", [0, -2])
    def test_rejects_invalid_size(
        self,
        encoding_type: type[xtce.BinaryDataEncoding]
        | type[xtce.ArgumentBinaryDataEncoding],
        size: int,
    ) -> None:
        """Reject invalid binary widths."""
        with pytest.raises(ValidationError):
            encoding_type(size_in_bits=size)

    def test_requires_size(
        self,
        encoding_type: type[xtce.BinaryDataEncoding]
        | type[xtce.ArgumentBinaryDataEncoding],
    ) -> None:
        """Require a size."""
        with pytest.raises(ValidationError) as error:
            encoding_type.model_validate({})
        assert error.value.errors()[0]["loc"] == ("size_in_bits",)


@pytest.mark.parametrize("version", XtceTestVersions.ALL)
@pytest.mark.parametrize(
    ("model", "raw_kind"),
    [
        (
            xtce.FloatDataEncoding(
                size_in_bits=64, byte_order=[7, 6, 5, 4, 3, 2, 1, 0]
            ),
            "float",
        ),
        (xtce.StringDataEncoding(allocation_size=64), "string"),
        (xtce.BinaryDataEncoding(size_in_bits=32), "binary"),
    ],
)
def test_time_encoding_alternatives(
    model: xtce.FloatDataEncoding | xtce.StringDataEncoding | xtce.BinaryDataEncoding,
    raw_kind: str,
    version: XtceVersion,
) -> None:
    """Import and export every alternative time encoding."""
    module = VERSION_MODULES[version]
    if raw_kind == "float":
        raw_choice = _raw_float(version)
    elif raw_kind == "string":
        raw_choice = _raw_fixed_string(version)
    else:
        raw_choice = module.BinaryDataEncodingType(
            size_in_bits=module.IntegerValueType(choice=32)
        )
    raw_type = (
        module.BaseTimeDataType.Encoding
        if version is XtceVersion.V1_1
        else module.EncodingType
    )
    raw = raw_type(choice=raw_choice, scale=2.5, offset=-3)
    time = xtce.TimeEncoding(encoding_type=model, scale=2.5, offset=-3)
    assert xtce.TimeEncoding.from_xsdata(raw, version) == time
    assert time.to_xsdata(version) == raw
    assert xtce.TimeEncoding.from_xsdata(time.to_xsdata(version), version) == time


@pytest.mark.parametrize(
    ("parse", "pack", "raw_type"),
    [
        (
            codec.parse_integer_value_v1_1,
            codec.pack_integer_value_v1_1,
            xtce_1_1.IntegerValueType,
        ),
        (
            codec.parse_integer_value_v1_2,
            codec.pack_integer_value_v1_2,
            xtce_1_2.IntegerValueType,
        ),
        (
            codec.parse_integer_value_v1_3,
            codec.pack_integer_value_v1_3,
            xtce_1_3.IntegerValueType,
        ),
        (
            codec.parse_argument_integer_value_v1_1,
            codec.pack_argument_integer_value_v1_1,
            xtce_1_1.IntegerValueType,
        ),
        (
            codec.parse_argument_integer_value_v1_2,
            codec.pack_argument_integer_value_v1_2,
            xtce_1_2.ArgumentIntegerValueType,
        ),
        (
            codec.parse_argument_integer_value_v1_3,
            codec.pack_argument_integer_value_v1_3,
            xtce_1_3.ArgumentIntegerValueType,
        ),
    ],
)
class TestIntegerValueHelpers:
    """Test integer-value wrapper conversion helpers."""

    def test_absent_value(
        self, parse: Callable[..., object], pack: Callable[..., object], raw_type: type
    ) -> None:
        """Preserve an absent wrapper."""
        assert parse(None) is None
        assert pack(None, DowngradePolicy.STRICT) is None

    @pytest.mark.parametrize("value", [0, 17, -1])
    def test_integer_value(
        self,
        parse: Callable[..., object],
        pack: Callable[..., object],
        raw_type: type,
        value: int,
    ) -> None:
        """Import and export a fixed integer value."""
        raw = raw_type(choice=value)
        assert parse(raw) == value
        assert pack(value, DowngradePolicy.STRICT) == raw

    def test_rejects_empty_wrapper(
        self, parse: Callable[..., object], pack: Callable[..., object], raw_type: type
    ) -> None:
        """Reject a present wrapper with no choice."""
        with pytest.raises(ValueError, match="missing a value"):
            parse(raw_type())


@pytest.mark.parametrize(
    "parse", [codec.parse_integer_value_v1_1, codec.parse_argument_integer_value_v1_1]
)
def test_v1_1_integer_string_literals(parse: Callable[..., object]) -> None:
    """Parse XTCE 1.1 integer string literals using their base prefix."""
    assert parse(xtce_1_1.IntegerValueType(choice="0x20")) == 32


def _lookup(version: XtceVersion, *, argument: bool) -> object:
    """Build a lookup with a version-appropriate default."""
    default = 32 if version is XtceVersion.V1_3 else None
    if argument:
        return xtce.ArgumentDiscreteLookupList(
            lookups=[
                xtce.ArgumentDiscreteLookup(
                    criteria=xtce.ArgumentComparison(
                        instance_ref=xtce.ArgumentInstanceRef(ref="Mode"),
                        comparison_operator=xtce.ComparisonOperator.EQ,
                        value=1,
                    ),
                    value=64,
                )
            ],
            default_value=default,
        )
    return xtce.DiscreteLookupList(
        lookups=[
            xtce.DiscreteLookup(
                criteria=xtce.Comparison(ref=XtcePath("/System/Mode"), value=1),
                value=64,
            )
        ],
        default_value=default,
    )


def _raw_lookup(version: XtceVersion, *, argument: bool) -> object:
    """Build a raw lookup without using the model exporter."""
    module = VERSION_MODULES[version]
    if argument:
        criterion = module.ArgumentComparisonType(
            choice=module.ArgumentInstanceRefType(argument_ref="Mode"),
            value="1",
        )
        lookup_type = module.ArgumentDiscreteLookupType
        list_type = module.ArgumentDiscreteLookupListType
    else:
        criterion = module.ComparisonType(parameter_ref="/System/Mode", value="1")
        lookup_type = module.DiscreteLookupType
        list_type = module.DiscreteLookupListType
    kwargs: dict[str, object] = {
        "discrete_lookup": [lookup_type(choice=criterion, value=64)]
    }
    if version is XtceVersion.V1_3:
        kwargs["default_value"] = 32
    return list_type(**kwargs)


@pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
@pytest.mark.parametrize("argument", [False, True], ids=["parameter", "argument"])
def test_variable_string_discrete_lookup(version: XtceVersion, argument: bool) -> None:
    """Import and export a variable string sized by a discrete lookup."""
    module = VERSION_MODULES[version]
    model_type = (
        xtce.ArgumentStringDataEncoding if argument else xtce.StringDataEncoding
    )
    raw_type = (
        module.ArgumentStringDataEncodingType
        if argument
        else module.StringDataEncodingType
    )
    variable_type = (
        module.ArgumentVariableStringType if argument else module.VariableStringType
    )
    model = model_type.model_validate(
        {
            "allocation_size": _lookup(version, argument=argument),
            "termination_character": b"\xff",
            "max_size_in_bits": 2048,
        }
    )
    marker = (
        {"termination_char": b"\xff"}
        if version is XtceVersion.V1_2
        else {"choice_1": b"\xff"}
    )
    raw = raw_type(
        choice=variable_type(
            choice=_raw_lookup(version, argument=argument),
            max_size_in_bits=2048,
            **marker,
        )
    )
    assert model_type.from_xsdata(raw, version) == model
    assert model.to_xsdata(version) == raw


@pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
def test_argument_binary_discrete_lookup(version: XtceVersion) -> None:
    """Import and export an argument binary size selected by a lookup."""
    module = VERSION_MODULES[version]
    model = xtce.ArgumentBinaryDataEncoding.model_validate(
        {"size_in_bits": _lookup(version, argument=True)}
    )
    raw = module.ArgumentBinaryDataEncodingType(
        size_in_bits=module.ArgumentIntegerValueType(
            choice=_raw_lookup(version, argument=True)
        )
    )
    assert xtce.ArgumentBinaryDataEncoding.from_xsdata(raw, version) == model
    assert model.to_xsdata(version) == raw


@pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
def test_argument_binary_argument_dynamic_size(version: XtceVersion) -> None:
    """Import and export an argument-backed binary size."""
    module = VERSION_MODULES[version]
    model = xtce.ArgumentBinaryDataEncoding(
        size_in_bits=xtce.ArgumentDynamicValue(
            instance=xtce.ArgumentInstanceRef(ref="Length", use_calibrated_value=False)
        )
    )
    raw = module.ArgumentBinaryDataEncodingType(
        size_in_bits=module.ArgumentIntegerValueType(
            choice=module.ArgumentDynamicValueType(
                choice=module.ArgumentInstanceRefType(
                    argument_ref="Length", use_calibrated_value=False
                )
            )
        )
    )
    assert xtce.ArgumentBinaryDataEncoding.from_xsdata(raw, version) == model
    assert model.to_xsdata(version) == raw


@pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
def test_argument_string_argument_dynamic_size(version: XtceVersion) -> None:
    """Import and export an argument-backed string allocation."""
    module = VERSION_MODULES[version]
    model = xtce.ArgumentStringDataEncoding(
        allocation_size=xtce.ArgumentDynamicValue(
            instance=xtce.ArgumentInstanceRef(ref="Length", use_calibrated_value=False)
        ),
        leading_size=xtce.LeadingSize(size_in_bits=8),
        max_size_in_bits=2048,
    )
    choice = module.ArgumentDynamicValueType(
        choice=module.ArgumentInstanceRefType(
            argument_ref="Length", use_calibrated_value=False
        )
    )
    marker = (
        {"leading_size": module.LeadingSizeType(size_in_bits_of_size_tag=8)}
        if version is XtceVersion.V1_2
        else {"choice_1": module.LeadingSizeType(size_in_bits_of_size_tag=8)}
    )
    raw = module.ArgumentStringDataEncodingType(
        choice=module.ArgumentVariableStringType(
            choice=choice, max_size_in_bits=2048, **marker
        )
    )
    assert xtce.ArgumentStringDataEncoding.from_xsdata(raw, version) == model
    assert model.to_xsdata(version) == raw


@pytest.mark.parametrize("policy", tuple(DowngradePolicy))
def test_argument_binary_rejects_v1_1_argument_size(policy: DowngradePolicy) -> None:
    """Reject an argument-backed binary size in XTCE 1.1."""
    model = xtce.ArgumentBinaryDataEncoding(
        size_in_bits=xtce.ArgumentDynamicValue(
            instance=xtce.ArgumentInstanceRef(ref="Length")
        )
    )
    error = XtceDowngradeError if policy is DowngradePolicy.STRICT else TypeError
    with pytest.raises(error, match="instance"):
        model.to_xsdata(XtceVersion.V1_1, policy)


@pytest.mark.parametrize(
    "encoding_type", [xtce.StringDataEncoding, xtce.ArgumentStringDataEncoding]
)
def test_v1_1_rejects_dynamic_string_marker(
    encoding_type: type[xtce.StringDataEncoding]
    | type[xtce.ArgumentStringDataEncoding],
) -> None:
    """Reject a dynamic string size and marker that cannot both fit in XTCE 1.1."""
    value = (
        _argument_dynamic()
        if encoding_type is xtce.ArgumentStringDataEncoding
        else _dynamic()
    )
    model = encoding_type.model_validate(
        {"allocation_size": value, "leading_size": xtce.LeadingSize(size_in_bits=8)}
    )
    with pytest.raises(XtceDowngradeError, match="leading_size"):
        model.to_xsdata(XtceVersion.V1_1)


@pytest.mark.parametrize(
    "encoding_type", [xtce.StringDataEncoding, xtce.ArgumentStringDataEncoding]
)
def test_v1_1_string_dynamic_allocation_without_marker(
    encoding_type: type[xtce.StringDataEncoding]
    | type[xtce.ArgumentStringDataEncoding],
) -> None:
    """Preserve a legacy dynamically sized string without a content marker."""
    value = (
        _argument_dynamic()
        if encoding_type is xtce.ArgumentStringDataEncoding
        else _dynamic()
    )
    model = encoding_type.model_validate({"allocation_size": value})
    raw_dynamic = _raw_dynamic(XtceVersion.V1_1)
    assert isinstance(raw_dynamic, xtce_1_1.IntegerValueType.DynamicValue)
    raw = xtce_1_1.StringDataEncodingType(
        size_in_bits=xtce_1_1.StringDataEncodingType.SizeInBits(
            choice=xtce_1_1.IntegerValueType(choice=raw_dynamic)
        )
    )
    assert encoding_type.from_xsdata(raw, XtceVersion.V1_1) == model
    assert model.to_xsdata(XtceVersion.V1_1) == raw


@pytest.mark.parametrize(
    "encoding_type", [xtce.StringDataEncoding, xtce.ArgumentStringDataEncoding]
)
@pytest.mark.parametrize("policy", tuple(DowngradePolicy))
def test_v1_3_dynamic_string_requires_content_marker(
    encoding_type: type[xtce.StringDataEncoding]
    | type[xtce.ArgumentStringDataEncoding],
    policy: DowngradePolicy,
) -> None:
    """Reject dynamic strings without the marker required by XTCE 1.3."""
    value = (
        _argument_dynamic()
        if encoding_type is xtce.ArgumentStringDataEncoding
        else _dynamic()
    )
    model = encoding_type.model_validate(
        {"allocation_size": value, "max_size_in_bits": 2048}
    )
    with pytest.raises(ValueError, match="termination_character or leading_size"):
        model.to_xsdata(XtceVersion.V1_3, policy)


@pytest.mark.parametrize(
    "encoding_type",
    [
        xtce.StringDataEncoding,
        xtce.ArgumentStringDataEncoding,
        xtce.BinaryDataEncoding,
        xtce.ArgumentBinaryDataEncoding,
    ],
)
def test_v1_1_preserves_explicit_byte_order(
    encoding_type: type[xtce.StringDataEncoding]
    | type[xtce.ArgumentStringDataEncoding]
    | type[xtce.BinaryDataEncoding]
    | type[xtce.ArgumentBinaryDataEncoding],
) -> None:
    """Preserve an explicit byte order on strings and binary encodings."""
    if encoding_type in (xtce.StringDataEncoding, xtce.ArgumentStringDataEncoding):
        model = encoding_type.model_validate(
            {"allocation_size": 16, "byte_order": [0, 1]}
        )
        raw = xtce_1_1.StringDataEncodingType(
            size_in_bits=xtce_1_1.StringDataEncodingType.SizeInBits(
                choice=xtce_1_1.IntegerValueType(choice=16)
            ),
            byte_order_list=xtce_1_1.ByteOrderType(
                byte=[
                    xtce_1_1.ByteOrderType.Byte(byte_significance=0),
                    xtce_1_1.ByteOrderType.Byte(byte_significance=1),
                ]
            ),
        )
    else:
        model = encoding_type.model_validate({"size_in_bits": 16, "byte_order": [0, 1]})
        raw = xtce_1_1.BinaryDataEncodingType(
            size_in_bits=xtce_1_1.IntegerValueType(choice=16),
            byte_order_list=xtce_1_1.ByteOrderType(
                byte=[
                    xtce_1_1.ByteOrderType.Byte(byte_significance=0),
                    xtce_1_1.ByteOrderType.Byte(byte_significance=1),
                ]
            ),
        )
    assert encoding_type.from_xsdata(raw, XtceVersion.V1_1) == model
    assert model.to_xsdata(XtceVersion.V1_1) == raw


@pytest.mark.parametrize(
    "encoding_type",
    [
        xtce.StringDataEncoding,
        xtce.ArgumentStringDataEncoding,
        xtce.BinaryDataEncoding,
        xtce.ArgumentBinaryDataEncoding,
    ],
)
def test_v1_1_expands_little_endian_for_fixed_size(
    encoding_type: type[xtce.StringDataEncoding]
    | type[xtce.ArgumentStringDataEncoding]
    | type[xtce.BinaryDataEncoding]
    | type[xtce.ArgumentBinaryDataEncoding],
) -> None:
    """Preserve little-endian order for fixed-size strings and binaries."""
    field = (
        "allocation_size"
        if encoding_type in (xtce.StringDataEncoding, xtce.ArgumentStringDataEncoding)
        else "size_in_bits"
    )
    model = encoding_type.model_validate({field: 16, "byte_order": xtce.Endian.LITTLE})
    raw = model.to_xsdata(XtceVersion.V1_1)
    assert (
        raw.byte_order_list
        == _raw_byte_order(XtceVersion.V1_1, [0, 1])["byte_order_list"]
    )


@pytest.mark.parametrize(
    "encoding_type",
    [
        xtce.StringDataEncoding,
        xtce.ArgumentStringDataEncoding,
        xtce.BinaryDataEncoding,
        xtce.ArgumentBinaryDataEncoding,
    ],
)
@pytest.mark.parametrize("policy", tuple(DowngradePolicy))
def test_v1_1_unknown_size_little_endian_policy(
    encoding_type: type[xtce.StringDataEncoding]
    | type[xtce.ArgumentStringDataEncoding]
    | type[xtce.BinaryDataEncoding]
    | type[xtce.ArgumentBinaryDataEncoding],
    policy: DowngradePolicy,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Apply the downgrade policy when little-endian byte order cannot be expanded."""
    if encoding_type in (xtce.StringDataEncoding, xtce.ArgumentStringDataEncoding):
        data: dict[str, object] = {"termination_character": b"\x00"}
    else:
        dynamic = (
            _argument_dynamic()
            if encoding_type is xtce.ArgumentBinaryDataEncoding
            else _dynamic()
        )
        data = {"size_in_bits": dynamic}
    model = encoding_type.model_validate({**data, "byte_order": xtce.Endian.LITTLE})
    if policy is DowngradePolicy.STRICT:
        with pytest.raises(XtceDowngradeError, match="byte_order"):
            model.to_xsdata(XtceVersion.V1_1, policy)
        return
    with caplog.at_level(logging.WARNING):
        raw = model.to_xsdata(XtceVersion.V1_1, policy)
    assert raw.byte_order_list is None
    warnings = _warnings(caplog)
    assert len(warnings) == (1 if policy is DowngradePolicy.WARN else 0)
    if warnings:
        assert "byte_order" in warnings[0]


@pytest.mark.parametrize("order", [[], [0]])
@pytest.mark.parametrize("policy", tuple(DowngradePolicy))
def test_v1_1_rejects_too_short_explicit_byte_order(
    order: list[int], policy: DowngradePolicy
) -> None:
    """Reject explicit XTCE 1.1 byte lists shorter than the schema minimum."""
    model = xtce.IntegerDataEncoding(size_in_bits=16, byte_order=order)
    with pytest.raises(ValueError, match="byte_order"):
        model.to_xsdata(XtceVersion.V1_1, policy)


@pytest.mark.parametrize("size", [1, 8])
def test_v1_1_integer_omits_unusable_byte_order(size: int) -> None:
    """Avoid emitting an invalid byte list when fewer than two bytes are known."""
    model = xtce.IntegerDataEncoding(size_in_bits=size)
    raw = model.to_xsdata(XtceVersion.V1_1)
    assert raw.byte_order_list is None


@pytest.mark.parametrize(("size", "expected"), [(9, [1, 0]), (17, [2, 1, 0])])
def test_v1_1_partial_byte_order(size: int, expected: list[int]) -> None:
    """Include the partially occupied byte when expanding big-endian order."""
    raw = xtce.IntegerDataEncoding(size_in_bits=size).to_xsdata(XtceVersion.V1_1)
    assert (
        raw.byte_order_list
        == _raw_byte_order(XtceVersion.V1_1, expected)["byte_order_list"]
    )


def test_v1_1_imports_default_generated_float_size() -> None:
    """Import the enum-valued default float width from generated XTCE 1.1 data."""
    raw = xtce_1_1.FloatDataEncodingType()
    assert (
        xtce.FloatDataEncoding.from_xsdata(raw, XtceVersion.V1_1)
        == xtce.FloatDataEncoding()
    )
