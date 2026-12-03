"""Tests for the `xtce_lib.xtce.verifier` module."""

import datetime
import logging

import pytest
from constants import VERSION_MODULES, XtceTestVersions
from pydantic import ValidationError
from xsdata.models.datatype import XmlDuration

from xtce_lib import (
    DowngradePolicy,
    XtceDowngradeError,
    XtcePath,
    XtceUnsupportedError,
    XtceVersion,
    xtce,
)
from xtce_lib.xtce._base import XtceBaseModel


def _check_conversion(
    model: XtceBaseModel, raw: object, version: XtceVersion, direction: str
) -> None:
    """Compare conversions with an independently constructed raw object."""
    if direction == "import":
        assert type(model).from_xsdata(raw, version) == model
    elif direction == "export":
        assert model.to_xsdata(version) == raw
    else:
        assert type(model).from_xsdata(model.to_xsdata(version), version) == model


def _window() -> xtce.CheckWindow:
    """Build a check window with distinct start and stop times."""
    return xtce.CheckWindow(
        start_time=datetime.timedelta(seconds=2),
        stop_time=datetime.timedelta(seconds=15),
        is_relative_to=xtce.TimeWindowIsRelativeTo.COMMAND_RELEASE,
    )


def _raw_window(version: XtceVersion) -> object:
    """Build the corresponding raw check window."""
    module = VERSION_MODULES[version]
    return module.CheckWindowType(
        time_to_start_checking=XmlDuration("PT2S"),
        time_to_stop_checking=XmlDuration("PT15S"),
        time_window_is_relative_to=module.TimeWindowIsRelativeToType.COMMAND_RELEASE,
    )


def _comparison(value: int) -> xtce.Comparison:
    """Build a comparison with a distinct value and non-default reference settings."""
    return xtce.Comparison(
        ref=XtcePath("/System/Mode"),
        instance=-2,
        use_calibrated_value=False,
        comparison_operator=xtce.ComparisonOperator.GT,
        value=value,
    )


def _raw_comparison(version: XtceVersion, value: int) -> object:
    """Build the corresponding versioned comparison."""
    module = VERSION_MODULES[version]
    return module.ComparisonType(
        parameter_ref="/System/Mode",
        instance=-2,
        use_calibrated_value=False,
        comparison_operator=module.ComparisonOperatorsType(">"),
        value=str(value),
    )


def _change() -> xtce.ParameterValueChange:
    """Build a parameter-value change verifier."""
    return xtce.ParameterValueChange(
        ref=xtce.ParameterRef(ref=XtcePath("/System/Counter")), change=1.5
    )


def _raw_change(version: XtceVersion) -> object:
    """Build the corresponding parameter-value change."""
    module = VERSION_MODULES[version]
    return module.ParameterValueChangeType(
        parameter_ref=module.ParameterRefType(parameter_ref="/System/Counter"),
        change=module.ChangeValueType(value=1.5),
    )


def _dynamic() -> xtce.DynamicValue:
    """Build a dynamic percentage using a non-default instance."""
    return xtce.DynamicValue(
        instance=xtce.ParameterInstanceRef(
            ref=XtcePath("/System/Progress"), instance=-2, use_calibrated_value=False
        )
    )


def _raw_dynamic(version: XtceVersion) -> object:
    """Build the corresponding dynamic percentage."""
    module = VERSION_MODULES[version]
    return module.DynamicValueType(
        parameter_instance_ref=module.ParameterInstanceRefType(
            parameter_ref="/System/Progress", instance=-2, use_calibrated_value=False
        )
    )


class TestParameterValueChange:
    """Test `xtce.ParameterValueChange`."""

    @pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
    @pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
    def test_conversion(self, version: XtceVersion, direction: str) -> None:
        """Preserve the parameter reference and change value."""
        _check_conversion(_change(), _raw_change(version), version, direction)

    @pytest.mark.parametrize("field", ["ref", "change"])
    def test_required_fields(self, field: str) -> None:
        """Require both the reference and change value."""
        values: dict[str, object] = {
            "ref": xtce.ParameterRef(ref=XtcePath("Counter")),
            "change": -2.0,
        }
        del values[field]
        with pytest.raises(ValidationError) as error:
            xtce.ParameterValueChange.model_validate(values)
        assert any(
            e["loc"] == (field,) and e["type"] == "missing"
            for e in error.value.errors()
        )

    @pytest.mark.parametrize("direction", ["import", "export"])
    def test_legacy_unsupported(self, direction: str) -> None:
        """Report that standalone XTCE 1.1 conversion is unsupported."""
        with pytest.raises(XtceUnsupportedError):
            if direction == "import":
                xtce.ParameterValueChange.from_xsdata(object(), XtceVersion.V1_1)
            else:
                _change().to_xsdata(XtceVersion.V1_1)


