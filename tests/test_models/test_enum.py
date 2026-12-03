"""Tests for the `xtce_lib.xtce.enum` module."""

from enum import Enum

import pytest
from constants import VERSION_MODULES, XtceTestVersions

from xtce_lib import (
    DowngradePolicy,
    XtceDowngradeError,
    XtceUnsupportedError,
    XtceVersion,
    xtce,
)
from xtce_lib.generated import xtce_1_1, xtce_1_2, xtce_1_3
from xtce_lib.xtce._base import XtceBaseEnum

EnumMapping = tuple[XtceBaseEnum, Enum | None, Enum | None, Enum | None]


_FLOAT_MAPPINGS: tuple[EnumMapping, ...] = (
    (
        xtce.FloatEncoding.IEEE754_1985,
        xtce_1_1.FloatDataEncodingTypeEncoding.IEEE754_1985,
        xtce_1_2.FloatEncodingType.IEEE754_1985,
        xtce_1_3.FloatEncodingType.IEEE754_1985,
    ),
    (
        xtce.FloatEncoding.IEEE754,
        None,
        xtce_1_2.FloatEncodingType.IEEE754,
        xtce_1_3.FloatEncodingType.IEEE754,
    ),
    (
        xtce.FloatEncoding.MILSTD_1750_A,
        xtce_1_1.FloatDataEncodingTypeEncoding.MILSTD_1750_A,
        xtce_1_2.FloatEncodingType.MILSTD_1750_A,
        xtce_1_3.FloatEncodingType.MILSTD_1750_A,
    ),
    (
        xtce.FloatEncoding.DEC,
        None,
        xtce_1_2.FloatEncodingType.DEC,
        xtce_1_3.FloatEncodingType.DEC,
    ),
    (
        xtce.FloatEncoding.IBM,
        None,
        xtce_1_2.FloatEncodingType.IBM,
        xtce_1_3.FloatEncodingType.IBM,
    ),
    (
        xtce.FloatEncoding.TI,
        None,
        xtce_1_2.FloatEncodingType.TI,
        xtce_1_3.FloatEncodingType.TI,
    ),
)

_INTEGER_MAPPINGS: tuple[EnumMapping, ...] = (
    (
        xtce.IntegerEncoding.UNSIGNED,
        xtce_1_1.IntegerDataEncodingTypeEncoding.UNSIGNED,
        xtce_1_2.IntegerEncodingType.UNSIGNED,
        xtce_1_3.IntegerEncodingType.UNSIGNED,
    ),
    (
        xtce.IntegerEncoding.SIGN_MAGNITUDE,
        xtce_1_1.IntegerDataEncodingTypeEncoding.SIGN_MAGNITUDE,
        xtce_1_2.IntegerEncodingType.SIGN_MAGNITUDE,
        xtce_1_3.IntegerEncodingType.SIGN_MAGNITUDE,
    ),
    (
        xtce.IntegerEncoding.TWOS_COMPLEMENT,
        xtce_1_1.IntegerDataEncodingTypeEncoding.TWOS_COMPLIMENT,
        xtce_1_2.IntegerEncodingType.TWOS_COMPLEMENT,
        xtce_1_3.IntegerEncodingType.TWOS_COMPLEMENT,
    ),
    (
        xtce.IntegerEncoding.ONES_COMPLEMENT,
        xtce_1_1.IntegerDataEncodingTypeEncoding.ONES_COMPLIMENT,
        xtce_1_2.IntegerEncodingType.ONES_COMPLEMENT,
        xtce_1_3.IntegerEncodingType.ONES_COMPLEMENT,
    ),
    (
        xtce.IntegerEncoding.BCD,
        xtce_1_1.IntegerDataEncodingTypeEncoding.BCD,
        xtce_1_2.IntegerEncodingType.BCD,
        xtce_1_3.IntegerEncodingType.BCD,
    ),
    (
        xtce.IntegerEncoding.PACKED_BCD,
        xtce_1_1.IntegerDataEncodingTypeEncoding.PACKED_BCD,
        xtce_1_2.IntegerEncodingType.PACKED_BCD,
        xtce_1_3.IntegerEncodingType.PACKED_BCD,
    ),
)

