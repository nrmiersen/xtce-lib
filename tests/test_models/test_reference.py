"""Tests for the `xtce_lib.xtce.reference` module."""

from unittest.mock import MagicMock

import pytest
from _versioned_model_tests import VersionedModelTestMixin
from constants import VERSION_MODULES, XtceTestVersions
from pydantic import ValidationError

from xtce_lib import (
    ValidationReport,
    XtcePath,
    XtceRegistry,
    XtceSemanticError,
    XtceUnsupportedError,
    XtceVersion,
    xtce,
)
from xtce_lib.generated import xtce_1_2
from xtce_lib.xtce._base import XtceBaseModel
from xtce_lib.xtce._pattern import (
    EXPD_NAME_REF_NO_PATH,
    EXPD_NAME_REF_W_PATH,
    NAME_REF_W_PATH,
)


@pytest.fixture
def reference_registry() -> XtceRegistry:
    """Build a registry containing parameter, container, and stream targets."""
    registry = XtceRegistry()
    registry.register(
        XtcePath("/System/Parameter"),
        xtce.Parameter(name="Parameter", parameter_type_ref=XtcePath("ParameterType")),
    )
    registry.register(
        XtcePath("/System/Container"),
        xtce.SequenceContainer(name="Container", entries=[]),
    )
    registry.register(
        XtcePath("/System/Stream"),
        xtce.FixedFrameStream(
            name="Stream",
            ref=xtce.ContainerRef(ref=XtcePath("/System/Container")),
            frame_length_bits=32,
            sync_strategy=xtce.FixedFrameSyncStrategy(
                sync_pattern=xtce.SyncPattern(pattern=b"\xaa", pattern_length_in_bits=8)
            ),
        ),
    )
    return registry


def _validate_reference(
    model: XtceBaseModel, registry: XtceRegistry
) -> ValidationReport[XtceSemanticError]:
    """Validate a reference against the test scope."""
    report = ValidationReport[XtceSemanticError](title="Reference validation")
    model._run_semantic_validation(report, registry, XtcePath("/System"))
    return report


class TestParameterRef(VersionedModelTestMixin[xtce.ParameterRef]):
    """Test `xtce.ParameterRef`."""

    def _make_model(self) -> xtce.ParameterRef:
        """Build a parameter reference."""
        return xtce.ParameterRef(ref=XtcePath("/System/Voltage"))

    def _make_raw_model(self, version: XtceVersion) -> object:
        """Build the corresponding raw parameter reference."""
        return VERSION_MODULES[version].ParameterRefType(
            parameter_ref="/System/Voltage"
        )

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import a parameter reference from each version."""
        self._assert_from_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export a parameter reference to each version."""
        self._assert_to_xsdata(version)

    @pytest.mark.parametrize(
        "ref",
        [
            "Parameter",
            "/System/Bus/Voltage",
            "../Bus/Voltage",
            "array[2].member",
        ],
    )
    def test_accepts_parameter_paths(self, ref: str) -> None:
        """Accept absolute, relative, and expanded parameter paths."""
        model = xtce.ParameterRef(ref=XtcePath(ref))

        assert model.ref == XtcePath(ref)

    def test_accepts_string_reference(self) -> None:
        """Convert a string reference to an XTCE path."""
        model = xtce.ParameterRef.model_validate({"ref": "../Bus/Voltage"})

        assert model.ref == XtcePath("../Bus/Voltage")

    @pytest.mark.parametrize("ref", [".", "..", "...", "/", "\t"])
    def test_rejects_invalid_paths(self, ref: str) -> None:
        """Reject malformed parameter paths."""
        with pytest.raises(ValidationError) as error:
            xtce.ParameterRef(ref=XtcePath(ref))

        assert error.value.errors()[0]["loc"] == ("ref",)

    def test_requires_reference(self) -> None:
        """Require a parameter reference."""
        with pytest.raises(ValidationError) as error:
            xtce.ParameterRef()  # type: ignore[reportCallIssue]

        assert error.value.errors()[0]["loc"] == ("ref",)
        assert error.value.errors()[0]["type"] == "missing"

    def test_rejects_non_string_reference(self) -> None:
        """Reject a non-string reference."""
        with pytest.raises(ValidationError) as error:
            xtce.ParameterRef.model_validate({"ref": 123})

        assert error.value.errors()[0]["loc"] == ("ref",)

    def test_json_schema_exposes_pattern_and_examples(self) -> None:
        """Expose the reference pattern and examples in the schema."""
        ref = xtce.ParameterRef.model_json_schema()["properties"]["ref"]
        field_examples = xtce.ParameterRef.model_fields["ref"].examples

        assert ref["pattern"] == EXPD_NAME_REF_W_PATH
        assert field_examples is not None
        assert all(isinstance(example, XtcePath) for example in field_examples)
        assert ref["examples"] == [str(example) for example in field_examples]
        assert ref["examples"] == [
            "/ConkSat/Bus/BatteryVoltage",
            "../Bus/BatteryVoltage",
            "../Payload/Camera/ExposureTime",
        ]

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_round_trip(self, version: XtceVersion) -> None:
        """Preserve the parameter path through each version."""
        model = self._make_model()

        assert xtce.ParameterRef.from_xsdata(model.to_xsdata(version), version) == model


