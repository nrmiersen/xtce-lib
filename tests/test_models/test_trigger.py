"""Tests for the `xtce_lib.xtce.trigger` module."""

from decimal import Decimal

import pytest
from _versioned_model_tests import VersionedModelTestMixin
from constants import VERSION_MODULES, XtceTestVersions
from pydantic import ValidationError

from xtce_lib import (
    ValidationReport,
    XtcePath,
    XtceRegistry,
    XtceSemanticError,
    XtceVersion,
    xtce,
)
from xtce_lib.generated import xtce_1_1
from xtce_lib.xtce._base import XtceBaseModel
from xtce_lib.xtce._pattern import EXPD_NAME_REF_W_PATH, NAME_REF_W_PATH


@pytest.fixture
def trigger_registry() -> XtceRegistry:
    """Build a registry containing parameter and container targets."""
    registry = XtceRegistry()
    registry.register(
        XtcePath("/System/Parameter"),
        xtce.Parameter(name="Parameter", parameter_type_ref=XtcePath("ParameterType")),
    )
    registry.register(
        XtcePath("/System/Container"),
        xtce.SequenceContainer(name="Container", entries=[]),
    )
    return registry


def _validate_trigger(
    model: XtceBaseModel, registry: XtceRegistry
) -> ValidationReport[XtceSemanticError]:
    """Validate a trigger against the test scope."""
    report = ValidationReport[XtceSemanticError](title="Trigger validation")
    model._run_semantic_validation(report, registry, XtcePath("/System"))
    return report


def _raw_parameter_trigger(version: XtceVersion, ref: str) -> object:
    """Build a version-specific raw parameter trigger."""
    module = VERSION_MODULES[version]
    raw_type = (
        module.TriggerSetType.OnParameterUpdateTrigger
        if version is XtceVersion.V1_1
        else module.OnParameterUpdateTriggerType
    )
    return raw_type(parameter_ref=ref)


def _raw_container_trigger(version: XtceVersion, ref: str) -> object:
    """Build a version-specific raw container trigger."""
    module = VERSION_MODULES[version]
    raw_type = (
        module.TriggerSetType.OnContainerUpdateTrigger
        if version is XtceVersion.V1_1
        else module.OnContainerUpdateTriggerType
    )
    return raw_type(container_ref=ref)


def _raw_periodic_trigger(version: XtceVersion, rate: float) -> object:
    """Build a version-specific raw periodic trigger."""
    module = VERSION_MODULES[version]
    if version is XtceVersion.V1_1:
        return module.TriggerSetType.OnPeriodicRateTrigger(
            fire_rate_in_seconds=Decimal(str(rate))
        )
    return module.OnPeriodicRateTriggerType(fire_rate_in_seconds=rate)


