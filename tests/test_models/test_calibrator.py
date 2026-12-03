"""Tests for the `xtce_lib.xtce.calibrator` module."""

import logging

import pytest
from _versioned_model_tests import VersionedModelTestMixin
from constants import VERSION_MODULES, XtceTestVersions
from pydantic import ValidationError

from xtce_lib import DowngradePolicy, XtceDowngradeError, XtcePath, XtceVersion, xtce
from xtce_lib.generated import xtce_1_1, xtce_1_2


def _polynomial() -> xtce.PolynomialCalibrator:
    """Build a polynomial with distinct terms."""
    return xtce.PolynomialCalibrator(
        terms=[
            xtce.Term(coefficient=-2.5, exponent=0),
            xtce.Term(coefficient=3.25, exponent=2),
        ]
    )


def _raw_polynomial(version: XtceVersion) -> object:
    """Build the corresponding versioned polynomial."""
    module = VERSION_MODULES[version]
    polynomial_type = (
        module.PolynomialType
        if version is XtceVersion.V1_1
        else module.PolynomialCalibratorType
    )
    term_type = (
        module.PolynomialType.Term if version is XtceVersion.V1_1 else module.TermType
    )
    return polynomial_type(
        term=[
            term_type(coefficient=-2.5, exponent=0),
            term_type(coefficient=3.25, exponent=2),
        ]
    )


def _spline() -> xtce.SplineCalibrator:
    """Build a spline with distinct points and non-default options."""
    return xtce.SplineCalibrator(
        spline_points=[
            xtce.SplinePoint(raw=-1.5, calibrated=2.5, order=0),
            xtce.SplinePoint(raw=4.0, calibrated=9.0, order=3),
        ],
        order=2,
        extrapolate=True,
    )


def _raw_spline(version: XtceVersion) -> object:
    """Build the corresponding versioned spline."""
    module = VERSION_MODULES[version]
    spline_type = (
        module.CalibratorType.SplineCalibrator
        if version is XtceVersion.V1_1
        else module.SplineCalibratorType
    )
    return spline_type(
        spline_point=[
            module.SplinePointType(raw=-1.5, calibrated=2.5, order=0),
            module.SplinePointType(raw=4.0, calibrated=9.0, order=3),
        ],
        order=2,
        extrapolate=True,
    )


def _ancillary_data() -> xtce.AncillaryData:
    """Build ancillary data with non-default fields."""
    return xtce.AncillaryData(
        name="Source", value="Lab", mime_type="text/plain", href="https://example.com"
    )


def _warnings(caplog: pytest.LogCaptureFixture) -> list[str]:
    """Return downgrade warnings from the shared model logger."""
    return [
        record.getMessage()
        for record in caplog.records
        if record.name == "xtce_lib.xtce._base" and record.levelno == logging.WARNING
    ]


class TestValueOperand:
    """Test `xtce.ValueOperand`."""

    @pytest.mark.parametrize("value", [3.25, "-2", "1e9", "0"])
    def test_accepts_numeric_values(self, value: float | str) -> None:
        """Preserve numeric values and numeric string literals."""
        assert xtce.ValueOperand(value=value).value == value

    def test_rejects_non_numeric_string(self) -> None:
        """Reject a string that cannot represent a number."""
        with pytest.raises(ValidationError) as error:
            xtce.ValueOperand(value="not-a-number")

        assert error.value.errors()[0]["loc"] == ("value",)

    def test_requires_value(self) -> None:
        """Require a constant value."""
        with pytest.raises(ValidationError) as error:
            xtce.ValueOperand()  # type: ignore[reportCallIssue]

        assert error.value.errors()[0]["loc"] == ("value",)