_STRING_MAPPINGS: tuple[EnumMapping, ...] = (
    (
        xtce.StringEncoding.US_ASCII,
        None,
        xtce_1_2.StringEncodingType.US_ASCII,
        xtce_1_3.StringEncodingType.US_ASCII,
    ),
    (
        xtce.StringEncoding.ISO_8859_1,
        None,
        xtce_1_2.StringEncodingType.ISO_8859_1,
        xtce_1_3.StringEncodingType.ISO_8859_1,
    ),
    (
        xtce.StringEncoding.WINDOWS_1252,
        None,
        xtce_1_2.StringEncodingType.WINDOWS_1252,
        xtce_1_3.StringEncodingType.WINDOWS_1252,
    ),
    (
        xtce.StringEncoding.UTF_8,
        xtce_1_1.StringDataEncodingTypeEncoding.UTF_8,
        xtce_1_2.StringEncodingType.UTF_8,
        xtce_1_3.StringEncodingType.UTF_8,
    ),
    (
        xtce.StringEncoding.UTF_16,
        xtce_1_1.StringDataEncodingTypeEncoding.UTF_16,
        xtce_1_2.StringEncodingType.UTF_16,
        xtce_1_3.StringEncodingType.UTF_16,
    ),
    (
        xtce.StringEncoding.UTF_16_LE,
        None,
        xtce_1_2.StringEncodingType.UTF_16_LE,
        xtce_1_3.StringEncodingType.UTF_16_LE,
    ),
    (
        xtce.StringEncoding.UTF_16_BE,
        None,
        xtce_1_2.StringEncodingType.UTF_16_BE,
        xtce_1_3.StringEncodingType.UTF_16_BE,
    ),
    (
        xtce.StringEncoding.UTF_32,
        None,
        xtce_1_2.StringEncodingType.UTF_32,
        xtce_1_3.StringEncodingType.UTF_32,
    ),
    (
        xtce.StringEncoding.UTF_32_LE,
        None,
        xtce_1_2.StringEncodingType.UTF_32_LE,
        xtce_1_3.StringEncodingType.UTF_32_LE,
    ),
    (
        xtce.StringEncoding.UTF_32_BE,
        None,
        xtce_1_2.StringEncodingType.UTF_32_BE,
        xtce_1_3.StringEncodingType.UTF_32_BE,
    ),
)

_TIME_MAPPINGS: tuple[EnumMapping, ...] = (
    (
        xtce.TimeUnits.SECONDS,
        xtce_1_1.TimeUnits.SECONDS,
        xtce_1_2.TimeUnitsType.SECONDS,
        xtce_1_3.TimeUnitsType.SECONDS,
    ),
    (xtce.TimeUnits.MILLISECONDS, None, None, xtce_1_3.TimeUnitsType.MILLISECONDS),
    (xtce.TimeUnits.MICROSECONDS, None, None, xtce_1_3.TimeUnitsType.MICROSECONDS),
    (xtce.TimeUnits.NANOSECONDS, None, None, xtce_1_3.TimeUnitsType.NANOSECONDS),
    (
        xtce.TimeUnits.PICOSECONDS,
        xtce_1_1.TimeUnits.PICO_SECONDS,
        xtce_1_2.TimeUnitsType.PICO_SECONDS,
        xtce_1_3.TimeUnitsType.PICOSECONDS,
    ),
    (xtce.TimeUnits.MINUTES, None, None, xtce_1_3.TimeUnitsType.MINUTES),
    (xtce.TimeUnits.HOURS, None, None, xtce_1_3.TimeUnitsType.HOURS),
    (
        xtce.TimeUnits.DAYS,
        xtce_1_1.TimeUnits.DAYS,
        xtce_1_2.TimeUnitsType.DAYS,
        xtce_1_3.TimeUnitsType.DAYS,
    ),
    (
        xtce.TimeUnits.MONTHS,
        xtce_1_1.TimeUnits.MONTHS,
        xtce_1_2.TimeUnitsType.MONTHS,
        xtce_1_3.TimeUnitsType.MONTHS,
    ),
    (
        xtce.TimeUnits.YEARS,
        xtce_1_1.TimeUnits.YEARS,
        xtce_1_2.TimeUnitsType.YEARS,
        xtce_1_3.TimeUnitsType.YEARS,
    ),
)