class TestOnParameterUpdateTrigger(
    VersionedModelTestMixin[xtce.OnParameterUpdateTrigger]
):
    """Test `xtce.OnParameterUpdateTrigger`."""

    def _make_model(self) -> xtce.OnParameterUpdateTrigger:
        """Build a parameter update trigger."""
        return xtce.OnParameterUpdateTrigger(ref=XtcePath("/System/Parameter"))

    def _make_raw_model(self, version: XtceVersion) -> object:
        """Build the corresponding raw parameter trigger."""
        return _raw_parameter_trigger(version, "/System/Parameter")

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import a parameter trigger from each version."""
        self._assert_from_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export a parameter trigger to each version."""
        self._assert_to_xsdata(version)

    def test_json_schema_exposes_pattern_and_examples(self) -> None:
        """Expose the parameter path pattern and examples in the schema."""
        ref = xtce.OnParameterUpdateTrigger.model_json_schema()["properties"]["ref"]

        assert ref["pattern"] == EXPD_NAME_REF_W_PATH
        assert ref["examples"] == [
            "/ConkSat/Bus/BatteryVoltage",
            "../Bus/BatteryVoltage",
            "../Payload/Camera/ExposureTime",
        ]

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_round_trip(self, version: XtceVersion) -> None:
        """Preserve the parameter path through each version."""
        model = self._make_model()

        assert (
            xtce.OnParameterUpdateTrigger.from_xsdata(model.to_xsdata(version), version)
            == model
        )

    @pytest.mark.parametrize("ref", ["/System/Parameter", "Parameter"])
    def test_accepts_resolved_parameter(
        self, ref: str, trigger_registry: XtceRegistry
    ) -> None:
        """Accept absolute and relative references to a parameter."""
        report = _validate_trigger(
            xtce.OnParameterUpdateTrigger(ref=XtcePath(ref)), trigger_registry
        )

        assert report.is_valid

    @pytest.mark.parametrize("ref", ["/System/Array[2]", "/System/Aggregate.member"])
    def test_reports_expanded_and_unresolved_reference(
        self, ref: str, trigger_registry: XtceRegistry
    ) -> None:
        """Report an expanded path and its failed resolution."""
        report = _validate_trigger(
            xtce.OnParameterUpdateTrigger(ref=XtcePath(ref)), trigger_registry
        )

        assert len(report.errors) == 2
        assert "contains an array index or aggregate member" in report.errors[0].message
        assert "does not resolve to a valid object" in report.errors[1].message

    def test_reports_missing_target(self, trigger_registry: XtceRegistry) -> None:
        """Report an unresolvable parameter reference."""
        report = _validate_trigger(
            xtce.OnParameterUpdateTrigger(ref=XtcePath("/System/Missing")),
            trigger_registry,
        )

        assert len(report.errors) == 1
        assert "/System/Missing" in report.errors[0].message
        assert "does not resolve to a valid object" in report.errors[0].message

    def test_reports_wrong_target_type(self, trigger_registry: XtceRegistry) -> None:
        """Report a reference resolving to a non-parameter target."""
        report = _validate_trigger(
            xtce.OnParameterUpdateTrigger(ref=XtcePath("/System/Container")),
            trigger_registry,
        )

        assert len(report.errors) == 1
        assert "'SequenceContainer' type" in report.errors[0].message
        assert "'Parameter' type was expected" in report.errors[0].message


class TestOnContainerUpdateTrigger(
    VersionedModelTestMixin[xtce.OnContainerUpdateTrigger]
):
    """Test `xtce.OnContainerUpdateTrigger`."""

    def _make_model(self) -> xtce.OnContainerUpdateTrigger:
        """Build a container update trigger."""
        return xtce.OnContainerUpdateTrigger(ref=XtcePath("/System/Container"))

    def _make_raw_model(self, version: XtceVersion) -> object:
        """Build the corresponding raw container trigger."""
        return _raw_container_trigger(version, "/System/Container")

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import a container trigger from each version."""
        self._assert_from_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export a container trigger to each version."""
        self._assert_to_xsdata(version)

    @pytest.mark.parametrize("ref", ["/System/Array[2]", "/System/Aggregate.member"])
    def test_rejects_expanded_paths(self, ref: str) -> None:
        """Reject array and aggregate container paths."""
        with pytest.raises(ValidationError) as error:
            xtce.OnContainerUpdateTrigger(ref=XtcePath(ref))

        assert error.value.errors()[0]["loc"] == ("ref",)

    def test_json_schema_exposes_pattern_and_examples(self) -> None:
        """Expose the container path pattern and examples in the schema."""
        ref = xtce.OnContainerUpdateTrigger.model_json_schema()["properties"]["ref"]

        assert ref["pattern"] == NAME_REF_W_PATH
        assert ref["examples"] == [
            "/Telemetry/Power/PowerStatus",
            "../Thermal/ThermalStatus",
            "Command/ExecutionReport",
        ]

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_round_trip(self, version: XtceVersion) -> None:
        """Preserve the container path through each version."""
        model = self._make_model()

        assert (
            xtce.OnContainerUpdateTrigger.from_xsdata(model.to_xsdata(version), version)
            == model
        )

    @pytest.mark.parametrize("ref", ["/System/Container", "Container"])
    def test_accepts_resolved_container(
        self, ref: str, trigger_registry: XtceRegistry
    ) -> None:
        """Accept absolute and relative references to a sequence container."""
        report = _validate_trigger(
            xtce.OnContainerUpdateTrigger(ref=XtcePath(ref)), trigger_registry
        )

        assert report.is_valid

    def test_reports_missing_target(self, trigger_registry: XtceRegistry) -> None:
        """Report an unresolvable container reference."""
        report = _validate_trigger(
            xtce.OnContainerUpdateTrigger(ref=XtcePath("/System/Missing")),
            trigger_registry,
        )

        assert len(report.errors) == 1
        assert "/System/Missing" in report.errors[0].message
        assert "does not resolve to a valid object" in report.errors[0].message

    def test_reports_wrong_target_type(self, trigger_registry: XtceRegistry) -> None:
        """Report a reference resolving to a non-container target."""
        report = _validate_trigger(
            xtce.OnContainerUpdateTrigger(ref=XtcePath("/System/Parameter")),
            trigger_registry,
        )

        assert len(report.errors) == 1
        assert "'Parameter' type" in report.errors[0].message
        assert "'SequenceContainer' type was expected" in report.errors[0].message