class TestCheckWindow:
    """Test `xtce.CheckWindow`."""

    @pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
    @pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
    def test_conversion(self, version: XtceVersion, direction: str) -> None:
        """Preserve the distinct boundaries and relative-time basis."""
        _check_conversion(_window(), _raw_window(version), version, direction)

    @pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
    @pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
    def test_optional_start_and_default_basis(
        self, version: XtceVersion, direction: str
    ) -> None:
        """Preserve an absent start time and the schema-default basis."""
        model = xtce.CheckWindow(stop_time=datetime.timedelta(seconds=10))
        raw = VERSION_MODULES[version].CheckWindowType(
            time_to_stop_checking=XmlDuration("PT10S")
        )
        _check_conversion(model, raw, version, direction)

    def test_requires_stop_time(self) -> None:
        """Require a stop time."""
        with pytest.raises(ValidationError) as error:
            xtce.CheckWindow.model_validate({})
        assert any(
            e["loc"] == ("stop_time",) and e["type"] == "missing"
            for e in error.value.errors()
        )

    @pytest.mark.parametrize("direction", ["import", "export"])
    def test_legacy_unsupported(self, direction: str) -> None:
        """Report that standalone XTCE 1.1 conversion is unsupported."""
        with pytest.raises(XtceUnsupportedError):
            if direction == "import":
                xtce.CheckWindow.from_xsdata(object(), XtceVersion.V1_1)
            else:
                _window().to_xsdata(XtceVersion.V1_1)


class TestCheckWindowAlgorithms:
    """Test `xtce.CheckWindowAlgorithms`."""

    @pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
    @pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
    def test_conversion(self, version: XtceVersion, direction: str) -> None:
        """Preserve distinct start and stop algorithms."""
        module = VERSION_MODULES[version]
        model = xtce.CheckWindowAlgorithms(
            start_time=xtce.InputAlgorithm(name="Start"),
            stop_time=xtce.InputAlgorithm(name="Stop"),
        )
        raw = module.CheckWindowAlgorithmsType(
            start_check=module.InputAlgorithmType(name="Start"),
            stop_time=module.InputAlgorithmType(name="Stop"),
        )
        _check_conversion(model, raw, version, direction)

    @pytest.mark.parametrize("field", ["start_time", "stop_time"])
    def test_requires_both_algorithms(self, field: str) -> None:
        """Require both check-window algorithms."""
        values: dict[str, object] = {
            "start_time": xtce.InputAlgorithm(name="Start"),
            "stop_time": xtce.InputAlgorithm(name="Stop"),
        }
        del values[field]
        with pytest.raises(ValidationError) as error:
            xtce.CheckWindowAlgorithms.model_validate(values)
        assert any(
            e["loc"] == (field,) and e["type"] == "missing"
            for e in error.value.errors()
        )

    @pytest.mark.parametrize("direction", ["import", "export"])
    def test_legacy_unsupported(self, direction: str) -> None:
        """Report that XTCE 1.1 algorithmic-window conversion is unsupported."""
        model = xtce.CheckWindowAlgorithms(
            start_time=xtce.InputAlgorithm(name="Start"),
            stop_time=xtce.InputAlgorithm(name="Stop"),
        )
        with pytest.raises(XtceUnsupportedError):
            if direction == "import":
                xtce.CheckWindowAlgorithms.from_xsdata(object(), XtceVersion.V1_1)
            else:
                model.to_xsdata(XtceVersion.V1_1)


_SIMPLE_VERIFIERS = [
    xtce.TransferredToRangeVerifier,
    xtce.SentFromRangeVerifier,
    xtce.ReceivedVerifier,
    xtce.AcceptedVerifier,
    xtce.QueuedVerifier,
]