class TestOutputParameterRef(VersionedModelTestMixin[xtce.OutputParameterRef]):
    """Test `xtce.OutputParameterRef`."""

    def _make_model(self) -> xtce.OutputParameterRef:
        """Build an output reference with a friendly name."""
        return xtce.OutputParameterRef(
            ref=XtcePath("/System/Voltage"), output_name="VoltageOutput"
        )

    def _make_raw_model(self, version: XtceVersion) -> object:
        """Build the corresponding version-specific output reference."""
        module = VERSION_MODULES[version]
        raw_type = (
            module.InputOutputAlgorithmType.OutputSet.OutputParameterRef
            if version is XtceVersion.V1_1
            else module.OutputParameterRefType
        )
        return raw_type(parameter_ref="/System/Voltage", output_name="VoltageOutput")

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import the path and output name from each version."""
        self._assert_from_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export the path and output name to each version."""
        self._assert_to_xsdata(version)

    def test_defaults_output_name(self) -> None:
        """Default an omitted output name to `None`."""
        assert xtce.OutputParameterRef(ref=XtcePath("Voltage")).output_name is None

    def test_json_schema_inherits_reference_pattern_and_examples(self) -> None:
        """Expose the inherited reference pattern and examples in the schema."""
        ref = xtce.OutputParameterRef.model_json_schema()["properties"]["ref"]

        assert ref["pattern"] == EXPD_NAME_REF_W_PATH
        assert ref["examples"] == [
            "/ConkSat/Bus/BatteryVoltage",
            "../Bus/BatteryVoltage",
            "../Payload/Camera/ExposureTime",
        ]

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    @pytest.mark.parametrize("output_name", [None, "VoltageOutput"])
    def test_round_trip(self, version: XtceVersion, output_name: str | None) -> None:
        """Preserve an absent or populated output name through each version."""
        model = xtce.OutputParameterRef(
            ref=XtcePath("/System/Voltage"), output_name=output_name
        )

        assert (
            xtce.OutputParameterRef.from_xsdata(model.to_xsdata(version), version)
            == model
        )


class TestParameterInstanceRef(VersionedModelTestMixin[xtce.ParameterInstanceRef]):
    """Test `xtce.ParameterInstanceRef`."""

    def _make_model(self) -> xtce.ParameterInstanceRef:
        """Build a parameter instance reference with non-default fields."""
        return xtce.ParameterInstanceRef(
            ref=XtcePath("/System/Voltage"), instance=-2, use_calibrated_value=False
        )

    def _make_raw_model(self, version: XtceVersion) -> object:
        """Build the corresponding raw parameter instance reference."""
        return VERSION_MODULES[version].ParameterInstanceRefType(
            parameter_ref="/System/Voltage", instance=-2, use_calibrated_value=False
        )

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import all parameter instance fields from each version."""
        self._assert_from_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export all parameter instance fields to each version."""
        self._assert_to_xsdata(version)

    def test_defaults(self) -> None:
        """Default to the current calibrated instance."""
        model = xtce.ParameterInstanceRef(ref=XtcePath("Voltage"))

        assert model.instance == 0
        assert model.use_calibrated_value is True

    @pytest.mark.parametrize("instance", [-1, 0, 1])
    def test_accepts_past_current_and_future_instances(self, instance: int) -> None:
        """Accept negative, zero, and positive instance offsets."""
        assert (
            xtce.ParameterInstanceRef(
                ref=XtcePath("Voltage"), instance=instance
            ).instance
            == instance
        )

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_round_trip(self, version: XtceVersion) -> None:
        """Preserve the reference and instance fields through each version."""
        model = self._make_model()

        assert (
            xtce.ParameterInstanceRef.from_xsdata(model.to_xsdata(version), version)
            == model
        )


