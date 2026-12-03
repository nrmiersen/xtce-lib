"""Tests for the `xtce_lib.xtce.algorithm` module."""

import datetime
import logging
import xml.etree.ElementTree as ET

import pytest
from _versioned_model_tests import VersionedModelTestMixin
from constants import VERSION_MODULES, XtceTestVersions
from pydantic import ValidationError
from xsdata.formats.dataclass.serializers import XmlSerializer

from xtce_lib import (
    DowngradePolicy,
    XtceDowngradeError,
    XtcePath,
    XtceUnsupportedError,
    XtceVersion,
    xtce,
)
from xtce_lib.generated import xtce_1_2, xtce_1_3


def _input_ref() -> xtce.InputParameterInstanceRef:
    """Build an input reference with non-default instance settings."""
    return xtce.InputParameterInstanceRef(
        ref=XtcePath("/System/Input"),
        input_name="reading",
        instance=-2,
        use_calibrated_value=False,
    )


def _raw_input_ref(version: XtceVersion) -> object:
    """Build the corresponding raw input reference."""
    module = VERSION_MODULES[version]
    raw_type = (
        module.InputAlgorithmType.InputSet.ParameterInstanceRef
        if version is XtceVersion.V1_1
        else module.InputParameterInstanceRefType
    )
    return raw_type(
        parameter_ref="/System/Input",
        input_name="reading",
        instance=-2,
        use_calibrated_value=False,
    )


def _raw_constant(version: XtceVersion) -> object:
    """Build a string-valued raw constant."""
    module = VERSION_MODULES[version]
    raw_type = (
        module.InputAlgorithmType.InputSet.Constant
        if version is XtceVersion.V1_1
        else module.ConstantType
    )
    return raw_type(constant_name="bias", value="12.5")


def _raw_input_set(version: XtceVersion, *, argument: bool = False) -> object:
    """Build the version-specific input set with distinct supported inputs."""
    module = VERSION_MODULES[version]
    if version is XtceVersion.V1_1:
        return module.InputAlgorithmType.InputSet(
            choice=[_raw_input_ref(version), _raw_constant(version)]
        )
    if argument:
        choices = [
            _raw_input_ref(version),
            module.ArgumentInstanceRefType(
                argument_ref="CommandArg", use_calibrated_value=False
            ),
        ]
        if version is XtceVersion.V1_3:
            choices.append(_raw_constant(version))
        return module.ArgumentInputSetType(choice=choices)
    return module.InputSetType(choice=[_raw_input_ref(version), _raw_constant(version)])


def _raw_trigger_set(version: XtceVersion) -> object:
    """Build a trigger set containing one parameter trigger."""
    module = VERSION_MODULES[version]
    trigger_type = (
        module.TriggerSetType.OnParameterUpdateTrigger
        if version is XtceVersion.V1_1
        else module.OnParameterUpdateTriggerType
    )
    return module.TriggerSetType(
        choice=[trigger_type(parameter_ref="/System/Trigger")], trigger_rate=3
    )


def _trigger_set() -> xtce.TriggerSet:
    """Build a trigger set containing one parameter trigger."""
    return xtce.TriggerSet(
        triggers=[xtce.OnParameterUpdateTrigger(ref=XtcePath("/System/Trigger"))],
        trigger_rate=3,
    )


def _raw_output_set(version: XtceVersion) -> object:
    """Build a version-specific output set with two named outputs."""
    module = VERSION_MODULES[version]
    set_type = (
        module.InputOutputAlgorithmType.OutputSet
        if version is XtceVersion.V1_1
        else module.OutputSetType
    )
    ref_type = (
        module.InputOutputAlgorithmType.OutputSet.OutputParameterRef
        if version is XtceVersion.V1_1
        else module.OutputParameterRefType
    )
    return set_type(
        output_parameter_ref=[
            ref_type(parameter_ref="/System/First", output_name="first"),
            ref_type(parameter_ref="/System/Second", output_name="second"),
        ]
    )


def _output_refs() -> list[xtce.OutputParameterRef]:
    """Build distinct output references."""
    return [
        xtce.OutputParameterRef(ref=XtcePath("/System/First"), output_name="first"),
        xtce.OutputParameterRef(ref=XtcePath("/System/Second"), output_name="second"),
    ]


def _raw_math_operation(version: XtceVersion) -> object:
    """Build a triggered operation with a non-default parameter reference."""
    module = VERSION_MODULES[version]
    raw_type = (
        module.MathAlgorithmType.MathOperation
        if version is XtceVersion.V1_1
        else module.TriggeredMathOperationType
    )
    return raw_type(
        choice=[
            module.ParameterInstanceRefType(
                parameter_ref="/System/Input", instance=-2, use_calibrated_value=False
            )
        ],
        trigger_set=_raw_trigger_set(version),
        output_parameter_ref="/System/Result",
    )


def _math_operation() -> xtce.TriggeredMathOperation:
    """Build a triggered operation with a non-default parameter reference."""
    return xtce.TriggeredMathOperation(
        operation=[
            xtce.ParameterInstanceRef(
                ref=XtcePath("/System/Input"), instance=-2, use_calibrated_value=False
            )
        ],
        trigger_set=_trigger_set(),
        output_parameter_ref=XtcePath("/System/Result"),
    )


def _warnings(caplog: pytest.LogCaptureFixture) -> list[str]:
    """Return downgrade warnings from the model logger."""
    return [
        record.getMessage()
        for record in caplog.records
        if record.name == "xtce_lib.xtce._base" and record.levelno == logging.WARNING
    ]