class TestCommandVerifier:
    """Test common command-verifier behavior."""

    @pytest.mark.parametrize(
        "verifier_type", _SIMPLE_VERIFIERS, ids=lambda c: c.__name__
    )
    @pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
    @pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
    def test_simple_verifier_types(
        self,
        verifier_type: type[xtce.CommandVerifier],
        version: XtceVersion,
        direction: str,
    ) -> None:
        """Preserve inherited data and the concrete verifier type."""
        model = verifier_type(
            name="Verifier",
            short_description="Verification",
            verifier=_change(),
            check_window=_window(),
        )
        raw_type = getattr(VERSION_MODULES[version], verifier_type.__name__ + "Type")
        raw = raw_type(
            name="Verifier",
            short_description="Verification",
            choice=_raw_change(version),
            choice_1=_raw_window(version),
        )
        _check_conversion(model, raw, version, direction)

    @pytest.mark.parametrize("field", ["verifier", "check_window"])
    def test_requires_choices(self, field: str) -> None:
        """Require both the verification method and the check window."""
        values: dict[str, object] = {"verifier": _change(), "check_window": _window()}
        del values[field]
        with pytest.raises(ValidationError) as error:
            xtce.ReceivedVerifier.model_validate(values)
        assert any(
            e["loc"] == (field,) and e["type"] == "missing"
            for e in error.value.errors()
        )

    @pytest.mark.parametrize(
        "choice", ["comparison", "list", "container", "change", "algorithm", "boolean"]
    )
    @pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
    @pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
    def test_verifier_choices(
        self, choice: str, version: XtceVersion, direction: str
    ) -> None:
        """Preserve every supported verification choice."""
        module = VERSION_MODULES[version]
        if choice == "comparison":
            verifier = _comparison(7)
            raw_choice = _raw_comparison(version, 7)
        elif choice == "list":
            verifier = [_comparison(7), _comparison(9)]
            raw_choice = module.ComparisonListType(
                comparison=[_raw_comparison(version, 7), _raw_comparison(version, 9)]
            )
        elif choice == "container":
            verifier = xtce.ContainerRef(ref=XtcePath("/System/Packet"))
            raw_choice = module.ContainerRefType(container_ref="/System/Packet")
        elif choice == "change":
            verifier = _change()
            raw_choice = _raw_change(version)
        elif choice == "algorithm":
            verifier = xtce.InputAlgorithm(name="Verify")
            raw_choice = module.InputAlgorithmType(name="Verify")
        else:
            verifier = xtce.BooleanExpression(
                comparison=xtce.ComparisonCheck(
                    left=xtce.ParameterInstanceRef(ref=XtcePath("/System/Mode")),
                    comparison_operator=xtce.ComparisonOperator.GT,
                    right=7,
                )
            )
            raw_choice = module.BooleanExpressionType(
                choice=module.ComparisonCheckType(
                    choice=[
                        module.ParameterInstanceRefType(parameter_ref="/System/Mode"),
                        module.ComparisonOperatorsType(">"),
                    ],
                    value="7",
                )
            )
        model = xtce.ReceivedVerifier.model_validate(
            {"verifier": verifier, "check_window": _window()}
        )
        raw = module.ReceivedVerifierType(
            choice=raw_choice, choice_1=_raw_window(version)
        )
        _check_conversion(model, raw, version, direction)

    @pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
    @pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
    def test_algorithm_window(self, version: XtceVersion, direction: str) -> None:
        """Preserve the algorithmic window choice."""
        module = VERSION_MODULES[version]
        model = xtce.ReceivedVerifier(
            verifier=_comparison(7),
            check_window=xtce.CheckWindowAlgorithms(
                start_time=xtce.InputAlgorithm(name="Start"),
                stop_time=xtce.InputAlgorithm(name="Stop"),
            ),
        )
        raw = module.ReceivedVerifierType(
            choice=_raw_comparison(version, 7),
            choice_1=module.CheckWindowAlgorithmsType(
                start_check=module.InputAlgorithmType(name="Start"),
                stop_time=module.InputAlgorithmType(name="Stop"),
            ),
        )
        _check_conversion(model, raw, version, direction)

    @pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
    @pytest.mark.parametrize("missing", ["verifier", "window"])
    def test_import_rejects_missing_choice(
        self, version: XtceVersion, missing: str
    ) -> None:
        """Reject a raw verifier missing either required choice."""
        raw = VERSION_MODULES[version].ReceivedVerifierType(
            choice=None if missing == "verifier" else _raw_change(version),
            choice_1=None if missing == "window" else _raw_window(version),
        )
        with pytest.raises(ValueError, match="choice"):
            xtce.ReceivedVerifier.from_xsdata(raw, version)

    def test_rejects_empty_comparison_list(self) -> None:
        """Require at least one comparison when a list is the verification method."""
        with pytest.raises(ValidationError):
            xtce.ReceivedVerifier(verifier=[], check_window=_window())

    @pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
    def test_import_rejects_empty_comparison_list(self, version: XtceVersion) -> None:
        """Reject a raw comparison-list choice without any comparisons."""
        module = VERSION_MODULES[version]
        raw = module.ReceivedVerifierType(
            choice=module.ComparisonListType(comparison=[]),
            choice_1=_raw_window(version),
        )
        with pytest.raises(ValueError):
            xtce.ReceivedVerifier.from_xsdata(raw, version)

    @pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
    def test_export_rejects_mutated_empty_comparison_list(
        self, version: XtceVersion
    ) -> None:
        """Reject a comparison list emptied after construction."""
        model = xtce.ReceivedVerifier(verifier=[_comparison(7)], check_window=_window())
        assert isinstance(model.verifier, list)
        model.verifier.clear()
        with pytest.raises(ValueError):
            model.to_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
    def test_accepts_explicitly_empty_restrictions(self, version: XtceVersion) -> None:
        """Treat an explicitly empty restriction list as an absent element."""
        model = xtce.ReceivedVerifier(
            verifier=_change(), check_window=_window(), argument_restrictions=[]
        )
        assert model.argument_restrictions == []
        assert model.to_xsdata(version) == VERSION_MODULES[
            version
        ].ReceivedVerifierType(
            choice=_raw_change(version), choice_1=_raw_window(version)
        )

    @pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
    def test_argument_restrictions_v1_3(self, direction: str) -> None:
        """Preserve ordered argument restrictions in XTCE 1.3."""
        module = VERSION_MODULES[XtceVersion.V1_3]
        model = xtce.ReceivedVerifier(
            verifier=_change(),
            check_window=_window(),
            argument_restrictions=[
                xtce.ArgumentAssignment(name=XtcePath("Mode"), value="SCIENCE"),
                xtce.ArgumentAssignment(name=XtcePath("Count"), value=7),
            ],
        )
        raw = module.ReceivedVerifierType(
            choice=_raw_change(XtceVersion.V1_3),
            choice_1=_raw_window(XtceVersion.V1_3),
            argument_restriction_list=module.ArgumentAssignmentListType(
                argument_assignment=[
                    module.ArgumentAssignmentType(
                        argument_name="Mode", argument_value="SCIENCE"
                    ),
                    module.ArgumentAssignmentType(
                        argument_name="Count", argument_value="7"
                    ),
                ]
            ),
        )
        _check_conversion(model, raw, XtceVersion.V1_3, direction)

    def test_import_rejects_empty_restriction_element(self) -> None:
        """Reject a present restriction element without any assignments."""
        module = VERSION_MODULES[XtceVersion.V1_3]
        raw = module.ReceivedVerifierType(
            choice=_raw_change(XtceVersion.V1_3),
            choice_1=_raw_window(XtceVersion.V1_3),
            argument_restriction_list=module.ArgumentAssignmentListType(
                argument_assignment=[]
            ),
        )
        with pytest.raises(ValueError, match="argument restriction list"):
            xtce.ReceivedVerifier.from_xsdata(raw, XtceVersion.V1_3)

    @pytest.mark.parametrize("policy", tuple(DowngradePolicy))
    def test_absent_restrictions_downgrade_is_lossless(
        self, policy: DowngradePolicy, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Export absent restrictions to XTCE 1.2 without warnings."""
        model = xtce.ReceivedVerifier(verifier=_change(), check_window=_window())
        raw = VERSION_MODULES[XtceVersion.V1_2].ReceivedVerifierType(
            choice=_raw_change(XtceVersion.V1_2), choice_1=_raw_window(XtceVersion.V1_2)
        )
        with caplog.at_level(logging.WARNING, logger="xtce_lib.xtce._base"):
            assert model.to_xsdata(XtceVersion.V1_2, policy) == raw
        assert not [r for r in caplog.records if r.levelno == logging.WARNING]

    @pytest.mark.parametrize("policy", tuple(DowngradePolicy))
    def test_restrictions_downgrade(
        self, policy: DowngradePolicy, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Apply the downgrade policy when restrictions are unavailable."""
        model = xtce.ReceivedVerifier(
            verifier=_change(),
            check_window=_window(),
            argument_restrictions=[
                xtce.ArgumentAssignment(name=XtcePath("Mode"), value="SCIENCE")
            ],
        )
        if policy is DowngradePolicy.STRICT:
            with pytest.raises(XtceDowngradeError, match="argument_restrictions"):
                model.to_xsdata(XtceVersion.V1_2, policy)
            return
        raw = VERSION_MODULES[XtceVersion.V1_2].ReceivedVerifierType(
            choice=_raw_change(XtceVersion.V1_2),
            choice_1=_raw_window(XtceVersion.V1_2),
        )
        with caplog.at_level(logging.WARNING, logger="xtce_lib.xtce._base"):
            assert model.to_xsdata(XtceVersion.V1_2, policy) == raw
        warnings = [
            r.getMessage() for r in caplog.records if r.levelno == logging.WARNING
        ]
        assert len(warnings) == (1 if policy is DowngradePolicy.WARN else 0)
        if warnings:
            assert "argument_restrictions" in warnings[0]

    @pytest.mark.parametrize("direction", ["import", "export"])
    def test_legacy_unsupported(self, direction: str) -> None:
        """Report that command-verifier conversion to XTCE 1.1 is unsupported."""
        with pytest.raises(XtceUnsupportedError):
            if direction == "import":
                xtce.ReceivedVerifier.from_xsdata(object(), XtceVersion.V1_1)
            else:
                xtce.ReceivedVerifier(
                    verifier=_change(), check_window=_window()
                ).to_xsdata(XtceVersion.V1_1)


class TestExecutionVerifier:
    """Test `xtce.ExecutionVerifier`."""

    @pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
    @pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
    @pytest.mark.parametrize("percent", ["absent", "zero", "upper", "dynamic"])
    def test_percent_complete(
        self, version: XtceVersion, direction: str, percent: str
    ) -> None:
        """Preserve absent, boundary, and dynamically computed percentages."""
        module = VERSION_MODULES[version]
        values: dict[str, float | xtce.DynamicValue | None] = {
            "absent": None,
            "zero": 0.0,
            "upper": 100.0,
            "dynamic": _dynamic(),
        }
        raw_values: dict[str, object] = {
            "absent": None,
            "zero": module.PercentCompleteType(choice=0.0),
            "upper": module.PercentCompleteType(choice=100.0),
            "dynamic": module.PercentCompleteType(choice=_raw_dynamic(version)),
        }
        model = xtce.ExecutionVerifier(
            verifier=_change(), check_window=_window(), percent_complete=values[percent]
        )
        raw = module.ExecutionVerifierType(
            choice=_raw_change(version),
            choice_1=_raw_window(version),
            percent_complete=raw_values[percent],
        )
        _check_conversion(model, raw, version, direction)

    @pytest.mark.parametrize("percent", [-0.01, 100.01])
    def test_rejects_out_of_range_percent(self, percent: float) -> None:
        """Reject percentages below zero or above one hundred."""
        with pytest.raises(ValidationError) as error:
            xtce.ExecutionVerifier(
                verifier=_change(), check_window=_window(), percent_complete=percent
            )
        assert any(e["loc"][0] == "percent_complete" for e in error.value.errors())

    @pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
    def test_import_rejects_empty_percent_complete(self, version: XtceVersion) -> None:
        """Reject a present percent-complete element without its required choice."""
        module = VERSION_MODULES[version]
        raw = module.ExecutionVerifierType(
            choice=_raw_change(version),
            choice_1=_raw_window(version),
            percent_complete=module.PercentCompleteType(choice=None),
        )
        with pytest.raises(ValueError, match="percent|choice"):
            xtce.ExecutionVerifier.from_xsdata(raw, version)


class TestReturnParameterVerifiers:
    """Test completion and failure verifier return references."""

    @pytest.mark.parametrize(
        "verifier_type", [xtce.CompleteVerifier, xtce.FailedVerifier]
    )
    @pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
    @pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
    @pytest.mark.parametrize("has_return", [False, True])
    def test_return_reference(
        self,
        verifier_type: type[xtce.CompleteVerifier] | type[xtce.FailedVerifier],
        version: XtceVersion,
        direction: str,
        has_return: bool,
    ) -> None:
        """Preserve an optional return parameter reference."""
        module = VERSION_MODULES[version]
        model = verifier_type(
            verifier=_change(),
            check_window=_window(),
            return_parm_ref=xtce.ParameterRef(ref=XtcePath("/System/Result"))
            if has_return
            else None,
        )
        raw_type = getattr(module, verifier_type.__name__ + "Type")
        raw = raw_type(
            choice=_raw_change(version),
            choice_1=_raw_window(version),
            return_parm_ref=module.ParameterRefType(parameter_ref="/System/Result")
            if has_return
            else None,
        )
        _check_conversion(model, raw, version, direction)


class TestVerifierSet:
    """Test `xtce.VerifierSet`."""

    @pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
    @pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
    def test_empty(self, version: XtceVersion, direction: str) -> None:
        """Preserve an empty verifier set."""
        _check_conversion(
            xtce.VerifierSet(),
            VERSION_MODULES[version].VerifierSetType(),
            version,
            direction,
        )

    @pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
    @pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
    def test_all_stages(self, version: XtceVersion, direction: str) -> None:
        """Preserve all stages and the ordering of repeated verifiers."""
        module = VERSION_MODULES[version]
        model = xtce.VerifierSet(
            transferred_to_range_verifier=xtce.TransferredToRangeVerifier(
                name="Transferred", verifier=_comparison(1), check_window=_window()
            ),
            sent_from_range_verifier=xtce.SentFromRangeVerifier(
                name="Sent", verifier=_comparison(2), check_window=_window()
            ),
            received_verifier=xtce.ReceivedVerifier(
                name="Received", verifier=_comparison(3), check_window=_window()
            ),
            accepted_verifier=xtce.AcceptedVerifier(
                name="Accepted", verifier=_comparison(4), check_window=_window()
            ),
            queued_verifier=xtce.QueuedVerifier(
                name="Queued", verifier=_comparison(5), check_window=_window()
            ),
            execution_verifiers=[
                xtce.ExecutionVerifier(
                    name="ExecutionOne",
                    verifier=_comparison(6),
                    check_window=_window(),
                    percent_complete=25.0,
                ),
                xtce.ExecutionVerifier(
                    name="ExecutionTwo",
                    verifier=_comparison(7),
                    check_window=_window(),
                    percent_complete=75.0,
                ),
            ],
            complete_verifiers=[
                xtce.CompleteVerifier(
                    name="CompleteOne",
                    verifier=_comparison(8),
                    check_window=_window(),
                    return_parm_ref=xtce.ParameterRef(ref=XtcePath("/System/ResultA")),
                ),
                xtce.CompleteVerifier(
                    name="CompleteTwo",
                    verifier=_comparison(9),
                    check_window=_window(),
                    return_parm_ref=xtce.ParameterRef(ref=XtcePath("/System/ResultB")),
                ),
            ],
            failed_verifier=xtce.FailedVerifier(
                name="Failed",
                verifier=_comparison(10),
                check_window=_window(),
                return_parm_ref=xtce.ParameterRef(ref=XtcePath("/System/Error")),
            ),
        )
        raw = module.VerifierSetType(
            transferred_to_range_verifier=module.TransferredToRangeVerifierType(
                name="Transferred",
                choice=_raw_comparison(version, 1),
                choice_1=_raw_window(version),
            ),
            sent_from_range_verifier=module.SentFromRangeVerifierType(
                name="Sent",
                choice=_raw_comparison(version, 2),
                choice_1=_raw_window(version),
            ),
            received_verifier=module.ReceivedVerifierType(
                name="Received",
                choice=_raw_comparison(version, 3),
                choice_1=_raw_window(version),
            ),
            accepted_verifier=module.AcceptedVerifierType(
                name="Accepted",
                choice=_raw_comparison(version, 4),
                choice_1=_raw_window(version),
            ),
            queued_verifier=module.QueuedVerifierType(
                name="Queued",
                choice=_raw_comparison(version, 5),
                choice_1=_raw_window(version),
            ),
            execution_verifier=[
                module.ExecutionVerifierType(
                    name="ExecutionOne",
                    choice=_raw_comparison(version, 6),
                    choice_1=_raw_window(version),
                    percent_complete=module.PercentCompleteType(choice=25.0),
                ),
                module.ExecutionVerifierType(
                    name="ExecutionTwo",
                    choice=_raw_comparison(version, 7),
                    choice_1=_raw_window(version),
                    percent_complete=module.PercentCompleteType(choice=75.0),
                ),
            ],
            complete_verifier=[
                module.CompleteVerifierType(
                    name="CompleteOne",
                    choice=_raw_comparison(version, 8),
                    choice_1=_raw_window(version),
                    return_parm_ref=module.ParameterRefType(
                        parameter_ref="/System/ResultA"
                    ),
                ),
                module.CompleteVerifierType(
                    name="CompleteTwo",
                    choice=_raw_comparison(version, 9),
                    choice_1=_raw_window(version),
                    return_parm_ref=module.ParameterRefType(
                        parameter_ref="/System/ResultB"
                    ),
                ),
            ],
            failed_verifier=module.FailedVerifierType(
                name="Failed",
                choice=_raw_comparison(version, 10),
                choice_1=_raw_window(version),
                return_parm_ref=module.ParameterRefType(parameter_ref="/System/Error"),
            ),
        )
        _check_conversion(model, raw, version, direction)

    @pytest.mark.parametrize("field", ["execution_verifiers", "complete_verifiers"])
    def test_invalid_collection_member(self, field: str) -> None:
        """Reject malformed members of repeated verifier collections."""
        with pytest.raises(ValidationError) as error:
            xtce.VerifierSet.model_validate({field: [42]})
        assert any(e["loc"][:2] == (field, 0) for e in error.value.errors())

    @pytest.mark.parametrize("policy", tuple(DowngradePolicy))
    def test_nested_restrictions_downgrade(
        self, policy: DowngradePolicy, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Propagate downgrade policies to nested verifiers."""
        model = xtce.VerifierSet(
            execution_verifiers=[
                xtce.ExecutionVerifier(
                    verifier=_change(),
                    check_window=_window(),
                    argument_restrictions=[
                        xtce.ArgumentAssignment(name=XtcePath("Mode"), value="SCIENCE")
                    ],
                )
            ]
        )
        if policy is DowngradePolicy.STRICT:
            with pytest.raises(XtceDowngradeError, match="argument_restrictions"):
                model.to_xsdata(XtceVersion.V1_2, policy)
            return
        module = VERSION_MODULES[XtceVersion.V1_2]
        raw = module.VerifierSetType(
            execution_verifier=[
                module.ExecutionVerifierType(
                    choice=_raw_change(XtceVersion.V1_2),
                    choice_1=_raw_window(XtceVersion.V1_2),
                )
            ]
        )
        with caplog.at_level(logging.WARNING, logger="xtce_lib.xtce._base"):
            assert model.to_xsdata(XtceVersion.V1_2, policy) == raw
        warnings = [
            r.getMessage() for r in caplog.records if r.levelno == logging.WARNING
        ]
        assert len(warnings) == (1 if policy is DowngradePolicy.WARN else 0)
        if warnings:
            assert "argument_restrictions" in warnings[0]

    @pytest.mark.parametrize("direction", ["import", "export"])
    def test_legacy_unsupported(self, direction: str) -> None:
        """Report that verifier-set conversion to XTCE 1.1 is unsupported."""
        with pytest.raises(XtceUnsupportedError):
            if direction == "import":
                xtce.VerifierSet.from_xsdata(object(), XtceVersion.V1_1)
            else:
                xtce.VerifierSet().to_xsdata(XtceVersion.V1_1)