class TestArgumentInstanceRef(VersionedModelTestMixin[xtce.ArgumentInstanceRef]):
    """Test `xtce.ArgumentInstanceRef`."""

    def _make_model(self) -> xtce.ArgumentInstanceRef:
        """Build an argument reference using a raw value."""
        return xtce.ArgumentInstanceRef(ref="CommandArg", use_calibrated_value=False)

    def _make_raw_model(self, version: XtceVersion) -> object:
        """Build the corresponding raw argument reference."""
        return VERSION_MODULES[version].ArgumentInstanceRefType(
            argument_ref="CommandArg", use_calibrated_value=False
        )

    @pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import the argument reference from each supported version."""
        self._assert_from_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export the argument reference to each supported version."""
        self._assert_to_xsdata(version)

    @pytest.mark.parametrize(
        "ref", ["Arg1", "CommandArg", "payload_arg_12", "Arg[2].member"]
    )
    def test_accepts_valid_argument_references(self, ref: str) -> None:
        """Accept names and expanded argument references."""
        assert xtce.ArgumentInstanceRef(ref=ref).ref == ref

    @pytest.mark.parametrize(
        "ref", ["", ".", "..", "/", ":", "\t", "path/arg", "/Arg", "Arg:", "Arg[abc]"]
    )
    def test_rejects_invalid_argument_references(self, ref: str) -> None:
        """Reject malformed or path-qualified argument references."""
        with pytest.raises(ValidationError) as error:
            xtce.ArgumentInstanceRef(ref=ref)

        assert error.value.errors()[0]["loc"] == ("ref",)
        assert error.value.errors()[0]["type"] == "string_pattern_mismatch"

    def test_requires_reference(self) -> None:
        """Require an argument reference."""
        with pytest.raises(ValidationError) as error:
            xtce.ArgumentInstanceRef()  # type: ignore[reportCallIssue]

        assert error.value.errors()[0]["loc"] == ("ref",)
        assert error.value.errors()[0]["type"] == "missing"

    def test_defaults_to_calibrated_value(self) -> None:
        """Default to the calibrated argument value."""
        assert xtce.ArgumentInstanceRef(ref="Arg1").use_calibrated_value is True

    def test_json_schema_exposes_pattern(self) -> None:
        """Expose the argument-reference pattern in the schema."""
        ref = xtce.ArgumentInstanceRef.model_json_schema()["properties"]["ref"]

        assert ref["pattern"] == rf"^{EXPD_NAME_REF_NO_PATH}$"

    def test_from_xsdata_rejects_v1_1(self) -> None:
        """Reject importing an argument reference as XTCE 1.1."""
        raw = xtce_1_2.ArgumentInstanceRefType(argument_ref="Arg1")

        with pytest.raises(XtceUnsupportedError):
            xtce.ArgumentInstanceRef.from_xsdata(raw, XtceVersion.V1_1)

    @pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
    def test_from_xsdata_rejects_path_qualified_argument(
        self, version: XtceVersion
    ) -> None:
        """Reject a path-qualified argument reference when importing."""
        raw = VERSION_MODULES[version].ArgumentInstanceRefType(argument_ref="path/arg")

        with pytest.raises(ValidationError) as error:
            xtce.ArgumentInstanceRef.from_xsdata(raw, version)

        assert error.value.errors()[0]["loc"] == ("ref",)
        assert error.value.errors()[0]["type"] == "string_pattern_mismatch"

    def test_to_xsdata_rejects_v1_1(self) -> None:
        """Reject exporting an argument reference as XTCE 1.1."""
        with pytest.raises(XtceUnsupportedError):
            self._make_model().to_xsdata(XtceVersion.V1_1)

    @pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
    def test_round_trip(self, version: XtceVersion) -> None:
        """Preserve the argument reference through supported versions."""
        model = self._make_model()

        assert (
            xtce.ArgumentInstanceRef.from_xsdata(model.to_xsdata(version), version)
            == model
        )