class TestMathOperationCalibrator(
    VersionedModelTestMixin[xtce.MathOperationCalibrator]
):
    """Test `xtce.MathOperationCalibrator`."""

    def _make_model(self) -> xtce.MathOperationCalibrator:
        """Build an operation with a parameter reference."""
        return xtce.MathOperationCalibrator(
            operation=[xtce.ParameterInstanceRef(ref=XtcePath("/System/Reading"))]
        )

    def _make_raw_model(self, version: XtceVersion) -> object:
        """Build the corresponding raw operation."""
        module = VERSION_MODULES[version]
        raw_type = (
            module.MathOperationType
            if version is XtceVersion.V1_1
            else module.MathOperationCalibratorType
        )
        return raw_type(
            choice=[module.ParameterInstanceRefType(parameter_ref="/System/Reading")]
        )

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import a reference operand from each version."""
        self._assert_from_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export a reference operand to each version."""
        self._assert_to_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_round_trip(self, version: XtceVersion) -> None:
        """Preserve a reference operation through each version."""
        model = self._make_model()
        assert (
            xtce.MathOperationCalibrator.from_xsdata(model.to_xsdata(version), version)
            == model
        )

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_empty_operation(self, version: XtceVersion) -> None:
        """Preserve an empty operation."""
        model = xtce.MathOperationCalibrator()
        assert model.operation == []
        assert (
            xtce.MathOperationCalibrator.from_xsdata(model.to_xsdata(version), version)
            == model
        )

    @pytest.mark.parametrize(
        ("operation", "message"),
        [
            ([xtce.MathOperator.ADD], "stack underflow"),
            ([xtce.ValueOperand(value=1), xtce.MathOperator.ADD], "stack underflow"),
            (
                [xtce.ValueOperand(value=1), xtce.ValueOperand(value=2)],
                "final stack depth",
            ),
            ([xtce.ValueOperand(value=1), xtce.MathOperator.DROP], "final stack depth"),
        ],
    )
    def test_rejects_invalid_rpn(
        self,
        operation: list[
            xtce.ValueOperand
            | xtce.ThisParameterOperand
            | xtce.MathOperator
            | xtce.ParameterInstanceRef
        ],
        message: str,
    ) -> None:
        """Reject stack underflow and expressions with the wrong final depth."""
        with pytest.raises(ValidationError, match=message):
            xtce.MathOperationCalibrator(operation=operation)

    def test_accepts_stack_manipulation(self) -> None:
        """Accept a valid operation that duplicates and combines a value."""
        operation: list[
            xtce.ValueOperand
            | xtce.ThisParameterOperand
            | xtce.MathOperator
            | xtce.ParameterInstanceRef
        ] = [
            xtce.ValueOperand(value=3),
            xtce.MathOperator.DUP,
            xtce.MathOperator.ADD,
        ]
        assert xtce.MathOperationCalibrator(operation=operation).operation == operation

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_numeric_literal_and_operator_conversion(
        self, version: XtceVersion
    ) -> None:
        """Map numeric operands and operators using each version's representation."""
        module = VERSION_MODULES[version]
        if version is XtceVersion.V1_1:
            model = xtce.MathOperationCalibrator(
                operation=[
                    xtce.ValueOperand(value=1e9),
                    xtce.ValueOperand(value=2.5),
                    xtce.MathOperator.SUBTRACT,
                ]
            )
            raw = module.MathOperationType(
                choice=[1e9, 2.5, module.MathOperatorsType("-")]
            )
        else:
            model = xtce.MathOperationCalibrator(
                operation=[
                    xtce.ValueOperand(value="1e9"),
                    xtce.ValueOperand(value="-2.5"),
                    xtce.MathOperator.SUBTRACT,
                ]
            )
            raw_type = module.MathOperationCalibratorType
            raw = raw_type(
                choice=[
                    raw_type.ValueOperand(value="1e9"),
                    raw_type.ValueOperand(value="-2.5"),
                    module.MathOperatorsType("-"),
                ]
            )
        assert model.to_xsdata(version) == raw
        assert xtce.MathOperationCalibrator.from_xsdata(raw, version) == model

    def test_v1_1_converts_numeric_string_to_float(self) -> None:
        """Convert a numeric string operand to a float for XTCE 1.1."""
        model = xtce.MathOperationCalibrator(operation=[xtce.ValueOperand(value="1e9")])
        assert model.to_xsdata(XtceVersion.V1_1) == xtce_1_1.MathOperationType(
            choice=[1e9]
        )

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_this_parameter_operand(self, version: XtceVersion) -> None:
        """Convert a reference to the current parameter."""
        model = xtce.MathOperationCalibrator(operation=[xtce.ThisParameterOperand()])
        if version is XtceVersion.V1_1:
            raw = xtce_1_1.MathOperationType(choice=[object()])
            exported = model.to_xsdata(version)
            assert len(exported.choice) == 1
            assert type(exported.choice[0]) is object
        else:
            raw_type = VERSION_MODULES[version].MathOperationCalibratorType
            raw = raw_type(choice=[raw_type.ThisParameterOperand()])
            assert model.to_xsdata(version) == raw
        assert xtce.MathOperationCalibrator.from_xsdata(raw, version) == model

    def test_v1_1_import_preserves_reference_instance_settings(self) -> None:
        """Preserve non-default reference settings when importing XTCE 1.1."""
        raw = xtce_1_1.MathOperationType(
            choice=[
                xtce_1_1.ParameterInstanceRefType(
                    parameter_ref="/System/Reading",
                    instance=2,
                    use_calibrated_value=False,
                )
            ]
        )
        model = xtce.MathOperationCalibrator.from_xsdata(raw, XtceVersion.V1_1)
        assert model.operation == [
            xtce.ParameterInstanceRef(
                ref=XtcePath("/System/Reading"), instance=2, use_calibrated_value=False
            )
        ]

    def test_v1_1_exports_reference_instance_settings(self) -> None:
        """Preserve non-default reference settings when exporting XTCE 1.1."""
        model = xtce.MathOperationCalibrator(
            operation=[
                xtce.ParameterInstanceRef(
                    ref=XtcePath("/System/Reading"),
                    instance=2,
                    use_calibrated_value=False,
                )
            ]
        )
        raw = xtce_1_1.MathOperationType(
            choice=[
                xtce_1_1.ParameterInstanceRefType(
                    parameter_ref="/System/Reading",
                    instance=2,
                    use_calibrated_value=False,
                )
            ]
        )
        assert model.to_xsdata(XtceVersion.V1_1) == raw
        assert (
            xtce.MathOperationCalibrator.from_xsdata(
                model.to_xsdata(XtceVersion.V1_1), XtceVersion.V1_1
            )
            == model
        )

    @pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
    def test_reference_instance_settings(self, version: XtceVersion) -> None:
        """Preserve non-default reference settings in XTCE 1.2 and later."""
        model = xtce.MathOperationCalibrator(
            operation=[
                xtce.ParameterInstanceRef(
                    ref=XtcePath("/System/Reading"),
                    instance=2,
                    use_calibrated_value=False,
                )
            ]
        )
        module = VERSION_MODULES[version]
        raw = module.MathOperationCalibratorType(
            choice=[
                module.ParameterInstanceRefType(
                    parameter_ref="/System/Reading",
                    instance=2,
                    use_calibrated_value=False,
                )
            ]
        )
        assert model.to_xsdata(version) == raw
        assert xtce.MathOperationCalibrator.from_xsdata(raw, version) == model


