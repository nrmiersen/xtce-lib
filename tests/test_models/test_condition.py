"""Tests for the `xtce_lib.xtce.condition` module."""

import datetime

import pytest
from _versioned_model_tests import VersionedModelTestMixin
from constants import VERSION_MODULES, XtceTestVersions
from pydantic import ValidationError

from xtce_lib import DowngradePolicy, XtceDowngradeError, XtcePath, XtceVersion, xtce

ScalarValue = int | float | str | bool | bytes | datetime.timedelta | datetime.datetime


def _make_comparison(value: int = 42) -> xtce.Comparison:
    """Build a comparison with a non-default operator and instance."""
    return xtce.Comparison(
        ref=XtcePath("/System/Parameter"),
        instance=-1,
        use_calibrated_value=False,
        comparison_operator=xtce.ComparisonOperator.GT,
        value=value,
    )


def _make_parameter_ref() -> xtce.ParameterInstanceRef:
    """Build a parameter instance reference."""
    return xtce.ParameterInstanceRef(
        ref=XtcePath("/System/Parameter"), instance=-1, use_calibrated_value=False
    )


def _make_check(value: int = 42) -> xtce.ComparisonCheck:
    """Build a comparison check against a literal."""
    return xtce.ComparisonCheck(
        left=_make_parameter_ref(),
        comparison_operator=xtce.ComparisonOperator.GT,
        right=value,
    )


def _make_argument_check(value: int = 42) -> xtce.ArgumentComparisonCheck:
    """Build an argument comparison check with a parameter reference."""
    return xtce.ArgumentComparisonCheck(
        left=_make_parameter_ref(),
        comparison_operator=xtce.ComparisonOperator.GT,
        right=value,
    )


def _make_argument_comparison(value: int = 42) -> xtce.ArgumentComparison:
    """Build an argument comparison with a parameter reference."""
    return xtce.ArgumentComparison(
        instance_ref=_make_parameter_ref(),
        comparison_operator=xtce.ComparisonOperator.GT,
        value=value,
    )


def _make_raw_comparison(version: XtceVersion, value: int = 42) -> object:
    """Build a raw comparison independently of model conversion."""
    module = VERSION_MODULES[version]
    return module.ComparisonType(
        parameter_ref="/System/Parameter",
        instance=-1,
        use_calibrated_value=False,
        comparison_operator=module.ComparisonOperatorsType(">"),
        value=str(value),
    )


def _make_raw_parameter_ref(version: XtceVersion) -> object:
    """Build a raw parameter instance reference."""
    return VERSION_MODULES[version].ParameterInstanceRefType(
        parameter_ref="/System/Parameter", instance=-1, use_calibrated_value=False
    )


def _make_raw_check(version: XtceVersion, value: int = 42) -> object:
    """Build a raw comparison check against a literal."""
    module = VERSION_MODULES[version]
    return module.ComparisonCheckType(
        choice=[_make_raw_parameter_ref(version), module.ComparisonOperatorsType(">")],
        value=str(value),
    )


def _make_raw_argument_check(version: XtceVersion, value: int = 42) -> object:
    """Build a raw argument comparison check for the given version."""
    if version is XtceVersion.V1_1:
        return _make_raw_check(version, value)
    module = VERSION_MODULES[version]
    return module.ArgumentComparisonCheckType(
        choice=[_make_raw_parameter_ref(version)],
        comparison_operator=module.ComparisonOperatorsType(">"),
        value=str(value),
    )


def _make_raw_argument_comparison(version: XtceVersion, value: int = 42) -> object:
    """Build a raw argument comparison for the given version."""
    if version is XtceVersion.V1_1:
        return _make_raw_comparison(version, value)
    module = VERSION_MODULES[version]
    return module.ArgumentComparisonType(
        choice=_make_raw_parameter_ref(version),
        comparison_operator=module.ComparisonOperatorsType(">"),
        value=str(value),
    )


def _make_raw_group(
    version: XtceVersion, *, argument: bool, conjunction: bool
) -> object:
    """Build a raw condition group with two distinct comparisons."""
    module = VERSION_MODULES[version]
    if argument and version is not XtceVersion.V1_1:
        group_type = (
            module.ArgumentAndedConditionsType
            if conjunction
            else module.ArgumentOredConditionsType
        )
        checks = [_make_raw_argument_check(version, value) for value in (1, 2)]
    else:
        group_type = (
            module.AndedConditionsType if conjunction else module.OredConditionsType
        )
        checks = [_make_raw_check(version, value) for value in (1, 2)]
    return group_type(choice=checks)


def _make_lookup(value: int) -> xtce.DiscreteLookup:
    """Build a lookup with a distinct criterion and result."""
    return xtce.DiscreteLookup(criteria=_make_comparison(value), value=value + 10)


def _make_argument_lookup(value: int) -> xtce.ArgumentDiscreteLookup:
    """Build an argument lookup with a distinct criterion and result."""
    return xtce.ArgumentDiscreteLookup(
        criteria=_make_argument_comparison(value), value=value + 10
    )


def _make_raw_lookup(version: XtceVersion, value: int, *, argument: bool) -> object:
    """Build a raw lookup with an independently constructed criterion."""
    module = VERSION_MODULES[version]
    if version is XtceVersion.V1_1:
        raw_type = module.IntegerValueType.DiscreteLookupList.DiscreteLookup
    else:
        raw_type = (
            module.ArgumentDiscreteLookupType if argument else module.DiscreteLookupType
        )
    choice = (
        _make_raw_argument_comparison(version, value)
        if argument
        else _make_raw_comparison(version, value)
    )
    return raw_type(choice=choice, value=value + 10)


def _make_raw_lookup_list(version: XtceVersion, *, argument: bool) -> object:
    """Build a raw lookup list with the version-appropriate default."""
    module = VERSION_MODULES[version]
    if version is XtceVersion.V1_1:
        raw_type = module.IntegerValueType.DiscreteLookupList
    else:
        raw_type = (
            module.ArgumentDiscreteLookupListType
            if argument
            else module.DiscreteLookupListType
        )
    kwargs: dict[str, object] = {
        "discrete_lookup": [
            _make_raw_lookup(version, 1, argument=argument),
            _make_raw_lookup(version, 2, argument=argument),
        ]
    }
    if version is XtceVersion.V1_3:
        kwargs["default_value"] = 99
    return raw_type(**kwargs)