class TestInputParameterInstanceRef(
    VersionedModelTestMixin[xtce.InputParameterInstanceRef]
):
    """Test `xtce.InputParameterInstanceRef`."""

    def _make_model(self) -> xtce.InputParameterInstanceRef:
        """Build an input reference with non-default instance fields."""
        return xtce.InputParameterInstanceRef(
            ref=XtcePath("/System/Voltage"),
            instance=-1,
            use_calibrated_value=False,
            input_name="VoltageInput",
        )

    def _make_raw_model(self, version: XtceVersion) -> object:
        """Build the corresponding version-specific input reference."""
        module = VERSION_MODULES[version]
        raw_type = (
            module.InputAlgorithmType.InputSet.ParameterInstanceRef
            if version is XtceVersion.V1_1
            else module.InputParameterInstanceRefType
        )
        return raw_type(
            parameter_ref="/System/Voltage",
            instance=-1,
            use_calibrated_value=False,
            input_name="VoltageInput",
        )

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import all input reference fields from each version."""
        self._assert_from_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export all input reference fields to each version."""
        self._assert_to_xsdata(version)

    def test_defaults_input_name(self) -> None:
        """Default an omitted input name to `None`."""
        assert (
            xtce.InputParameterInstanceRef(ref=XtcePath("Voltage")).input_name is None
        )

    def test_validate_semantics_tracks_source(self) -> None:
        """Include the model source when validating through the public entry point."""
        model = xtce.InputParameterInstanceRef(ref=XtcePath("Missing"))
        report = ValidationReport[XtceSemanticError](title="Reference validation")

        model.validate_semantics(report, XtceRegistry(), XtcePath("/System"))

        assert len(report.errors) == 1
        assert report.errors[0].source == ("InputParameterInstanceRef",)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    @pytest.mark.parametrize("input_name", [None, "VoltageInput"])
    def test_round_trip(self, version: XtceVersion, input_name: str | None) -> None:
        """Preserve an absent or populated input name through each version."""
        model = xtce.InputParameterInstanceRef(
            ref=XtcePath("/System/Voltage"), input_name=input_name
        )

        assert (
            xtce.InputParameterInstanceRef.from_xsdata(
                model.to_xsdata(version), version
            )
            == model
        )


class TestContainerRef(VersionedModelTestMixin[xtce.ContainerRef]):
    """Test `xtce.ContainerRef`."""

    def _make_model(self) -> xtce.ContainerRef:
        """Build a container reference."""
        return xtce.ContainerRef(ref=XtcePath("/System/Container"))

    def _make_raw_model(self, version: XtceVersion) -> object:
        """Build the corresponding raw container reference."""
        return VERSION_MODULES[version].ContainerRefType(
            container_ref="/System/Container"
        )

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import a container reference from each version."""
        self._assert_from_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export a container reference to each version."""
        self._assert_to_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_round_trip(self, version: XtceVersion) -> None:
        """Preserve the container path through each version."""
        model = self._make_model()

        assert xtce.ContainerRef.from_xsdata(model.to_xsdata(version), version) == model


class TestServiceRef(VersionedModelTestMixin[xtce.ServiceRef]):
    """Test `xtce.ServiceRef`."""

    def _make_model(self) -> xtce.ServiceRef:
        """Build a service reference."""
        return xtce.ServiceRef(ref=XtcePath("/System/Service"))

    def _make_raw_model(self, version: XtceVersion) -> object:
        """Build the corresponding raw service reference."""
        return VERSION_MODULES[version].ServiceRefType(service_ref="/System/Service")

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import a service reference from each version."""
        self._assert_from_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export a service reference to each version."""
        self._assert_to_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_round_trip(self, version: XtceVersion) -> None:
        """Preserve the service path through each version."""
        model = self._make_model()

        assert xtce.ServiceRef.from_xsdata(model.to_xsdata(version), version) == model

    def test_accepts_resolved_service(self) -> None:
        """Accept a registry result whose target is a service."""
        registry = MagicMock(spec=XtceRegistry)
        registry.resolve.return_value.target = xtce.Service(name="Service")

        report = _validate_reference(self._make_model(), registry)

        assert report.is_valid
        registry.resolve.assert_called_once_with(
            XtcePath("/System/Service"), XtcePath("/System")
        )