class TestTriggerPaths:
    """Test path validation shared by update triggers."""

    @pytest.mark.parametrize(
        "model_type", [xtce.OnParameterUpdateTrigger, xtce.OnContainerUpdateTrigger]
    )
    @pytest.mark.parametrize("ref", ["Item", "/System/Item", "../Other/Item"])
    def test_accepts_paths(
        self,
        model_type: type[xtce.OnParameterUpdateTrigger | xtce.OnContainerUpdateTrigger],
        ref: str,
    ) -> None:
        """Accept simple absolute and relative paths as strings or XTCE paths."""
        assert model_type(ref=XtcePath(ref)).ref == XtcePath(ref)
        assert model_type.model_validate({"ref": ref}).ref == XtcePath(ref)

    @pytest.mark.parametrize(
        "model_type", [xtce.OnParameterUpdateTrigger, xtce.OnContainerUpdateTrigger]
    )
    @pytest.mark.parametrize("ref", [".", "..", "...", "/", "\t"])
    def test_rejects_invalid_paths(
        self,
        model_type: type[xtce.OnParameterUpdateTrigger | xtce.OnContainerUpdateTrigger],
        ref: str,
    ) -> None:
        """Reject malformed update trigger paths."""
        with pytest.raises(ValidationError) as error:
            model_type(ref=XtcePath(ref))

        assert error.value.errors()[0]["loc"] == ("ref",)

    @pytest.mark.parametrize(
        "model_type", [xtce.OnParameterUpdateTrigger, xtce.OnContainerUpdateTrigger]
    )
    def test_requires_path(
        self,
        model_type: type[xtce.OnParameterUpdateTrigger | xtce.OnContainerUpdateTrigger],
    ) -> None:
        """Require a reference path."""
        with pytest.raises(ValidationError) as error:
            model_type.model_validate({})

        assert error.value.errors()[0]["loc"] == ("ref",)
        assert error.value.errors()[0]["type"] == "missing"

    @pytest.mark.parametrize(
        "model_type", [xtce.OnParameterUpdateTrigger, xtce.OnContainerUpdateTrigger]
    )
    def test_rejects_non_string_path(
        self,
        model_type: type[xtce.OnParameterUpdateTrigger | xtce.OnContainerUpdateTrigger],
    ) -> None:
        """Reject a non-string reference."""
        with pytest.raises(ValidationError) as error:
            model_type.model_validate({"ref": 123})

        assert error.value.errors()[0]["loc"] == ("ref",)


