"""Tests for the `xtce_lib.xtce.alarm` module."""

import logging

import pytest
from _versioned_model_tests import VersionedModelTestMixin
from constants import VERSION_MODULES, XtceTestVersions
from pydantic import ValidationError

from xtce_lib import (
    DowngradePolicy,
    XtceDatabase,
    XtceDowngradeError,
    XtcePath,
    XtceUnsupportedError,
    XtceVersion,
    xtce,
)
from xtce_lib.common.validation import ValidationReport, XtceSemanticError
from xtce_lib.common.xtce_registry import XtceRegistry


def _make_criteria(value: int) -> xtce.MatchCriteria:
    """Build a `xtce.MatchCriteria` with the given value."""
    return xtce.MatchCriteria(
        criteria=xtce.Comparison(
            ref=XtcePath("/System/Parameter"),
            value=value,
        )
    )


def _make_alarm_conditions() -> xtce.AlarmConditions:
    """Build a `xtce.AlarmConditions` with unique criteria at each alarm level."""
    return xtce.AlarmConditions(
        watch_alarm=_make_criteria(1),
        warning_alarm=_make_criteria(2),
        distress_alarm=_make_criteria(3),
        critical_alarm=_make_criteria(4),
        severe_alarm=_make_criteria(5),
    )


def _make_float_range(min_inclusive: float = 0.0) -> xtce.FloatRange:
    """Build a float range with the given lower bound."""
    return xtce.FloatRange(min_inclusive=min_inclusive)


def _validate_alarm_ranges(
    model: xtce.AlarmRanges,
) -> ValidationReport[XtceSemanticError]:
    """Run semantic validation for an alarm-ranges model."""
    report = ValidationReport[XtceSemanticError](title="Semantic Validation")
    model._run_semantic_validation(report, XtceRegistry(), XtcePath("/System"))
    return report


def _make_context_match() -> xtce.ContextMatch:
    """Build a context match with a single comparison."""
    return xtce.ContextMatch(
        criteria=xtce.Comparison(
            ref=XtcePath("/System/Parameter"),
            value=42,
        )
    )


def _make_raw_alarm_conditions(version: XtceVersion) -> object:
    """Build a raw `AlarmConditionsType` for the given version."""
    module = VERSION_MODULES[version]

    def criteria(value: int) -> object:
        return module.MatchCriteriaType(
            choice=module.ComparisonType(
                parameter_ref="/System/Parameter",
                value=str(value),
            )
        )

    return module.AlarmConditionsType(
        watch_alarm=criteria(1),
        warning_alarm=criteria(2),
        distress_alarm=criteria(3),
        critical_alarm=criteria(4),
        severe_alarm=criteria(5),
    )


def _make_raw_comparison(version: XtceVersion) -> object:
    module = VERSION_MODULES[version]
    return module.ComparisonType(
        parameter_ref="/System/Parameter",
        value="42",
    )


def _make_raw_match_criteria(version: XtceVersion) -> object:
    module = VERSION_MODULES[version]
    return module.MatchCriteriaType(choice=_make_raw_comparison(version))


def _make_raw_context_match(version: XtceVersion) -> object:
    if version is XtceVersion.V1_1:
        return _make_raw_match_criteria(version)

    module = VERSION_MODULES[version]
    return module.ContextMatchType(choice=_make_raw_comparison(version))


def _make_raw_float_range(version: XtceVersion, min_inclusive: float) -> object:
    module = VERSION_MODULES[version]
    return module.FloatRangeType(min_inclusive=min_inclusive)


def _make_raw_alarm_ranges(
    version: XtceVersion,
    ranges: dict[str, float],
) -> object:
    module = VERSION_MODULES[version]
    kwargs = {
        name: _make_raw_float_range(version, minimum)
        for name, minimum in ranges.items()
    }

    return module.AlarmRangesType(**kwargs)


def _make_raw_change_alarm_ranges(version: XtceVersion) -> object:
    module = VERSION_MODULES[version]
    ranges = {"watch_range": _make_raw_float_range(version, 1.0)}

    if version is XtceVersion.V1_1:
        return module.NumericAlarmType.ChangeAlarmRanges(
            **ranges,
            change_type=module.ChangeAlarmRangesChangeType("changePerSample"),
            change_basis=module.ChangeAlarmRangesChangeBasis("percentageChange"),
            span_of_interest_in_samples=5,
            span_of_interest_in_seconds=2.5,
        )

    return module.ChangeAlarmRangesType(
        **ranges,
        change_type=module.ChangeSpanType("changePerSample"),
        change_basis=module.ChangeBasisType("percentageChange"),
        span_of_interest_in_samples=5,
        span_of_interest_in_seconds=2.5,
    )


def _make_raw_time_alarm_ranges(
    version: XtceVersion,
    ranges: dict[str, float],
    time_units: xtce.TimeUnits = xtce.TimeUnits.SECONDS,
) -> object:
    module = VERSION_MODULES[version]
    kwargs = {
        name: _make_raw_float_range(version, minimum)
        for name, minimum in ranges.items()
    }
    kwargs["time_units"] = module.TimeUnitsType(time_units.value)

    return module.TimeAlarmRangesType(**kwargs)


def _make_raw_alarm_multi_ranges(version: XtceVersion) -> object:
    module = VERSION_MODULES[version]
    return module.AlarmMultiRangesType(
        range=[
            module.MultiRangeType(
                min_inclusive=1.0,
                level=module.ConcernLevelsType("warning"),
            ),
            module.MultiRangeType(
                max_inclusive=10.0,
                range_form=module.RangeFormType("inside"),
                level=module.ConcernLevelsType("critical"),
            ),
        ]
    )


def _make_raw_string_alarm_level(
    version: XtceVersion,
    level: xtce.ConcernLevel,
    match_pattern: str,
) -> object:
    module = VERSION_MODULES[version]
    if version is XtceVersion.V1_1:
        alarm_level_type = module.AlarmLevels
        alarm_level = alarm_level_type(level.value)
        return module.StringAlarmType.StringAlarmList.StringAlarm(
            alarm_level=alarm_level,
            match_pattern=match_pattern,
        )

    return module.StringAlarmLevelType(
        alarm_level=module.ConcernLevelsType(level.value),
        match_pattern=match_pattern,
    )


def _make_raw_enumeration_alarm_level(
    version: XtceVersion,
    level: xtce.ConcernLevel,
    enumeration_label: str,
) -> object:
    module = VERSION_MODULES[version]
    if version is XtceVersion.V1_1:
        return module.EnumerationAlarmType.EnumerationAlarmList.EnumerationAlarm(
            alarm_level=module.AlarmLevels(level.value),
            enumeration_value=enumeration_label,
        )

    return module.EnumerationAlarmLevelType(
        alarm_level=module.ConcernLevelsType(level.value),
        enumeration_label=enumeration_label,
    )


def _make_raw_string_alarm_list(version: XtceVersion) -> object:
    module = VERSION_MODULES[version]
    alarms = [
        _make_raw_string_alarm_level(version, xtce.ConcernLevel.WARNING, "^WARN.*"),
        _make_raw_string_alarm_level(version, xtce.ConcernLevel.CRITICAL, "^CRIT.*"),
    ]

    if version is XtceVersion.V1_1:
        return module.StringAlarmType.StringAlarmList(string_alarm=alarms)

    return module.StringAlarmListType(string_alarm=alarms)


def _make_raw_enumeration_alarm_list(version: XtceVersion) -> object:
    module = VERSION_MODULES[version]
    alarms = [
        _make_raw_enumeration_alarm_level(version, xtce.ConcernLevel.WARNING, "ARMED"),
        _make_raw_enumeration_alarm_level(version, xtce.ConcernLevel.SEVERE, "FAULT"),
    ]

    if version is XtceVersion.V1_1:
        return module.EnumerationAlarmType.EnumerationAlarmList(
            enumeration_alarm=alarms
        )

    return module.EnumerationAlarmListType(enumeration_alarm=alarms)


def _make_raw_alarm_kwargs(
    version: XtceVersion,
    min_violations: int = 1,
) -> dict[str, object]:
    kwargs: dict[str, object] = {"min_violations": min_violations}
    if version is not XtceVersion.V1_1:
        kwargs["min_conformance"] = min_violations
    if version is XtceVersion.V1_3:
        kwargs["disabled"] = False
    return kwargs