_ASSOCIATION_MAPPINGS: tuple[EnumMapping, ...] = (
    (
        xtce.TimeAssociationUnits.SECONDS,
        None,
        xtce_1_2.TimeAssociationUnitType.SI_SECOND,
        xtce_1_3.TimeAssociationUnitType.SECONDS,
    ),
    (
        xtce.TimeAssociationUnits.MILLISECONDS,
        None,
        xtce_1_2.TimeAssociationUnitType.SI_MILLSECOND,
        xtce_1_3.TimeAssociationUnitType.MILLISECONDS,
    ),
    (
        xtce.TimeAssociationUnits.MICROSECONDS,
        None,
        xtce_1_2.TimeAssociationUnitType.SI_MICROSECOND,
        xtce_1_3.TimeAssociationUnitType.MICROSECONDS,
    ),
    (
        xtce.TimeAssociationUnits.NANOSECONDS,
        None,
        xtce_1_2.TimeAssociationUnitType.SI_NANOSECOND,
        xtce_1_3.TimeAssociationUnitType.NANOSECONDS,
    ),
    (
        xtce.TimeAssociationUnits.PICOSECONDS,
        None,
        None,
        xtce_1_3.TimeAssociationUnitType.PICOSECONDS,
    ),
    (
        xtce.TimeAssociationUnits.MINUTES,
        None,
        xtce_1_2.TimeAssociationUnitType.MINUTE,
        xtce_1_3.TimeAssociationUnitType.MINUTES,
    ),
    (
        xtce.TimeAssociationUnits.HOURS,
        None,
        None,
        xtce_1_3.TimeAssociationUnitType.HOURS,
    ),
    (
        xtce.TimeAssociationUnits.DAYS,
        None,
        xtce_1_2.TimeAssociationUnitType.DAY,
        xtce_1_3.TimeAssociationUnitType.DAYS,
    ),
    (
        xtce.TimeAssociationUnits.MONTHS,
        None,
        None,
        xtce_1_3.TimeAssociationUnitType.MONTHS,
    ),
    (
        xtce.TimeAssociationUnits.YEARS,
        None,
        xtce_1_2.TimeAssociationUnitType.JULIAN_YEAR,
        xtce_1_3.TimeAssociationUnitType.YEARS,
    ),
)


def _supported_cases(
    mappings: tuple[EnumMapping, ...],
) -> list[tuple[XtceVersion, XtceBaseEnum, Enum]]:
    """Expand explicit mappings into supported version cases."""
    versions = (XtceVersion.V1_1, XtceVersion.V1_2, XtceVersion.V1_3)
    return [
        (version, value, raw)
        for value, *raw_values in mappings
        for version, raw in zip(versions, raw_values, strict=True)
        if raw is not None
    ]


def _unsupported_cases(
    mappings: tuple[EnumMapping, ...],
    fallbacks: tuple[Enum | None, Enum | None, Enum | None],
) -> list[tuple[XtceVersion, XtceBaseEnum, Enum]]:
    """Expand unsupported values with the expected version-specific fallback."""
    versions = (XtceVersion.V1_1, XtceVersion.V1_2, XtceVersion.V1_3)
    return [
        (version, value, fallback)
        for value, *raw_values in mappings
        for version, raw, fallback in zip(versions, raw_values, fallbacks, strict=True)
        if raw is None and fallback is not None
    ]


_SUPPORTED_CASES = (
    _supported_cases(_FLOAT_MAPPINGS)
    + _supported_cases(_INTEGER_MAPPINGS)
    + _supported_cases(_STRING_MAPPINGS)
    + _supported_cases(_TIME_MAPPINGS)
    + _supported_cases(_ASSOCIATION_MAPPINGS)
)
_UNSUPPORTED_CASES = (
    _unsupported_cases(
        _FLOAT_MAPPINGS,
        (xtce_1_1.FloatDataEncodingTypeEncoding.IEEE754_1985, None, None),
    )
    + _unsupported_cases(
        _STRING_MAPPINGS, (xtce_1_1.StringDataEncodingTypeEncoding.UTF_8, None, None)
    )
    + _unsupported_cases(
        _TIME_MAPPINGS,
        (xtce_1_1.TimeUnits.SECONDS, xtce_1_2.TimeUnitsType.SECONDS, None),
    )
    + _unsupported_cases(
        _ASSOCIATION_MAPPINGS, (None, xtce_1_2.TimeAssociationUnitType.SI_SECOND, None)
    )
)