class TestStreamRef(VersionedModelTestMixin[xtce.StreamRef]):
    """Test `xtce.StreamRef`."""

    def _make_model(self) -> xtce.StreamRef:
        """Build a stream reference."""
        return xtce.StreamRef(ref=XtcePath("/System/Stream"))

    def _make_raw_model(self, version: XtceVersion) -> object:
        """Build the corresponding raw stream reference."""
        return VERSION_MODULES[version].StreamRefType(stream_ref="/System/Stream")

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import a stream reference from each version."""
        self._assert_from_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export a stream reference to each version."""
        self._assert_to_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_round_trip(self, version: XtceVersion) -> None:
        """Preserve the stream path through each version."""
        model = self._make_model()

        assert xtce.StreamRef.from_xsdata(model.to_xsdata(version), version) == model


class TestParameterReferenceSemantics:
    """Test standalone and output parameter reference semantics."""

    @pytest.mark.parametrize("model_type", [xtce.ParameterRef, xtce.OutputParameterRef])
    @pytest.mark.parametrize("ref", ["/System/Parameter", "Parameter"])
    def test_accepts_resolved_parameter(
        self,
        model_type: type[xtce.ParameterRef],
        ref: str,
        reference_registry: XtceRegistry,
    ) -> None:
        """Accept absolute and relative references to a parameter."""
        report = _validate_reference(model_type(ref=XtcePath(ref)), reference_registry)

        assert report.is_valid

    @pytest.mark.parametrize("model_type", [xtce.ParameterRef, xtce.OutputParameterRef])
    @pytest.mark.parametrize("ref", ["/System/Array[2]", "/System/Aggregate.member"])
    def test_reports_expanded_and_unresolved_references(
        self,
        model_type: type[xtce.ParameterRef],
        ref: str,
        reference_registry: XtceRegistry,
    ) -> None:
        """Report both prohibited expanded paths and failed resolution."""
        report = _validate_reference(model_type(ref=XtcePath(ref)), reference_registry)

        assert len(report.errors) == 2
        assert "contains an array index or aggregate member" in report.errors[0].message
        assert "does not resolve to a valid object" in report.errors[1].message

    @pytest.mark.parametrize("model_type", [xtce.ParameterRef, xtce.OutputParameterRef])
    def test_reports_missing_target(
        self, model_type: type[xtce.ParameterRef], reference_registry: XtceRegistry
    ) -> None:
        """Report an unresolvable parameter reference."""
        report = _validate_reference(
            model_type(ref=XtcePath("/System/Missing")), reference_registry
        )

        assert len(report.errors) == 1
        assert "does not resolve to a valid object" in report.errors[0].message
        assert "/System/Missing" in report.errors[0].message

    @pytest.mark.parametrize("model_type", [xtce.ParameterRef, xtce.OutputParameterRef])
    def test_reports_wrong_target_type(
        self, model_type: type[xtce.ParameterRef], reference_registry: XtceRegistry
    ) -> None:
        """Report a reference that resolves to a non-parameter target."""
        report = _validate_reference(
            model_type(ref=XtcePath("/System/Container")), reference_registry
        )

        assert len(report.errors) == 1
        assert "'SequenceContainer' type" in report.errors[0].message
        assert "'Parameter' type was expected" in report.errors[0].message