class TestAlarmConditions(VersionedModelTestMixin[xtce.AlarmConditions]):
    """Test `xtce.AlarmConditions`."""

    def _make_model(self) -> xtce.AlarmConditions:
        return _make_alarm_conditions()

    def _make_raw_model(self, version: XtceVersion) -> object:
        return _make_raw_alarm_conditions(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import alarm conditions from a version's raw object."""
        self._assert_from_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export alarm conditions to a version's raw object."""
        self._assert_to_xsdata(version)

    def test_defaults(self) -> None:
        """Each alarm level is optional and defaults to None."""
        model = xtce.AlarmConditions()

        assert model.watch_alarm is None
        assert model.warning_alarm is None
        assert model.distress_alarm is None
        assert model.critical_alarm is None
        assert model.severe_alarm is None

    def test_accepts_conditions(self) -> None:
        """Each alarm level retains its given match criteria."""
        model = _make_alarm_conditions()

        assert model.watch_alarm == _make_criteria(1)
        assert model.warning_alarm == _make_criteria(2)
        assert model.distress_alarm == _make_criteria(3)
        assert model.critical_alarm == _make_criteria(4)
        assert model.severe_alarm == _make_criteria(5)

    @pytest.mark.parametrize(
        "field",
        (
            "watch_alarm",
            "warning_alarm",
            "distress_alarm",
            "critical_alarm",
            "severe_alarm",
        ),
    )
    def test_rejects_invalid_condition(self, field: str) -> None:
        """Every alarm level rejects values that cannot be match criteria."""
        with pytest.raises(ValidationError) as error:
            xtce.AlarmConditions(**{field: 42})  # type: ignore[arg-type]

        assert error.value.errors()[0]["loc"] == (field,)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_round_trip(self, version: XtceVersion) -> None:
        """Preserve every condition through a versioned round trip."""
        original = _make_alarm_conditions()

        round_tripped = xtce.AlarmConditions.from_xsdata(
            original.to_xsdata(version), version
        )

        assert round_tripped == original

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_round_trip_empty(self, version: XtceVersion) -> None:
        """Preserve an alarm with no conditions."""
        original = xtce.AlarmConditions()

        round_tripped = xtce.AlarmConditions.from_xsdata(
            original.to_xsdata(version), version
        )

        assert round_tripped == original


class TestCustomAlarm(VersionedModelTestMixin[xtce.CustomAlarm]):
    """Test `xtce.CustomAlarm`."""

    def _make_model(self) -> xtce.CustomAlarm:
        return xtce.CustomAlarm(
            name="MyCustomAlarm",
            description="A custom alarm",
            input_algorithm=xtce.InputAlgorithm(name="MyAlgorithm"),
        )

    def _make_raw_model(self, version: XtceVersion) -> object:
        module = VERSION_MODULES[version]
        return module.CustomAlarmType(
            name="MyCustomAlarm",
            short_description="A custom alarm",
            input_algorithm=module.InputAlgorithmType(name="MyAlgorithm"),
        )

    @pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export a custom alarm to its versioned raw type."""
        self._assert_to_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import a custom alarm from its versioned raw type."""
        self._assert_from_xsdata(version)

    def test_defaults_and_accepts_input_algorithm(self) -> None:
        """Accept a required input algorithm and default optional metadata."""
        model = xtce.CustomAlarm(
            input_algorithm=xtce.InputAlgorithm(name="MyAlgorithm")
        )

        assert model.name is None
        assert model.description is None
        assert model.ancillary_data == []
        assert model.input_algorithm == xtce.InputAlgorithm(name="MyAlgorithm")

    def test_rejects_missing_input_algorithm(self) -> None:
        """Require an input algorithm for a custom alarm."""
        with pytest.raises(ValidationError) as error:
            xtce.CustomAlarm()  # type: ignore[reportCallIssue]

        assert error.value.errors()[0]["loc"] == ("input_algorithm",)

    @pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
    def test_round_trip(self, version: XtceVersion) -> None:
        """Preserve custom alarm metadata through supported versions."""
        original = xtce.CustomAlarm(
            name="MyCustomAlarm",
            description="A custom alarm",
            input_algorithm=xtce.InputAlgorithm(name="MyAlgorithm"),
        )

        round_tripped = xtce.CustomAlarm.from_xsdata(
            original.to_xsdata(version), version
        )

        assert round_tripped == original

    def test_v1_1_is_unsupported(self) -> None:
        """Custom alarms cannot be exported to XTCE 1.1."""
        model = xtce.CustomAlarm(
            input_algorithm=xtce.InputAlgorithm(name="MyAlgorithm")
        )

        with pytest.raises(XtceUnsupportedError):
            model.to_xsdata(XtceVersion.V1_1)


class TestAlarm:
    """Test common behavior inherited by concrete alarm models."""

    def test_min_conformances_defaults_to_min_violations(self) -> None:
        """Default min_conformances to min_violations when omitted."""
        model = xtce.BooleanAlarm(min_violations=3)

        assert model.min_conformances == 3

    def test_defaults(self) -> None:
        """Default alarm state and counters."""
        model = xtce.BooleanAlarm()

        assert model.alarm is None
        assert model.min_violations == 1
        assert model.min_conformances == 1
        assert model.disabled is False

    def test_accepts_alarm_conditions(self) -> None:
        """Accept alarm conditions in the common alarm field."""
        conditions = _make_alarm_conditions()
        model = xtce.BooleanAlarm(alarm=conditions)

        assert model.alarm == conditions

    def test_min_conformances_accepts_explicit_value(self) -> None:
        """Retain an explicitly provided min_conformances value."""
        model = xtce.BooleanAlarm(min_violations=3, min_conformances=5)

        assert model.min_conformances == 5

    @pytest.mark.parametrize("field", ("min_violations", "min_conformances"))
    @pytest.mark.parametrize("value", (0, -1))
    def test_rejects_non_positive_counts(self, field: str, value: int) -> None:
        """Require positive violation and conformance counts."""
        with pytest.raises(ValidationError) as error:
            xtce.BooleanAlarm(**{field: value})  # type: ignore[arg-type]

        assert error.value.errors()[0]["loc"] == (field,)
        assert error.value.errors()[0]["type"] == "greater_than_equal"

    @pytest.mark.parametrize("field", ("min_violations", "min_conformances"))
    def test_accepts_minimum_count(self, field: str) -> None:
        """Accept one as the minimum violation or conformance count."""
        model = xtce.BooleanAlarm(**{field: 1})  # type: ignore[arg-type]

        assert getattr(model, field) == 1

    @pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
    def test_exports_distinct_counts(self, version: XtceVersion) -> None:
        """Export violation and conformance counts independently."""
        model = xtce.BooleanAlarm(min_violations=2, min_conformances=5)
        expected = VERSION_MODULES[version].BooleanAlarmType(
            min_violations=2, min_conformance=5
        )

        assert model.to_xsdata(version) == expected

    @pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
    def test_imports_distinct_counts(self, version: XtceVersion) -> None:
        """Import violation and conformance counts independently."""
        raw = VERSION_MODULES[version].BooleanAlarmType(
            min_violations=2, min_conformance=5
        )

        assert xtce.BooleanAlarm.from_xsdata(raw, version) == xtce.BooleanAlarm(
            min_violations=2, min_conformances=5
        )

    @pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
    def test_round_trip_with_custom_alarm(self, version: XtceVersion) -> None:
        """Preserve a custom alarm choice in versions that support it."""
        original = xtce.BooleanAlarm(
            alarm=xtce.CustomAlarm(
                input_algorithm=xtce.InputAlgorithm(name="MyAlgorithm")
            ),
        )

        round_tripped = xtce.BooleanAlarm.from_xsdata(
            original.to_xsdata(version), version
        )

        assert round_tripped == original

    @pytest.mark.parametrize(
        ("version", "model", "field"),
        (
            pytest.param(
                XtceVersion.V1_1,
                xtce.BooleanAlarm(min_violations=2, disabled=True),
                "disabled",
                id="v1_1-disabled",
            ),
            pytest.param(
                XtceVersion.V1_1,
                xtce.BooleanAlarm(min_violations=2, min_conformances=5),
                "min_conformances",
                id="v1_1-conformances",
            ),
            pytest.param(
                XtceVersion.V1_1,
                xtce.BooleanAlarm(min_violations=2, name="NamedAlarm"),
                "name",
                id="v1_1-name",
            ),
            pytest.param(
                XtceVersion.V1_1,
                xtce.BooleanAlarm(min_violations=2, description="Alarm description"),
                "description",
                id="v1_1-description",
            ),
            pytest.param(
                XtceVersion.V1_1,
                xtce.BooleanAlarm(
                    min_violations=2,
                    ancillary_data=[xtce.AncillaryData(name="source", value="test")],
                ),
                "ancillary_data",
                id="v1_1-ancillary-data",
            ),
            pytest.param(
                XtceVersion.V1_2,
                xtce.BooleanAlarm(min_violations=2, disabled=True),
                "disabled",
                id="v1_2-disabled",
            ),
        ),
    )
    @pytest.mark.parametrize("policy", tuple(DowngradePolicy))
    def test_downgrade_policy_for_unsupported_fields(
        self,
        version: XtceVersion,
        model: xtce.BooleanAlarm,
        field: str,
        policy: DowngradePolicy,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Reject, warn about, or silently drop unsupported fields by policy."""
        if policy is DowngradePolicy.STRICT:
            with pytest.raises(XtceDowngradeError, match=field):
                model.to_xsdata(version, policy)
            return

        with caplog.at_level("WARNING", logger="xtce_lib.xtce._base"):
            raw = model.to_xsdata(version, policy)

        expected = VERSION_MODULES[version].BooleanAlarmType(
            **_make_raw_alarm_kwargs(version, min_violations=2)
        )
        assert raw == expected
        warnings = [
            record for record in caplog.records if record.levelname == "WARNING"
        ]
        if policy is DowngradePolicy.WARN:
            assert len(warnings) == 1
            assert f"'{field}'" in warnings[0].getMessage()
        else:
            assert warnings == []

    def test_v1_1_preserves_defaulted_conformances(self) -> None:
        """Equal counts need no warning because XTCE 1.1 reconstructs them."""
        model = xtce.BooleanAlarm(min_violations=2, min_conformances=2)

        raw = model.to_xsdata(XtceVersion.V1_1, DowngradePolicy.STRICT)

        assert xtce.BooleanAlarm.from_xsdata(raw, XtceVersion.V1_1) == model

    def test_v1_1_warns_for_each_unsupported_field_in_numeric_alarm(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Report each loss through an inherited numeric-alarm conversion."""
        model = xtce.NumericAlarm(
            min_violations=2,
            min_conformances=5,
            disabled=True,
            name="NamedAlarm",
        )

        with caplog.at_level("WARNING", logger="xtce_lib.xtce._base"):
            raw = model.to_xsdata(XtceVersion.V1_1, DowngradePolicy.WARN)

        module = VERSION_MODULES[XtceVersion.V1_1]
        assert raw == module.NumericAlarmType(min_violations=2)
        messages = [record.getMessage() for record in caplog.records]
        assert len(messages) == 3
        assert all(
            any(f"'{field}'" in message for message in messages)
            for field in ("min_conformances", "disabled", "name")
        )

    @pytest.mark.parametrize("policy", tuple(DowngradePolicy))
    def test_v1_1_downgrade_policy_for_custom_alarm_metadata(
        self, policy: DowngradePolicy, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Apply the downgrade policy to nested custom alarm metadata."""
        model = xtce.BooleanAlarm(
            alarm=xtce.CustomAlarm(
                name="CustomAlarm",
                input_algorithm=xtce.InputAlgorithm(name="MyAlgorithm"),
            )
        )

        if policy is DowngradePolicy.STRICT:
            with pytest.raises(XtceDowngradeError, match="name"):
                model.to_xsdata(XtceVersion.V1_1, policy)
            return

        with caplog.at_level("WARNING", logger="xtce_lib.xtce._base"):
            raw = model.to_xsdata(XtceVersion.V1_1, policy)

        module = VERSION_MODULES[XtceVersion.V1_1]
        assert raw == module.BooleanAlarmType(
            min_violations=1,
            choice=module.InputAlgorithmType(name="MyAlgorithm"),
        )
        warnings = [
            record for record in caplog.records if record.levelname == "WARNING"
        ]
        if policy is DowngradePolicy.WARN:
            assert len(warnings) == 1
            assert "'name'" in warnings[0].getMessage()
        else:
            assert warnings == []

    def test_round_trip_disabled_in_v1_3(self) -> None:
        """Preserve the disabled flag in XTCE 1.3."""
        original = xtce.BooleanAlarm(disabled=True)

        round_tripped = xtce.BooleanAlarm.from_xsdata(
            original.to_xsdata(XtceVersion.V1_3), XtceVersion.V1_3
        )

        assert round_tripped == original


class TestAlarmRanges(VersionedModelTestMixin[xtce.AlarmRanges]):
    """Test `xtce.AlarmRanges`."""

    def _make_model(self) -> xtce.AlarmRanges:
        return xtce.AlarmRanges(
            watch_range=_make_float_range(1.0),
            warning_range=_make_float_range(2.0),
            distress_range=_make_float_range(3.0),
            critical_range=_make_float_range(4.0),
            severe_range=_make_float_range(5.0),
        )

    def _make_raw_model(self, version: XtceVersion) -> object:
        return _make_raw_alarm_ranges(
            version,
            {
                "watch_range": 1.0,
                "warning_range": 2.0,
                "distress_range": 3.0,
                "critical_range": 4.0,
                "severe_range": 5.0,
            },
        )

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export each concern-level range for every version."""
        self._assert_to_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import each concern-level range for every version."""
        self._assert_from_xsdata(version)

    def test_defaults(self) -> None:
        """Default every range to None and range_form to OUTSIDE."""
        model = xtce.AlarmRanges()

        assert model.watch_range is None
        assert model.warning_range is None
        assert model.distress_range is None
        assert model.critical_range is None
        assert model.severe_range is None
        assert model.range_form == xtce.RangeForm.OUTSIDE

    def test_accepts_ranges(self) -> None:
        """Retain configured ranges for each concern level."""
        model = xtce.AlarmRanges(
            watch_range=_make_float_range(1.0),
            warning_range=_make_float_range(2.0),
            distress_range=_make_float_range(3.0),
            critical_range=_make_float_range(4.0),
            severe_range=_make_float_range(5.0),
        )

        assert model.watch_range == _make_float_range(1.0)
        assert model.warning_range == _make_float_range(2.0)
        assert model.distress_range == _make_float_range(3.0)
        assert model.critical_range == _make_float_range(4.0)
        assert model.severe_range == _make_float_range(5.0)

    def test_validate_semantics_accepts_nested_outside_ranges(self) -> None:
        """Allow nested outside ranges, with more severe ranges farther out."""
        model = xtce.AlarmRanges(
            watch_range=xtce.FloatRange(min_inclusive=-5, max_inclusive=5),
            warning_range=xtce.FloatRange(min_exclusive=-10, max_exclusive=10),
            critical_range=xtce.FloatRange(min_inclusive=-20, max_inclusive=20),
        )

        assert _validate_alarm_ranges(model).is_valid

    def test_validate_semantics_rejects_outside_ranges_out_of_order(self) -> None:
        """Reject a more severe outside range that extends inward past its parent."""
        model = xtce.AlarmRanges(
            watch_range=xtce.FloatRange(min_inclusive=-10, max_inclusive=10),
            warning_range=xtce.FloatRange(min_inclusive=-5, max_inclusive=20),
        )

        report = _validate_alarm_ranges(model)

        assert [error.message for error in report.errors] == [
            "the more severe 'warning' range must be contained in the less severe "
            "'watch' range"
        ]

    def test_validate_semantics_checks_outside_endpoint_inclusivity(self) -> None:
        """A contained threshold cannot include a boundary excluded by its parent."""
        model = xtce.AlarmRanges(
            watch_range=xtce.FloatRange(min_exclusive=-5),
            warning_range=xtce.FloatRange(min_inclusive=-5),
        )

        assert not _validate_alarm_ranges(model).is_valid

    def test_validate_semantics_accepts_nested_inside_ranges(self) -> None:
        """Allow more severe inside ranges to be contained by less severe ranges."""
        model = xtce.AlarmRanges(
            range_form=xtce.RangeForm.INSIDE,
            watch_range=xtce.FloatRange(min_inclusive=-10, max_inclusive=10),
            warning_range=xtce.FloatRange(min_exclusive=-5, max_exclusive=5),
            severe_range=xtce.FloatRange(min_inclusive=-1, max_inclusive=1),
        )

        assert _validate_alarm_ranges(model).is_valid

    def test_validate_semantics_checks_inside_endpoint_inclusivity(self) -> None:
        """A nested inside range cannot include a boundary excluded by its parent."""
        model = xtce.AlarmRanges(
            range_form=xtce.RangeForm.INSIDE,
            watch_range=xtce.FloatRange(min_exclusive=0, max_inclusive=10),
            warning_range=xtce.FloatRange(min_inclusive=0, max_exclusive=10),
        )

        assert not _validate_alarm_ranges(model).is_valid

    def test_validate_semantics_rejects_empty_inside_range(self) -> None:
        """An inside range with equal bounds must include both endpoints."""
        model = xtce.AlarmRanges(
            range_form=xtce.RangeForm.INSIDE,
            watch_range=xtce.FloatRange(min_inclusive=5, max_exclusive=5),
        )

        report = _validate_alarm_ranges(model)

        assert [error.message for error in report.errors] == [
            "watch range is empty for range_form 'inside'"
        ]

    def test_validate_semantics_rejects_nan_boundaries(self) -> None:
        """NaN boundaries cannot be ordered against neighboring alarm ranges."""
        model = xtce.AlarmRanges(
            watch_range=xtce.FloatRange(min_inclusive=float("nan")),
            warning_range=xtce.FloatRange(min_inclusive=1),
        )

        report = _validate_alarm_ranges(model)

        assert [error.message for error in report.errors] == [
            "watch range contains NaN, which cannot be ordered"
        ]

    @pytest.mark.parametrize(
        "kind, message",
        [
            ("nan", "warning range contains NaN, which cannot be ordered"),
            ("empty", "warning range is empty for range_form 'inside'"),
            (
                "nested",
                "the more severe 'critical' range must be contained in the less "
                "severe 'warning' range",
            ),
        ],
    )
    def test_validate_semantics_logs_context_at_info_level(
        self, kind: str, message: str, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Include the report's source and scope in each semantic warning."""
        if kind == "nan":
            ranges = xtce.AlarmRanges(
                name="Limits",
                warning_range=xtce.FloatRange(min_inclusive=float("nan")),
            )
        elif kind == "empty":
            ranges = xtce.AlarmRanges(
                name="Limits",
                range_form=xtce.RangeForm.INSIDE,
                warning_range=xtce.FloatRange(min_inclusive=5, max_exclusive=5),
            )
        else:
            ranges = xtce.AlarmRanges(
                name="Limits",
                warning_range=xtce.FloatRange(min_inclusive=-10, max_inclusive=10),
                critical_range=xtce.FloatRange(min_inclusive=-5, max_inclusive=20),
            )

        db = XtceDatabase("Sat")
        db.space_systems = [
            xtce.SpaceSystem(
                name=name,
                telemetry_metadata=xtce.TelemetryMetadata(
                    parameter_types=[
                        xtce.IntegerParameter(
                            name="Voltage",
                            encoding_type=None,
                            default_alarm=xtce.NumericAlarm(static_alarm_ranges=ranges),
                        )
                    ]
                ),
            )
            for name in ("One", "Two")
        ]

        with caplog.at_level(logging.INFO):
            report = db.validate_semantics()

        warnings = [
            record.getMessage()
            for record in caplog.records
            if record.name == "xtce_lib.xtce.alarm"
            and record.levelno == logging.WARNING
        ]
        assert [error.message for error in report.errors] == [message, message]
        assert warnings == [error.format() for error in report.errors]
        assert [str(error.scope) for error in report.errors] == ["/Sat/One", "/Sat/Two"]

    @pytest.mark.parametrize(
        "field",
        (
            "watch_range",
            "warning_range",
            "distress_range",
            "critical_range",
            "severe_range",
        ),
    )
    def test_rejects_invalid_range(self, field: str) -> None:
        """Reject values that are not float ranges."""
        with pytest.raises(ValidationError) as error:
            xtce.AlarmRanges(**{field: 42})  # type: ignore[arg-type]

        assert error.value.errors()[0]["loc"] == (field,)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_round_trip(self, version: XtceVersion) -> None:
        """Preserve each concern-level range through every XTCE version."""
        original = xtce.AlarmRanges(
            watch_range=_make_float_range(1.0),
            warning_range=_make_float_range(2.0),
            distress_range=_make_float_range(3.0),
            critical_range=_make_float_range(4.0),
            severe_range=_make_float_range(5.0),
        )

        round_tripped = xtce.AlarmRanges.from_xsdata(
            original.to_xsdata(version), version
        )

        assert round_tripped == original

    @pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
    def test_round_trip_metadata_and_range_form(self, version: XtceVersion) -> None:
        """Preserve metadata and a non-default range form in XTCE 1.2+."""
        original = xtce.AlarmRanges(
            name="MyAlarm",
            description="A description",
            watch_range=_make_float_range(1.0),
            range_form=xtce.RangeForm.INSIDE,
        )

        round_tripped = xtce.AlarmRanges.from_xsdata(
            original.to_xsdata(version), version
        )

        assert round_tripped == original

    @pytest.mark.parametrize(
        ("model", "field"),
        (
            pytest.param(
                xtce.AlarmRanges(
                    watch_range=_make_float_range(1.0),
                    range_form=xtce.RangeForm.INSIDE,
                ),
                "range_form",
                id="range-form",
            ),
            pytest.param(
                xtce.AlarmRanges(name="MyAlarm", watch_range=_make_float_range(1.0)),
                "name",
                id="metadata",
            ),
        ),
    )
    @pytest.mark.parametrize("policy", tuple(DowngradePolicy))
    def test_v1_1_downgrade_policy_for_unsupported_fields(
        self,
        model: xtce.AlarmRanges,
        field: str,
        policy: DowngradePolicy,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Apply the downgrade policy to range form and metadata."""
        if policy is DowngradePolicy.STRICT:
            with pytest.raises(XtceDowngradeError, match=field):
                model.to_xsdata(XtceVersion.V1_1, policy)
            return

        with caplog.at_level("WARNING", logger="xtce_lib.xtce._base"):
            raw = model.to_xsdata(XtceVersion.V1_1, policy)

        assert raw == _make_raw_alarm_ranges(XtceVersion.V1_1, {"watch_range": 1.0})
        warnings = [
            record for record in caplog.records if record.levelname == "WARNING"
        ]
        if policy is DowngradePolicy.WARN:
            assert len(warnings) == 1
            assert f"'{field}'" in warnings[0].getMessage()
        else:
            assert warnings == []


class TestChangeAlarmRanges(VersionedModelTestMixin[xtce.ChangeAlarmRanges]):
    """Test `xtce.ChangeAlarmRanges`."""

    def _make_model(self) -> xtce.ChangeAlarmRanges:
        return xtce.ChangeAlarmRanges(
            watch_range=_make_float_range(1.0),
            change_type=xtce.ChangeSpan.CHANGE_PER_SAMPLE,
            change_basis=xtce.ChangeBasis.PERCENTAGE_CHANGE,
            span_of_interest_samples=5,
            span_of_interest_seconds=2.5,
        )

    def _make_raw_model(self, version: XtceVersion) -> object:
        return _make_raw_change_alarm_ranges(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export change alarm ranges for every version."""
        self._assert_to_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import change alarm ranges for every version."""
        self._assert_from_xsdata(version)

    def test_defaults(self) -> None:
        """Default the range, change settings, and span values."""
        model = xtce.ChangeAlarmRanges()

        assert model.watch_range is None
        assert model.change_type == xtce.ChangeSpan.CHANGE_PER_SECOND
        assert model.change_basis == xtce.ChangeBasis.ABSOLUTE_CHANGE
        assert model.span_of_interest_samples == 1
        assert model.span_of_interest_seconds == 0.0

    @pytest.mark.parametrize(
        ("field", "value"),
        (
            ("span_of_interest_samples", 0),
            ("span_of_interest_samples", -1),
            ("span_of_interest_seconds", -1.0),
        ),
    )
    def test_rejects_invalid_spans(self, field: str, value: int | float) -> None:
        """Require positive sample counts and non-negative seconds."""
        with pytest.raises(ValidationError) as error:
            xtce.ChangeAlarmRanges(**{field: value})  # type: ignore[arg-type]

        assert error.value.errors()[0]["loc"] == (field,)
        assert error.value.errors()[0]["type"] == "greater_than_equal"

    def test_accepts_minimum_spans(self) -> None:
        """Accept one sample and zero seconds at the boundaries."""
        model = xtce.ChangeAlarmRanges(
            span_of_interest_samples=1, span_of_interest_seconds=0.0
        )

        assert model.span_of_interest_samples == 1
        assert model.span_of_interest_seconds == 0.0

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_round_trip(self, version: XtceVersion) -> None:
        """Preserve range and change-rate settings in every version."""
        original = xtce.ChangeAlarmRanges(
            watch_range=_make_float_range(1.0),
            change_type=xtce.ChangeSpan.CHANGE_PER_SAMPLE,
            change_basis=xtce.ChangeBasis.PERCENTAGE_CHANGE,
            span_of_interest_samples=5,
            span_of_interest_seconds=2.5,
        )

        round_tripped = xtce.ChangeAlarmRanges.from_xsdata(
            original.to_xsdata(version), version
        )

        assert round_tripped == original


class TestTimeAlarmRanges(VersionedModelTestMixin[xtce.TimeAlarmRanges]):
    """Test `xtce.TimeAlarmRanges`."""

    def _make_model(self) -> xtce.TimeAlarmRanges:
        return xtce.TimeAlarmRanges(
            watch_range=_make_float_range(1.0),
            time_units=xtce.TimeUnits.SECONDS,
        )

    def _make_raw_model(self, version: XtceVersion) -> object:
        return _make_raw_time_alarm_ranges(version, {"watch_range": 1.0})

    @pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export time alarm ranges for supported versions."""
        self._assert_to_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import time alarm ranges for supported versions."""
        self._assert_from_xsdata(version)

    def test_defaults(self) -> None:
        """Default ranges to None and units to seconds."""
        model = xtce.TimeAlarmRanges()

        assert model.watch_range is None
        assert model.range_form == xtce.RangeForm.OUTSIDE
        assert model.time_units == xtce.TimeUnits.SECONDS

    def test_rejects_invalid_range(self) -> None:
        """Reject a non-range value for a concern-level range."""
        with pytest.raises(ValidationError) as error:
            xtce.TimeAlarmRanges(watch_range=42)  # type: ignore[arg-type]

        assert error.value.errors()[0]["loc"] == ("watch_range",)

    @pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
    def test_round_trip(self, version: XtceVersion) -> None:
        """Preserve time-based ranges in versions that support this model."""
        original = xtce.TimeAlarmRanges(
            watch_range=_make_float_range(1.0),
            time_units=xtce.TimeUnits.SECONDS,
        )

        round_tripped = xtce.TimeAlarmRanges.from_xsdata(
            original.to_xsdata(version), version
        )

        assert round_tripped == original

    def test_round_trip_v1_3_time_unit(self) -> None:
        """Preserve time units introduced in XTCE 1.3."""
        original = xtce.TimeAlarmRanges(
            watch_range=_make_float_range(1.0),
            time_units=xtce.TimeUnits.MINUTES,
        )

        round_tripped = xtce.TimeAlarmRanges.from_xsdata(
            original.to_xsdata(XtceVersion.V1_3), XtceVersion.V1_3
        )

        assert round_tripped == original

    def test_v1_1_is_unsupported(self) -> None:
        """Time alarm ranges cannot be exported as a standalone XTCE 1.1 model."""
        with pytest.raises(XtceUnsupportedError):
            xtce.TimeAlarmRanges(watch_range=_make_float_range(1.0)).to_xsdata(
                XtceVersion.V1_1
            )


class TestAlarmMultiRanges(VersionedModelTestMixin[xtce.AlarmMultiRanges]):
    """Test `xtce.AlarmMultiRanges`."""

    def _make_model(self) -> xtce.AlarmMultiRanges:
        return xtce.AlarmMultiRanges(
            ranges=[
                xtce.MultiRange(
                    min_inclusive=1.0,
                    level=xtce.ConcernLevel.WARNING,
                    range_form=xtce.RangeForm.OUTSIDE,
                ),
                xtce.MultiRange(
                    max_inclusive=10.0,
                    level=xtce.ConcernLevel.CRITICAL,
                    range_form=xtce.RangeForm.INSIDE,
                ),
            ]
        )

    def _make_raw_model(self, version: XtceVersion) -> object:
        return _make_raw_alarm_multi_ranges(version)

    @pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export multiple alarm ranges for supported versions."""
        self._assert_to_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import multiple alarm ranges for supported versions."""
        self._assert_from_xsdata(version)

    def test_defaults(self) -> None:
        """Default to an empty list of ranges."""
        assert xtce.AlarmMultiRanges().ranges == []

    def test_rejects_invalid_range_item(self) -> None:
        """Require every item in ranges to be a multi-range."""
        with pytest.raises(ValidationError) as error:
            xtce.AlarmMultiRanges(ranges=[42])  # type: ignore[list-item]

        assert error.value.errors()[0]["loc"] == ("ranges", 0)

    @pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
    def test_round_trip(self, version: XtceVersion) -> None:
        """Preserve multiple ranges in versions that support them."""
        original = xtce.AlarmMultiRanges(
            ranges=[
                xtce.MultiRange(
                    min_inclusive=1.0,
                    level=xtce.ConcernLevel.WARNING,
                    range_form=xtce.RangeForm.OUTSIDE,
                ),
                xtce.MultiRange(
                    max_inclusive=10.0,
                    level=xtce.ConcernLevel.CRITICAL,
                    range_form=xtce.RangeForm.INSIDE,
                ),
            ]
        )

        round_tripped = xtce.AlarmMultiRanges.from_xsdata(
            original.to_xsdata(version), version
        )

        assert round_tripped == original

    def test_v1_1_is_unsupported(self) -> None:
        """Alarm multi-ranges cannot be exported to XTCE 1.1."""
        with pytest.raises(XtceUnsupportedError):
            xtce.AlarmMultiRanges().to_xsdata(XtceVersion.V1_1)


class TestStringAlarmLevel(VersionedModelTestMixin[xtce.StringAlarmLevel]):
    """Test `xtce.StringAlarmLevel`."""

    def _make_model(self) -> xtce.StringAlarmLevel:
        return xtce.StringAlarmLevel(
            level=xtce.ConcernLevel.WARNING,
            match_pattern="^ARMED$",
        )

    def _make_raw_model(self, version: XtceVersion) -> object:
        return _make_raw_string_alarm_level(
            version, xtce.ConcernLevel.WARNING, "^ARMED$"
        )

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export a string alarm level for every version."""
        self._assert_to_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import a string alarm level for every version."""
        self._assert_from_xsdata(version)

    def test_requires_level_and_pattern(self) -> None:
        """Require a concern level and pattern for each string alarm level."""
        with pytest.raises(ValidationError) as error:
            xtce.StringAlarmLevel()  # type: ignore[reportCallIssue]

        assert {item["loc"] for item in error.value.errors()} == {
            ("level",),
            ("match_pattern",),
        }

    def test_rejects_unknown_concern_level(self) -> None:
        """Reject a concern level outside the XTCE enum."""
        with pytest.raises(ValidationError) as error:
            xtce.StringAlarmLevel(
                level="UNKNOWN",  # type: ignore[arg-type]
                match_pattern="^ARMED$",
            )

        assert error.value.errors()[0]["loc"] == ("level",)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    @pytest.mark.parametrize(
        "level",
        (
            xtce.ConcernLevel.NORMAL,
            xtce.ConcernLevel.WATCH,
            xtce.ConcernLevel.WARNING,
            xtce.ConcernLevel.DISTRESS,
            xtce.ConcernLevel.CRITICAL,
            xtce.ConcernLevel.SEVERE,
        ),
    )
    def test_round_trip(self, version: XtceVersion, level: xtce.ConcernLevel) -> None:
        """Preserve each concern level and pattern through every version."""
        original = xtce.StringAlarmLevel(level=level, match_pattern="^ARMED$")

        round_tripped = xtce.StringAlarmLevel.from_xsdata(
            original.to_xsdata(version), version
        )

        assert round_tripped == original


class TestEnumerationAlarmLevel(VersionedModelTestMixin[xtce.EnumerationAlarmLevel]):
    """Test `xtce.EnumerationAlarmLevel`."""

    def _make_model(self) -> xtce.EnumerationAlarmLevel:
        return xtce.EnumerationAlarmLevel(
            level=xtce.ConcernLevel.WARNING,
            enumeration_label="ARMED",
        )

    def _make_raw_model(self, version: XtceVersion) -> object:
        return _make_raw_enumeration_alarm_level(
            version, xtce.ConcernLevel.WARNING, "ARMED"
        )

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export an enumeration alarm level for every version."""
        self._assert_to_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import an enumeration alarm level for every version."""
        self._assert_from_xsdata(version)

    def test_requires_level_and_label(self) -> None:
        """Require a concern level and enumeration label."""
        with pytest.raises(ValidationError) as error:
            xtce.EnumerationAlarmLevel()  # type: ignore[reportCallIssue]

        assert {item["loc"] for item in error.value.errors()} == {
            ("level",),
            ("enumeration_label",),
        }

    def test_rejects_unknown_concern_level(self) -> None:
        """Reject a concern level outside the XTCE enum."""
        with pytest.raises(ValidationError) as error:
            xtce.EnumerationAlarmLevel(
                level="UNKNOWN",  # type: ignore[arg-type]
                enumeration_label="ARMED",
            )

        assert error.value.errors()[0]["loc"] == ("level",)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    @pytest.mark.parametrize(
        "level",
        (
            xtce.ConcernLevel.NORMAL,
            xtce.ConcernLevel.WATCH,
            xtce.ConcernLevel.WARNING,
            xtce.ConcernLevel.DISTRESS,
            xtce.ConcernLevel.CRITICAL,
            xtce.ConcernLevel.SEVERE,
        ),
    )
    def test_round_trip(self, version: XtceVersion, level: xtce.ConcernLevel) -> None:
        """Preserve each concern level and label through every version."""
        original = xtce.EnumerationAlarmLevel(
            level=level,
            enumeration_label="ARMED",
        )

        round_tripped = xtce.EnumerationAlarmLevel.from_xsdata(
            original.to_xsdata(version), version
        )

        assert round_tripped == original


class TestNumericAlarm(VersionedModelTestMixin[xtce.NumericAlarm]):
    """Test `xtce.NumericAlarm`."""

    def _make_model(self) -> xtce.NumericAlarm:
        return xtce.NumericAlarm(
            static_alarm_ranges=xtce.AlarmRanges(watch_range=_make_float_range(1.0)),
            change_alarm_ranges=xtce.ChangeAlarmRanges(
                watch_range=_make_float_range(2.0)
            ),
            min_violations=2,
        )

    def _make_raw_model(self, version: XtceVersion) -> object:
        module = VERSION_MODULES[version]
        kwargs = _make_raw_alarm_kwargs(version, min_violations=2)
        kwargs["static_alarm_ranges"] = _make_raw_alarm_ranges(
            version, {"watch_range": 1.0}
        )
        change_range = _make_raw_float_range(version, 2.0)
        if version is XtceVersion.V1_1:
            kwargs["change_alarm_ranges"] = module.NumericAlarmType.ChangeAlarmRanges(
                watch_range=change_range
            )
        else:
            kwargs["change_alarm_ranges"] = module.ChangeAlarmRangesType(
                watch_range=change_range
            )
        return module.NumericAlarmType(**kwargs)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export numeric alarm ranges for every version."""
        self._assert_to_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import numeric alarm ranges for every version."""
        self._assert_from_xsdata(version)

    def test_defaults(self) -> None:
        """Default each specialized numeric range to None."""
        model = xtce.NumericAlarm()

        assert model.static_alarm_ranges is None
        assert model.change_alarm_ranges is None
        assert model.alarm_multi_ranges is None

    def test_rejects_invalid_static_ranges(self) -> None:
        """Reject a value that is not an alarm range."""
        with pytest.raises(ValidationError) as error:
            xtce.NumericAlarm(static_alarm_ranges=42)  # type: ignore[arg-type]

        assert error.value.errors()[0]["loc"] == ("static_alarm_ranges",)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_round_trip_with_static_and_change_ranges(
        self, version: XtceVersion
    ) -> None:
        """Preserve static and change ranges in every version."""
        original = xtce.NumericAlarm(
            static_alarm_ranges=xtce.AlarmRanges(watch_range=_make_float_range(1.0)),
            change_alarm_ranges=xtce.ChangeAlarmRanges(
                watch_range=_make_float_range(2.0)
            ),
            min_violations=2,
        )

        round_tripped = xtce.NumericAlarm.from_xsdata(
            original.to_xsdata(version), version
        )

        assert round_tripped == original

    @pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
    def test_round_trip_with_multi_ranges(self, version: XtceVersion) -> None:
        """Preserve multi-ranges in XTCE 1.2 and 1.3."""
        original = xtce.NumericAlarm(
            alarm_multi_ranges=xtce.AlarmMultiRanges(
                ranges=[
                    xtce.MultiRange(
                        min_inclusive=1.0,
                        level=xtce.ConcernLevel.WARNING,
                    )
                ]
            ),
        )

        round_tripped = xtce.NumericAlarm.from_xsdata(
            original.to_xsdata(version), version
        )

        assert round_tripped == original

    @pytest.mark.parametrize("policy", tuple(DowngradePolicy))
    def test_v1_1_downgrade_policy_for_multi_ranges(
        self, policy: DowngradePolicy, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Apply the downgrade policy to multi-ranges in XTCE 1.1."""
        model = xtce.NumericAlarm(
            alarm_multi_ranges=xtce.AlarmMultiRanges(
                ranges=[
                    xtce.MultiRange(
                        min_inclusive=1.0,
                        level=xtce.ConcernLevel.WARNING,
                    )
                ]
            )
        )

        if policy is DowngradePolicy.STRICT:
            with pytest.raises(XtceDowngradeError, match="alarm_multi_ranges"):
                model.to_xsdata(XtceVersion.V1_1, policy)
            return

        with caplog.at_level("WARNING", logger="xtce_lib.xtce._base"):
            raw = model.to_xsdata(XtceVersion.V1_1, policy)

        module = VERSION_MODULES[XtceVersion.V1_1]
        assert raw == module.NumericAlarmType(min_violations=1)
        warnings = [
            record for record in caplog.records if record.levelname == "WARNING"
        ]
        if policy is DowngradePolicy.WARN:
            assert len(warnings) == 1
            assert "'alarm_multi_ranges'" in warnings[0].getMessage()
        else:
            assert warnings == []


class TestStringAlarm(VersionedModelTestMixin[xtce.StringAlarm]):
    """Test `xtce.StringAlarm`."""

    def _make_model(self) -> xtce.StringAlarm:
        return xtce.StringAlarm(
            alarms=[
                xtce.StringAlarmLevel(
                    level=xtce.ConcernLevel.WARNING,
                    match_pattern="^WARN.*",
                ),
                xtce.StringAlarmLevel(
                    level=xtce.ConcernLevel.CRITICAL,
                    match_pattern="^CRIT.*",
                ),
            ],
            default_level=xtce.ConcernLevel.WATCH,
        )

    def _make_raw_model(self, version: XtceVersion) -> object:
        module = VERSION_MODULES[version]
        alarm_level = (
            module.AlarmLevels("watch")
            if version is XtceVersion.V1_1
            else module.ConcernLevelsType("watch")
        )
        return module.StringAlarmType(
            **_make_raw_alarm_kwargs(version),
            string_alarm_list=_make_raw_string_alarm_list(version),
            default_alarm_level=alarm_level,
        )

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export string alarm levels for every version."""
        self._assert_to_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import string alarm levels for every version."""
        self._assert_from_xsdata(version)

    def test_defaults(self) -> None:
        """Default to no string alarms and a NORMAL concern level."""
        model = xtce.StringAlarm()

        assert model.alarms == []
        assert model.default_level == xtce.ConcernLevel.NORMAL

    def test_rejects_invalid_alarm_level(self) -> None:
        """Reject items that are not string alarm levels."""
        with pytest.raises(ValidationError) as error:
            xtce.StringAlarm(alarms=[42])  # type: ignore[list-item]

        assert error.value.errors()[0]["loc"] == ("alarms", 0)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_round_trip(self, version: XtceVersion) -> None:
        """Preserve alarm levels and the default level through every version."""
        original = xtce.StringAlarm(
            alarms=[
                xtce.StringAlarmLevel(
                    level=xtce.ConcernLevel.WARNING,
                    match_pattern="^WARN.*",
                ),
                xtce.StringAlarmLevel(
                    level=xtce.ConcernLevel.CRITICAL,
                    match_pattern="^CRIT.*",
                ),
            ],
            default_level=xtce.ConcernLevel.WATCH,
        )

        round_tripped = xtce.StringAlarm.from_xsdata(
            original.to_xsdata(version), version
        )

        assert round_tripped == original


class TestBinaryAlarm(VersionedModelTestMixin[xtce.BinaryAlarm]):
    """Test `xtce.BinaryAlarm`."""

    def _make_model(self) -> xtce.BinaryAlarm:
        return xtce.BinaryAlarm(
            alarm=_make_alarm_conditions(),
            min_violations=3,
        )

    def _make_raw_model(self, version: XtceVersion) -> object:
        module = VERSION_MODULES[version]
        raw_type = (
            module.BinaryAlarmConditionType
            if version is XtceVersion.V1_1
            else module.BinaryAlarmType
        )
        return raw_type(
            **_make_raw_alarm_kwargs(version, min_violations=3),
            choice=_make_raw_alarm_conditions(version),
        )

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export binary alarm conditions for every version."""
        self._assert_to_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import binary alarm conditions for every version."""
        self._assert_from_xsdata(version)

    def test_defaults(self) -> None:
        """Inherit the shared alarm defaults."""
        model = xtce.BinaryAlarm()

        assert model.alarm is None
        assert model.min_violations == 1
        assert model.disabled is False

    def test_rejects_invalid_alarm(self) -> None:
        """Reject a value that is not an alarm condition or custom alarm."""
        with pytest.raises(ValidationError) as error:
            xtce.BinaryAlarm(alarm=42)  # type: ignore[arg-type]

        assert error.value.errors()[0]["loc"][0] == "alarm"

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_round_trip(self, version: XtceVersion) -> None:
        """Preserve binary alarm conditions through every version."""
        original = xtce.BinaryAlarm(
            alarm=_make_alarm_conditions(),
            min_violations=3,
        )

        round_tripped = xtce.BinaryAlarm.from_xsdata(
            original.to_xsdata(version), version
        )

        assert round_tripped == original


class TestBooleanAlarm(VersionedModelTestMixin[xtce.BooleanAlarm]):
    """Test `xtce.BooleanAlarm`."""

    def _make_model(self) -> xtce.BooleanAlarm:
        return xtce.BooleanAlarm(
            alarm=_make_alarm_conditions(),
            min_violations=2,
        )

    def _make_raw_model(self, version: XtceVersion) -> object:
        module = VERSION_MODULES[version]
        return module.BooleanAlarmType(
            **_make_raw_alarm_kwargs(version, min_violations=2),
            choice=_make_raw_alarm_conditions(version),
        )

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export boolean alarm conditions for every version."""
        self._assert_to_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import boolean alarm conditions for every version."""
        self._assert_from_xsdata(version)

    def test_rejects_invalid_alarm(self) -> None:
        """Reject a value that is not an alarm condition or custom alarm."""
        with pytest.raises(ValidationError) as error:
            xtce.BooleanAlarm(alarm=42)  # type: ignore[arg-type]

        assert error.value.errors()[0]["loc"][0] == "alarm"

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_round_trip(self, version: XtceVersion) -> None:
        """Preserve boolean alarm conditions through every version."""
        original = xtce.BooleanAlarm(
            alarm=_make_alarm_conditions(),
            min_violations=2,
        )

        round_tripped = xtce.BooleanAlarm.from_xsdata(
            original.to_xsdata(version), version
        )

        assert round_tripped == original


class TestEnumerationAlarm(VersionedModelTestMixin[xtce.EnumerationAlarm]):
    """Test `xtce.EnumerationAlarm`."""

    def _make_model(self) -> xtce.EnumerationAlarm:
        return xtce.EnumerationAlarm(
            alarms=[
                xtce.EnumerationAlarmLevel(
                    level=xtce.ConcernLevel.WARNING,
                    enumeration_label="ARMED",
                ),
                xtce.EnumerationAlarmLevel(
                    level=xtce.ConcernLevel.SEVERE,
                    enumeration_label="FAULT",
                ),
            ],
            default_alarm_level=xtce.ConcernLevel.DISTRESS,
        )

    def _make_raw_model(self, version: XtceVersion) -> object:
        module = VERSION_MODULES[version]
        alarm_level = (
            module.AlarmLevels("distress")
            if version is XtceVersion.V1_1
            else module.ConcernLevelsType("distress")
        )
        return module.EnumerationAlarmType(
            **_make_raw_alarm_kwargs(version),
            enumeration_alarm_list=_make_raw_enumeration_alarm_list(version),
            default_alarm_level=alarm_level,
        )

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export enumeration alarm levels for every version."""
        self._assert_to_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import enumeration alarm levels for every version."""
        self._assert_from_xsdata(version)

    def test_defaults(self) -> None:
        """Default to no enumeration alarms and NORMAL concern."""
        model = xtce.EnumerationAlarm()

        assert model.alarms == []
        assert model.default_alarm_level == xtce.ConcernLevel.NORMAL

    def test_rejects_invalid_alarm_level(self) -> None:
        """Reject items that are not enumeration alarm levels."""
        with pytest.raises(ValidationError) as error:
            xtce.EnumerationAlarm(alarms=[42])  # type: ignore[list-item]

        assert error.value.errors()[0]["loc"] == ("alarms", 0)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_round_trip(self, version: XtceVersion) -> None:
        """Preserve enumeration labels and the default level through every version."""
        original = xtce.EnumerationAlarm(
            alarms=[
                xtce.EnumerationAlarmLevel(
                    level=xtce.ConcernLevel.WARNING,
                    enumeration_label="ARMED",
                ),
                xtce.EnumerationAlarmLevel(
                    level=xtce.ConcernLevel.SEVERE,
                    enumeration_label="FAULT",
                ),
            ],
            default_alarm_level=xtce.ConcernLevel.DISTRESS,
        )

        round_tripped = xtce.EnumerationAlarm.from_xsdata(
            original.to_xsdata(version), version
        )

        assert round_tripped == original

    def test_v1_1_imports_default_alarm_level(self) -> None:
        """Read the default alarm level from an XTCE 1.1 object."""
        module = VERSION_MODULES[XtceVersion.V1_1]
        raw_obj = module.EnumerationAlarmType(
            enumeration_alarm_list=module.EnumerationAlarmType.EnumerationAlarmList(
                enumeration_alarm=[
                    module.EnumerationAlarmType.EnumerationAlarmList.EnumerationAlarm(
                        alarm_level=module.AlarmLevels.WARNING,
                        enumeration_value="ARMED",
                    )
                ]
            ),
            default_alarm_level=module.AlarmLevels.CRITICAL,
        )

        model = xtce.EnumerationAlarm.from_xsdata(raw_obj, XtceVersion.V1_1)

        assert model.default_alarm_level == xtce.ConcernLevel.CRITICAL


class TestTimeAlarm(VersionedModelTestMixin[xtce.TimeAlarm]):
    """Test `xtce.TimeAlarm`."""

    def _make_model(self) -> xtce.TimeAlarm:
        return xtce.TimeAlarm(
            static_alarm_ranges=xtce.TimeAlarmRanges(
                watch_range=_make_float_range(1.0),
                time_units=xtce.TimeUnits.SECONDS,
            ),
            change_per_second_alarm_ranges=xtce.TimeAlarmRanges(
                critical_range=_make_float_range(2.0),
                time_units=xtce.TimeUnits.DAYS,
            ),
        )

    def _make_raw_model(self, version: XtceVersion) -> object:
        module = VERSION_MODULES[version]
        ranges = {
            "watch_range": _make_raw_float_range(version, 1.0),
        }
        change_ranges = {
            "critical_range": _make_raw_float_range(version, 2.0),
        }
        if version is XtceVersion.V1_1:
            return module.TimeAlarmType(
                **_make_raw_alarm_kwargs(version),
                static_alarm_ranges=module.TimeAlarmType.StaticAlarmRanges(
                    **ranges,
                    time_units=module.TimeUnits.SECONDS,
                ),
                change_per_second_alarm_ranges=(
                    module.TimeAlarmType.ChangePerSecondAlarmRanges(
                        **change_ranges,
                        time_units=module.TimeUnits.DAYS,
                    )
                ),
            )

        return module.TimeAlarmType(
            **_make_raw_alarm_kwargs(version),
            static_alarm_ranges=_make_raw_time_alarm_ranges(
                version, {"watch_range": 1.0}
            ),
            change_per_second_alarm_ranges=_make_raw_time_alarm_ranges(
                version, {"critical_range": 2.0}, xtce.TimeUnits.DAYS
            ),
        )

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export time alarm ranges for every version."""
        self._assert_to_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import time alarm ranges for every version."""
        self._assert_from_xsdata(version)

    def test_defaults(self) -> None:
        """Default both specialized time ranges to None."""
        model = xtce.TimeAlarm()

        assert model.static_alarm_ranges is None
        assert model.change_per_second_alarm_ranges is None

    def test_rejects_invalid_static_ranges(self) -> None:
        """Reject a value that is not a time alarm range."""
        with pytest.raises(ValidationError) as error:
            xtce.TimeAlarm(static_alarm_ranges=42)  # type: ignore[arg-type]

        assert error.value.errors()[0]["loc"] == ("static_alarm_ranges",)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_round_trip(self, version: XtceVersion) -> None:
        """Preserve static and changing time ranges through every version."""
        original = xtce.TimeAlarm(
            static_alarm_ranges=xtce.TimeAlarmRanges(
                watch_range=_make_float_range(1.0),
                time_units=xtce.TimeUnits.SECONDS,
            ),
            change_per_second_alarm_ranges=xtce.TimeAlarmRanges(
                critical_range=_make_float_range(2.0),
                time_units=xtce.TimeUnits.DAYS,
            ),
        )

        round_tripped = xtce.TimeAlarm.from_xsdata(original.to_xsdata(version), version)

        assert round_tripped == original

    def test_round_trip_v1_3_time_unit(self) -> None:
        """Preserve time units introduced in XTCE 1.3."""
        original = xtce.TimeAlarm(
            static_alarm_ranges=xtce.TimeAlarmRanges(
                watch_range=_make_float_range(1.0),
                time_units=xtce.TimeUnits.MINUTES,
            ),
        )

        round_tripped = xtce.TimeAlarm.from_xsdata(
            original.to_xsdata(XtceVersion.V1_3), XtceVersion.V1_3
        )

        assert round_tripped == original

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_round_trip_without_ranges(self, version: XtceVersion) -> None:
        """Preserve a time alarm with no ranges configured."""
        original = xtce.TimeAlarm(alarm=_make_alarm_conditions())

        round_tripped = xtce.TimeAlarm.from_xsdata(original.to_xsdata(version), version)

        assert round_tripped == original


class TestNumericContextAlarm(VersionedModelTestMixin[xtce.NumericContextAlarm]):
    """Test `xtce.NumericContextAlarm`."""

    def _make_model(self) -> xtce.NumericContextAlarm:
        return xtce.NumericContextAlarm(
            context_match=_make_context_match(),
            static_alarm_ranges=xtce.AlarmRanges(watch_range=_make_float_range(1.0)),
        )

    def _make_raw_model(self, version: XtceVersion) -> object:
        module = VERSION_MODULES[version]
        return module.NumericContextAlarmType(
            **_make_raw_alarm_kwargs(version),
            static_alarm_ranges=_make_raw_alarm_ranges(version, {"watch_range": 1.0}),
            context_match=_make_raw_context_match(version),
        )

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export numeric context alarms for every version."""
        self._assert_to_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import numeric context alarms for every version."""
        self._assert_from_xsdata(version)

    def test_requires_context_match(self) -> None:
        """Require a context match for numeric context alarms."""
        with pytest.raises(ValidationError) as error:
            xtce.NumericContextAlarm()  # type: ignore[reportCallIssue]

        assert error.value.errors()[0]["loc"] == ("context_match",)

    def test_rejects_invalid_context_match(self) -> None:
        """Reject values that are not context matches."""
        with pytest.raises(ValidationError) as error:
            xtce.NumericContextAlarm(context_match=42)  # type: ignore[arg-type]

        assert error.value.errors()[0]["loc"] == ("context_match",)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_round_trip(self, version: XtceVersion) -> None:
        """Preserve context and numeric ranges through every version."""
        original = xtce.NumericContextAlarm(
            context_match=_make_context_match(),
            static_alarm_ranges=xtce.AlarmRanges(watch_range=_make_float_range(1.0)),
        )

        round_tripped = xtce.NumericContextAlarm.from_xsdata(
            original.to_xsdata(version), version
        )

        assert round_tripped == original


class TestStringContextAlarm(VersionedModelTestMixin[xtce.StringContextAlarm]):
    """Test `xtce.StringContextAlarm`."""

    def _make_model(self) -> xtce.StringContextAlarm:
        return xtce.StringContextAlarm(
            context_match=_make_context_match(),
            alarms=[
                xtce.StringAlarmLevel(
                    level=xtce.ConcernLevel.WARNING,
                    match_pattern="^WARN.*",
                )
            ],
        )

    def _make_raw_model(self, version: XtceVersion) -> object:
        module = VERSION_MODULES[version]
        alarm_level = _make_raw_string_alarm_level(
            version, xtce.ConcernLevel.WARNING, "^WARN.*"
        )
        if version is XtceVersion.V1_1:
            alarm_list = module.StringAlarmType.StringAlarmList(
                string_alarm=[alarm_level]
            )
            raw_type = module.ParameterTypeSetType.StringParameterType.ContextAlarmList.ContextAlarm
        else:
            alarm_list = module.StringAlarmListType(string_alarm=[alarm_level])
            raw_type = module.StringContextAlarmType

        return raw_type(
            **_make_raw_alarm_kwargs(version),
            string_alarm_list=alarm_list,
            context_match=_make_raw_context_match(version),
        )

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export string context alarms for every version."""
        self._assert_to_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import string context alarms for every version."""
        self._assert_from_xsdata(version)

    def test_requires_context_match(self) -> None:
        """Require a context match for string context alarms."""
        with pytest.raises(ValidationError) as error:
            xtce.StringContextAlarm()  # type: ignore[reportCallIssue]

        assert error.value.errors()[0]["loc"] == ("context_match",)

    def test_rejects_invalid_context_match(self) -> None:
        """Reject values that are not context matches."""
        with pytest.raises(ValidationError) as error:
            xtce.StringContextAlarm(context_match=42)  # type: ignore[arg-type]

        assert error.value.errors()[0]["loc"] == ("context_match",)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_round_trip(self, version: XtceVersion) -> None:
        """Preserve context and string alarm levels through every version."""
        original = xtce.StringContextAlarm(
            context_match=_make_context_match(),
            alarms=[
                xtce.StringAlarmLevel(
                    level=xtce.ConcernLevel.WARNING,
                    match_pattern="^WARN.*",
                )
            ],
        )

        round_tripped = xtce.StringContextAlarm.from_xsdata(
            original.to_xsdata(version), version
        )

        assert round_tripped == original


class TestBinaryContextAlarm(VersionedModelTestMixin[xtce.BinaryContextAlarm]):
    """Test `xtce.BinaryContextAlarm`."""

    def _make_model(self) -> xtce.BinaryContextAlarm:
        return xtce.BinaryContextAlarm(
            context_match=_make_context_match(),
            min_violations=2,
        )

    def _make_raw_model(self, version: XtceVersion) -> object:
        module = VERSION_MODULES[version]
        if version is XtceVersion.V1_1:
            raw_type = module.ParameterTypeSetType.BinaryParameterType.ContextAlarmList.ContextAlarm
        else:
            raw_type = module.BinaryContextAlarmType
        return raw_type(
            **_make_raw_alarm_kwargs(version, min_violations=2),
            context_match=_make_raw_context_match(version),
        )

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export binary context alarms for every version."""
        self._assert_to_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import binary context alarms for every version."""
        self._assert_from_xsdata(version)

    def test_requires_context_match(self) -> None:
        """Require a context match for binary context alarms."""
        with pytest.raises(ValidationError) as error:
            xtce.BinaryContextAlarm()  # type: ignore[reportCallIssue]

        assert error.value.errors()[0]["loc"] == ("context_match",)

    def test_rejects_invalid_context_match(self) -> None:
        """Reject values that are not context matches."""
        with pytest.raises(ValidationError) as error:
            xtce.BinaryContextAlarm(context_match=42)  # type: ignore[arg-type]

        assert error.value.errors()[0]["loc"] == ("context_match",)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_round_trip(self, version: XtceVersion) -> None:
        """Preserve binary alarm context through every version."""
        original = xtce.BinaryContextAlarm(
            context_match=_make_context_match(),
            min_violations=2,
        )

        round_tripped = xtce.BinaryContextAlarm.from_xsdata(
            original.to_xsdata(version), version
        )

        assert round_tripped == original


class TestBooleanContextAlarm(VersionedModelTestMixin[xtce.BooleanContextAlarm]):
    """Test `xtce.BooleanContextAlarm`."""

    def _make_model(self) -> xtce.BooleanContextAlarm:
        return xtce.BooleanContextAlarm(
            context_match=_make_context_match(),
            min_violations=2,
        )

    def _make_raw_model(self, version: XtceVersion) -> object:
        module = VERSION_MODULES[version]
        if version is XtceVersion.V1_1:
            raw_type = module.ParameterTypeSetType.BooleanParameterType.ContextAlarmList.ContextAlarm
        else:
            raw_type = module.BooleanContextAlarmType
        return raw_type(
            **_make_raw_alarm_kwargs(version, min_violations=2),
            context_match=_make_raw_context_match(version),
        )

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export boolean context alarms for every version."""
        self._assert_to_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import boolean context alarms for every version."""
        self._assert_from_xsdata(version)

    def test_requires_context_match(self) -> None:
        """Require a context match for boolean context alarms."""
        with pytest.raises(ValidationError) as error:
            xtce.BooleanContextAlarm()  # type: ignore[reportCallIssue]

        assert error.value.errors()[0]["loc"] == ("context_match",)

    def test_rejects_invalid_context_match(self) -> None:
        """Reject values that are not context matches."""
        with pytest.raises(ValidationError) as error:
            xtce.BooleanContextAlarm(context_match=42)  # type: ignore[arg-type]

        assert error.value.errors()[0]["loc"] == ("context_match",)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_round_trip(self, version: XtceVersion) -> None:
        """Preserve boolean alarm context through every version."""
        original = xtce.BooleanContextAlarm(
            context_match=_make_context_match(),
            min_violations=2,
        )

        round_tripped = xtce.BooleanContextAlarm.from_xsdata(
            original.to_xsdata(version), version
        )

        assert round_tripped == original


class TestEnumerationContextAlarm(
    VersionedModelTestMixin[xtce.EnumerationContextAlarm]
):
    """Test `xtce.EnumerationContextAlarm`."""

    def _make_model(self) -> xtce.EnumerationContextAlarm:
        return xtce.EnumerationContextAlarm(
            context_match=_make_context_match(),
            alarms=[
                xtce.EnumerationAlarmLevel(
                    level=xtce.ConcernLevel.SEVERE,
                    enumeration_label="FAULT",
                )
            ],
            default_alarm_level=xtce.ConcernLevel.NORMAL,
        )

    def _make_raw_model(self, version: XtceVersion) -> object:
        module = VERSION_MODULES[version]
        alarm_level = (
            module.AlarmLevels("normal")
            if version is XtceVersion.V1_1
            else module.ConcernLevelsType("normal")
        )
        level = _make_raw_enumeration_alarm_level(
            version, xtce.ConcernLevel.SEVERE, "FAULT"
        )
        if version is XtceVersion.V1_1:
            alarm_list = module.EnumerationAlarmType.EnumerationAlarmList(
                enumeration_alarm=[level]
            )
            raw_type = module.ParameterTypeSetType.EnumeratedParameterType.ContextAlarmList.ContextAlarm
        else:
            alarm_list = module.EnumerationAlarmListType(enumeration_alarm=[level])
            raw_type = module.EnumerationContextAlarmType
        return raw_type(
            **_make_raw_alarm_kwargs(version),
            enumeration_alarm_list=alarm_list,
            default_alarm_level=alarm_level,
            context_match=_make_raw_context_match(version),
        )

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export enumeration context alarms for every version."""
        self._assert_to_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import enumeration context alarms for every version."""
        self._assert_from_xsdata(version)

    def test_requires_context_match(self) -> None:
        """Require a context match for enumeration context alarms."""
        with pytest.raises(ValidationError) as error:
            xtce.EnumerationContextAlarm()  # type: ignore[reportCallIssue]

        assert error.value.errors()[0]["loc"] == ("context_match",)

    def test_rejects_invalid_context_match(self) -> None:
        """Reject values that are not context matches."""
        with pytest.raises(ValidationError) as error:
            xtce.EnumerationContextAlarm(context_match=42)  # type: ignore[arg-type]

        assert error.value.errors()[0]["loc"] == ("context_match",)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_round_trip(self, version: XtceVersion) -> None:
        """Preserve enumeration context and levels through every version."""
        original = xtce.EnumerationContextAlarm(
            context_match=_make_context_match(),
            alarms=[
                xtce.EnumerationAlarmLevel(
                    level=xtce.ConcernLevel.SEVERE,
                    enumeration_label="FAULT",
                )
            ],
            default_alarm_level=xtce.ConcernLevel.NORMAL,
        )

        round_tripped = xtce.EnumerationContextAlarm.from_xsdata(
            original.to_xsdata(version), version
        )

        assert round_tripped == original


class TestTimeContextAlarm(VersionedModelTestMixin[xtce.TimeContextAlarm]):
    """Test `xtce.TimeContextAlarm`."""

    def _make_model(self) -> xtce.TimeContextAlarm:
        return xtce.TimeContextAlarm(
            context_match=_make_context_match(),
            static_alarm_ranges=xtce.TimeAlarmRanges(
                watch_range=_make_float_range(1.0),
            ),
        )

    def _make_raw_model(self, version: XtceVersion) -> object:
        module = VERSION_MODULES[version]
        if version is XtceVersion.V1_1:
            return module.TimeContextAlarmType(
                **_make_raw_alarm_kwargs(version),
                static_alarm_ranges=module.TimeAlarmType.StaticAlarmRanges(
                    watch_range=_make_raw_float_range(version, 1.0),
                    time_units=module.TimeUnits.SECONDS,
                ),
                context_match=_make_raw_context_match(version),
            )
        return module.TimeContextAlarmType(
            **_make_raw_alarm_kwargs(version),
            static_alarm_ranges=_make_raw_time_alarm_ranges(
                version, {"watch_range": 1.0}
            ),
            context_match=_make_raw_context_match(version),
        )

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export time context alarms for every version."""
        self._assert_to_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import time context alarms for every version."""
        self._assert_from_xsdata(version)

    def test_requires_context_match(self) -> None:
        """Require a context match for time context alarms."""
        with pytest.raises(ValidationError) as error:
            xtce.TimeContextAlarm()  # type: ignore[reportCallIssue]

        assert error.value.errors()[0]["loc"] == ("context_match",)

    def test_rejects_invalid_context_match(self) -> None:
        """Reject values that are not context matches."""
        with pytest.raises(ValidationError) as error:
            xtce.TimeContextAlarm(context_match=42)  # type: ignore[arg-type]

        assert error.value.errors()[0]["loc"] == ("context_match",)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_round_trip(self, version: XtceVersion) -> None:
        """Preserve time ranges and context through every version."""
        original = xtce.TimeContextAlarm(
            context_match=_make_context_match(),
            static_alarm_ranges=xtce.TimeAlarmRanges(
                watch_range=_make_float_range(1.0),
            ),
        )

        round_tripped = xtce.TimeContextAlarm.from_xsdata(
            original.to_xsdata(version), version
        )

        assert round_tripped == original
