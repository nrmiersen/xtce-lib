"""Tests for the `xtce_lib.xtce.command` module."""

import datetime
import logging
import xml.etree.ElementTree as ET
from decimal import Decimal

import pytest
from constants import VERSION_MODULES, XtceTestVersions
from pydantic import ValidationError
from xsdata.formats.dataclass.parsers import XmlParser
from xsdata.formats.dataclass.serializers import XmlSerializer
from xsdata.models.datatype import XmlDuration

from xtce_lib import DowngradePolicy, XtceDowngradeError, XtcePath, XtceVersion, xtce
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


def _raw_argument(version: XtceVersion, **fields: object) -> object:
    """Build a version-specific raw command argument."""
    module = VERSION_MODULES[version]
    raw_type = (
        module.MetaCommandType.ArgumentList.Argument
        if version is XtceVersion.V1_1
        else module.ArgumentType
    )
    return raw_type(name="Mode", argument_type_ref="/System/ModeType", **fields)


def _assignment(name: str, value: int | str) -> xtce.ArgumentAssignment:
    """Build an argument assignment."""
    return xtce.ArgumentAssignment(name=XtcePath(name), value=value)


def _raw_assignment(version: XtceVersion, name: str, value: str) -> object:
    """Build the corresponding raw argument assignment."""
    module = VERSION_MODULES[version]
    raw_type = (
        module.MetaCommandType.BaseMetaCommand.ArgumentAssignmentList.ArgumentAssignment
        if version is XtceVersion.V1_1
        else module.ArgumentAssignmentType
    )
    return raw_type(argument_name=name, argument_value=value)


def _raw_base(version: XtceVersion, with_assignments: bool) -> object:
    """Build a base command and optional ordered assignments."""
    module = VERSION_MODULES[version]
    legacy = version is XtceVersion.V1_1
    raw_type = (
        module.MetaCommandType.BaseMetaCommand if legacy else module.BaseMetaCommandType
    )
    list_type = (
        module.MetaCommandType.BaseMetaCommand.ArgumentAssignmentList
        if legacy
        else module.ArgumentAssignmentListType
    )
    return raw_type(
        meta_command_ref="/System/Base",
        argument_assignment_list=list_type(
            argument_assignment=[
                _raw_assignment(version, "Mode", "SAFE"),
                _raw_assignment(version, "Count", "7"),
            ]
        )
        if with_assignments
        else None,
    )


def _comparison() -> xtce.Comparison:
    """Build a non-default comparison."""
    return xtce.Comparison(
        ref=XtcePath("/System/Status"),
        instance=-2,
        use_calibrated_value=False,
        comparison_operator=xtce.ComparisonOperator.GT,
        value=7,
    )


def _raw_comparison(version: XtceVersion) -> object:
    """Build the corresponding raw comparison."""
    module = VERSION_MODULES[version]
    return module.ComparisonType(
        parameter_ref="/System/Status",
        instance=-2,
        use_calibrated_value=False,
        comparison_operator=module.ComparisonOperatorsType(">"),
        value="7",
    )


def _raw_constraint(version: XtceVersion, **fields: object) -> object:
    """Build a raw transmission constraint."""
    module = VERSION_MODULES[version]
    raw_type = (
        module.MetaCommandType.TransmissionConstraintList.TransmissionConstraint
        if version is XtceVersion.V1_1
        else module.TransmissionConstraintType
    )
    return raw_type(
        choice=_raw_comparison(version),
        time_out=XmlDuration("PT10S"),
        suspendable=True,
        **fields,
    )


def _raw_step(version: XtceVersion, reference: str, name: str, value: str) -> object:
    """Build a command step with its version-specific assignment list."""
    module = VERSION_MODULES[version]
    if version is XtceVersion.V1_1:
        step_type = module.CommandMetaDataType.MetaCommandSet.BlockMetaCommand.MetaCommandStepList.MetaCommandStep
        argument_list = step_type.ArgumentList(
            argument=[step_type.ArgumentList.Argument(name=name, value=value)]
        )
        return step_type(meta_command_ref=reference, argument_list=argument_list)
    assignments = module.ArgumentAssignmentListType(
        argument_assignment=[_raw_assignment(version, name, value)]
    )
    if version is XtceVersion.V1_2:
        return module.MetaCommandStepType(
            meta_command_ref=reference, argument_assigment_list=assignments
        )
    return module.MetaCommandStepType(
        meta_command_ref=reference, argument_assignment_list=assignments
    )


def _step(reference: str, name: str, value: int) -> xtce.MetaCommandStep:
    """Build a command step with an assignment."""
    return xtce.MetaCommandStep(
        meta_command_ref=XtcePath(reference),
        argument_assignments=[_assignment(name, value)],
    )


def _raw_block(version: XtceVersion) -> object:
    """Build a block with two distinct command steps."""
    module = VERSION_MODULES[version]
    if version is XtceVersion.V1_1:
        raw_type = module.CommandMetaDataType.MetaCommandSet.BlockMetaCommand
        list_type = raw_type.MetaCommandStepList
    else:
        raw_type = module.BlockMetaCommandType
        list_type = module.MetaCommandStepListType
    return raw_type(
        name="Block",
        meta_command_step_list=list_type(
            meta_command_step=[
                _raw_step(version, "/System/First", "Mode", "1"),
                _raw_step(version, "/System/Second", "Count", "2"),
            ]
        ),
    )


def _block() -> xtce.BlockMetaCommand:
    """Build a block with two distinct command steps."""
    return xtce.BlockMetaCommand(
        name="Block",
        meta_command_steps=[
            _step("/System/First", "Mode", 1),
            _step("/System/Second", "Count", 2),
        ],
    )