class TestOnPeriodicRateTrigger(VersionedModelTestMixin[xtce.OnPeriodicRateTrigger]):
    """Test `xtce.OnPeriodicRateTrigger`."""

    def _make_model(self) -> xtce.OnPeriodicRateTrigger:
        """Build a periodic trigger with an integral rate."""
        return xtce.OnPeriodicRateTrigger(fire_rate_sec=5.0)

    def _make_raw_model(self, version: XtceVersion) -> object:
        """Build the corresponding raw periodic trigger."""
        return _raw_periodic_trigger(version, 5.0)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import an integral periodic rate from each version."""
        self._assert_from_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export an integral periodic rate to each version."""
        self._assert_to_xsdata(version)

    @pytest.mark.parametrize("rate", [0.0, 0.5, 1.0, 100.0])
    def test_accepts_non_negative_rates(self, rate: float) -> None:
        """Accept zero and positive periodic rates."""
        assert xtce.OnPeriodicRateTrigger(fire_rate_sec=rate).fire_rate_sec == rate

    def test_requires_rate(self) -> None:
        """Require a periodic rate."""
        with pytest.raises(ValidationError) as error:
            xtce.OnPeriodicRateTrigger()  # type: ignore[reportCallIssue]

        assert error.value.errors()[0]["loc"] == ("fire_rate_sec",)
        assert error.value.errors()[0]["type"] == "missing"

    def test_rejects_negative_rate(self) -> None:
        """Reject a negative periodic rate."""
        with pytest.raises(ValidationError) as error:
            xtce.OnPeriodicRateTrigger(fire_rate_sec=-0.1)

        assert error.value.errors()[0]["loc"] == ("fire_rate_sec",)
        assert error.value.errors()[0]["type"] == "greater_than_equal"

    def test_rejects_non_numeric_rate(self) -> None:
        """Reject a non-numeric periodic rate."""
        with pytest.raises(ValidationError) as error:
            xtce.OnPeriodicRateTrigger.model_validate({"fire_rate_sec": "fast"})

        assert error.value.errors()[0]["loc"] == ("fire_rate_sec",)
        assert error.value.errors()[0]["type"] == "float_parsing"

    @pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
    def test_maps_fractional_rate(self, version: XtceVersion) -> None:
        """Import and export a fractional rate in XTCE 1.2 and later."""
        raw = _raw_periodic_trigger(version, 7.5)
        model = xtce.OnPeriodicRateTrigger(fire_rate_sec=7.5)

        assert xtce.OnPeriodicRateTrigger.from_xsdata(raw, version) == model
        assert model.to_xsdata(version) == raw

    @pytest.mark.parametrize("rate", [0.1, 0.125, 7.5])
    def test_v1_1_fractional_rate_conversion(self, rate: float) -> None:
        """Preserve fractional rates when importing and exporting XTCE 1.1."""
        model = xtce.OnPeriodicRateTrigger(fire_rate_sec=rate)
        raw = xtce_1_1.TriggerSetType.OnPeriodicRateTrigger(
            fire_rate_in_seconds=Decimal(str(rate))
        )

        assert model.to_xsdata(XtceVersion.V1_1) == raw
        assert xtce.OnPeriodicRateTrigger.from_xsdata(raw, XtceVersion.V1_1) == model

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_round_trip(self, version: XtceVersion) -> None:
        """Preserve an integral periodic rate through each version."""
        model = self._make_model()

        assert (
            xtce.OnPeriodicRateTrigger.from_xsdata(model.to_xsdata(version), version)
            == model
        )

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_round_trip_fractional_rate(self, version: XtceVersion) -> None:
        """Preserve a fractional rate through each version."""
        model = xtce.OnPeriodicRateTrigger(fire_rate_sec=7.5)

        assert (
            xtce.OnPeriodicRateTrigger.from_xsdata(model.to_xsdata(version), version)
            == model
        )