class TestSimpleReferencePaths:
    """Test path validation shared by container, service, and stream references."""

    @pytest.mark.parametrize(
        "model_type", [xtce.ContainerRef, xtce.ServiceRef, xtce.StreamRef]
    )
    @pytest.mark.parametrize("ref", ["Item", "/System/Item", "../Other/Item"])
    def test_accepts_valid_paths(
        self,
        model_type: type[xtce.ContainerRef | xtce.ServiceRef | xtce.StreamRef],
        ref: str,
    ) -> None:
        """Accept simple absolute and relative paths."""
        model = model_type(ref=XtcePath(ref))

        assert model.ref == XtcePath(ref)

    @pytest.mark.parametrize(
        "model_type", [xtce.ContainerRef, xtce.ServiceRef, xtce.StreamRef]
    )
    @pytest.mark.parametrize(
        "ref", [".", "..", "...", "/", "\t", "Array[2]", "Agg.member"]
    )
    def test_rejects_invalid_paths(
        self,
        model_type: type[xtce.ContainerRef | xtce.ServiceRef | xtce.StreamRef],
        ref: str,
    ) -> None:
        """Reject malformed paths and expanded array or aggregate references."""
        with pytest.raises(ValidationError) as error:
            model_type(ref=XtcePath(ref))

        assert error.value.errors()[0]["loc"] == ("ref",)

    @pytest.mark.parametrize(
        ("model_type", "examples"),
        [
            (
                xtce.ContainerRef,
                [
                    "/Telemetry/Power/PowerStatus",
                    "../Thermal/ThermalStatus",
                    "Command/ExecutionReport",
                ],
            ),
            (
                xtce.ServiceRef,
                ["/ConkSat/PowerService", "../ThermalService", "CommandService"],
            ),
            (
                xtce.StreamRef,
                ["/ConkSat/PowerStream", "../ThermalStream", "CommandStream"],
            ),
        ],
    )
    def test_json_schema_exposes_pattern_and_examples(
        self,
        model_type: type[xtce.ContainerRef | xtce.ServiceRef | xtce.StreamRef],
        examples: list[str],
    ) -> None:
        """Expose the appropriate simple-reference pattern and examples."""
        ref = model_type.model_json_schema()["properties"]["ref"]

        assert ref["pattern"] == NAME_REF_W_PATH
        assert ref["examples"] == examples


class TestSimpleReferenceSemantics:
    """Test container, service, and stream reference semantics."""

    @pytest.mark.parametrize(
        ("model_type", "ref"),
        [
            (xtce.ContainerRef, "/System/Container"),
            (xtce.StreamRef, "/System/Stream"),
        ],
    )
    def test_accepts_resolved_target(
        self,
        model_type: type[xtce.ContainerRef | xtce.StreamRef],
        ref: str,
        reference_registry: XtceRegistry,
    ) -> None:
        """Accept a resolved target of the expected type."""
        report = _validate_reference(model_type(ref=XtcePath(ref)), reference_registry)

        assert report.is_valid

    @pytest.mark.parametrize(
        "model_type", [xtce.ContainerRef, xtce.ServiceRef, xtce.StreamRef]
    )
    def test_reports_missing_target(
        self,
        model_type: type[xtce.ContainerRef | xtce.ServiceRef | xtce.StreamRef],
        reference_registry: XtceRegistry,
    ) -> None:
        """Report an unresolvable reference."""
        report = _validate_reference(
            model_type(ref=XtcePath("/System/Missing")), reference_registry
        )

        assert len(report.errors) == 1
        assert "does not resolve to a valid object" in report.errors[0].message
        assert "/System/Missing" in report.errors[0].message

    @pytest.mark.parametrize(
        ("model_type", "expected_type"),
        [
            (xtce.ContainerRef, "SequenceContainer"),
            (xtce.ServiceRef, "Service"),
            (xtce.StreamRef, "CustomStream"),
        ],
    )
    def test_reports_wrong_target_type(
        self,
        model_type: type[xtce.ContainerRef | xtce.ServiceRef | xtce.StreamRef],
        expected_type: str,
        reference_registry: XtceRegistry,
    ) -> None:
        """Report a reference that resolves to the wrong target type."""
        report = _validate_reference(
            model_type(ref=XtcePath("/System/Parameter")), reference_registry
        )

        assert len(report.errors) == 1
        assert "'Parameter' type" in report.errors[0].message
        assert f"'{expected_type}'" in report.errors[0].message