class TestArgument:
    """Test `xtce.Argument`."""

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    @pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
    @pytest.mark.parametrize(
        ("initial", "raw_initial"),
        [
            (None, None),
            (42, "42"),
            (2.5, "2.5"),
            ("SAFE", "SAFE"),
            (True, "true"),
            (False, "false"),
            (b"\xca\xfe", "cafe"),
            (datetime.timedelta(seconds=15), "PT15S"),
            (
                datetime.datetime(2026, 1, 1, tzinfo=datetime.timezone.utc),
                "2026-01-01T00:00:00Z",
            ),
        ],
        ids=[
            "absent",
            "integer",
            "float",
            "string",
            "boolean",
            "false",
            "binary",
            "duration",
            "datetime",
        ],
    )
    def test_scalar_values(
        self,
        version: XtceVersion,
        direction: str,
        initial: object,
        raw_initial: str | None,
    ) -> None:
        """Preserve scalar initial values in their XTCE lexical forms."""
        model = xtce.Argument.model_validate(
            {
                "name": "Mode",
                "argument_type_ref": XtcePath("/System/ModeType"),
                "initial_value": initial,
            }
        )
        _check_conversion(
            model, _raw_argument(version, initial_value=raw_initial), version, direction
        )

    @pytest.mark.parametrize(
        ("initial", "raw_initial"),
        [
            ([1, 2], "[1, 2]"),
            ({"state": "SAFE"}, '{"state": "SAFE"}'),
            ([], "[]"),
            ({}, "{}"),
        ],
        ids=["array", "aggregate", "empty-array", "empty-aggregate"],
    )
    @pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
    def test_composite_v1_3(
        self, initial: object, raw_initial: str, direction: str
    ) -> None:
        """Preserve XTCE 1.3 composite initial values using JSON."""
        model = xtce.Argument.model_validate(
            {
                "name": "Mode",
                "argument_type_ref": XtcePath("/System/ModeType"),
                "initial_value": initial,
            }
        )
        _check_conversion(
            model,
            _raw_argument(XtceVersion.V1_3, initial_value=raw_initial),
            XtceVersion.V1_3,
            direction,
        )

    @pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
    def test_nested_composite_v1_3(self, direction: str) -> None:
        """Preserve nested JSON composites and strings inside them."""
        model = xtce.Argument(
            name="Mode",
            argument_type_ref=XtcePath("/System/ModeType"),
            initial_value={"values": [1, {"state": "true"}]},
        )
        raw = _raw_argument(
            XtceVersion.V1_3, initial_value='{"values": [1, {"state": "true"}]}'
        )
        _check_conversion(model, raw, XtceVersion.V1_3, direction)

    @pytest.mark.parametrize(
        "value", ["[not JSON]", "[1,]", "[NaN]", '{"value": Infinity}']
    )
    def test_non_json_string_initial_value_v1_3(self, value: str) -> None:
        """Preserve invalid JSON as an ordinary string initial value."""
        raw = _raw_argument(XtceVersion.V1_3, initial_value=value)
        assert xtce.Argument.from_xsdata(raw, XtceVersion.V1_3) == xtce.Argument(
            name="Mode",
            argument_type_ref=XtcePath("/System/ModeType"),
            initial_value=value,
        )

    def test_composite_non_json_native_export(self) -> None:
        """Encode binary and time values as XTCE strings inside JSON."""
        model = xtce.Argument(
            name="Mode",
            argument_type_ref=XtcePath("/System/ModeType"),
            initial_value=[b"\xca\xfe", datetime.timedelta(seconds=12)],
        )
        assert model.to_xsdata(XtceVersion.V1_3) == _raw_argument(
            XtceVersion.V1_3, initial_value='["cafe", "PT12S"]'
        )

    def test_composite_export_rejects_non_json_float(self) -> None:
        """Reject non-finite floats instead of emitting invalid JSON."""
        model = xtce.Argument(
            name="Mode",
            argument_type_ref=XtcePath("/System/ModeType"),
            initial_value=[float("nan")],
        )
        with pytest.raises(ValueError):
            model.to_xsdata(XtceVersion.V1_3)

    @pytest.mark.parametrize(
        "version", XtceTestVersions.PRE_V1_2 + XtceTestVersions.V1_2
    )
    @pytest.mark.parametrize("policy", tuple(DowngradePolicy))
    @pytest.mark.parametrize(
        "initial", [[1, 2], [], {}], ids=["array", "empty-array", "empty-aggregate"]
    )
    def test_composite_downgrade(
        self,
        version: XtceVersion,
        policy: DowngradePolicy,
        initial: list[int] | dict[str, int],
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Apply downgrade policies when composite initial values are unavailable."""
        model = xtce.Argument.model_validate(
            {
                "name": "Mode",
                "argument_type_ref": XtcePath("/System/ModeType"),
                "initial_value": initial,
            }
        )
        if policy is DowngradePolicy.STRICT:
            with pytest.raises(XtceDowngradeError, match="initial_value"):
                model.to_xsdata(version, policy)
            return
        with caplog.at_level(logging.WARNING, logger="xtce_lib.xtce._base"):
            assert model.to_xsdata(version, policy) == _raw_argument(version)
        warnings = [
            r.getMessage() for r in caplog.records if r.levelno == logging.WARNING
        ]
        assert len(warnings) == (1 if policy is DowngradePolicy.WARN else 0)
        if warnings:
            assert "initial_value" in warnings[0]

    @pytest.mark.parametrize("field", ["name", "argument_type_ref"])
    def test_required_fields(self, field: str) -> None:
        """Require the argument name and type reference."""
        values: dict[str, object] = {
            "name": "Mode",
            "argument_type_ref": XtcePath("Type"),
        }
        del values[field]
        with pytest.raises(ValidationError) as error:
            xtce.Argument.model_validate(values)
        assert any(
            e["loc"] == (field,) and e["type"] == "missing"
            for e in error.value.errors()
        )


class TestArgumentAssignment:
    """Test `xtce.ArgumentAssignment`."""

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    @pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
    @pytest.mark.parametrize(
        ("value", "raw_value"),
        [
            (7, "7"),
            (2.5, "2.5"),
            ("SAFE", "SAFE"),
            (True, "true"),
            (False, "false"),
            (b"\xca\xfe", "cafe"),
            (datetime.timedelta(seconds=30), "PT30S"),
            (
                datetime.datetime(2026, 6, 1, tzinfo=datetime.timezone.utc),
                "2026-06-01T00:00:00Z",
            ),
        ],
        ids=[
            "integer",
            "float",
            "string",
            "boolean",
            "false",
            "binary",
            "duration",
            "datetime",
        ],
    )
    def test_values(
        self, version: XtceVersion, direction: str, value: object, raw_value: str
    ) -> None:
        """Preserve assignments using schema lexical representations."""
        model = xtce.ArgumentAssignment.model_validate(
            {"name": XtcePath("Mode"), "value": value}
        )
        _check_conversion(
            model, _raw_assignment(version, "Mode", raw_value), version, direction
        )

    @pytest.mark.parametrize("field", ["name", "value"])
    def test_required_fields(self, field: str) -> None:
        """Require a name and a value."""
        values: dict[str, object] = {"name": XtcePath("Mode"), "value": 7}
        del values[field]
        with pytest.raises(ValidationError) as error:
            xtce.ArgumentAssignment.model_validate(values)
        assert any(
            e["loc"] == (field,) and e["type"] == "missing"
            for e in error.value.errors()
        )

    def test_rejects_path_in_name(self) -> None:
        """Reject argument names containing a path."""
        with pytest.raises(ValidationError):
            _assignment("/System/Mode", 7)


class TestBaseMetaCommand:
    """Test `xtce.BaseMetaCommand`."""

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    @pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
    @pytest.mark.parametrize("with_assignments", [False, True])
    def test_conversion(
        self, version: XtceVersion, direction: str, with_assignments: bool
    ) -> None:
        """Preserve the reference and ordered assignments."""
        model = xtce.BaseMetaCommand(
            meta_command_ref=XtcePath("/System/Base"),
            argument_assignments=[_assignment("Mode", "SAFE"), _assignment("Count", 7)]
            if with_assignments
            else [],
        )
        _check_conversion(
            model, _raw_base(version, with_assignments), version, direction
        )

    def test_requires_reference(self) -> None:
        """Require the base command reference."""
        with pytest.raises(ValidationError) as error:
            xtce.BaseMetaCommand.model_validate({})
        assert any(e["loc"] == ("meta_command_ref",) for e in error.value.errors())


class TestTransmissionConstraint:
    """Test `xtce.TransmissionConstraint`."""

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    @pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
    def test_conversion(self, version: XtceVersion, direction: str) -> None:
        """Preserve criteria, timeout, and suspendability."""
        model = xtce.TransmissionConstraint(
            criteria=_comparison(),
            timeout=datetime.timedelta(seconds=10),
            suspendable=True,
        )
        _check_conversion(model, _raw_constraint(version), version, direction)

    @pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
    def test_restrictions_v1_3(self, direction: str) -> None:
        """Preserve ordered argument restrictions in XTCE 1.3."""
        module = VERSION_MODULES[XtceVersion.V1_3]
        model = xtce.TransmissionConstraint(
            criteria=_comparison(),
            timeout=datetime.timedelta(seconds=10),
            suspendable=True,
            argument_restrictions=[
                _assignment("Mode", "SAFE"),
                _assignment("Count", 7),
            ],
        )
        raw = _raw_constraint(
            XtceVersion.V1_3,
            argument_restriction_list=module.ArgumentAssignmentListType(
                argument_assignment=[
                    _raw_assignment(XtceVersion.V1_3, "Mode", "SAFE"),
                    _raw_assignment(XtceVersion.V1_3, "Count", "7"),
                ]
            ),
        )
        _check_conversion(model, raw, XtceVersion.V1_3, direction)

    @pytest.mark.parametrize("version", [XtceVersion.V1_1, XtceVersion.V1_2])
    @pytest.mark.parametrize("policy", tuple(DowngradePolicy))
    def test_restrictions_downgrade(
        self,
        version: XtceVersion,
        policy: DowngradePolicy,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Apply policies when restrictions cannot be represented."""
        model = xtce.TransmissionConstraint(
            criteria=_comparison(),
            timeout=datetime.timedelta(seconds=10),
            suspendable=True,
            argument_restrictions=[_assignment("Mode", "SAFE")],
        )
        if policy is DowngradePolicy.STRICT:
            with pytest.raises(XtceDowngradeError, match="argument_restrictions"):
                model.to_xsdata(version, policy)
            return
        with caplog.at_level(logging.WARNING, logger="xtce_lib.xtce._base"):
            assert model.to_xsdata(version, policy) == _raw_constraint(version)
        warnings = [
            r.getMessage() for r in caplog.records if r.levelno == logging.WARNING
        ]
        assert len(warnings) == (1 if policy is DowngradePolicy.WARN else 0)
        if warnings:
            assert "argument_restrictions" in warnings[0]

    def test_import_rejects_empty_restriction_element(self) -> None:
        """Reject a present restriction list without assignments."""
        module = VERSION_MODULES[XtceVersion.V1_3]
        raw = _raw_constraint(
            XtceVersion.V1_3,
            argument_restriction_list=module.ArgumentAssignmentListType(
                argument_assignment=[]
            ),
        )
        with pytest.raises(ValueError):
            xtce.TransmissionConstraint.from_xsdata(raw, XtceVersion.V1_3)


class TestSignificance:
    """Test `xtce.Significance`."""

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    @pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
    def test_critical(self, version: XtceVersion, direction: str) -> None:
        """Preserve critical significance and its non-default details."""
        module = VERSION_MODULES[version]
        level = (
            module.SignificanceTypeConsequenceLevel.CRITICAL
            if version is XtceVersion.V1_1
            else module.ConsequenceLevelType.CRITICAL
        )
        model = xtce.Significance(
            consequence_level=xtce.ConsequenceLevel.CRITICAL,
            space_system_at_risk=XtcePath("/System/Power"),
            reason_for_warning="Power loss",
        )
        raw = module.SignificanceType(
            consequence_level=level,
            space_system_at_risk="/System/Power",
            reason_for_warning="Power loss",
        )
        _check_conversion(model, raw, version, direction)

    @pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
    @pytest.mark.parametrize("level", list(xtce.ConsequenceLevel))
    @pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
    def test_modern_levels(
        self, version: XtceVersion, level: xtce.ConsequenceLevel, direction: str
    ) -> None:
        """Preserve every modern consequence level."""
        module = VERSION_MODULES[version]
        _check_conversion(
            xtce.Significance(consequence_level=level),
            module.SignificanceType(
                consequence_level=module.ConsequenceLevelType(level.value)
            ),
            version,
            direction,
        )

    @pytest.mark.parametrize("raw_level", [None, "none"])
    def test_legacy_normal(self, raw_level: str | None) -> None:
        """Interpret an absent or none legacy consequence as normal."""
        module = VERSION_MODULES[XtceVersion.V1_1]
        raw = module.SignificanceType(
            consequence_level=module.SignificanceTypeConsequenceLevel(raw_level)
            if raw_level
            else None
        )
        assert (
            xtce.Significance.from_xsdata(raw, XtceVersion.V1_1) == xtce.Significance()
        )

    @pytest.mark.parametrize("level", ["watch", "warning", "distress", "severe"])
    def test_import_rejects_unrepresentable_legacy_level(self, level: str) -> None:
        """Reject legacy levels that have no equivalent in the model."""
        module = VERSION_MODULES[XtceVersion.V1_1]
        raw = module.SignificanceType(
            consequence_level=module.SignificanceTypeConsequenceLevel(level)
        )
        with pytest.raises(ValueError):
            xtce.Significance.from_xsdata(raw, XtceVersion.V1_1)

    @pytest.mark.parametrize("policy", tuple(DowngradePolicy))
    def test_legacy_level_downgrade(
        self, policy: DowngradePolicy, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Apply policies when a consequence level is unavailable in XTCE 1.1."""
        model = xtce.Significance(consequence_level=xtce.ConsequenceLevel.VITAL)
        if policy is DowngradePolicy.STRICT:
            with pytest.raises(XtceDowngradeError, match="consequence_level"):
                model.to_xsdata(XtceVersion.V1_1, policy)
            return
        module = VERSION_MODULES[XtceVersion.V1_1]
        raw = module.SignificanceType(
            consequence_level=module.SignificanceTypeConsequenceLevel.NONE
        )
        with caplog.at_level(logging.WARNING, logger="xtce_lib.xtce._base"):
            assert model.to_xsdata(XtceVersion.V1_1, policy) == raw
        warnings = [
            r.getMessage() for r in caplog.records if r.levelno == logging.WARNING
        ]
        assert len(warnings) == (1 if policy is DowngradePolicy.WARN else 0)
        if warnings:
            assert "consequence_level" in warnings[0]


class TestContextSignificance:
    """Test `xtce.ContextSignificance`."""

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    @pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
    def test_conversion(self, version: XtceVersion, direction: str) -> None:
        """Preserve both the match criteria and significance."""
        module = VERSION_MODULES[version]
        legacy = version is XtceVersion.V1_1
        raw_type = (
            module.MetaCommandType.ContextSignificanceList.ContextSignificance
            if legacy
            else module.ContextSignificanceType
        )
        match_type = module.MatchCriteriaType if legacy else module.ContextMatchType
        level = (
            module.SignificanceTypeConsequenceLevel.CRITICAL
            if legacy
            else module.ConsequenceLevelType.CRITICAL
        )
        model = xtce.ContextSignificance(
            context_match=xtce.ContextMatch(criteria=_comparison()),
            significance=xtce.Significance(
                consequence_level=xtce.ConsequenceLevel.CRITICAL,
                reason_for_warning="Warning",
            ),
        )
        raw = raw_type(
            context_match=match_type(choice=_raw_comparison(version)),
            significance=module.SignificanceType(
                consequence_level=level, reason_for_warning="Warning"
            ),
        )
        _check_conversion(model, raw, version, direction)

    @pytest.mark.parametrize("field", ["context_match", "significance"])
    def test_required_fields(self, field: str) -> None:
        """Require both the match criteria and significance."""
        values: dict[str, object] = {
            "context_match": xtce.ContextMatch(criteria=_comparison()),
            "significance": xtce.Significance(),
        }
        del values[field]
        with pytest.raises(ValidationError) as error:
            xtce.ContextSignificance.model_validate(values)
        assert any(
            e["loc"] == (field,) and e["type"] == "missing"
            for e in error.value.errors()
        )


class TestInterlock:
    """Test `xtce.Interlock`."""

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    @pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
    def test_conversion(self, version: XtceVersion, direction: str) -> None:
        """Preserve scope, verifier stage, progress, and suspendability."""
        module = VERSION_MODULES[version]
        raw_type = (
            module.MetaCommandType.Interlock
            if version is XtceVersion.V1_1
            else module.InterlockType
        )
        model = xtce.Interlock(
            scope_to_space_system=XtcePath("/System/Power"),
            verification_to_wait_for=xtce.VerifierType.EXECUTING,
            verification_progress_percentage=75.5,
            suspendable=True,
        )
        raw = raw_type(
            scope_to_space_system="/System/Power",
            verification_to_wait_for=module.VerifierEnumerationType.EXECUTING,
            verification_progress_percentage=Decimal("75.5")
            if version is XtceVersion.V1_1
            else 75.5,
            suspendable=True,
        )
        _check_conversion(model, raw, version, direction)


class TestParameterToSet:
    """Test `xtce.ParameterToSet`."""

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    @pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
    def test_literal_value(self, version: XtceVersion, direction: str) -> None:
        """Preserve the parameter, literal value, and verifier stage."""
        module = VERSION_MODULES[version]
        raw_type = (
            module.MetaCommandType.ParameterToSetList.ParameterToSet
            if version is XtceVersion.V1_1
            else module.ParameterToSetType
        )
        model = xtce.ParameterToSet(
            ref=XtcePath("/System/State"),
            derivation_or_new_value="ACTIVE",
            set_on_verification=xtce.VerifierType.ACCEPTED,
        )
        raw = raw_type(
            parameter_ref="/System/State",
            choice="ACTIVE",
            set_on_verification=module.VerifierEnumerationType.ACCEPTED,
        )
        _check_conversion(model, raw, version, direction)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    @pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
    def test_derivation(self, version: XtceVersion, direction: str) -> None:
        """Preserve the version-specific math-operation choice."""
        module = VERSION_MODULES[version]
        if version is XtceVersion.V1_1:
            raw_type = module.MetaCommandType.ParameterToSetList.ParameterToSet
            raw_math = module.MathOperationType(choice=[3.5])
            value: float | str = 3.5
        elif version is XtceVersion.V1_2:
            raw_type = module.ParameterToSetType
            raw_math = module.MathOperationType(
                choice=[module.MathOperationCalibratorType.ValueOperand(value="3.5")]
            )
            value = "3.5"
        else:
            raw_type = module.ParameterToSetType
            raw_math = module.ArgumentMathOperationType(
                choice=[module.ArgumentMathOperationType.ValueOperand(value="3.5")]
            )
            value = "3.5"
        model = xtce.ParameterToSet(
            ref=XtcePath("/System/State"),
            derivation_or_new_value=xtce.ArgumentMathOperation(
                operation=[xtce.ValueOperand(value=value)]
            ),
        )
        raw = raw_type(parameter_ref="/System/State", choice=raw_math)
        _check_conversion(model, raw, version, direction)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_rejects_missing_choice_export(self, version: XtceVersion) -> None:
        """Reject a parameter-to-set without the required value or derivation."""
        model = xtce.ParameterToSet(ref=XtcePath("/System/State"))
        with pytest.raises(ValueError):
            model.to_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_rejects_missing_choice_import(self, version: XtceVersion) -> None:
        """Reject a raw parameter-to-set without the required choice."""
        module = VERSION_MODULES[version]
        raw_type = (
            module.MetaCommandType.ParameterToSetList.ParameterToSet
            if version is XtceVersion.V1_1
            else module.ParameterToSetType
        )
        with pytest.raises(ValueError):
            xtce.ParameterToSet.from_xsdata(
                raw_type(parameter_ref="/System/State"), version
            )


class TestParameterToSuspendAlarmsOn:
    """Test `xtce.ParameterToSuspendAlarmsOn`."""

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    @pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
    def test_conversion(self, version: XtceVersion, direction: str) -> None:
        """Preserve the parameter, duration, and verifier stage."""
        module = VERSION_MODULES[version]
        raw_type = (
            module.MetaCommandType.ParametersToSuspendAlarmsOnSet.ParameterToSuspendAlarmsOn
            if version is XtceVersion.V1_1
            else module.ParameterToSuspendAlarmsOnType
        )
        model = xtce.ParameterToSuspendAlarmsOn(
            ref=XtcePath("/System/State"),
            suspense_time=datetime.timedelta(seconds=12),
            verifier_to_trigger_on=xtce.VerifierType.ACCEPTED,
        )
        raw = raw_type(
            parameter_ref="/System/State",
            suspense_time=XmlDuration("PT12S"),
            verifier_to_trigger_on=module.VerifierEnumerationType.ACCEPTED,
        )
        _check_conversion(model, raw, version, direction)

    def test_requires_duration(self) -> None:
        """Require the alarm suspension duration."""
        with pytest.raises(ValidationError) as error:
            xtce.ParameterToSuspendAlarmsOn.model_validate({"ref": XtcePath("State")})
        assert any(e["loc"] == ("suspense_time",) for e in error.value.errors())


class TestMetaCommand:
    """Test `xtce.MetaCommand`."""

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    @pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
    def test_minimal(self, version: XtceVersion, direction: str) -> None:
        """Preserve a command with absent optional fields."""
        _check_conversion(
            xtce.MetaCommand(name="Command"),
            VERSION_MODULES[version].MetaCommandType(name="Command"),
            version,
            direction,
        )

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    @pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
    def test_nested_fields(self, version: XtceVersion, direction: str) -> None:
        """Preserve distinct nested arguments, constraints, and command settings."""
        module = VERSION_MODULES[version]
        legacy = version is XtceVersion.V1_1
        argument_list_type = (
            module.MetaCommandType.ArgumentList if legacy else module.ArgumentListType
        )
        constraint_list_type = (
            module.MetaCommandType.TransmissionConstraintList
            if legacy
            else module.TransmissionConstraintListType
        )
        parameter_list_type = (
            module.MetaCommandType.ParameterToSetList
            if legacy
            else module.ParameterToSetListType
        )
        parameter_type = (
            module.MetaCommandType.ParameterToSetList.ParameterToSet
            if legacy
            else module.ParameterToSetType
        )
        level = (
            module.SignificanceTypeConsequenceLevel.CRITICAL
            if legacy
            else module.ConsequenceLevelType.CRITICAL
        )
        interlock_type = (
            module.MetaCommandType.Interlock if legacy else module.InterlockType
        )
        model = xtce.MetaCommand(
            name="Command",
            short_description="Execute",
            base_meta_command=xtce.BaseMetaCommand(
                meta_command_ref=XtcePath("/System/Base")
            ),
            system_name="Power",
            abstract=True,
            arguments=[
                xtce.Argument(
                    name="Mode",
                    argument_type_ref=XtcePath("/System/ModeType"),
                    initial_value=7,
                )
            ],
            transmission_constraints=[
                xtce.TransmissionConstraint(
                    criteria=_comparison(),
                    timeout=datetime.timedelta(seconds=10),
                    suspendable=True,
                )
            ],
            default_significance=xtce.Significance(
                consequence_level=xtce.ConsequenceLevel.CRITICAL
            ),
            interlock=xtce.Interlock(suspendable=True),
            parameters_to_set=[
                xtce.ParameterToSet(
                    ref=XtcePath("/System/State"), derivation_or_new_value="ACTIVE"
                )
            ],
        )
        raw = module.MetaCommandType(
            name="Command",
            short_description="Execute",
            base_meta_command=_raw_base(version, False),
            system_name="Power",
            abstract=True,
            argument_list=argument_list_type(
                argument=[_raw_argument(version, initial_value="7")]
            ),
            transmission_constraint_list=constraint_list_type(
                transmission_constraint=[_raw_constraint(version)]
            ),
            default_significance=module.SignificanceType(consequence_level=level),
            interlock=interlock_type(suspendable=True),
            parameter_to_set_list=parameter_list_type(
                parameter_to_set=[
                    parameter_type(parameter_ref="/System/State", choice="ACTIVE")
                ]
            ),
        )
        _check_conversion(model, raw, version, direction)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    @pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
    def test_container_context_and_alarm_suspension(
        self, version: XtceVersion, direction: str
    ) -> None:
        """Preserve the container, contextual significance, and alarm suspension."""
        module = VERSION_MODULES[version]
        legacy = version is XtceVersion.V1_1
        context_type = (
            module.MetaCommandType.ContextSignificanceList.ContextSignificance
            if legacy
            else module.ContextSignificanceType
        )
        context_list_type = (
            module.MetaCommandType.ContextSignificanceList
            if legacy
            else module.ContextSignificanceListType
        )
        match_type = module.MatchCriteriaType if legacy else module.ContextMatchType
        level = (
            module.SignificanceTypeConsequenceLevel.CRITICAL
            if legacy
            else module.ConsequenceLevelType.CRITICAL
        )
        suspension_list_type = (
            module.MetaCommandType.ParametersToSuspendAlarmsOnSet
            if legacy
            else module.ParametersToSuspendAlarmsOnSetType
        )
        suspension_type = (
            suspension_list_type.ParameterToSuspendAlarmsOn
            if legacy
            else module.ParameterToSuspendAlarmsOnType
        )
        fixed_type = (
            module.CommandContainerEntryListType.FixedValueEntry
            if legacy
            else module.ArgumentFixedValueEntryType
        )
        model = xtce.MetaCommand(
            name="Command",
            command_container=xtce.CommandContainer(
                name="Packet",
                entries=[
                    xtce.ArgumentFixedValueEntry(
                        binary_value=b"\x12\x34", size_in_bits=16
                    )
                ],
            ),
            context_significance=[
                xtce.ContextSignificance(
                    context_match=xtce.ContextMatch(criteria=_comparison()),
                    significance=xtce.Significance(
                        consequence_level=xtce.ConsequenceLevel.CRITICAL
                    ),
                )
            ],
            parameters_to_suspend_alarms_on=[
                xtce.ParameterToSuspendAlarmsOn(
                    ref=XtcePath("/System/State"),
                    suspense_time=datetime.timedelta(seconds=12),
                    verifier_to_trigger_on=xtce.VerifierType.ACCEPTED,
                )
            ],
        )
        raw = module.MetaCommandType(
            name="Command",
            command_container=module.CommandContainerType(
                name="Packet",
                entry_list=module.CommandContainerEntryListType(
                    choice=[fixed_type(binary_value=b"\x12\x34", size_in_bits=16)]
                ),
            ),
            context_significance_list=context_list_type(
                context_significance=[
                    context_type(
                        context_match=match_type(choice=_raw_comparison(version)),
                        significance=module.SignificanceType(consequence_level=level),
                    )
                ]
            ),
            parameters_to_suspend_alarms_on_set=suspension_list_type(
                parameter_to_suspend_alarms_on=[
                    suspension_type(
                        parameter_ref="/System/State",
                        suspense_time=XmlDuration("PT12S"),
                        verifier_to_trigger_on=module.VerifierEnumerationType.ACCEPTED,
                    )
                ]
            ),
        )
        _check_conversion(model, raw, version, direction)

    @pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
    @pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
    def test_nested_verifier(self, version: XtceVersion, direction: str) -> None:
        """Preserve a command's verifier set."""
        module = VERSION_MODULES[version]
        model = xtce.MetaCommand(
            name="Command",
            verifier_set=xtce.VerifierSet(
                received_verifier=xtce.ReceivedVerifier(
                    verifier=_comparison(),
                    check_window=xtce.CheckWindow(
                        stop_time=datetime.timedelta(seconds=10)
                    ),
                )
            ),
        )
        raw = module.MetaCommandType(
            name="Command",
            verifier_set=module.VerifierSetType(
                received_verifier=module.ReceivedVerifierType(
                    choice=_raw_comparison(version),
                    choice_1=module.CheckWindowType(
                        time_to_stop_checking=XmlDuration("PT10S")
                    ),
                )
            ),
        )
        _check_conversion(model, raw, version, direction)

    @pytest.mark.parametrize("policy", tuple(DowngradePolicy))
    def test_nested_restriction_downgrade(
        self, policy: DowngradePolicy, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Propagate policy to nested transmission constraints."""
        version = XtceVersion.V1_2
        module = VERSION_MODULES[version]
        model = xtce.MetaCommand(
            name="Command",
            transmission_constraints=[
                xtce.TransmissionConstraint(
                    criteria=_comparison(),
                    timeout=datetime.timedelta(seconds=10),
                    suspendable=True,
                    argument_restrictions=[_assignment("Mode", "SAFE")],
                )
            ],
        )
        if policy is DowngradePolicy.STRICT:
            with pytest.raises(XtceDowngradeError, match="argument_restrictions"):
                model.to_xsdata(version, policy)
            return
        raw = module.MetaCommandType(
            name="Command",
            transmission_constraint_list=module.TransmissionConstraintListType(
                transmission_constraint=[_raw_constraint(version)]
            ),
        )
        with caplog.at_level(logging.WARNING, logger="xtce_lib.xtce._base"):
            assert model.to_xsdata(version, policy) == raw
        warnings = [
            r.getMessage() for r in caplog.records if r.levelno == logging.WARNING
        ]
        assert len(warnings) == (1 if policy is DowngradePolicy.WARN else 0)
        if warnings:
            assert "argument_restrictions" in warnings[0]

    @pytest.mark.parametrize(
        "field",
        [
            "arguments",
            "transmission_constraints",
            "context_significance",
            "parameters_to_set",
            "parameters_to_suspend_alarms_on",
        ],
    )
    def test_rejects_invalid_collection_member(self, field: str) -> None:
        """Reject invalid members of command collections."""
        with pytest.raises(ValidationError) as error:
            xtce.MetaCommand.model_validate({"name": "Command", field: [42]})
        assert any(e["loc"][:2] == (field, 0) for e in error.value.errors())


class TestMetaCommandRef:
    """Test `xtce.MetaCommandRef`."""

    def test_string_representation(self) -> None:
        """Render the referenced command path."""
        assert (
            str(xtce.MetaCommandRef(name=XtcePath("/System/Command")))
            == "/System/Command"
        )

    def test_rejects_empty_name(self) -> None:
        """Reject an empty command reference."""
        with pytest.raises(ValidationError) as error:
            xtce.MetaCommandRef(name=XtcePath(""))
        assert any(e["loc"] == ("name",) for e in error.value.errors())


class TestMetaCommandStep:
    """Test `xtce.MetaCommandStep`."""

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    @pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
    def test_assignments(self, version: XtceVersion, direction: str) -> None:
        """Preserve the version-specific assignment list."""
        _check_conversion(
            _step("/System/First", "Mode", 7),
            _raw_step(version, "/System/First", "Mode", "7"),
            version,
            direction,
        )

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_boolean_assignment_export(self, version: XtceVersion) -> None:
        """Export boolean assignments using the XML boolean lexical form."""
        model = xtce.MetaCommandStep(
            meta_command_ref=XtcePath("/System/First"),
            argument_assignments=[
                xtce.ArgumentAssignment(name=XtcePath("Mode"), value=True)
            ],
        )
        assert model.to_xsdata(version) == _raw_step(
            version, "/System/First", "Mode", "true"
        )

    def test_requires_reference(self) -> None:
        """Require the referenced command."""
        with pytest.raises(ValidationError) as error:
            xtce.MetaCommandStep.model_validate({})
        assert any(e["loc"] == ("meta_command_ref",) for e in error.value.errors())


class TestBlockMetaCommand:
    """Test `xtce.BlockMetaCommand`."""

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    @pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
    def test_ordered_steps(self, version: XtceVersion, direction: str) -> None:
        """Preserve ordered command steps and their assignments."""
        _check_conversion(_block(), _raw_block(version), version, direction)

    @pytest.mark.parametrize("steps", [None, []], ids=["missing", "empty"])
    def test_requires_steps(self, steps: list[object] | None) -> None:
        """Require at least one command step."""
        values: dict[str, object] = {"name": "Block"}
        if steps is not None:
            values["meta_command_steps"] = steps
        with pytest.raises(ValidationError) as error:
            xtce.BlockMetaCommand.model_validate(values)
        assert any(e["loc"] == ("meta_command_steps",) for e in error.value.errors())

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_export_rejects_mutated_empty_steps(self, version: XtceVersion) -> None:
        """Reject steps emptied after model validation."""
        model = _block()
        model.meta_command_steps.clear()
        with pytest.raises(ValueError):
            model.to_xsdata(version)


class TestCommandMetadata:
    """Test `xtce.CommandMetadata`."""

    @pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
    @pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
    def test_empty_modern(self, version: XtceVersion, direction: str) -> None:
        """Preserve absent optional sets in modern versions."""
        _check_conversion(
            xtce.CommandMetadata(),
            VERSION_MODULES[version].CommandMetaDataType(),
            version,
            direction,
        )

    @pytest.mark.parametrize("policy", tuple(DowngradePolicy))
    def test_empty_legacy_metadata_cannot_be_exported(
        self, policy: DowngradePolicy
    ) -> None:
        """Reject an absent required XTCE 1.1 command set."""
        with pytest.raises(ValueError):
            xtce.CommandMetadata().to_xsdata(XtceVersion.V1_1, policy)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    @pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
    def test_command_choices(self, version: XtceVersion, direction: str) -> None:
        """Preserve command definitions, blocks, and references in order."""
        module = VERSION_MODULES[version]
        set_type = (
            module.CommandMetaDataType.MetaCommandSet
            if version is XtceVersion.V1_1
            else module.MetaCommandSetType
        )
        model = xtce.CommandMetadata(
            meta_commands=[
                xtce.MetaCommand(name="Command"),
                _block(),
                xtce.MetaCommandRef(name=XtcePath("/System/Other")),
            ]
        )
        raw = module.CommandMetaDataType(
            meta_command_set=set_type(
                choice=[
                    module.MetaCommandType(name="Command"),
                    _raw_block(version),
                    "/System/Other",
                ]
            )
        )
        _check_conversion(model, raw, version, direction)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_import_rejects_empty_command_set(self, version: XtceVersion) -> None:
        """Reject a present command set without any command choices."""
        module = VERSION_MODULES[version]
        set_type = (
            module.CommandMetaDataType.MetaCommandSet
            if version is XtceVersion.V1_1
            else module.MetaCommandSetType
        )
        raw = module.CommandMetaDataType(meta_command_set=set_type(choice=[]))
        with pytest.raises(ValueError):
            xtce.CommandMetadata.from_xsdata(raw, version)

    def test_import_rejects_missing_legacy_command_set(self) -> None:
        """Reject a missing command set in XTCE 1.1."""
        module = VERSION_MODULES[XtceVersion.V1_1]
        raw = module.CommandMetaDataType(meta_command_set=None)
        with pytest.raises(ValueError, match="meta command set"):
            xtce.CommandMetadata.from_xsdata(raw, XtceVersion.V1_1)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    @pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
    def test_stream_and_algorithm_choices(
        self, version: XtceVersion, direction: str
    ) -> None:
        """Preserve independently constructed stream and algorithm choice sets."""
        module = VERSION_MODULES[version]
        set_type = (
            module.CommandMetaDataType.MetaCommandSet
            if version is XtceVersion.V1_1
            else module.MetaCommandSetType
        )
        model = xtce.CommandMetadata(
            meta_commands=[xtce.MetaCommand(name="Command")],
            streams=[
                xtce.CustomStream(
                    name="Stream",
                    encoding_algorithm=xtce.InputAlgorithm(name="Encode"),
                    decoding_algorithm=xtce.InputOutputAlgorithm(name="Decode"),
                    encoded_stream_ref=xtce.StreamRef(ref=XtcePath("Encoded")),
                    decoded_stream_ref=xtce.StreamRef(ref=XtcePath("Decoded")),
                )
            ],
            algorithms=[xtce.InputOutputTriggerAlgorithm(name="Transform")],
        )
        raw = module.CommandMetaDataType(
            meta_command_set=set_type(choice=[module.MetaCommandType(name="Command")]),
            stream_set=module.StreamSetType(
                choice=[
                    module.CustomStreamType(
                        name="Stream",
                        encoding_algorithm=module.InputAlgorithmType(name="Encode"),
                        decoding_algorithm=module.InputOutputAlgorithmType(
                            name="Decode", thread=False
                        ),
                        encoded_stream_ref="Encoded",
                        decoded_stream_ref="Decoded",
                    )
                ]
            ),
            algorithm_set=module.AlgorithmSetType(
                choice=[
                    module.InputOutputTriggerAlgorithmType(
                        name="Transform", thread=False
                    )
                ]
            ),
        )
        _check_conversion(model, raw, version, direction)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    @pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
    def test_algorithm_choice_without_stream(
        self, version: XtceVersion, direction: str
    ) -> None:
        """Preserve algorithm choices when there is no stream set."""
        module = VERSION_MODULES[version]
        set_type = (
            module.CommandMetaDataType.MetaCommandSet
            if version is XtceVersion.V1_1
            else module.MetaCommandSetType
        )
        model = xtce.CommandMetadata(
            meta_commands=[xtce.MetaCommand(name="Command")],
            algorithms=[xtce.InputOutputTriggerAlgorithm(name="Transform")],
        )
        raw = module.CommandMetaDataType(
            meta_command_set=set_type(choice=[module.MetaCommandType(name="Command")]),
            algorithm_set=module.AlgorithmSetType(
                choice=[
                    module.InputOutputTriggerAlgorithmType(
                        name="Transform", thread=False
                    )
                ]
            ),
        )
        _check_conversion(model, raw, version, direction)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_stream_and_algorithm_xml_round_trip(self, version: XtceVersion) -> None:
        """Serialize stream and algorithm choices as their schema elements."""
        model = xtce.CommandMetadata(
            meta_commands=[xtce.MetaCommand(name="Command")],
            streams=[
                xtce.CustomStream(
                    name="Stream",
                    encoding_algorithm=xtce.InputAlgorithm(name="Encode"),
                    decoding_algorithm=xtce.InputOutputAlgorithm(name="Decode"),
                    encoded_stream_ref=xtce.StreamRef(ref=XtcePath("Encoded")),
                    decoded_stream_ref=xtce.StreamRef(ref=XtcePath("Decoded")),
                )
            ],
            algorithms=[xtce.InputOutputTriggerAlgorithm(name="Transform")],
        )
        document = XmlSerializer().render(model.to_xsdata(version))  # type: ignore[reportUnknownMemberType]
        root = ET.fromstring(document)
        namespace = f"{{{version.value.namespace}}}"
        stream_set = root.find(f"{namespace}StreamSet")
        algorithm_set = root.find(f"{namespace}AlgorithmSet")
        assert stream_set is not None
        assert [element.tag for element in stream_set] == [f"{namespace}CustomStream"]
        assert algorithm_set is not None
        assert [element.tag for element in algorithm_set] == [
            f"{namespace}CustomAlgorithm"
        ]
        raw = XmlParser().from_string(  # type: ignore[reportUnknownMemberType]
            document, VERSION_MODULES[version].CommandMetaDataType
        )
        assert xtce.CommandMetadata.from_xsdata(raw, version) == model

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    @pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
    def test_definitions_and_containers(
        self, version: XtceVersion, direction: str
    ) -> None:
        """Preserve parameter and argument definitions, references, and containers."""
        module = VERSION_MODULES[version]
        legacy = version is XtceVersion.V1_1
        set_type = (
            module.CommandMetaDataType.MetaCommandSet
            if legacy
            else module.MetaCommandSetType
        )
        parameter_type = (
            module.ParameterTypeSetType.IntegerParameterType
            if legacy
            else module.IntegerParameterType
        )
        argument_type = (
            module.ArgumentTypeSetType.IntegerArgumentType
            if legacy
            else module.IntegerArgumentType
        )
        parameter = (
            module.ParameterSetType.Parameter if legacy else module.ParameterType
        )
        unit_set = module.BaseDataType.UnitSet() if legacy else module.UnitSetType()
        legacy_fields = {"valid_range_applies_to_calibrated": None} if legacy else {}
        model = xtce.CommandMetadata(
            parameter_types=[
                xtce.IntegerParameter(name="ParameterType", encoding_type=None)
            ],
            parameters=[
                xtce.Parameter(
                    name="Value", parameter_type_ref=XtcePath("ParameterType")
                ),
                xtce.ParameterRef(ref=XtcePath("/System/Shared")),
            ],
            argument_types=[
                xtce.IntegerArgument(name="ArgumentType", encoding_type=None)
            ],
            meta_commands=[xtce.MetaCommand(name="Command")],
            containers=[
                xtce.SequenceContainer(
                    name="Container",
                    entries=[xtce.ParameterRefEntry(parameter_ref=XtcePath("Value"))],
                )
            ],
        )
        raw = module.CommandMetaDataType(
            parameter_type_set=module.ParameterTypeSetType(
                choice=[
                    parameter_type(
                        name="ParameterType", unit_set=unit_set, **legacy_fields
                    )
                ]
            ),
            parameter_set=module.ParameterSetType(
                choice=[
                    parameter(name="Value", parameter_type_ref="ParameterType"),
                    module.ParameterRefType(parameter_ref="/System/Shared"),
                ]
            ),
            argument_type_set=module.ArgumentTypeSetType(
                choice=[
                    argument_type(
                        name="ArgumentType", unit_set=unit_set, **legacy_fields
                    )
                ]
            ),
            meta_command_set=set_type(choice=[module.MetaCommandType(name="Command")]),
            command_container_set=module.CommandContainerSetType(
                command_container=[
                    module.SequenceContainerType(
                        name="Container",
                        entry_list=module.EntryListType(
                            choice=[module.ParameterRefEntryType(parameter_ref="Value")]
                        ),
                        abstract=False,
                        idle_pattern=0,
                    )
                ]
            ),
        )
        _check_conversion(model, raw, version, direction)

    @pytest.mark.parametrize(
        "field",
        [
            "parameter_types",
            "parameters",
            "argument_types",
            "meta_commands",
            "containers",
            "streams",
            "algorithms",
        ],
    )
    def test_rejects_invalid_collection_member(self, field: str) -> None:
        """Reject invalid metadata collection members."""
        with pytest.raises(ValidationError) as error:
            xtce.CommandMetadata.model_validate({field: [42]})
        assert any(e["loc"][:2] == (field, 0) for e in error.value.errors())