class TestTriggerSet(VersionedModelTestMixin[xtce.TriggerSet]):
    """Test `xtce.TriggerSet`."""

    def _make_model(self) -> xtce.TriggerSet:
        """Build a named trigger set with all trigger types."""
        return xtce.TriggerSet(
            triggers=[
                xtce.OnParameterUpdateTrigger(ref=XtcePath("/System/Parameter")),
                xtce.OnPeriodicRateTrigger(fire_rate_sec=5.0),
                xtce.OnContainerUpdateTrigger(ref=XtcePath("/System/Container")),
                xtce.OnParameterUpdateTrigger(ref=XtcePath("/System/OtherParameter")),
            ],
            name="Acquisition",
            trigger_rate=3,
        )

    def _make_raw_model(self, version: XtceVersion) -> object:
        """Build the corresponding raw trigger set in the same order."""
        return VERSION_MODULES[version].TriggerSetType(
            choice=[
                _raw_parameter_trigger(version, "/System/Parameter"),
                _raw_periodic_trigger(version, 5.0),
                _raw_container_trigger(version, "/System/Container"),
                _raw_parameter_trigger(version, "/System/OtherParameter"),
            ],
            name="Acquisition",
            trigger_rate=3,
        )

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import ordered mixed triggers and metadata from each version."""
        self._assert_from_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export ordered mixed triggers and metadata to each version."""
        self._assert_to_xsdata(version)

    def test_defaults(self) -> None:
        """Default to an empty, unnamed trigger set with rate one."""
        model = xtce.TriggerSet()

        assert model.triggers == []
        assert model.name is None
        assert model.trigger_rate == 1

    def test_default_trigger_lists_are_independent(self) -> None:
        """Keep default trigger lists independent between sets."""
        first = xtce.TriggerSet()
        second = xtce.TriggerSet()
        first.triggers.append(xtce.OnPeriodicRateTrigger(fire_rate_sec=1.0))

        assert second.triggers == []

    @pytest.mark.parametrize("rate", [0, 1, 5])
    def test_accepts_non_negative_trigger_rate(self, rate: int) -> None:
        """Accept zero and positive trigger limits."""
        assert xtce.TriggerSet(trigger_rate=rate).trigger_rate == rate

    def test_rejects_negative_trigger_rate(self) -> None:
        """Reject a negative trigger limit."""
        with pytest.raises(ValidationError) as error:
            xtce.TriggerSet(trigger_rate=-1)

        assert error.value.errors()[0]["loc"] == ("trigger_rate",)
        assert error.value.errors()[0]["type"] == "greater_than_equal"

    def test_rejects_invalid_trigger(self) -> None:
        """Reject an invalid item in the trigger collection."""
        with pytest.raises(ValidationError) as error:
            xtce.TriggerSet.model_validate({"triggers": [42]})

        assert all(item["loc"][:2] == ("triggers", 0) for item in error.value.errors())

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_imports_empty_set(self, version: XtceVersion) -> None:
        """Import an empty trigger set from each version."""
        raw = VERSION_MODULES[version].TriggerSetType()

        assert xtce.TriggerSet.from_xsdata(raw, version) == xtce.TriggerSet()

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_exports_empty_set(self, version: XtceVersion) -> None:
        """Export an empty trigger set to each version."""
        assert (
            xtce.TriggerSet().to_xsdata(version)
            == VERSION_MODULES[version].TriggerSetType()
        )

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_round_trip(self, version: XtceVersion) -> None:
        """Preserve trigger types, order, and metadata through each version."""
        model = self._make_model()

        assert xtce.TriggerSet.from_xsdata(model.to_xsdata(version), version) == model

    def test_v1_1_nested_fractional_rate(self) -> None:
        """Preserve a fractional periodic rate nested in a trigger set."""
        model = xtce.TriggerSet(
            triggers=[xtce.OnPeriodicRateTrigger(fire_rate_sec=0.1)]
        )
        raw = xtce_1_1.TriggerSetType(
            choice=[
                xtce_1_1.TriggerSetType.OnPeriodicRateTrigger(
                    fire_rate_in_seconds=Decimal("0.1")
                )
            ]
        )
        assert xtce.TriggerSet.from_xsdata(raw, XtceVersion.V1_1) == model
        assert model.to_xsdata(XtceVersion.V1_1) == raw

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_round_trip_empty(self, version: XtceVersion) -> None:
        """Preserve an empty trigger set through each version."""
        model = xtce.TriggerSet()

        assert xtce.TriggerSet.from_xsdata(model.to_xsdata(version), version) == model

    def test_accepts_resolved_triggers(self, trigger_registry: XtceRegistry) -> None:
        """Accept a set containing valid parameter, container, and periodic triggers."""
        model = xtce.TriggerSet(
            triggers=[
                xtce.OnParameterUpdateTrigger(ref=XtcePath("/System/Parameter")),
                xtce.OnContainerUpdateTrigger(ref=XtcePath("/System/Container")),
                xtce.OnPeriodicRateTrigger(fire_rate_sec=1.0),
            ]
        )

        assert _validate_trigger(model, trigger_registry).is_valid

    def test_collects_errors_from_multiple_triggers(
        self, trigger_registry: XtceRegistry
    ) -> None:
        """Collect semantic errors from each invalid child trigger."""
        model = xtce.TriggerSet(
            triggers=[
                xtce.OnParameterUpdateTrigger(ref=XtcePath("/System/MissingParameter")),
                xtce.OnContainerUpdateTrigger(ref=XtcePath("/System/MissingContainer")),
            ]
        )

        report = _validate_trigger(model, trigger_registry)

        assert len(report.errors) == 2
        assert "/System/MissingParameter" in report.errors[0].message
        assert "/System/MissingContainer" in report.errors[1].message