def _make_match_criteria() -> xtce.MatchCriteria:
    """Build a `xtce.MatchCriteria` with a single comparison."""
    return xtce.MatchCriteria(
        criteria=xtce.Comparison(
            ref=XtcePath("/System/Parameter"),
            value=42,
        )
    )


def _make_raw_match_criteria(version: XtceVersion) -> object:
    """Build a raw `MatchCriteriaType` for the given version."""
    module = VERSION_MODULES[version]
    return module.MatchCriteriaType(
        choice=module.ComparisonType(
            parameter_ref="/System/Parameter",
            value="42",
        )
    )


class TestMatchCriteria(VersionedModelTestMixin[xtce.MatchCriteria]):
    """Test `xtce.MatchCriteria`."""

    def _make_model(self) -> xtce.MatchCriteria:
        """Build a representative condition model."""
        return _make_match_criteria()

    def _make_raw_model(self, version: XtceVersion) -> object:
        """Build the corresponding raw object for the version."""
        return _make_raw_match_criteria(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import match criteria from a version's raw object."""
        self._assert_from_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export match criteria to a version's raw object."""
        self._assert_to_xsdata(version)

    def test_requires_criteria(self) -> None:
        """Require match criteria."""
        with pytest.raises(ValidationError) as error:
            xtce.MatchCriteria()  # type: ignore[reportCallIssue]

        assert error.value.errors()[0]["loc"] == ("criteria",)
        assert error.value.errors()[0]["type"] == "missing"

    def test_accepts_comparison(self) -> None:
        """Accept a comparison as criteria."""
        comparison = xtce.Comparison(
            ref=XtcePath("/System/Parameter"),
            value=42,
        )
        match_criteria = xtce.MatchCriteria(criteria=comparison)

        assert match_criteria.criteria == comparison

    def test_accepts_comparison_list(self) -> None:
        """Accept a list of comparisons as criteria."""
        comparisons = [
            xtce.Comparison(ref=XtcePath("/System/Parameter1"), value=42),
            xtce.Comparison(ref=XtcePath("/System/Parameter2"), value=43),
        ]
        match_criteria = xtce.MatchCriteria(criteria=comparisons)

        assert match_criteria.criteria == comparisons

    def test_accepts_boolean_expression(self) -> None:
        """Accept a boolean expression as criteria."""
        expression = xtce.BooleanExpression(
            comparison=xtce.ComparisonCheck(
                left=xtce.ParameterInstanceRef(ref=XtcePath("/System/Parameter1")),
                comparison_operator=xtce.ComparisonOperator.GT,
                right=42,
            )
        )
        match_criteria = xtce.MatchCriteria(criteria=expression)

        assert match_criteria.criteria == expression

    def test_accepts_input_algorithm(self) -> None:
        """Accept an input algorithm as criteria."""
        algorithm = xtce.InputAlgorithm(name="example_algorithm")
        match_criteria = xtce.MatchCriteria(criteria=algorithm)

        assert match_criteria.criteria == algorithm

    def test_rejects_empty_comparison_list(self) -> None:
        """Require at least one comparison in a list."""
        with pytest.raises(ValidationError) as error:
            xtce.MatchCriteria(criteria=[])

        assert any(
            item["type"] == "too_short" and item["loc"][0] == "criteria"
            for item in error.value.errors()
        )

    def test_accepts_one_comparison_in_list(self) -> None:
        """Accept a comparison list at its minimum length."""
        comparison = _make_comparison()

        assert xtce.MatchCriteria(criteria=[comparison]).criteria == [comparison]

    def test_rejects_invalid_comparison_list_item(self) -> None:
        """Reject a comparison list containing an invalid item."""
        with pytest.raises(ValidationError) as error:
            xtce.MatchCriteria(criteria=[42])  # type: ignore[list-item]

        assert any(
            item["loc"][0] == "criteria" and item["loc"][-1] == 0
            for item in error.value.errors()
        )

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_round_trip_comparison(self, version: XtceVersion) -> None:
        """Preserve a comparison through a versioned round trip."""
        original = xtce.MatchCriteria(
            criteria=xtce.Comparison(
                ref=XtcePath("/System/Parameter"),
                value=42,
            )
        )

        raw = original.to_xsdata(version)
        assert type(raw) is VERSION_MODULES[version].MatchCriteriaType
        assert xtce.MatchCriteria.from_xsdata(raw, version) == original

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_round_trip_comparison_list(self, version: XtceVersion) -> None:
        """Preserve every comparison in a list through a versioned round trip."""
        original = xtce.MatchCriteria(
            criteria=[
                xtce.Comparison(
                    ref=XtcePath("/System/Parameter1"),
                    value=42,
                ),
                xtce.Comparison(
                    ref=XtcePath("/System/Parameter2"),
                    value=43,
                ),
            ]
        )

        raw = original.to_xsdata(version)
        assert type(raw) is VERSION_MODULES[version].MatchCriteriaType
        round_tripped = xtce.MatchCriteria.from_xsdata(raw, version)

        assert round_tripped == original

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_round_trip_boolean_expression(self, version: XtceVersion) -> None:
        """Preserve a boolean expression through a versioned round trip."""
        original = xtce.MatchCriteria(
            criteria=xtce.BooleanExpression(
                comparison=xtce.ComparisonCheck(
                    left=xtce.ParameterInstanceRef(ref=XtcePath("/System/Parameter1")),
                    comparison_operator=xtce.ComparisonOperator.GT,
                    right=42,
                )
            )
        )

        raw = original.to_xsdata(version)
        assert type(raw) is VERSION_MODULES[version].MatchCriteriaType
        assert xtce.MatchCriteria.from_xsdata(raw, version) == original

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_round_trip_input_algorithm(self, version: XtceVersion) -> None:
        """Preserve an input algorithm through every version."""
        original = xtce.MatchCriteria(
            criteria=xtce.InputAlgorithm(name="example_algorithm")
        )

        raw = original.to_xsdata(version)
        assert type(raw) is VERSION_MODULES[version].MatchCriteriaType
        assert xtce.MatchCriteria.from_xsdata(raw, version) == original

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_comparison_list_conversion(self, version: XtceVersion) -> None:
        """Import and export a list of distinct comparisons."""
        model = xtce.MatchCriteria(criteria=[_make_comparison(1), _make_comparison(2)])
        module = VERSION_MODULES[version]
        list_type = (
            module.MatchCriteriaType.ComparisonList
            if version is XtceVersion.V1_1
            else module.ComparisonListType
        )
        raw = module.MatchCriteriaType(
            choice=list_type(
                comparison=[
                    _make_raw_comparison(version, 1),
                    _make_raw_comparison(version, 2),
                ]
            )
        )

        assert model.to_xsdata(version) == raw
        assert xtce.MatchCriteria.from_xsdata(raw, version) == model

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_boolean_expression_conversion(self, version: XtceVersion) -> None:
        """Import and export a boolean expression choice."""
        model = xtce.MatchCriteria(
            criteria=xtce.BooleanExpression(comparison=_make_check())
        )
        module = VERSION_MODULES[version]
        raw = module.MatchCriteriaType(
            choice=module.BooleanExpressionType(choice=_make_raw_check(version))
        )

        assert model.to_xsdata(version) == raw
        assert xtce.MatchCriteria.from_xsdata(raw, version) == model

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_input_algorithm_conversion(self, version: XtceVersion) -> None:
        """Import and export an input algorithm choice."""
        model = xtce.MatchCriteria(criteria=xtce.InputAlgorithm(name="Algorithm"))
        module = VERSION_MODULES[version]
        raw = module.MatchCriteriaType(
            choice=module.InputAlgorithmType(name="Algorithm")
        )

        assert model.to_xsdata(version) == raw
        assert xtce.MatchCriteria.from_xsdata(raw, version) == model


class TestComparison(VersionedModelTestMixin[xtce.Comparison]):
    """Test `xtce.Comparison`."""

    def _make_model(self) -> xtce.Comparison:
        """Build a representative condition model."""
        return _make_comparison()

    def _make_raw_model(self, version: XtceVersion) -> object:
        """Build the corresponding raw object for the version."""
        return _make_raw_comparison(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import comparison fields independently."""
        self._assert_from_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export comparison fields independently."""
        self._assert_to_xsdata(version)

    def test_defaults(self) -> None:
        """Default the operator and inherited instance settings."""
        model = xtce.Comparison(ref=XtcePath("/System/Parameter"), value=1)

        assert model.instance == 0
        assert model.use_calibrated_value is True
        assert model.comparison_operator == xtce.ComparisonOperator.EQ

    def test_requires_ref_and_value(self) -> None:
        """Require a reference and comparison value."""
        with pytest.raises(ValidationError) as error:
            xtce.Comparison()  # type: ignore[reportCallIssue]

        assert {item["loc"] for item in error.value.errors()} == {("ref",), ("value",)}

    def test_rejects_unknown_operator(self) -> None:
        """Reject a comparison operator outside the enum."""
        with pytest.raises(ValidationError) as error:
            xtce.Comparison(
                ref=XtcePath("/System/Parameter"),
                value=1,
                comparison_operator="invalid",  # type: ignore[arg-type]
            )

        assert error.value.errors()[0]["loc"] == ("comparison_operator",)
        assert error.value.errors()[0]["type"] == "enum"

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    @pytest.mark.parametrize(
        "value",
        (
            12,
            3.5,
            "armed",
            True,
            b"\xab\x12",
            datetime.timedelta(days=1, seconds=5),
            datetime.datetime(2024, 1, 2, 3, 4, 5),
        ),
    )
    def test_round_trip_values(self, version: XtceVersion, value: ScalarValue) -> None:
        """Preserve supported literal types through every version."""
        original = xtce.Comparison(ref=XtcePath("/System/Parameter"), value=value)

        raw = original.to_xsdata(version)

        assert xtce.Comparison.from_xsdata(raw, version) == original


class TestArgumentComparison(VersionedModelTestMixin[xtce.ArgumentComparison]):
    """Test `xtce.ArgumentComparison`."""

    def _make_model(self) -> xtce.ArgumentComparison:
        """Build a representative condition model."""
        return _make_argument_comparison()

    def _make_raw_model(self, version: XtceVersion) -> object:
        """Build the corresponding raw object for the version."""
        return _make_raw_argument_comparison(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import a parameter comparison for each version."""
        self._assert_from_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export a parameter comparison for each version."""
        self._assert_to_xsdata(version)

    def test_requires_reference_and_value(self) -> None:
        """Require an instance reference and value."""
        with pytest.raises(ValidationError) as error:
            xtce.ArgumentComparison()  # type: ignore[reportCallIssue]

        assert {item["loc"] for item in error.value.errors()} == {
            ("instance_ref",),
            ("value",),
        }

    @pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
    def test_argument_reference_conversion(self, version: XtceVersion) -> None:
        """Import and export an argument reference in supported versions."""
        model = xtce.ArgumentComparison(
            instance_ref=xtce.ArgumentInstanceRef(
                ref="ArgumentA", use_calibrated_value=False
            ),
            comparison_operator=xtce.ComparisonOperator.NEQ,
            value=7,
        )
        module = VERSION_MODULES[version]
        raw = module.ArgumentComparisonType(
            choice=module.ArgumentInstanceRefType(
                argument_ref="ArgumentA", use_calibrated_value=False
            ),
            comparison_operator=module.ComparisonOperatorsType("!="),
            value="7",
        )

        assert model.to_xsdata(version) == raw
        assert xtce.ArgumentComparison.from_xsdata(raw, version) == model

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_round_trip(self, version: XtceVersion) -> None:
        """Preserve a parameter comparison through each version."""
        model = self._make_model()

        assert (
            xtce.ArgumentComparison.from_xsdata(model.to_xsdata(version), version)
            == model
        )

    @pytest.mark.parametrize("policy", tuple(DowngradePolicy))
    def test_v1_1_rejects_argument_reference(
        self, policy: DowngradePolicy, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Reject argument references that cannot be represented in XTCE 1.1."""
        model = xtce.ArgumentComparison(
            instance_ref=xtce.ArgumentInstanceRef(ref="ArgumentA"), value=1
        )
        expected_error = (
            XtceDowngradeError if policy is DowngradePolicy.STRICT else TypeError
        )

        with caplog.at_level("WARNING", logger="xtce_lib.xtce._base"):
            with pytest.raises(expected_error, match="instance_ref"):
                model.to_xsdata(XtceVersion.V1_1, policy)

        warnings = [
            record for record in caplog.records if record.levelname == "WARNING"
        ]
        if policy is DowngradePolicy.WARN:
            assert len(warnings) == 1
            assert "'instance_ref'" in warnings[0].getMessage()
        else:
            assert warnings == []


class TestComparisonCheck(VersionedModelTestMixin[xtce.ComparisonCheck]):
    """Test `xtce.ComparisonCheck`."""

    def _make_model(self) -> xtce.ComparisonCheck:
        """Build a representative condition model."""
        return _make_check()

    def _make_raw_model(self, version: XtceVersion) -> object:
        """Build the corresponding raw object for the version."""
        return _make_raw_check(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import a comparison against a literal."""
        self._assert_from_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export a comparison against a literal."""
        self._assert_to_xsdata(version)

    def test_requires_operands_and_operator(self) -> None:
        """Require both operands and the operator."""
        with pytest.raises(ValidationError) as error:
            xtce.ComparisonCheck()  # type: ignore[reportCallIssue]

        assert {item["loc"] for item in error.value.errors()} == {
            ("left",),
            ("comparison_operator",),
            ("right",),
        }

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_parameter_right_operand_conversion(self, version: XtceVersion) -> None:
        """Import and export distinct parameter operands."""
        model = xtce.ComparisonCheck(
            left=_make_parameter_ref(),
            comparison_operator=xtce.ComparisonOperator.NEQ,
            right=xtce.ParameterInstanceRef(ref=XtcePath("/System/Other"), instance=2),
        )
        module = VERSION_MODULES[version]
        raw = module.ComparisonCheckType(
            choice=[
                _make_raw_parameter_ref(version),
                module.ComparisonOperatorsType("!="),
                module.ParameterInstanceRefType(
                    parameter_ref="/System/Other", instance=2
                ),
            ]
        )

        assert model.to_xsdata(version) == raw
        assert xtce.ComparisonCheck.from_xsdata(raw, version) == model

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_rejects_missing_raw_right_operand(self, version: XtceVersion) -> None:
        """Reject a raw comparison without a right operand."""
        module = VERSION_MODULES[version]
        raw = module.ComparisonCheckType(
            choice=[
                _make_raw_parameter_ref(version),
                module.ComparisonOperatorsType(">"),
            ]
        )

        with pytest.raises(ValueError, match="missing right-hand side"):
            xtce.ComparisonCheck.from_xsdata(raw, version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    @pytest.mark.parametrize(
        "right",
        (42, "locked", datetime.timedelta(minutes=3), datetime.datetime(2024, 5, 6)),
    )
    def test_round_trip_literal(self, version: XtceVersion, right: ScalarValue) -> None:
        """Preserve literal right-hand operands through each version."""
        model = xtce.ComparisonCheck(
            left=_make_parameter_ref(),
            comparison_operator=xtce.ComparisonOperator.EQ,
            right=right,
        )

        assert (
            xtce.ComparisonCheck.from_xsdata(model.to_xsdata(version), version) == model
        )


class TestArgumentComparisonCheck(
    VersionedModelTestMixin[xtce.ArgumentComparisonCheck]
):
    """Test `xtce.ArgumentComparisonCheck`."""

    def _make_model(self) -> xtce.ArgumentComparisonCheck:
        """Build a representative condition model."""
        return _make_argument_check()

    def _make_raw_model(self, version: XtceVersion) -> object:
        """Build the corresponding raw object for the version."""
        return _make_raw_argument_check(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import an argument comparison against a literal."""
        self._assert_from_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export an argument comparison against a literal."""
        self._assert_to_xsdata(version)

    def test_requires_operands_and_operator(self) -> None:
        """Require both operands and the operator."""
        with pytest.raises(ValidationError) as error:
            xtce.ArgumentComparisonCheck()  # type: ignore[reportCallIssue]

        assert {item["loc"] for item in error.value.errors()} == {
            ("left",),
            ("comparison_operator",),
            ("right",),
        }

    @pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
    def test_argument_operands_conversion(self, version: XtceVersion) -> None:
        """Import and export distinct argument operands."""
        model = xtce.ArgumentComparisonCheck(
            left=xtce.ArgumentInstanceRef(ref="ArgumentA", use_calibrated_value=False),
            comparison_operator=xtce.ComparisonOperator.LTE,
            right=xtce.ArgumentInstanceRef(ref="ArgumentB"),
        )
        module = VERSION_MODULES[version]
        raw = module.ArgumentComparisonCheckType(
            choice=[
                module.ArgumentInstanceRefType(
                    argument_ref="ArgumentA", use_calibrated_value=False
                ),
                module.ArgumentInstanceRefType(argument_ref="ArgumentB"),
            ],
            comparison_operator=module.ComparisonOperatorsType("<="),
        )

        assert model.to_xsdata(version) == raw
        assert xtce.ArgumentComparisonCheck.from_xsdata(raw, version) == model

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_round_trip(self, version: XtceVersion) -> None:
        """Preserve a parameter-based check through each version."""
        model = self._make_model()

        assert (
            xtce.ArgumentComparisonCheck.from_xsdata(model.to_xsdata(version), version)
            == model
        )

    @pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
    def test_parameter_right_operand_conversion(self, version: XtceVersion) -> None:
        """Import and export an argument compared with a parameter."""
        model = xtce.ArgumentComparisonCheck(
            left=xtce.ArgumentInstanceRef(ref="ArgumentA"),
            comparison_operator=xtce.ComparisonOperator.GT,
            right=_make_parameter_ref(),
        )
        module = VERSION_MODULES[version]
        raw = module.ArgumentComparisonCheckType(
            choice=[
                module.ArgumentInstanceRefType(argument_ref="ArgumentA"),
                _make_raw_parameter_ref(version),
            ],
            comparison_operator=module.ComparisonOperatorsType(">"),
        )

        assert model.to_xsdata(version) == raw
        assert xtce.ArgumentComparisonCheck.from_xsdata(raw, version) == model

    @pytest.mark.parametrize("field", ("left", "right"))
    def test_v1_1_rejects_argument_operand(self, field: str) -> None:
        """Reject an argument reference on either side in XTCE 1.1."""
        parameter = _make_parameter_ref()
        argument = xtce.ArgumentInstanceRef(ref="ArgumentA")
        model = xtce.ArgumentComparisonCheck(
            left=argument if field == "left" else parameter,
            comparison_operator=xtce.ComparisonOperator.EQ,
            right=argument if field == "right" else 1,
        )

        with pytest.raises(XtceDowngradeError, match=field):
            model.to_xsdata(XtceVersion.V1_1)


class TestAndedConditions(VersionedModelTestMixin[xtce.AndedConditions]):
    """Test `xtce.AndedConditions`."""

    def _make_model(self) -> xtce.AndedConditions:
        """Build a representative condition model."""
        return xtce.AndedConditions(conditions=[_make_check(1), _make_check(2)])

    def _make_raw_model(self, version: XtceVersion) -> object:
        """Build the corresponding raw object for the version."""
        return _make_raw_group(version, argument=False, conjunction=True)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import an ordered AND group."""
        self._assert_from_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export an ordered AND group."""
        self._assert_to_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_round_trip(self, version: XtceVersion) -> None:
        """Preserve both conditions in every version."""
        model = self._make_model()

        assert (
            xtce.AndedConditions.from_xsdata(model.to_xsdata(version), version) == model
        )


class TestOredConditions(VersionedModelTestMixin[xtce.OredConditions]):
    """Test `xtce.OredConditions`."""

    def _make_model(self) -> xtce.OredConditions:
        """Build a representative condition model."""
        return xtce.OredConditions(conditions=[_make_check(1), _make_check(2)])

    def _make_raw_model(self, version: XtceVersion) -> object:
        """Build the corresponding raw object for the version."""
        return _make_raw_group(version, argument=False, conjunction=False)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import an ordered OR group."""
        self._assert_from_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export an ordered OR group."""
        self._assert_to_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_round_trip(self, version: XtceVersion) -> None:
        """Preserve both conditions in every version."""
        model = self._make_model()

        assert (
            xtce.OredConditions.from_xsdata(model.to_xsdata(version), version) == model
        )

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_nested_and_conversion(self, version: XtceVersion) -> None:
        """Preserve a nested AND group in both conversion directions."""
        model = xtce.OredConditions(
            conditions=[
                _make_check(3),
                xtce.AndedConditions(conditions=[_make_check(1), _make_check(2)]),
            ]
        )
        raw = VERSION_MODULES[version].OredConditionsType(
            choice=[
                _make_raw_check(version, 3),
                _make_raw_group(version, argument=False, conjunction=True),
            ]
        )

        assert model.to_xsdata(version) == raw
        assert xtce.OredConditions.from_xsdata(raw, version) == model


class TestArgumentAndedConditions(
    VersionedModelTestMixin[xtce.ArgumentAndedConditions]
):
    """Test `xtce.ArgumentAndedConditions`."""

    def _make_model(self) -> xtce.ArgumentAndedConditions:
        """Build a representative condition model."""
        return xtce.ArgumentAndedConditions(
            conditions=[_make_argument_check(1), _make_argument_check(2)]
        )

    def _make_raw_model(self, version: XtceVersion) -> object:
        """Build the corresponding raw object for the version."""
        return _make_raw_group(version, argument=True, conjunction=True)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import an ordered argument AND group."""
        self._assert_from_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export an ordered argument AND group."""
        self._assert_to_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_round_trip(self, version: XtceVersion) -> None:
        """Preserve both argument conditions in every version."""
        model = self._make_model()

        assert (
            xtce.ArgumentAndedConditions.from_xsdata(model.to_xsdata(version), version)
            == model
        )


class TestArgumentOredConditions(VersionedModelTestMixin[xtce.ArgumentOredConditions]):
    """Test `xtce.ArgumentOredConditions`."""

    def _make_model(self) -> xtce.ArgumentOredConditions:
        """Build a representative condition model."""
        return xtce.ArgumentOredConditions(
            conditions=[_make_argument_check(1), _make_argument_check(2)]
        )

    def _make_raw_model(self, version: XtceVersion) -> object:
        """Build the corresponding raw object for the version."""
        return _make_raw_group(version, argument=True, conjunction=False)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import an ordered argument OR group."""
        self._assert_from_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export an ordered argument OR group."""
        self._assert_to_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_round_trip(self, version: XtceVersion) -> None:
        """Preserve both argument conditions in every version."""
        model = self._make_model()

        assert (
            xtce.ArgumentOredConditions.from_xsdata(model.to_xsdata(version), version)
            == model
        )

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_nested_and_conversion(self, version: XtceVersion) -> None:
        """Preserve a nested argument AND group in both directions."""
        model = xtce.ArgumentOredConditions(
            conditions=[
                _make_argument_check(3),
                xtce.ArgumentAndedConditions(
                    conditions=[_make_argument_check(1), _make_argument_check(2)]
                ),
            ]
        )
        module = VERSION_MODULES[version]
        group_type = (
            module.OredConditionsType
            if version is XtceVersion.V1_1
            else module.ArgumentOredConditionsType
        )
        raw = group_type(
            choice=[
                _make_raw_argument_check(version, 3),
                _make_raw_group(version, argument=True, conjunction=True),
            ]
        )

        assert model.to_xsdata(version) == raw
        assert xtce.ArgumentOredConditions.from_xsdata(raw, version) == model


class TestConditionGroupValidation:
    """Test the shared cardinality rules for condition groups."""

    @pytest.mark.parametrize(
        "model_type",
        (
            xtce.AndedConditions,
            xtce.OredConditions,
            xtce.ArgumentAndedConditions,
            xtce.ArgumentOredConditions,
        ),
    )
    @pytest.mark.parametrize("count", (0, 1))
    def test_rejects_fewer_than_two_conditions(
        self,
        model_type: type[
            xtce.AndedConditions
            | xtce.OredConditions
            | xtce.ArgumentAndedConditions
            | xtce.ArgumentOredConditions
        ],
        count: int,
    ) -> None:
        """Require at least two conditions in each group."""
        is_argument = model_type in (
            xtce.ArgumentAndedConditions,
            xtce.ArgumentOredConditions,
        )
        conditions = (
            [_make_argument_check(1)] * count
            if is_argument
            else [_make_check(1)] * count
        )

        with pytest.raises(ValidationError) as error:
            model_type(conditions=conditions)  # type: ignore[arg-type]

        assert error.value.errors()[0]["loc"] == ("conditions",)
        assert error.value.errors()[0]["type"] == "too_short"


class TestBooleanExpression(VersionedModelTestMixin[xtce.BooleanExpression]):
    """Test `xtce.BooleanExpression`."""

    def _make_model(self) -> xtce.BooleanExpression:
        """Build a representative condition model."""
        return xtce.BooleanExpression(comparison=_make_check())

    def _make_raw_model(self, version: XtceVersion) -> object:
        """Build the corresponding raw object for the version."""
        return VERSION_MODULES[version].BooleanExpressionType(
            choice=_make_raw_check(version)
        )

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import a comparison expression."""
        self._assert_from_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export a comparison expression."""
        self._assert_to_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_round_trip(self, version: XtceVersion) -> None:
        """Preserve a comparison expression through each version."""
        model = self._make_model()

        result = xtce.BooleanExpression.from_xsdata(model.to_xsdata(version), version)

        assert result == model

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    @pytest.mark.parametrize("conjunction", (True, False), ids=("and", "or"))
    def test_group_conversion(self, version: XtceVersion, conjunction: bool) -> None:
        """Import and export AND and OR expression choices."""
        group = (
            xtce.AndedConditions(conditions=[_make_check(1), _make_check(2)])
            if conjunction
            else xtce.OredConditions(conditions=[_make_check(1), _make_check(2)])
        )
        model = xtce.BooleanExpression(comparison=group)
        raw = VERSION_MODULES[version].BooleanExpressionType(
            choice=_make_raw_group(version, argument=False, conjunction=conjunction)
        )

        assert model.to_xsdata(version) == raw
        assert xtce.BooleanExpression.from_xsdata(raw, version) == model


class TestArgumentBooleanExpression(
    VersionedModelTestMixin[xtce.ArgumentBooleanExpression]
):
    """Test `xtce.ArgumentBooleanExpression`."""

    def _make_model(self) -> xtce.ArgumentBooleanExpression:
        """Build a representative condition model."""
        return xtce.ArgumentBooleanExpression(comparison=_make_argument_check())

    def _make_raw_model(self, version: XtceVersion) -> object:
        """Build the corresponding raw object for the version."""
        module = VERSION_MODULES[version]
        raw_type = (
            module.BooleanExpressionType
            if version is XtceVersion.V1_1
            else module.ArgumentBooleanExpressionType
        )
        return raw_type(choice=_make_raw_argument_check(version))

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import an argument comparison expression."""
        self._assert_from_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export an argument comparison expression."""
        self._assert_to_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_round_trip(self, version: XtceVersion) -> None:
        """Preserve an argument expression through each version."""
        model = self._make_model()

        result = xtce.ArgumentBooleanExpression.from_xsdata(
            model.to_xsdata(version), version
        )

        assert result == model

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    @pytest.mark.parametrize("conjunction", (True, False), ids=("and", "or"))
    def test_group_conversion(self, version: XtceVersion, conjunction: bool) -> None:
        """Import and export argument AND and OR expression choices."""
        group = (
            xtce.ArgumentAndedConditions(
                conditions=[_make_argument_check(1), _make_argument_check(2)]
            )
            if conjunction
            else xtce.ArgumentOredConditions(
                conditions=[_make_argument_check(1), _make_argument_check(2)]
            )
        )
        model = xtce.ArgumentBooleanExpression(comparison=group)
        module = VERSION_MODULES[version]
        raw_type = (
            module.BooleanExpressionType
            if version is XtceVersion.V1_1
            else module.ArgumentBooleanExpressionType
        )
        raw = raw_type(
            choice=_make_raw_group(version, argument=True, conjunction=conjunction)
        )

        assert model.to_xsdata(version) == raw
        assert xtce.ArgumentBooleanExpression.from_xsdata(raw, version) == model


class TestArgumentMatchCriteria(VersionedModelTestMixin[xtce.ArgumentMatchCriteria]):
    """Test `xtce.ArgumentMatchCriteria`."""

    def _make_model(self) -> xtce.ArgumentMatchCriteria:
        """Build a representative condition model."""
        return xtce.ArgumentMatchCriteria(criteria=_make_argument_comparison())

    def _make_raw_model(self, version: XtceVersion) -> object:
        """Build the corresponding raw object for the version."""
        module = VERSION_MODULES[version]
        raw_type = (
            module.MatchCriteriaType
            if version is XtceVersion.V1_1
            else module.ArgumentMatchCriteriaType
        )
        return raw_type(choice=_make_raw_argument_comparison(version))

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import an argument comparison choice."""
        self._assert_from_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export an argument comparison choice."""
        self._assert_to_xsdata(version)

    def test_requires_criteria(self) -> None:
        """Require argument match criteria."""
        with pytest.raises(ValidationError) as error:
            xtce.ArgumentMatchCriteria()  # type: ignore[reportCallIssue]

        assert error.value.errors()[0]["loc"] == ("criteria",)
        assert error.value.errors()[0]["type"] == "missing"

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_round_trip(self, version: XtceVersion) -> None:
        """Preserve an argument comparison choice through each version."""
        model = self._make_model()

        assert (
            xtce.ArgumentMatchCriteria.from_xsdata(model.to_xsdata(version), version)
            == model
        )

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_comparison_list_conversion(self, version: XtceVersion) -> None:
        """Import and export a list of distinct argument comparisons."""
        model = xtce.ArgumentMatchCriteria(
            criteria=[_make_argument_comparison(1), _make_argument_comparison(2)]
        )
        module = VERSION_MODULES[version]
        if version is XtceVersion.V1_1:
            raw_type = module.MatchCriteriaType
            list_type = module.MatchCriteriaType.ComparisonList
        else:
            raw_type = module.ArgumentMatchCriteriaType
            list_type = module.ArgumentComparisonListType
        raw = raw_type(
            choice=list_type(
                comparison=[
                    _make_raw_argument_comparison(version, 1),
                    _make_raw_argument_comparison(version, 2),
                ]
            )
        )

        assert model.to_xsdata(version) == raw
        assert xtce.ArgumentMatchCriteria.from_xsdata(raw, version) == model

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_boolean_expression_conversion(self, version: XtceVersion) -> None:
        """Import and export an argument boolean expression choice."""
        model = xtce.ArgumentMatchCriteria(
            criteria=xtce.ArgumentBooleanExpression(comparison=_make_argument_check())
        )
        module = VERSION_MODULES[version]
        if version is XtceVersion.V1_1:
            raw_type = module.MatchCriteriaType
            expression_type = module.BooleanExpressionType
        else:
            raw_type = module.ArgumentMatchCriteriaType
            expression_type = module.ArgumentBooleanExpressionType
        raw = raw_type(choice=expression_type(choice=_make_raw_argument_check(version)))

        assert model.to_xsdata(version) == raw
        assert xtce.ArgumentMatchCriteria.from_xsdata(raw, version) == model

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_input_algorithm_conversion(self, version: XtceVersion) -> None:
        """Import and export an argument input algorithm choice."""
        model = xtce.ArgumentMatchCriteria(
            criteria=xtce.ArgumentInputAlgorithm(name="Algorithm")
        )
        module = VERSION_MODULES[version]
        if version is XtceVersion.V1_1:
            raw_type = module.MatchCriteriaType
            algorithm_type = module.InputAlgorithmType
        else:
            raw_type = module.ArgumentMatchCriteriaType
            algorithm_type = module.ArgumentInputAlgorithmType
        raw = raw_type(choice=algorithm_type(name="Algorithm"))

        assert model.to_xsdata(version) == raw
        assert xtce.ArgumentMatchCriteria.from_xsdata(raw, version) == model


class TestContextMatch(VersionedModelTestMixin[xtce.ContextMatch]):
    """Test `xtce.ContextMatch`."""

    def _make_model(self) -> xtce.ContextMatch:
        """Build a representative condition model."""
        return xtce.ContextMatch(criteria=_make_comparison())

    def _make_raw_model(self, version: XtceVersion) -> object:
        """Build the corresponding raw object for the version."""
        module = VERSION_MODULES[version]
        raw_type = (
            module.MatchCriteriaType
            if version is XtceVersion.V1_1
            else module.ContextMatchType
        )
        return raw_type(choice=_make_raw_comparison(version))

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import context criteria using the version-specific raw type."""
        self._assert_from_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export context criteria using the version-specific raw type."""
        self._assert_to_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_round_trip(self, version: XtceVersion) -> None:
        """Preserve context criteria through each version."""
        model = self._make_model()

        assert xtce.ContextMatch.from_xsdata(model.to_xsdata(version), version) == model


class TestDiscreteLookup(VersionedModelTestMixin[xtce.DiscreteLookup]):
    """Test `xtce.DiscreteLookup`."""

    def _make_model(self) -> xtce.DiscreteLookup:
        """Build a representative condition model."""
        return _make_lookup(1)

    def _make_raw_model(self, version: XtceVersion) -> object:
        """Build the corresponding raw object for the version."""
        return _make_raw_lookup(version, 1, argument=False)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import the criterion and lookup value."""
        self._assert_from_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export the criterion and lookup value."""
        self._assert_to_xsdata(version)

    def test_requires_value(self) -> None:
        """Require the lookup result."""
        with pytest.raises(ValidationError) as error:
            xtce.DiscreteLookup(  # type: ignore[reportCallIssue]
                criteria=_make_comparison()
            )

        assert error.value.errors()[0]["loc"] == ("value",)
        assert error.value.errors()[0]["type"] == "missing"

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_round_trip(self, version: XtceVersion) -> None:
        """Preserve the criterion and lookup value."""
        model = self._make_model()

        assert (
            xtce.DiscreteLookup.from_xsdata(model.to_xsdata(version), version) == model
        )


class TestArgumentDiscreteLookup(VersionedModelTestMixin[xtce.ArgumentDiscreteLookup]):
    """Test `xtce.ArgumentDiscreteLookup`."""

    def _make_model(self) -> xtce.ArgumentDiscreteLookup:
        """Build a representative condition model."""
        return _make_argument_lookup(1)

    def _make_raw_model(self, version: XtceVersion) -> object:
        """Build the corresponding raw object for the version."""
        return _make_raw_lookup(version, 1, argument=True)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import the argument criterion and lookup value."""
        self._assert_from_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export the argument criterion and lookup value."""
        self._assert_to_xsdata(version)

    def test_requires_value(self) -> None:
        """Require the argument lookup result."""
        with pytest.raises(ValidationError) as error:
            xtce.ArgumentDiscreteLookup(  # type: ignore[reportCallIssue]
                criteria=_make_argument_comparison()
            )

        assert error.value.errors()[0]["loc"] == ("value",)
        assert error.value.errors()[0]["type"] == "missing"

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_round_trip(self, version: XtceVersion) -> None:
        """Preserve the argument criterion and lookup value."""
        model = self._make_model()

        assert (
            xtce.ArgumentDiscreteLookup.from_xsdata(model.to_xsdata(version), version)
            == model
        )


class TestDiscreteLookupList:
    """Test `xtce.DiscreteLookupList`."""

    def _make_model(self, version: XtceVersion) -> xtce.DiscreteLookupList:
        """Build a lookup list with the version-appropriate default."""
        return xtce.DiscreteLookupList(
            lookups=[_make_lookup(1), _make_lookup(2)],
            default_value=99 if version is XtceVersion.V1_3 else None,
        )

    def test_defaults(self) -> None:
        """Default to an empty list without a fallback value."""
        model = xtce.DiscreteLookupList()

        assert model.lookups == []
        assert model.default_value is None

    def test_rejects_invalid_lookup(self) -> None:
        """Reject a lookup list containing an invalid item."""
        with pytest.raises(ValidationError) as error:
            xtce.DiscreteLookupList(lookups=[42])  # type: ignore[list-item]

        assert error.value.errors()[0]["loc"] == ("lookups", 0)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import ordered lookups with the version-specific default."""
        raw = _make_raw_lookup_list(version, argument=False)

        assert xtce.DiscreteLookupList.from_xsdata(raw, version) == self._make_model(
            version
        )

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export ordered lookups with the version-specific default."""
        raw = _make_raw_lookup_list(version, argument=False)

        assert self._make_model(version).to_xsdata(version) == raw

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_round_trip(self, version: XtceVersion) -> None:
        """Preserve ordered lookups and their representable default."""
        model = self._make_model(version)

        assert (
            xtce.DiscreteLookupList.from_xsdata(model.to_xsdata(version), version)
            == model
        )

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_round_trip_empty(self, version: XtceVersion) -> None:
        """Preserve an empty lookup list and its representable default."""
        model = xtce.DiscreteLookupList(
            default_value=99 if version is XtceVersion.V1_3 else None
        )

        assert (
            xtce.DiscreteLookupList.from_xsdata(model.to_xsdata(version), version)
            == model
        )


class TestArgumentDiscreteLookupList:
    """Test `xtce.ArgumentDiscreteLookupList`."""

    def _make_model(self, version: XtceVersion) -> xtce.ArgumentDiscreteLookupList:
        """Build an argument lookup list with the version-appropriate default."""
        return xtce.ArgumentDiscreteLookupList(
            lookups=[_make_argument_lookup(1), _make_argument_lookup(2)],
            default_value=99 if version is XtceVersion.V1_3 else None,
        )

    def test_defaults(self) -> None:
        """Default to an empty list without a fallback value."""
        model = xtce.ArgumentDiscreteLookupList()

        assert model.lookups == []
        assert model.default_value is None

    def test_rejects_invalid_lookup(self) -> None:
        """Reject an argument lookup list containing an invalid item."""
        with pytest.raises(ValidationError) as error:
            xtce.ArgumentDiscreteLookupList(lookups=[42])  # type: ignore[list-item]

        assert error.value.errors()[0]["loc"] == ("lookups", 0)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import ordered argument lookups and their default."""
        raw = _make_raw_lookup_list(version, argument=True)

        assert xtce.ArgumentDiscreteLookupList.from_xsdata(
            raw, version
        ) == self._make_model(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export ordered argument lookups and their default."""
        raw = _make_raw_lookup_list(version, argument=True)

        assert self._make_model(version).to_xsdata(version) == raw

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_round_trip(self, version: XtceVersion) -> None:
        """Preserve ordered argument lookups and their representable default."""
        model = self._make_model(version)

        assert (
            xtce.ArgumentDiscreteLookupList.from_xsdata(
                model.to_xsdata(version), version
            )
            == model
        )

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_round_trip_empty(self, version: XtceVersion) -> None:
        """Preserve an empty argument lookup list and representable default."""
        model = xtce.ArgumentDiscreteLookupList(
            default_value=99 if version is XtceVersion.V1_3 else None
        )

        assert (
            xtce.ArgumentDiscreteLookupList.from_xsdata(
                model.to_xsdata(version), version
            )
            == model
        )


class TestLookupListDowngrade:
    """Test version-specific default handling for both lookup list models."""

    @pytest.mark.parametrize("argument", (False, True), ids=("parameter", "argument"))
    @pytest.mark.parametrize("version", (XtceVersion.V1_1, XtceVersion.V1_2))
    @pytest.mark.parametrize("policy", tuple(DowngradePolicy))
    def test_older_versions_drop_default_by_policy(
        self,
        argument: bool,
        version: XtceVersion,
        policy: DowngradePolicy,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Reject, warn about, or silently drop an unsupported default."""
        model = (
            xtce.ArgumentDiscreteLookupList(
                lookups=[_make_argument_lookup(1), _make_argument_lookup(2)],
                default_value=99,
            )
            if argument
            else xtce.DiscreteLookupList(
                lookups=[_make_lookup(1), _make_lookup(2)], default_value=99
            )
        )
        if policy is DowngradePolicy.STRICT:
            with pytest.raises(XtceDowngradeError, match="default_value"):
                model.to_xsdata(version, policy)
            return

        with caplog.at_level("WARNING", logger="xtce_lib.xtce._base"):
            raw = model.to_xsdata(version, policy)

        assert raw == _make_raw_lookup_list(version, argument=argument)
        warnings = [
            record for record in caplog.records if record.levelname == "WARNING"
        ]
        if policy is DowngradePolicy.WARN:
            assert len(warnings) == 1
            assert "'default_value'" in warnings[0].getMessage()
        else:
            assert warnings == []

    @pytest.mark.parametrize(
        "model_type", (xtce.DiscreteLookupList, xtce.ArgumentDiscreteLookupList)
    )
    @pytest.mark.parametrize("policy", tuple(DowngradePolicy))
    def test_v1_3_requires_default_for_all_policies(
        self,
        model_type: type[xtce.DiscreteLookupList | xtce.ArgumentDiscreteLookupList],
        policy: DowngradePolicy,
    ) -> None:
        """Reject a missing XTCE 1.3 default regardless of downgrade policy."""
        with pytest.raises(ValueError, match="default_value"):
            model_type().to_xsdata(XtceVersion.V1_3, policy)