class TestArgumentMathOperation(VersionedModelTestMixin[xtce.ArgumentMathOperation]):
    """Test `xtce.ArgumentMathOperation`."""

    def _make_model(self) -> xtce.ArgumentMathOperation:
        """Build an expression containing every supported operand kind."""
        return xtce.ArgumentMathOperation(
            operation=[
                xtce.ValueOperand(value="1e2"),
                xtce.ThisParameterOperand(),
                xtce.MathOperator.ADD,
                xtce.ParameterInstanceRef(
                    ref=XtcePath("/System/Reading"),
                    instance=2,
                    use_calibrated_value=False,
                ),
                xtce.MathOperator.MULTIPLY,
                xtce.ArgumentInstanceRef(ref="Argument", use_calibrated_value=False),
                xtce.MathOperator.SUBTRACT,
            ]
        )

    def _make_raw_model(self, version: XtceVersion) -> object:
        """Build the XTCE 1.3 representation of the expression."""
        module = VERSION_MODULES[version]
        raw_type = module.ArgumentMathOperationType
        return raw_type(
            choice=[
                raw_type.ValueOperand(value="1e2"),
                raw_type.ThisParameterOperand(),
                module.MathOperatorsType("+"),
                module.ParameterInstanceRefType(
                    parameter_ref="/System/Reading",
                    instance=2,
                    use_calibrated_value=False,
                ),
                module.MathOperatorsType("*"),
                module.ArgumentInstanceRefType(
                    argument_ref="Argument", use_calibrated_value=False
                ),
                module.MathOperatorsType("-"),
            ]
        )

    def test_from_xsdata(self) -> None:
        """Import every operand kind from XTCE 1.3."""
        self._assert_from_xsdata(XtceVersion.V1_3)

    def test_to_xsdata(self) -> None:
        """Export every operand kind to XTCE 1.3."""
        self._assert_to_xsdata(XtceVersion.V1_3)

    def test_round_trip(self) -> None:
        """Preserve the complete XTCE 1.3 expression."""
        model = self._make_model()
        assert (
            xtce.ArgumentMathOperation.from_xsdata(
                model.to_xsdata(XtceVersion.V1_3), XtceVersion.V1_3
            )
            == model
        )

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_single_value_conversion(self, version: XtceVersion) -> None:
        """Import and export a single value with the version-specific representation."""
        module = VERSION_MODULES[version]
        if version is XtceVersion.V1_1:
            model = xtce.ArgumentMathOperation(operation=[xtce.ValueOperand(value=3.5)])
            raw = module.MathOperationType(choice=[3.5])
        else:
            model = xtce.ArgumentMathOperation(
                operation=[xtce.ValueOperand(value="3.5")]
            )
            raw_type = (
                module.MathOperationType
                if version is XtceVersion.V1_2
                else module.ArgumentMathOperationType
            )
            value_type = (
                module.MathOperationCalibratorType.ValueOperand
                if version is XtceVersion.V1_2
                else module.ArgumentMathOperationType.ValueOperand
            )
            raw = raw_type(choice=[value_type(value="3.5")])
        assert model.to_xsdata(version) == raw
        assert xtce.ArgumentMathOperation.from_xsdata(raw, version) == model

    def test_v1_1_imports_reference_settings(self) -> None:
        """Import non-default parameter reference settings from XTCE 1.1."""
        raw = xtce_1_1.MathOperationType(
            choice=[
                xtce_1_1.ParameterInstanceRefType(
                    parameter_ref="/System/Reading",
                    instance=2,
                    use_calibrated_value=False,
                )
            ]
        )
        assert xtce.ArgumentMathOperation.from_xsdata(
            raw, XtceVersion.V1_1
        ) == xtce.ArgumentMathOperation(
            operation=[
                xtce.ParameterInstanceRef(
                    ref=XtcePath("/System/Reading"),
                    instance=2,
                    use_calibrated_value=False,
                )
            ]
        )

    def test_v1_2_expression_conversion(self) -> None:
        """Import and export an XTCE 1.2 expression with multiple operand kinds."""
        model = xtce.ArgumentMathOperation(
            operation=[
                xtce.ValueOperand(value="2.5"),
                xtce.ThisParameterOperand(),
                xtce.MathOperator.ADD,
                xtce.ParameterInstanceRef(
                    ref=XtcePath("/System/Reading"),
                    instance=2,
                    use_calibrated_value=False,
                ),
                xtce.MathOperator.MULTIPLY,
            ]
        )
        operand = xtce_1_2.MathOperationCalibratorType
        raw = xtce_1_2.MathOperationType(
            choice=[
                operand.ValueOperand(value="2.5"),
                operand.ThisParameterOperand(),
                xtce_1_2.MathOperatorsType("+"),
                xtce_1_2.ParameterInstanceRefType(
                    parameter_ref="/System/Reading",
                    instance=2,
                    use_calibrated_value=False,
                ),
                xtce_1_2.MathOperatorsType("*"),
            ]
        )
        assert model.to_xsdata(XtceVersion.V1_2) == raw
        assert xtce.ArgumentMathOperation.from_xsdata(raw, XtceVersion.V1_2) == model

    @pytest.mark.parametrize("message", ["stack underflow", "final stack depth"])
    def test_rejects_invalid_rpn(self, message: str) -> None:
        """Reject underflow and unmatched operands."""
        operation: list[
            xtce.ValueOperand
            | xtce.ThisParameterOperand
            | xtce.MathOperator
            | xtce.ParameterInstanceRef
            | xtce.ArgumentInstanceRef
        ] = (
            [xtce.ValueOperand(value=1), xtce.MathOperator.ADD]
            if message == "stack underflow"
            else [xtce.ValueOperand(value=1), xtce.ValueOperand(value=2)]
        )
        with pytest.raises(ValidationError, match=message):
            xtce.ArgumentMathOperation(operation=operation)

    @pytest.mark.parametrize(
        "version", XtceTestVersions.PRE_V1_2 + XtceTestVersions.V1_2
    )
    @pytest.mark.parametrize("policy", list(DowngradePolicy))
    def test_older_versions_reject_argument_reference(
        self,
        version: XtceVersion,
        policy: DowngradePolicy,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Reject argument references where no conversion is available."""
        model = xtce.ArgumentMathOperation(
            operation=[xtce.ArgumentInstanceRef(ref="Argument")]
        )
        expected_error = (
            XtceDowngradeError if policy is DowngradePolicy.STRICT else TypeError
        )
        with caplog.at_level(logging.WARNING, logger="xtce_lib.xtce._base"):
            with pytest.raises(expected_error, match=r"operation\[0\]"):
                model.to_xsdata(version, policy)
        warnings = _warnings(caplog)
        assert len(warnings) == (1 if policy is DowngradePolicy.WARN else 0)
        if warnings:
            assert "operation[0]" in warnings[0]

    def test_v1_1_exports_reference_settings(self) -> None:
        """Export parameter reference settings as an XTCE 1.1 reference."""
        model = xtce.ArgumentMathOperation(
            operation=[
                xtce.ParameterInstanceRef(
                    ref=XtcePath("/System/Reading"),
                    instance=2,
                    use_calibrated_value=False,
                )
            ]
        )
        raw = xtce_1_1.MathOperationType(
            choice=[
                xtce_1_1.ParameterInstanceRefType(
                    parameter_ref="/System/Reading",
                    instance=2,
                    use_calibrated_value=False,
                )
            ]
        )
        assert model.to_xsdata(XtceVersion.V1_1) == raw

    def test_v1_1_exports_operator(self) -> None:
        """Export an operator using the XTCE 1.1 schema enum."""
        model = xtce.ArgumentMathOperation(
            operation=[
                xtce.ValueOperand(value=1.0),
                xtce.ValueOperand(value=2.0),
                xtce.MathOperator.ADD,
            ]
        )
        raw = xtce_1_1.MathOperationType(
            choice=[1.0, 2.0, xtce_1_1.MathOperatorsType("+")]
        )
        exported = model.to_xsdata(XtceVersion.V1_1)
        assert exported == raw
        assert type(exported.choice[2]) is xtce_1_1.MathOperatorsType

    def test_v1_1_expression_round_trip(self) -> None:
        """Preserve reference settings and operators through XTCE 1.1."""
        model = xtce.ArgumentMathOperation(
            operation=[
                xtce.ParameterInstanceRef(
                    ref=XtcePath("/System/Reading"),
                    instance=2,
                    use_calibrated_value=False,
                ),
                xtce.ValueOperand(value=2.0),
                xtce.MathOperator.ADD,
            ]
        )
        raw = model.to_xsdata(XtceVersion.V1_1)
        assert xtce.ArgumentMathOperation.from_xsdata(raw, XtceVersion.V1_1) == model

    def test_v1_1_imports_operator(self) -> None:
        """Import an XTCE 1.1 operator in an expression."""
        raw = xtce_1_1.MathOperationType(
            choice=[1.0, 2.0, xtce_1_1.MathOperatorsType("+")]
        )
        assert xtce.ArgumentMathOperation.from_xsdata(
            raw, XtceVersion.V1_1
        ) == xtce.ArgumentMathOperation(
            operation=[
                xtce.ValueOperand(value=1.0),
                xtce.ValueOperand(value=2.0),
                xtce.MathOperator.ADD,
            ]
        )


class TestSplinePoint(VersionedModelTestMixin[xtce.SplinePoint]):
    """Test `xtce.SplinePoint`."""

    def _make_model(self) -> xtce.SplinePoint:
        """Build a spline point with non-default order."""
        return xtce.SplinePoint(raw=-1.5, calibrated=2.5, order=0)

    def _make_raw_model(self, version: XtceVersion) -> object:
        """Build the corresponding raw point."""
        return VERSION_MODULES[version].SplinePointType(
            raw=-1.5, calibrated=2.5, order=0
        )

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import the point from each version."""
        self._assert_from_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export the point to each version."""
        self._assert_to_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_round_trip(self, version: XtceVersion) -> None:
        """Preserve the point through each version."""
        model = self._make_model()
        assert xtce.SplinePoint.from_xsdata(model.to_xsdata(version), version) == model

    def test_default_order(self) -> None:
        """Default interpolation to first order."""
        assert xtce.SplinePoint(raw=1, calibrated=2).order == 1

    def test_rejects_negative_order(self) -> None:
        """Reject an interpolation order below zero."""
        with pytest.raises(ValidationError) as error:
            xtce.SplinePoint(raw=1, calibrated=2, order=-1)
        assert error.value.errors()[0]["loc"] == ("order",)

    def test_requires_coordinates(self) -> None:
        """Require both raw and calibrated coordinates."""
        with pytest.raises(ValidationError) as error:
            xtce.SplinePoint()  # type: ignore[reportCallIssue]
        assert {item["loc"] for item in error.value.errors()} == {
            ("raw",),
            ("calibrated",),
        }


class TestSplineCalibrator(VersionedModelTestMixin[xtce.SplineCalibrator]):
    """Test `xtce.SplineCalibrator`."""

    def _make_model(self) -> xtce.SplineCalibrator:
        """Build a representative spline."""
        return _spline()

    def _make_raw_model(self, version: XtceVersion) -> object:
        """Build the corresponding raw spline."""
        return _raw_spline(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import distinct points and spline options."""
        self._assert_from_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export distinct points and spline options."""
        self._assert_to_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_round_trip(self, version: XtceVersion) -> None:
        """Preserve the spline through each version."""
        model = self._make_model()
        assert (
            xtce.SplineCalibrator.from_xsdata(model.to_xsdata(version), version)
            == model
        )

    @pytest.mark.parametrize("count", [0, 1])
    def test_rejects_too_few_points(self, count: int) -> None:
        """Reject explicitly supplied point lists shorter than two."""
        points = [xtce.SplinePoint(raw=1, calibrated=2) for _ in range(count)]
        with pytest.raises(ValidationError) as error:
            xtce.SplineCalibrator(spline_points=points)
        assert error.value.errors()[0]["loc"] == ("spline_points",)

    def test_requires_spline_points(self) -> None:
        """Reject omitted spline points because at least two are required."""
        with pytest.raises(ValidationError) as error:
            xtce.SplineCalibrator()  # type: ignore[reportCallIssue]
        assert error.value.errors()[0]["loc"] == ("spline_points",)

    def test_defaults_and_zero_order(self) -> None:
        """Default extrapolation and accept the zero-order boundary."""
        model = xtce.SplineCalibrator(
            spline_points=[
                xtce.SplinePoint(raw=0, calibrated=0),
                xtce.SplinePoint(raw=1, calibrated=1),
            ],
            order=0,
        )
        assert model.order == 0
        assert model.extrapolate is False

    def test_rejects_negative_order(self) -> None:
        """Reject a global interpolation order below zero."""
        with pytest.raises(ValidationError) as error:
            xtce.SplineCalibrator(spline_points=_spline().spline_points, order=-1)
        assert error.value.errors()[0]["loc"] == ("order",)


class TestTerm(VersionedModelTestMixin[xtce.Term]):
    """Test `xtce.Term`."""

    def _make_model(self) -> xtce.Term:
        """Build a non-default polynomial term."""
        return xtce.Term(coefficient=-2.5, exponent=3)

    def _make_raw_model(self, version: XtceVersion) -> object:
        """Build the corresponding raw term."""
        module = VERSION_MODULES[version]
        raw_type = (
            module.PolynomialType.Term
            if version is XtceVersion.V1_1
            else module.TermType
        )
        return raw_type(coefficient=-2.5, exponent=3)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import the term from each version."""
        self._assert_from_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export the term to each version."""
        self._assert_to_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_round_trip(self, version: XtceVersion) -> None:
        """Preserve the term through each version."""
        model = self._make_model()
        assert xtce.Term.from_xsdata(model.to_xsdata(version), version) == model

    def test_exponent_boundary(self) -> None:
        """Accept zero and reject negative exponents."""
        assert xtce.Term(coefficient=2, exponent=0).exponent == 0
        with pytest.raises(ValidationError) as error:
            xtce.Term(coefficient=2, exponent=-1)
        assert error.value.errors()[0]["loc"] == ("exponent",)


class TestPolynomialCalibrator(VersionedModelTestMixin[xtce.PolynomialCalibrator]):
    """Test `xtce.PolynomialCalibrator`."""

    def _make_model(self) -> xtce.PolynomialCalibrator:
        """Build a polynomial with two terms."""
        return _polynomial()

    def _make_raw_model(self, version: XtceVersion) -> object:
        """Build the corresponding raw polynomial."""
        return _raw_polynomial(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import distinct polynomial terms."""
        self._assert_from_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export distinct polynomial terms."""
        self._assert_to_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_round_trip(self, version: XtceVersion) -> None:
        """Preserve the terms through each version."""
        model = self._make_model()
        assert (
            xtce.PolynomialCalibrator.from_xsdata(model.to_xsdata(version), version)
            == model
        )

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_empty_terms(self, version: XtceVersion) -> None:
        """Preserve the default empty term list."""
        model = xtce.PolynomialCalibrator()
        assert model.terms == []
        assert (
            xtce.PolynomialCalibrator.from_xsdata(model.to_xsdata(version), version)
            == model
        )

    @pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
    def test_metadata_conversion(self, version: XtceVersion) -> None:
        """Import and export calibrator metadata in XTCE 1.2 and later."""
        model = _polynomial().model_copy(
            update={
                "name": "Calibration",
                "short_description": "Sensor calibration",
                "ancillary_data": [_ancillary_data()],
            }
        )
        module = VERSION_MODULES[version]
        raw = module.PolynomialCalibratorType(
            name="Calibration",
            short_description="Sensor calibration",
            ancillary_data_set=module.AncillaryDataSetType(
                ancillary_data=[
                    module.AncillaryDataType(
                        name="Source",
                        value="Lab",
                        mime_type="text/plain",
                        href="https://example.com",
                    )
                ]
            ),
            term=[
                module.TermType(coefficient=-2.5, exponent=0),
                module.TermType(coefficient=3.25, exponent=2),
            ],
        )
        assert model.to_xsdata(version) == raw
        assert xtce.PolynomialCalibrator.from_xsdata(raw, version) == model

    @pytest.mark.parametrize(
        ("field", "value"),
        [
            ("name", "Calibration"),
            ("short_description", "Sensor calibration"),
            ("ancillary_data", [_ancillary_data()]),
        ],
    )
    @pytest.mark.parametrize("policy", list(DowngradePolicy))
    def test_v1_1_metadata_downgrade(
        self,
        field: str,
        value: object,
        policy: DowngradePolicy,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Apply the downgrade policy to each unsupported metadata field."""
        model = _polynomial().model_copy(update={field: value})
        with caplog.at_level(logging.WARNING, logger="xtce_lib.xtce._base"):
            if policy is DowngradePolicy.STRICT:
                with pytest.raises(XtceDowngradeError, match=field):
                    model.to_xsdata(XtceVersion.V1_1, policy)
                return
            raw = model.to_xsdata(XtceVersion.V1_1, policy)
        assert raw == _raw_polynomial(XtceVersion.V1_1)
        warnings = _warnings(caplog)
        assert len(warnings) == (1 if policy is DowngradePolicy.WARN else 0)
        if warnings:
            assert field in warnings[0]

    @pytest.mark.parametrize("policy", list(DowngradePolicy))
    def test_v1_1_default_metadata_is_lossless(
        self, policy: DowngradePolicy, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Export absent metadata without downgrade warnings."""
        with caplog.at_level(logging.WARNING, logger="xtce_lib.xtce._base"):
            raw = self._make_model().to_xsdata(XtceVersion.V1_1, policy)
        assert raw == _raw_polynomial(XtceVersion.V1_1)
        assert _warnings(caplog) == []


class TestCalibrator(VersionedModelTestMixin[xtce.Calibrator]):
    """Test `xtce.Calibrator`."""

    def _make_model(self) -> xtce.Calibrator:
        """Build a polynomial calibrator wrapper."""
        return xtce.Calibrator(calibrator_type=_polynomial())

    def _make_raw_model(self, version: XtceVersion) -> object:
        """Build the corresponding raw calibrator wrapper."""
        return VERSION_MODULES[version].CalibratorType(choice=_raw_polynomial(version))

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import a polynomial calibrator wrapper."""
        self._assert_from_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export a polynomial calibrator wrapper."""
        self._assert_to_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    @pytest.mark.parametrize("kind", ["spline", "math"])
    def test_other_calibrator_choices(self, version: XtceVersion, kind: str) -> None:
        """Import and export the spline and math-operation alternatives."""
        module = VERSION_MODULES[version]
        if kind == "spline":
            model = xtce.Calibrator(calibrator_type=_spline())
            raw_choice = _raw_spline(version)
        else:
            model = xtce.Calibrator(
                calibrator_type=xtce.MathOperationCalibrator(
                    operation=[
                        xtce.ParameterInstanceRef(ref=XtcePath("/System/Reading"))
                    ]
                )
            )
            raw_type = (
                module.MathOperationType
                if version is XtceVersion.V1_1
                else module.MathOperationCalibratorType
            )
            raw_choice = raw_type(
                choice=[
                    module.ParameterInstanceRefType(parameter_ref="/System/Reading")
                ]
            )
        raw = module.CalibratorType(choice=raw_choice)
        assert model.to_xsdata(version) == raw
        assert xtce.Calibrator.from_xsdata(raw, version) == model

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_round_trip(self, version: XtceVersion) -> None:
        """Preserve a nested calibrator through each version."""
        model = self._make_model()
        assert xtce.Calibrator.from_xsdata(model.to_xsdata(version), version) == model

    def test_v1_1_description_and_aliases(self) -> None:
        """Preserve XTCE 1.1-only description and alias fields."""
        model = xtce.Calibrator(
            long_description="Extended description",
            aliases=[xtce.Alias(namespace="Bus", alias="Voltage")],
            calibrator_type=_polynomial(),
        )
        raw = xtce_1_1.CalibratorType(
            long_description="Extended description",
            alias_set=xtce_1_1.AliasSetType(
                alias=[xtce_1_1.AliasSetType.Alias(name_space="Bus", alias="Voltage")]
            ),
            choice=xtce_1_1.PolynomialType(
                term=[
                    xtce_1_1.PolynomialType.Term(coefficient=-2.5, exponent=0),
                    xtce_1_1.PolynomialType.Term(coefficient=3.25, exponent=2),
                ]
            ),
        )
        assert model.to_xsdata(XtceVersion.V1_1) == raw
        assert xtce.Calibrator.from_xsdata(raw, XtceVersion.V1_1) == model

    @pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
    @pytest.mark.parametrize(
        ("field", "value"),
        [
            ("long_description", "Extended description"),
            ("aliases", [xtce.Alias(namespace="Bus", alias="Voltage")]),
        ],
    )
    @pytest.mark.parametrize("policy", list(DowngradePolicy))
    def test_later_versions_drop_v1_1_fields(
        self,
        version: XtceVersion,
        field: str,
        value: object,
        policy: DowngradePolicy,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Apply the downgrade policy to fields absent from XTCE 1.2 and later."""
        model = self._make_model().model_copy(update={field: value})
        with caplog.at_level(logging.WARNING, logger="xtce_lib.xtce._base"):
            if policy is DowngradePolicy.STRICT:
                with pytest.raises(XtceDowngradeError, match=field):
                    model.to_xsdata(version, policy)
                return
            raw = model.to_xsdata(version, policy)
        assert raw == self._make_raw_model(version)
        warnings = _warnings(caplog)
        assert len(warnings) == (1 if policy is DowngradePolicy.WARN else 0)
        if warnings:
            assert field in warnings[0]

    @pytest.mark.parametrize("policy", list(DowngradePolicy))
    def test_nested_metadata_downgrade(
        self, policy: DowngradePolicy, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Forward the policy to nested calibrator metadata."""
        model = xtce.Calibrator(
            calibrator_type=_polynomial().model_copy(update={"name": "Nested"})
        )
        with caplog.at_level(logging.WARNING, logger="xtce_lib.xtce._base"):
            if policy is DowngradePolicy.STRICT:
                with pytest.raises(XtceDowngradeError, match="name"):
                    model.to_xsdata(XtceVersion.V1_1, policy)
                return
            raw = model.to_xsdata(XtceVersion.V1_1, policy)
        assert raw == self._make_raw_model(XtceVersion.V1_1)
        warnings = _warnings(caplog)
        assert len(warnings) == (1 if policy is DowngradePolicy.WARN else 0)
        if warnings:
            assert "name" in warnings[0]


class TestContextCalibrator(VersionedModelTestMixin[xtce.ContextCalibrator]):
    """Test `xtce.ContextCalibrator`."""

    def _make_model(self) -> xtce.ContextCalibrator:
        """Build a conditional polynomial calibrator."""
        return xtce.ContextCalibrator(
            context_match=xtce.ContextMatch(
                criteria=xtce.Comparison(ref=XtcePath("/System/Mode"), value=7)
            ),
            calibrator=xtce.Calibrator(calibrator_type=_polynomial()),
        )

    def _make_raw_model(self, version: XtceVersion) -> object:
        """Build the corresponding raw conditional calibrator."""
        module = VERSION_MODULES[version]
        match_type = (
            module.MatchCriteriaType
            if version is XtceVersion.V1_1
            else module.ContextMatchType
        )
        return module.ContextCalibratorType(
            context_match=match_type(
                choice=module.ComparisonType(parameter_ref="/System/Mode", value="7")
            ),
            calibrator=module.CalibratorType(choice=_raw_polynomial(version)),
        )

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import a conditional calibrator."""
        self._assert_from_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export a conditional calibrator."""
        self._assert_to_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_round_trip(self, version: XtceVersion) -> None:
        """Preserve the condition and calibrator through each version."""
        model = self._make_model()
        assert (
            xtce.ContextCalibrator.from_xsdata(model.to_xsdata(version), version)
            == model
        )


class TestLinearAdjustment(VersionedModelTestMixin[xtce.LinearAdjustment]):
    """Test `xtce.LinearAdjustment`."""

    def _make_model(self) -> xtce.LinearAdjustment:
        """Build a non-default linear adjustment."""
        return xtce.LinearAdjustment(slope=2.5, intercept=-1.25)

    def _make_raw_model(self, version: XtceVersion) -> object:
        """Build the corresponding raw adjustment."""
        module = VERSION_MODULES[version]
        raw_type = (
            module.DecimalValueType.DynamicValue.LinearAdjustment
            if version is XtceVersion.V1_1
            else module.LinearAdjustmentType
        )
        return raw_type(slope=2.5, intercept=-1.25)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import the adjustment from each version."""
        self._assert_from_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export the adjustment to each version."""
        self._assert_to_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_round_trip(self, version: XtceVersion) -> None:
        """Preserve a non-default adjustment through each version."""
        model = self._make_model()
        assert (
            xtce.LinearAdjustment.from_xsdata(model.to_xsdata(version), version)
            == model
        )

    def test_defaults(self) -> None:
        """Default to an identity adjustment."""
        assert xtce.LinearAdjustment() == xtce.LinearAdjustment(
            slope=1.0, intercept=0.0
        )

    def test_v1_1_imports_integer_adjustment(self) -> None:
        """Import an XTCE 1.1 integer-valued adjustment."""
        raw = xtce_1_1.IntegerValueType.DynamicValue.LinearAdjustment(
            slope=-3, intercept=0
        )
        assert xtce.LinearAdjustment.from_xsdata(
            raw, XtceVersion.V1_1
        ) == xtce.LinearAdjustment(slope=-3, intercept=0)

    def test_v1_2_missing_slope_defaults_to_one(self) -> None:
        """Default an omitted XTCE 1.2 slope to one."""
        raw = xtce_1_2.LinearAdjustmentType(slope=None, intercept=2.0)
        assert xtce.LinearAdjustment.from_xsdata(
            raw, XtceVersion.V1_2
        ) == xtce.LinearAdjustment(slope=1.0, intercept=2.0)

    def test_v1_2_preserves_zero_slope(self) -> None:
        """Preserve an explicit zero slope in XTCE 1.2."""
        raw = xtce_1_2.LinearAdjustmentType(slope=0.0, intercept=2.0)
        assert xtce.LinearAdjustment.from_xsdata(
            raw, XtceVersion.V1_2
        ) == xtce.LinearAdjustment(slope=0.0, intercept=2.0)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_round_trip_zero_slope(self, version: XtceVersion) -> None:
        """Preserve a zero slope and nonzero intercept through each version."""
        model = xtce.LinearAdjustment(slope=0.0, intercept=2.0)
        assert (
            xtce.LinearAdjustment.from_xsdata(model.to_xsdata(version), version)
            == model
        )


class TestMathOperation:
    """Test `xtce.MathOperation`."""

    def test_inherits_rpn_validation(self) -> None:
        """Validate reverse Polish notation in math operations."""
        assert xtce.MathOperation(operation=[xtce.ValueOperand(value=1)]).operation == [
            xtce.ValueOperand(value=1)
        ]
        with pytest.raises(ValidationError, match="stack underflow"):
            xtce.MathOperation(
                operation=[xtce.ValueOperand(value=1), xtce.MathOperator.ADD]
            )