class TestConstant(VersionedModelTestMixin[xtce.Constant]):
    """Test `xtce.Constant`."""

    def _make_model(self) -> xtce.Constant:
        """Build a string-valued constant."""
        return xtce.Constant(constant_name="bias", value="12.5")

    def _make_raw_model(self, version: XtceVersion) -> object:
        """Build the corresponding raw constant."""
        return _raw_constant(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import a string constant from each version."""
        self._assert_from_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export a string constant to each version."""
        self._assert_to_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_round_trip(self, version: XtceVersion) -> None:
        """Preserve a string constant through each version."""
        model = self._make_model()
        assert xtce.Constant.from_xsdata(model.to_xsdata(version), version) == model

    @pytest.mark.parametrize(
        "value",
        [
            42,
            3.25,
            "text",
            True,
            b"\x01\xff",
            datetime.timedelta(seconds=5),
            datetime.datetime(2020, 1, 2, 3, 4, 5),
        ],
        ids=["integer", "float", "string", "boolean", "bytes", "duration", "datetime"],
    )
    def test_accepts_value_types(
        self,
        value: int
        | float
        | str
        | bool
        | bytes
        | datetime.timedelta
        | datetime.datetime,
    ) -> None:
        """Accept each documented constant value type."""
        model = xtce.Constant(constant_name="value", value=value)
        assert model.value == value
        assert type(model.value) is type(value)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    @pytest.mark.parametrize(
        ("value", "expected"),
        [
            (42, "42"),
            (3.25, "3.25"),
            (True, "True"),
            (b"\x01\xff", "01ff"),
            (b"", ""),
            (datetime.timedelta(seconds=5), "PT5S"),
            (datetime.datetime(2020, 1, 2, 3, 4, 5), "2020-01-02T03:04:05"),
        ],
        ids=[
            "integer",
            "float",
            "boolean",
            "bytes",
            "empty-bytes",
            "duration",
            "datetime",
        ],
    )
    def test_exports_non_string_values_as_schema_strings(
        self,
        version: XtceVersion,
        value: int | float | bool | bytes | datetime.timedelta | datetime.datetime,
        expected: str,
    ) -> None:
        """Export constant values as their XTCE string representations."""
        model = xtce.Constant(constant_name="value", value=value)
        raw = model.to_xsdata(version)
        assert raw.value == expected

        imported = xtce.Constant.from_xsdata(raw, version)
        assert imported.value == expected
        assert isinstance(imported.value, str)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    @pytest.mark.parametrize(
        ("value", "expected"),
        [
            (b"\x01\xff", "01ff"),
            (b"", ""),
            (datetime.timedelta(seconds=5), "PT5S"),
            (datetime.datetime(2020, 1, 2, 3, 4, 5), "2020-01-02T03:04:05"),
        ],
        ids=["bytes", "empty-bytes", "duration", "datetime"],
    )
    def test_serializes_non_string_values_to_xml(
        self,
        version: XtceVersion,
        value: bytes | datetime.timedelta | datetime.datetime,
        expected: str,
    ) -> None:
        """Serialize supported constant values to XML and parse their text."""
        raw = xtce.Constant(constant_name="value", value=value).to_xsdata(version)
        document = XmlSerializer().render(raw)  # type: ignore[reportUnknownMemberType]
        element = ET.fromstring(document)
        assert element.attrib["constantName"] == "value"
        assert element.attrib["value"] == expected

    def test_requires_name_and_value(self) -> None:
        """Require both a constant name and value."""
        with pytest.raises(ValidationError) as error:
            xtce.Constant()  # type: ignore[reportCallIssue]
        assert {item["loc"] for item in error.value.errors()} == {
            ("constant_name",),
            ("value",),
        }


class TestAlgorithmText(VersionedModelTestMixin[xtce.AlgorithmText]):
    """Test `xtce.AlgorithmText`."""

    def _make_model(self) -> xtce.AlgorithmText:
        """Build code with a non-default language."""
        return xtce.AlgorithmText(text="return x + 1", language="python")

    def _make_raw_model(self, version: XtceVersion) -> object:
        """Build the corresponding raw code."""
        module = VERSION_MODULES[version]
        raw_type = (
            module.SimpleAlgorithmType.AlgorithmText
            if version is XtceVersion.V1_1
            else module.AlgorithmTextType
        )
        return raw_type(value="return x + 1", language="python")

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import algorithm code and language."""
        self._assert_from_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export algorithm code and language."""
        self._assert_to_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_round_trip(self, version: XtceVersion) -> None:
        """Preserve algorithm code through each version."""
        model = self._make_model()
        assert (
            xtce.AlgorithmText.from_xsdata(model.to_xsdata(version), version) == model
        )

    def test_defaults(self) -> None:
        """Default to empty pseudocode."""
        model = xtce.AlgorithmText()
        assert model.text == ""
        assert model.language == "pseudo"


class TestExternalAlgorithm(VersionedModelTestMixin[xtce.ExternalAlgorithm]):
    """Test `xtce.ExternalAlgorithm`."""

    def _make_model(self) -> xtce.ExternalAlgorithm:
        """Build an external algorithm."""
        return xtce.ExternalAlgorithm(
            implementation_name="OpenC3", algorithm_location="/algorithms/compute"
        )

    def _make_raw_model(self, version: XtceVersion) -> object:
        """Build the corresponding raw external algorithm."""
        module = VERSION_MODULES[version]
        raw_type = (
            module.SimpleAlgorithmType.ExternalAlgorithmSet.ExternalAlgorithm
            if version is XtceVersion.V1_1
            else module.ExternalAlgorithmType
        )
        return raw_type(
            implementation_name="OpenC3", algorithm_location="/algorithms/compute"
        )

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import implementation and location."""
        self._assert_from_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export implementation and location."""
        self._assert_to_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_round_trip(self, version: XtceVersion) -> None:
        """Preserve an external algorithm through each version."""
        model = self._make_model()
        assert (
            xtce.ExternalAlgorithm.from_xsdata(model.to_xsdata(version), version)
            == model
        )

    def test_requires_implementation_and_location(self) -> None:
        """Require the implementation name and location."""
        with pytest.raises(ValidationError) as error:
            xtce.ExternalAlgorithm()  # type: ignore[reportCallIssue]
        assert {item["loc"] for item in error.value.errors()} == {
            ("implementation_name",),
            ("algorithm_location",),
        }


class TestInputAlgorithm(VersionedModelTestMixin[xtce.InputAlgorithm]):
    """Test `xtce.InputAlgorithm`."""

    def _make_model(self) -> xtce.InputAlgorithm:
        """Build an algorithm with code, implementations, and mixed inputs."""
        return xtce.InputAlgorithm(
            name="Compute",
            short_description="Compute a reading",
            algorithm_text=xtce.AlgorithmText(text="reading + bias", language="python"),
            external_algorithms=[
                xtce.ExternalAlgorithm(
                    implementation_name="A", algorithm_location="/a"
                ),
                xtce.ExternalAlgorithm(
                    implementation_name="B", algorithm_location="/b"
                ),
            ],
            inputs=[_input_ref(), xtce.Constant(constant_name="bias", value="12.5")],
        )

    def _make_raw_model(self, version: XtceVersion) -> object:
        """Build the corresponding raw input algorithm."""
        module = VERSION_MODULES[version]
        if version is XtceVersion.V1_1:
            text_type = module.SimpleAlgorithmType.AlgorithmText
            set_type = module.SimpleAlgorithmType.ExternalAlgorithmSet
            external_type = set_type.ExternalAlgorithm
        else:
            text_type = module.AlgorithmTextType
            set_type = module.ExternalAlgorithmSetType
            external_type = module.ExternalAlgorithmType
        return module.InputAlgorithmType(
            name="Compute",
            short_description="Compute a reading",
            algorithm_text=text_type(value="reading + bias", language="python"),
            external_algorithm_set=set_type(
                external_algorithm=[
                    external_type(implementation_name="A", algorithm_location="/a"),
                    external_type(implementation_name="B", algorithm_location="/b"),
                ]
            ),
            input_set=_raw_input_set(version),
        )

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import nested code, implementations, and inputs."""
        self._assert_from_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export nested code, implementations, and inputs."""
        self._assert_to_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_round_trip(self, version: XtceVersion) -> None:
        """Preserve a populated algorithm through each version."""
        model = self._make_model()
        assert (
            xtce.InputAlgorithm.from_xsdata(model.to_xsdata(version), version) == model
        )

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_empty_optional_fields(self, version: XtceVersion) -> None:
        """Import and export absent optional code, implementations, and inputs."""
        model = xtce.InputAlgorithm(name="Empty")
        raw = VERSION_MODULES[version].InputAlgorithmType(name="Empty")
        assert model.algorithm_text is None
        assert model.external_algorithms == []
        assert model.inputs == []
        assert model.to_xsdata(version) == raw
        assert xtce.InputAlgorithm.from_xsdata(raw, version) == model

    def test_rejects_invalid_input(self) -> None:
        """Reject an invalid item in the input collection."""
        with pytest.raises(ValidationError) as error:
            xtce.InputAlgorithm.model_validate({"name": "Compute", "inputs": [42]})
        assert all(item["loc"][:2] == ("inputs", 0) for item in error.value.errors())

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_description_and_aliases(self, version: XtceVersion) -> None:
        """Preserve inherited long description and aliases."""
        model = xtce.InputAlgorithm(
            name="Compute",
            long_description="Detailed explanation",
            aliases=[xtce.Alias(namespace="Ground", alias="ComputeAlias")],
        )
        assert (
            xtce.InputAlgorithm.from_xsdata(model.to_xsdata(version), version) == model
        )


class TestArgumentInputAlgorithm(VersionedModelTestMixin[xtce.ArgumentInputAlgorithm]):
    """Test `xtce.ArgumentInputAlgorithm`."""

    def _make_model(self) -> xtce.ArgumentInputAlgorithm:
        """Build an algorithm with all XTCE 1.3 input variants."""
        return xtce.ArgumentInputAlgorithm(
            name="Compute",
            inputs=[
                _input_ref(),
                xtce.ArgumentInstanceRef(ref="CommandArg", use_calibrated_value=False),
                xtce.Constant(constant_name="bias", value="12.5"),
            ],
        )

    def _make_raw_model(self, version: XtceVersion) -> object:
        """Build the corresponding XTCE 1.3 input algorithm."""
        return VERSION_MODULES[version].ArgumentInputAlgorithmType(
            name="Compute", input_set=_raw_input_set(version, argument=True)
        )

    def test_from_xsdata(self) -> None:
        """Import all three input kinds in XTCE 1.3."""
        self._assert_from_xsdata(XtceVersion.V1_3)

    def test_to_xsdata(self) -> None:
        """Export all three input kinds in XTCE 1.3."""
        self._assert_to_xsdata(XtceVersion.V1_3)

    def test_round_trip(self) -> None:
        """Preserve all input kinds through XTCE 1.3."""
        model = self._make_model()
        assert (
            xtce.ArgumentInputAlgorithm.from_xsdata(
                model.to_xsdata(XtceVersion.V1_3), XtceVersion.V1_3
            )
            == model
        )

    @pytest.mark.parametrize("version", (XtceVersion.V1_1, XtceVersion.V1_2))
    def test_older_version_input_variants(self, version: XtceVersion) -> None:
        """Import and export the inputs supported by each older version."""
        module = VERSION_MODULES[version]
        inputs: list[
            xtce.InputParameterInstanceRef | xtce.ArgumentInstanceRef | xtce.Constant
        ] = (
            [_input_ref(), xtce.Constant(constant_name="bias", value="12.5")]
            if version is XtceVersion.V1_1
            else [
                _input_ref(),
                xtce.ArgumentInstanceRef(ref="CommandArg", use_calibrated_value=False),
            ]
        )
        model = xtce.ArgumentInputAlgorithm(name="Compute", inputs=inputs)
        raw_type = (
            module.InputAlgorithmType
            if version is XtceVersion.V1_1
            else module.ArgumentInputAlgorithmType
        )
        raw = raw_type(name="Compute", input_set=_raw_input_set(version, argument=True))
        assert model.to_xsdata(version) == raw
        assert xtce.ArgumentInputAlgorithm.from_xsdata(raw, version) == model

    @pytest.mark.parametrize(
        ("version", "unsupported"),
        [
            (XtceVersion.V1_1, xtce.ArgumentInstanceRef(ref="CommandArg")),
            (XtceVersion.V1_2, xtce.Constant(constant_name="bias", value="12.5")),
        ],
        ids=["v1_1-argument", "v1_2-constant"],
    )
    @pytest.mark.parametrize("policy", tuple(DowngradePolicy))
    def test_unsupported_input_policy(
        self,
        version: XtceVersion,
        unsupported: xtce.ArgumentInstanceRef | xtce.Constant,
        policy: DowngradePolicy,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Reject unrepresentable inputs under every policy."""
        model = xtce.ArgumentInputAlgorithm(
            name="Compute", inputs=[_input_ref(), unsupported]
        )
        error_type = (
            XtceDowngradeError if policy is DowngradePolicy.STRICT else TypeError
        )
        with caplog.at_level(logging.WARNING, logger="xtce_lib.xtce._base"):
            with pytest.raises(error_type, match=r"inputs\[1\]"):
                model.to_xsdata(version, policy)
        warnings = _warnings(caplog)
        assert len(warnings) == (1 if policy is DowngradePolicy.WARN else 0)
        if warnings:
            assert "inputs[1]" in warnings[0]


class TestTriggeredMathOperation(VersionedModelTestMixin[xtce.TriggeredMathOperation]):
    """Test `xtce.TriggeredMathOperation`."""

    def _make_model(self) -> xtce.TriggeredMathOperation:
        """Build a triggered math operation."""
        return _math_operation()

    def _make_raw_model(self, version: XtceVersion) -> object:
        """Build the corresponding raw triggered operation."""
        return _raw_math_operation(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import an operation, trigger set, and output reference."""
        self._assert_from_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export an operation, trigger set, and output reference."""
        self._assert_to_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_round_trip(self, version: XtceVersion) -> None:
        """Preserve the operation and trigger through each version."""
        model = self._make_model()
        assert (
            xtce.TriggeredMathOperation.from_xsdata(model.to_xsdata(version), version)
            == model
        )

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_numeric_operation(self, version: XtceVersion) -> None:
        """Import and export value operands and operators in each version."""
        module = VERSION_MODULES[version]
        value = 2.5 if version is XtceVersion.V1_1 else "2.5"
        model = xtce.TriggeredMathOperation(
            operation=[
                xtce.ValueOperand(value=value),
                xtce.ParameterInstanceRef(ref=XtcePath("/System/Input")),
                xtce.MathOperator.ADD,
            ],
            trigger_set=_trigger_set(),
            output_parameter_ref=XtcePath("/System/Result"),
        )
        raw_type = (
            module.MathAlgorithmType.MathOperation
            if version is XtceVersion.V1_1
            else module.TriggeredMathOperationType
        )
        raw_value = (
            2.5
            if version is XtceVersion.V1_1
            else module.MathOperationCalibratorType.ValueOperand(value="2.5")
        )
        raw = raw_type(
            choice=[
                raw_value,
                module.ParameterInstanceRefType(parameter_ref="/System/Input"),
                module.MathOperatorsType("+"),
            ],
            trigger_set=_raw_trigger_set(version),
            output_parameter_ref="/System/Result",
        )
        assert model.to_xsdata(version) == raw
        assert xtce.TriggeredMathOperation.from_xsdata(raw, version) == model

    @pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
    def test_metadata_conversion(self, version: XtceVersion) -> None:
        """Import and export operation metadata in XTCE 1.2 and later."""
        model = _math_operation().model_copy(
            update={
                "name": "Operation",
                "short_description": "Compute result",
                "ancillary_data": [xtce.AncillaryData(name="source", value="ground")],
            }
        )
        module = VERSION_MODULES[version]
        raw = module.TriggeredMathOperationType(
            name="Operation",
            short_description="Compute result",
            ancillary_data_set=module.AncillaryDataSetType(
                ancillary_data=[module.AncillaryDataType(name="source", value="ground")]
            ),
            choice=[
                module.ParameterInstanceRefType(
                    parameter_ref="/System/Input",
                    instance=-2,
                    use_calibrated_value=False,
                )
            ],
            trigger_set=_raw_trigger_set(version),
            output_parameter_ref="/System/Result",
        )
        assert model.to_xsdata(version) == raw
        assert xtce.TriggeredMathOperation.from_xsdata(raw, version) == model

    @pytest.mark.parametrize(
        ("field", "value"),
        [
            ("name", "Operation"),
            ("short_description", "A math operation"),
            ("ancillary_data", [xtce.AncillaryData(name="source", value="ground")]),
        ],
    )
    @pytest.mark.parametrize("policy", tuple(DowngradePolicy))
    def test_v1_1_metadata_policy(
        self,
        field: str,
        value: object,
        policy: DowngradePolicy,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Apply the downgrade policy once per unsupported metadata field."""
        model = self._make_model().model_copy(update={field: value})
        if policy is DowngradePolicy.STRICT:
            with pytest.raises(XtceDowngradeError, match=field):
                model.to_xsdata(XtceVersion.V1_1, policy)
            return
        with caplog.at_level(logging.WARNING, logger="xtce_lib.xtce._base"):
            raw = model.to_xsdata(XtceVersion.V1_1, policy)
        assert raw == self._make_raw_model(XtceVersion.V1_1)
        warnings = _warnings(caplog)
        assert len(warnings) == (1 if policy is DowngradePolicy.WARN else 0)
        if warnings:
            assert field in warnings[0]

    def test_v1_2_rejects_expanded_output_path(self) -> None:
        """Reject output paths unsupported by the XTCE 1.2 schema."""
        model = xtce.TriggeredMathOperation(
            trigger_set=_trigger_set(),
            output_parameter_ref=XtcePath("/System/Result[0]"),
        )
        with pytest.raises(ValueError):
            model.to_xsdata(XtceVersion.V1_2)


class TestMathAlgorithm(VersionedModelTestMixin[xtce.MathAlgorithm]):
    """Test `xtce.MathAlgorithm`."""

    def _make_model(self) -> xtce.MathAlgorithm:
        """Build a named triggered math algorithm."""
        return xtce.MathAlgorithm(name="Compute", math_operation=_math_operation())

    def _make_raw_model(self, version: XtceVersion) -> object:
        """Build the corresponding raw math algorithm."""
        return VERSION_MODULES[version].MathAlgorithmType(
            name="Compute", math_operation=_raw_math_operation(version)
        )

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import the nested triggered operation."""
        self._assert_from_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export the nested triggered operation."""
        self._assert_to_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_round_trip(self, version: XtceVersion) -> None:
        """Preserve a math algorithm through each version."""
        model = self._make_model()
        assert (
            xtce.MathAlgorithm.from_xsdata(model.to_xsdata(version), version) == model
        )

    def test_requires_math_operation(self) -> None:
        """Require a nested mathematical operation."""
        with pytest.raises(ValidationError) as error:
            xtce.MathAlgorithm(name="Compute")  # type: ignore[reportCallIssue]
        assert error.value.errors()[0]["loc"] == ("math_operation",)


class TestInputOutputAlgorithm(VersionedModelTestMixin[xtce.InputOutputAlgorithm]):
    """Test `xtce.InputOutputAlgorithm`."""

    def _make_model(self) -> xtce.InputOutputAlgorithm:
        """Build an algorithm with inputs, outputs, and a thread."""
        return xtce.InputOutputAlgorithm(
            name="Compute",
            inputs=[_input_ref(), xtce.Constant(constant_name="bias", value="12.5")],
            outputs=_output_refs(),
            thread=True,
        )

    def _make_raw_model(self, version: XtceVersion) -> object:
        """Build the corresponding raw input/output algorithm."""
        return VERSION_MODULES[version].InputOutputAlgorithmType(
            name="Compute",
            input_set=_raw_input_set(version),
            output_set=_raw_output_set(version),
            thread=True,
        )

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import inputs, outputs, and thread settings."""
        self._assert_from_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export inputs, outputs, and thread settings."""
        self._assert_to_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_round_trip(self, version: XtceVersion) -> None:
        """Preserve the input/output algorithm through each version."""
        model = self._make_model()
        assert (
            xtce.InputOutputAlgorithm.from_xsdata(model.to_xsdata(version), version)
            == model
        )

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_empty_inputs_outputs_and_default_thread(
        self, version: XtceVersion
    ) -> None:
        """Preserve absent input and output collections and the default thread flag."""
        model = xtce.InputOutputAlgorithm(name="Empty")
        raw = VERSION_MODULES[version].InputOutputAlgorithmType(
            name="Empty", thread=False
        )
        assert model.to_xsdata(version) == raw
        assert xtce.InputOutputAlgorithm.from_xsdata(raw, version) == model

    def test_v1_1_imports_absent_thread_as_false(self) -> None:
        """Default an omitted XTCE 1.1 thread setting to false."""
        raw = VERSION_MODULES[XtceVersion.V1_1].InputOutputAlgorithmType(name="Empty")
        assert xtce.InputOutputAlgorithm.from_xsdata(
            raw, XtceVersion.V1_1
        ) == xtce.InputOutputAlgorithm(name="Empty", thread=False)


class TestInputOutputTriggerAlgorithm(
    VersionedModelTestMixin[xtce.InputOutputTriggerAlgorithm]
):
    """Test `xtce.InputOutputTriggerAlgorithm`."""

    def _make_model(self) -> xtce.InputOutputTriggerAlgorithm:
        """Build a triggered algorithm with non-default fields."""
        return xtce.InputOutputTriggerAlgorithm(
            name="Compute",
            inputs=[_input_ref(), xtce.Constant(constant_name="bias", value="12.5")],
            outputs=_output_refs(),
            thread=True,
            triggers=_trigger_set(),
            trigger_container=XtcePath("/System/Container"),
            priority=4,
        )

    def _make_raw_model(self, version: XtceVersion) -> object:
        """Build the corresponding raw triggered algorithm."""
        return VERSION_MODULES[version].InputOutputTriggerAlgorithmType(
            name="Compute",
            input_set=_raw_input_set(version),
            output_set=_raw_output_set(version),
            thread=True,
            trigger_set=_raw_trigger_set(version),
            trigger_container="/System/Container",
            priority=4,
        )

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import a triggered input/output algorithm."""
        self._assert_from_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export a triggered input/output algorithm."""
        self._assert_to_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_round_trip(self, version: XtceVersion) -> None:
        """Preserve triggers, container, priority, and I/O."""
        model = self._make_model()
        assert (
            xtce.InputOutputTriggerAlgorithm.from_xsdata(
                model.to_xsdata(version), version
            )
            == model
        )

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_without_triggers(self, version: XtceVersion) -> None:
        """Preserve absent optional trigger settings."""
        model = xtce.InputOutputTriggerAlgorithm(name="Empty")
        raw = VERSION_MODULES[version].InputOutputTriggerAlgorithmType(
            name="Empty", thread=False
        )
        assert model.to_xsdata(version) == raw
        assert xtce.InputOutputTriggerAlgorithm.from_xsdata(raw, version) == model

    @pytest.mark.parametrize(
        "path", ["/System/Container[1]", "/System/Container.member"]
    )
    def test_rejects_expanded_trigger_container(self, path: str) -> None:
        """Reject array and aggregate container references."""
        with pytest.raises(ValidationError) as error:
            xtce.InputOutputTriggerAlgorithm(
                name="Compute", trigger_container=XtcePath(path)
            )
        assert error.value.errors()[0]["loc"] == ("trigger_container",)


class TestChecksum(VersionedModelTestMixin[xtce.Checksum]):
    """Test `xtce.Checksum`."""

    def _make_model(self) -> xtce.Checksum:
        """Build a checksum with a nested algorithm and non-default options."""
        return xtce.Checksum(
            name=xtce.ChecksumType.CUSTOM,
            input_algorithm=xtce.InputAlgorithm(name="Hash"),
            bits_from_reference=8,
            reference=xtce.ReferencePoint.END,
            hash_size_bits=32,
        )

    def _make_raw_model(self, version: XtceVersion) -> object:
        """Build the corresponding raw checksum."""
        module = VERSION_MODULES[version]
        return module.ChecksumType(
            name=module.ChecksumTypeName("custom"),
            input_algorithm=module.InputAlgorithmType(name="Hash"),
            bits_from_reference=8,
            reference=module.ReferencePointType("end"),
            hash_size_in_bits=32,
        )

    @pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import checksum fields and the nested algorithm."""
        self._assert_from_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export checksum fields and the nested algorithm."""
        self._assert_to_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
    def test_round_trip(self, version: XtceVersion) -> None:
        """Preserve a checksum through supported versions."""
        model = self._make_model()
        assert xtce.Checksum.from_xsdata(model.to_xsdata(version), version) == model

    def test_v1_3_parameter_reference(self) -> None:
        """Import and export a checksum parameter reference in XTCE 1.3."""
        model = xtce.Checksum(
            name=xtce.ChecksumType.SUM8, parameter_ref=XtcePath("/System/Hash")
        )
        raw = xtce_1_3.ChecksumType(
            name=xtce_1_3.ChecksumTypeName("sum8"),
            bits_from_reference=0,
            parameter_ref="/System/Hash",
        )
        assert model.to_xsdata(XtceVersion.V1_3) == raw
        assert xtce.Checksum.from_xsdata(raw, XtceVersion.V1_3) == model

    @pytest.mark.parametrize("policy", tuple(DowngradePolicy))
    def test_v1_2_parameter_reference_policy(
        self, policy: DowngradePolicy, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Apply the downgrade policy to the unsupported parameter reference."""
        model = xtce.Checksum(
            name=xtce.ChecksumType.SUM8, parameter_ref=XtcePath("/System/Hash")
        )
        if policy is DowngradePolicy.STRICT:
            with pytest.raises(XtceDowngradeError, match="parameter_ref"):
                model.to_xsdata(XtceVersion.V1_2, policy)
            return
        with caplog.at_level(logging.WARNING, logger="xtce_lib.xtce._base"):
            raw = model.to_xsdata(XtceVersion.V1_2, policy)
        assert raw == xtce_1_2.ChecksumType(
            name=xtce_1_2.ChecksumTypeName("sum8"), bits_from_reference=0
        )
        warnings = _warnings(caplog)
        assert len(warnings) == (1 if policy is DowngradePolicy.WARN else 0)
        if warnings:
            assert "parameter_ref" in warnings[0]

    @pytest.mark.parametrize(
        ("field", "value"), [("bits_from_reference", -1), ("hash_size_bits", 0)]
    )
    def test_rejects_out_of_range_fields(self, field: str, value: int) -> None:
        """Reject values below the checksum field bounds."""
        with pytest.raises(ValidationError) as error:
            xtce.Checksum.model_validate({"name": "sum8", field: value})
        assert error.value.errors()[0]["loc"] == (field,)

    def test_accepts_field_boundaries(self) -> None:
        """Accept zero skipped bits and a one-bit hash."""
        model = xtce.Checksum(
            name=xtce.ChecksumType.SUM8, bits_from_reference=0, hash_size_bits=1
        )
        assert model.bits_from_reference == 0
        assert model.hash_size_bits == 1

    def test_v1_1_is_unsupported(self) -> None:
        """Reject checksum import and export in XTCE 1.1."""
        with pytest.raises(XtceUnsupportedError):
            xtce.Checksum.from_xsdata(object(), XtceVersion.V1_1)
        with pytest.raises(XtceUnsupportedError):
            self._make_model().to_xsdata(XtceVersion.V1_1)


class TestCRC(VersionedModelTestMixin[xtce.CRC]):
    """Test `xtce.CRC`."""

    def _make_model(self) -> xtce.CRC:
        """Build a CRC with distinct non-default fields."""
        return xtce.CRC(
            polynomial=b"\x07",
            init_remainder=b"\xa5",
            final_xor=b"\x5a",
            width=8,
            reflect_data=True,
            reflect_remainder=False,
            bits_from_reference=4,
            reference=xtce.ReferencePoint.END,
        )

    def _make_raw_model(self, version: XtceVersion) -> object:
        """Build the corresponding raw CRC."""
        module = VERSION_MODULES[version]
        return module.Crctype(
            polynomial=b"\x07",
            init_remainder=b"\xa5",
            final_xor=b"\x5a",
            width=8,
            reflect_data=True,
            reflect_remainder=False,
            bits_from_reference=4,
            reference=module.ReferencePointType("end"),
        )

    @pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import CRC settings from supported versions."""
        self._assert_from_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export CRC settings to supported versions."""
        self._assert_to_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
    def test_round_trip(self, version: XtceVersion) -> None:
        """Preserve a CRC through supported versions."""
        model = self._make_model()
        assert xtce.CRC.from_xsdata(model.to_xsdata(version), version) == model

    def test_v1_3_direction_and_parameter_reference(self) -> None:
        """Import and export the XTCE 1.3 direction and parameter reference."""
        model = xtce.CRC(
            polynomial=b"\x07",
            width=8,
            direction=xtce.BitOrder.LEAST_SIGNIFICANT_BIT_FIRST,
            parameter_ref=XtcePath("/System/CRC"),
        )
        raw = xtce_1_3.Crctype(
            polynomial=b"\x07",
            width=8,
            direction=xtce_1_3.BitOrderType("leastSignificantBitFirst"),
            parameter_ref="/System/CRC",
        )
        assert xtce.CRC.from_xsdata(raw, XtceVersion.V1_3) == model
        assert model.to_xsdata(XtceVersion.V1_3) == raw

    def test_v1_3_round_trip_parameter_reference(self) -> None:
        """Preserve the CRC parameter reference through XTCE 1.3."""
        model = xtce.CRC(
            polynomial=b"\x07", width=8, parameter_ref=XtcePath("/System/CRC")
        )
        assert (
            xtce.CRC.from_xsdata(model.to_xsdata(XtceVersion.V1_3), XtceVersion.V1_3)
            == model
        )

    @pytest.mark.parametrize(
        ("field", "value"),
        [
            ("direction", xtce.BitOrder.LEAST_SIGNIFICANT_BIT_FIRST),
            ("parameter_ref", XtcePath("/System/CRC")),
        ],
    )
    @pytest.mark.parametrize("policy", tuple(DowngradePolicy))
    def test_v1_2_downgrade_policy(
        self,
        field: str,
        value: object,
        policy: DowngradePolicy,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Apply the downgrade policy to unsupported CRC fields."""
        model = self._make_model().model_copy(update={field: value})
        if policy is DowngradePolicy.STRICT:
            with pytest.raises(XtceDowngradeError, match=field):
                model.to_xsdata(XtceVersion.V1_2, policy)
            return
        with caplog.at_level(logging.WARNING, logger="xtce_lib.xtce._base"):
            raw = model.to_xsdata(XtceVersion.V1_2, policy)
        assert raw == self._make_raw_model(XtceVersion.V1_2)
        warnings = _warnings(caplog)
        assert len(warnings) == (1 if policy is DowngradePolicy.WARN else 0)
        if warnings:
            assert field in warnings[0]

    @pytest.mark.parametrize(
        ("field", "value"), [("width", 0), ("bits_from_reference", -1)]
    )
    def test_rejects_out_of_range_fields(self, field: str, value: int) -> None:
        """Reject CRC values below their supported bounds."""
        with pytest.raises(ValidationError) as error:
            xtce.CRC.model_validate({"polynomial": b"\x07", "width": 8, field: value})
        assert error.value.errors()[0]["loc"] == (field,)

    def test_requires_polynomial(self) -> None:
        """Require a polynomial."""
        with pytest.raises(ValidationError) as error:
            xtce.CRC()  # type: ignore[reportCallIssue]
        assert {item["loc"] for item in error.value.errors()} == {("polynomial",)}

    def test_accepts_field_boundaries(self) -> None:
        """Accept a one-bit CRC and zero skipped bits."""
        model = xtce.CRC(polynomial=b"\x01", width=1, bits_from_reference=0)
        assert model.width == 1
        assert model.bits_from_reference == 0

    @pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
    def test_rejects_raw_zero_width(self, version: XtceVersion) -> None:
        """Reject a raw zero width instead of replacing it with a valid width."""
        raw = VERSION_MODULES[version].Crctype(polynomial=b"\x07", width=0)
        with pytest.raises(ValidationError) as error:
            xtce.CRC.from_xsdata(raw, version)
        assert error.value.errors()[0]["loc"] == ("width",)

    def test_v1_2_preserves_missing_raw_width(self) -> None:
        """Preserve an absent width when importing and exporting XTCE 1.2."""
        raw = xtce_1_2.Crctype(polynomial=b"\x07", width=None)
        model = xtce.CRC(polynomial=b"\x07")
        assert xtce.CRC.from_xsdata(raw, XtceVersion.V1_2) == model
        assert model.to_xsdata(XtceVersion.V1_2) == xtce_1_2.Crctype(
            polynomial=b"\x07", width=None, bits_from_reference=0
        )

    def test_v1_3_rejects_missing_raw_width(self) -> None:
        """Reject a missing width in an invalid XTCE 1.3 object."""
        raw = xtce_1_3.Crctype(
            polynomial=b"\x07",
            width=None,  # type: ignore[reportArgumentType]
        )
        with pytest.raises(ValueError, match="width"):
            xtce.CRC.from_xsdata(raw, XtceVersion.V1_3)

    @pytest.mark.parametrize("policy", tuple(DowngradePolicy))
    def test_v1_3_rejects_missing_width(self, policy: DowngradePolicy) -> None:
        """Reject export without a width required by XTCE 1.3."""
        model = xtce.CRC(polynomial=b"\x07")
        with pytest.raises(ValueError, match="width"):
            model.to_xsdata(XtceVersion.V1_3, policy)

    def test_v1_1_is_unsupported(self) -> None:
        """Reject CRC import and export in XTCE 1.1."""
        with pytest.raises(XtceUnsupportedError):
            xtce.CRC.from_xsdata(object(), XtceVersion.V1_1)
        with pytest.raises(XtceUnsupportedError):
            self._make_model().to_xsdata(XtceVersion.V1_1)


class TestXOR(VersionedModelTestMixin[xtce.XOR]):
    """Test `xtce.XOR`."""

    def _make_model(self) -> xtce.XOR:
        """Build an XOR with non-default fields."""
        return xtce.XOR(
            bits_from_reference=3,
            reference=xtce.ReferencePoint.END,
            parameter_ref=XtcePath("/System/XOR"),
        )

    def _make_raw_model(self, version: XtceVersion) -> object:
        """Build the corresponding XTCE 1.3 raw XOR."""
        return VERSION_MODULES[version].Xortype(
            bits_from_reference=3,
            reference=xtce_1_3.ReferencePointType("end"),
            parameter_ref="/System/XOR",
        )

    def test_from_xsdata(self) -> None:
        """Import an XOR from XTCE 1.3."""
        self._assert_from_xsdata(XtceVersion.V1_3)

    def test_to_xsdata(self) -> None:
        """Export an XOR to XTCE 1.3."""
        self._assert_to_xsdata(XtceVersion.V1_3)

    def test_round_trip(self) -> None:
        """Preserve an XOR through XTCE 1.3."""
        model = self._make_model()
        assert (
            xtce.XOR.from_xsdata(model.to_xsdata(XtceVersion.V1_3), XtceVersion.V1_3)
            == model
        )

    def test_absent_parameter_reference(self) -> None:
        """Preserve an absent parameter reference."""
        model = xtce.XOR()
        raw = xtce_1_3.Xortype()
        assert model.to_xsdata(XtceVersion.V1_3) == raw
        assert xtce.XOR.from_xsdata(raw, XtceVersion.V1_3) == model

    def test_rejects_negative_bits_from_reference(self) -> None:
        """Reject a negative bit offset."""
        with pytest.raises(ValidationError) as error:
            xtce.XOR(bits_from_reference=-1)
        assert error.value.errors()[0]["loc"] == ("bits_from_reference",)

    @pytest.mark.parametrize("version", (XtceVersion.V1_1, XtceVersion.V1_2))
    def test_older_versions_are_unsupported(self, version: XtceVersion) -> None:
        """Reject XOR import and export in earlier versions."""
        with pytest.raises(XtceUnsupportedError):
            xtce.XOR.from_xsdata(object(), version)
        with pytest.raises(XtceUnsupportedError):
            self._make_model().to_xsdata(version)


class TestParity(VersionedModelTestMixin[xtce.Parity]):
    """Test `xtce.Parity`."""

    def _make_model(self) -> xtce.Parity:
        """Build parity with a non-default reference and offset."""
        return xtce.Parity(
            parity_form=xtce.ParityForm.ODD,
            bits_from_reference=2,
            reference=xtce.ReferencePoint.END,
        )

    def _make_raw_model(self, version: XtceVersion) -> object:
        """Build the corresponding raw parity."""
        module = VERSION_MODULES[version]
        return module.ParityType(
            type_value=module.ParityFormType("Odd"),
            bits_from_reference=2,
            reference=module.ReferencePointType("end"),
        )

    @pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import parity settings from supported versions."""
        self._assert_from_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export parity settings to supported versions."""
        self._assert_to_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
    def test_round_trip(self, version: XtceVersion) -> None:
        """Preserve parity through supported versions."""
        model = self._make_model()
        assert xtce.Parity.from_xsdata(model.to_xsdata(version), version) == model

    def test_v1_3_parameter_reference(self) -> None:
        """Import and export the XTCE 1.3 parameter reference."""
        model = xtce.Parity(
            parity_form=xtce.ParityForm.EVEN, parameter_ref=XtcePath("/System/Parity")
        )
        raw = xtce_1_3.ParityType(
            type_value=xtce_1_3.ParityFormType("Even"),
            parameter_ref="/System/Parity",
        )
        assert model.to_xsdata(XtceVersion.V1_3) == raw
        assert xtce.Parity.from_xsdata(raw, XtceVersion.V1_3) == model

    def test_rejects_invalid_fields(self) -> None:
        """Reject an invalid parity form and negative bit offset."""
        with pytest.raises(ValidationError) as error:
            xtce.Parity.model_validate(
                {"parity_form": "invalid", "bits_from_reference": -1}
            )
        assert {item["loc"] for item in error.value.errors()} == {
            ("parity_form",),
            ("bits_from_reference",),
        }

    @pytest.mark.parametrize("policy", tuple(DowngradePolicy))
    def test_v1_2_parameter_reference_policy(
        self, policy: DowngradePolicy, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Apply the downgrade policy to the unsupported parameter reference."""
        model = self._make_model().model_copy(
            update={"parameter_ref": XtcePath("/System/Parity")}
        )
        if policy is DowngradePolicy.STRICT:
            with pytest.raises(XtceDowngradeError, match="parameter_ref"):
                model.to_xsdata(XtceVersion.V1_2, policy)
            return
        with caplog.at_level(logging.WARNING, logger="xtce_lib.xtce._base"):
            raw = model.to_xsdata(XtceVersion.V1_2, policy)
        assert raw == self._make_raw_model(XtceVersion.V1_2)
        warnings = _warnings(caplog)
        assert len(warnings) == (1 if policy is DowngradePolicy.WARN else 0)
        if warnings:
            assert "parameter_ref" in warnings[0]

    def test_v1_1_is_unsupported(self) -> None:
        """Reject parity import and export in XTCE 1.1."""
        with pytest.raises(XtceUnsupportedError):
            xtce.Parity.from_xsdata(object(), XtceVersion.V1_1)
        with pytest.raises(XtceUnsupportedError):
            self._make_model().to_xsdata(XtceVersion.V1_1)