class TestVersionedEnumConversions:
    """Test explicit mappings for versioned encoding and time enums."""

    @pytest.mark.parametrize(("version", "value", "raw"), _SUPPORTED_CASES)
    def test_from_xsdata(
        self, version: XtceVersion, value: XtceBaseEnum, raw: Enum
    ) -> None:
        """Import each supported raw enum as its expected unified value."""
        assert type(value).from_xsdata(raw, version) is value

    @pytest.mark.parametrize(("version", "value", "raw"), _SUPPORTED_CASES)
    def test_to_xsdata(
        self, version: XtceVersion, value: XtceBaseEnum, raw: Enum
    ) -> None:
        """Export each supported value as the correct version-specific enum."""
        assert value.to_xsdata(version) is raw

    @pytest.mark.parametrize(("version", "value", "raw"), _SUPPORTED_CASES)
    def test_round_trip(
        self, version: XtceVersion, value: XtceBaseEnum, raw: Enum
    ) -> None:
        """Preserve each supported value through its versioned representation."""
        exported = value.to_xsdata(version)

        assert type(value).from_xsdata(exported, version) is value


class TestVersionedEnumDowngrade:
    """Test fallback policies for values unsupported by older versions."""

    @pytest.mark.parametrize(("version", "value", "fallback"), _UNSUPPORTED_CASES)
    @pytest.mark.parametrize("policy", tuple(DowngradePolicy))
    def test_unmapped_value_policy(
        self,
        version: XtceVersion,
        value: XtceBaseEnum,
        fallback: Enum,
        policy: DowngradePolicy,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Reject, warn about, or silently replace an unmapped value."""
        if policy is DowngradePolicy.STRICT:
            with pytest.raises(XtceDowngradeError, match=value.name):
                value.to_xsdata(version, policy)
            return

        with caplog.at_level("WARNING", logger="xtce_lib.xtce._base"):
            result = value.to_xsdata(version, policy)

        assert result is fallback
        warnings = [
            record for record in caplog.records if record.levelname == "WARNING"
        ]
        if policy is DowngradePolicy.WARN:
            assert len(warnings) == 1
            assert value.name in warnings[0].getMessage()
            assert version.value.version in warnings[0].getMessage()
        else:
            assert warnings == []


class TestTimeAssociationUnits:
    """Test unsupported XTCE 1.1 time-association conversions."""

    def test_v1_1_import_is_unsupported(self) -> None:
        """Reject importing a standalone time-association unit in XTCE 1.1."""
        with pytest.raises(XtceUnsupportedError, match="TimeAssociationUnits"):
            xtce.TimeAssociationUnits.from_xsdata(
                xtce_1_2.TimeAssociationUnitType.SI_SECOND, XtceVersion.V1_1
            )

    @pytest.mark.parametrize("policy", tuple(DowngradePolicy))
    def test_v1_1_export_is_unsupported(self, policy: DowngradePolicy) -> None:
        """Reject standalone XTCE 1.1 export under every policy."""
        with pytest.raises(XtceUnsupportedError, match="TimeAssociationUnits"):
            xtce.TimeAssociationUnits.SECONDS.to_xsdata(XtceVersion.V1_1, policy)


_COMPARISON_OPERATORS = (
    (xtce.ComparisonOperator.EQ, "=="),
    (xtce.ComparisonOperator.NEQ, "!="),
    (xtce.ComparisonOperator.LT, "<"),
    (xtce.ComparisonOperator.LTE, "<="),
    (xtce.ComparisonOperator.GT, ">"),
    (xtce.ComparisonOperator.GTE, ">="),
)


class TestComparisonOperator:
    """Test `xtce.ComparisonOperator` conversion and evaluation."""

    @pytest.mark.parametrize(("value", "raw_value"), _COMPARISON_OPERATORS)
    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_versioned_conversion(
        self,
        version: XtceVersion,
        value: xtce.ComparisonOperator,
        raw_value: str,
    ) -> None:
        """Import and export the correct version-specific comparison operator."""
        raw = VERSION_MODULES[version].ComparisonOperatorsType(raw_value)
        suffix = f"v{version.value.version.replace('.', '_')}"
        import_operator = getattr(xtce.ComparisonOperator, f"_from_{suffix}")
        export_operator = getattr(value, f"_to_{suffix}")

        assert import_operator(raw) is value
        assert export_operator() is raw

    @pytest.mark.parametrize(
        ("operator", "left", "right", "expected"),
        (
            (xtce.ComparisonOperator.EQ, 2, 2, True),
            (xtce.ComparisonOperator.EQ, 2, 3, False),
            (xtce.ComparisonOperator.NEQ, 2, 2, False),
            (xtce.ComparisonOperator.NEQ, 2, 3, True),
            (xtce.ComparisonOperator.LT, 2, 3, True),
            (xtce.ComparisonOperator.LT, 2, 2, False),
            (xtce.ComparisonOperator.LTE, 2, 2, True),
            (xtce.ComparisonOperator.LTE, 3, 2, False),
            (xtce.ComparisonOperator.GT, 3, 2, True),
            (xtce.ComparisonOperator.GT, 2, 2, False),
            (xtce.ComparisonOperator.GTE, 2, 2, True),
            (xtce.ComparisonOperator.GTE, 2, 3, False),
        ),
    )
    def test_evaluation(
        self,
        operator: xtce.ComparisonOperator,
        left: int,
        right: int,
        expected: bool,
    ) -> None:
        """Evaluate comparisons including equality boundaries."""
        assert operator(left, right) is expected
        assert operator.func(left, right) is expected


class TestMathOperator:
    """Test `xtce.MathOperator` stack effects."""

    @pytest.mark.parametrize(
        "operator",
        (
            xtce.MathOperator.EXP,
            xtce.MathOperator.LN,
            xtce.MathOperator.LOG,
            xtce.MathOperator.RECIPROCAL,
            xtce.MathOperator.FACTORIAL,
            xtce.MathOperator.ABS,
            xtce.MathOperator.DIV,
            xtce.MathOperator.INT,
            xtce.MathOperator.COS,
            xtce.MathOperator.SIN,
            xtce.MathOperator.TAN,
            xtce.MathOperator.ACOS,
            xtce.MathOperator.ASIN,
            xtce.MathOperator.ATAN,
            xtce.MathOperator.COSH,
            xtce.MathOperator.SINH,
            xtce.MathOperator.TANH,
            xtce.MathOperator.ACOSH,
            xtce.MathOperator.ASINH,
            xtce.MathOperator.ATANH,
            xtce.MathOperator.BITWISE_NOT,
            xtce.MathOperator.LOGICAL_NOT,
        ),
    )
    def test_unary_stack_effect(self, operator: xtce.MathOperator) -> None:
        """Consume one operand and push one result for unary operations."""
        assert operator.required_operands == 1
        assert operator.pushed_operands == 1

    @pytest.mark.parametrize(
        "operator",
        (
            xtce.MathOperator.ADD,
            xtce.MathOperator.SUBTRACT,
            xtce.MathOperator.MULTIPLY,
            xtce.MathOperator.DIVIDE,
            xtce.MathOperator.MODULO,
            xtce.MathOperator.POWER,
            xtce.MathOperator.REVERSE_POWER,
            xtce.MathOperator.MIN,
            xtce.MathOperator.MAX,
            xtce.MathOperator.ATAN2,
            xtce.MathOperator.LEFT_SHIFT,
            xtce.MathOperator.RIGHT_SHIFT,
            xtce.MathOperator.BITWISE_AND,
            xtce.MathOperator.BITWISE_OR,
            xtce.MathOperator.BITWISE_XOR,
            xtce.MathOperator.LOGICAL_AND,
            xtce.MathOperator.LOGICAL_OR,
            xtce.MathOperator.EQUAL,
            xtce.MathOperator.NOT_EQUAL,
            xtce.MathOperator.GREATER_THAN,
            xtce.MathOperator.GREATER_THAN_OR_EQUAL,
            xtce.MathOperator.LESS_THAN,
            xtce.MathOperator.LESS_THAN_OR_EQUAL,
        ),
    )
    def test_binary_stack_effect(self, operator: xtce.MathOperator) -> None:
        """Consume two operands and push one result for binary operations."""
        assert operator.required_operands == 2
        assert operator.pushed_operands == 1

    @pytest.mark.parametrize(
        ("operator", "required", "pushed"),
        (
            (xtce.MathOperator.DROP, 1, 0),
            (xtce.MathOperator.DUP, 1, 2),
            (xtce.MathOperator.SWAP, 2, 2),
            (xtce.MathOperator.OVER, 2, 3),
        ),
    )
    def test_stack_manipulation(
        self, operator: xtce.MathOperator, required: int, pushed: int
    ) -> None:
        """Preserve each stack operation's distinct input and output counts."""
        assert operator.required_operands == required
        assert operator.pushed_operands == pushed
