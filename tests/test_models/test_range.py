"""Tests for the `xtce_lib.xtce.range` module."""

import pytest
from _versioned_model_tests import VersionedModelTestMixin
from constants import VERSION_MODULES, XtceTestVersions
from pydantic import ValidationError

from xtce_lib import XtceUnsupportedError, XtceVersion, xtce
from xtce_lib.generated import xtce_1_1, xtce_1_2


class TestIntegerRange(VersionedModelTestMixin[xtce.IntegerRange]):
    """Test `xtce.IntegerRange`."""

    def _make_model(self) -> xtce.IntegerRange:
        """Build a bounded integer range."""
        return xtce.IntegerRange(min_inclusive=-3, max_inclusive=20)

    def _make_raw_model(self, version: XtceVersion) -> object:
        """Build the corresponding raw integer range."""
        return VERSION_MODULES[version].IntegerRangeType(
            min_inclusive=-3, max_inclusive=20
        )

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import integer bounds from each version."""
        self._assert_from_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export integer bounds to each version."""
        self._assert_to_xsdata(version)

    @pytest.mark.parametrize(
        ("minimum", "maximum"),
        [(0, 0), (None, 10), (-5, None), ("0x10", "0x20"), ("0b10", "0o10")],
    )
    def test_accepts_valid_bounds(
        self, minimum: int | str | None, maximum: int | str | None
    ) -> None:
        """Accept equal, one-sided, and integer-literal bounds."""
        model = xtce.IntegerRange(min_inclusive=minimum, max_inclusive=maximum)

        assert model.min_inclusive == minimum
        assert model.max_inclusive == maximum

    def test_rejects_missing_bounds(self) -> None:
        """Require at least one bound."""
        with pytest.raises(ValidationError, match="at least one of min_inclusive"):
            xtce.IntegerRange()

    @pytest.mark.parametrize(
        ("minimum", "maximum"), [(2, 1), ("0x20", "0x10"), ("0b11", "0o2")]
    )
    def test_rejects_reversed_bounds(
        self, minimum: int | str, maximum: int | str
    ) -> None:
        """Reject bounds whose numeric minimum exceeds the maximum."""
        with pytest.raises(ValidationError, match="cannot be greater than maximum"):
            xtce.IntegerRange(min_inclusive=minimum, max_inclusive=maximum)

    def test_rejects_invalid_integer_literal(self) -> None:
        """Reject a bound that is not an integer literal."""
        with pytest.raises(ValidationError):
            xtce.IntegerRange(min_inclusive="not-an-integer")

    def test_imports_v1_1_integer_literals_as_integers(self) -> None:
        """Normalize XTCE 1.1 integer literals when importing."""
        raw = xtce_1_1.IntegerRangeType(min_inclusive="0x10", max_inclusive="0o40")

        assert xtce.IntegerRange.from_xsdata(
            raw, XtceVersion.V1_1
        ) == xtce.IntegerRange(min_inclusive=16, max_inclusive=32)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_exports_integer_literals(self, version: XtceVersion) -> None:
        """Preserve literals in 1.1 and normalize them in later versions."""
        model = xtce.IntegerRange(min_inclusive="0x10", max_inclusive="0o40")
        module = VERSION_MODULES[version]
        if version is XtceVersion.V1_1:
            expected = module.IntegerRangeType(
                min_inclusive="0x10", max_inclusive="0o40"
            )
        else:
            expected = module.IntegerRangeType(min_inclusive=16, max_inclusive=32)

        assert model.to_xsdata(version) == expected

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_round_trip(self, version: XtceVersion) -> None:
        """Preserve numeric bounds through each version."""
        model = self._make_model()

        assert xtce.IntegerRange.from_xsdata(model.to_xsdata(version), version) == model

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    @pytest.mark.parametrize(("minimum", "maximum"), [(None, 10), (-5, None)])
    def test_round_trip_one_sided(
        self, version: XtceVersion, minimum: int | None, maximum: int | None
    ) -> None:
        """Preserve a missing bound through each version."""
        model = xtce.IntegerRange(min_inclusive=minimum, max_inclusive=maximum)

        assert xtce.IntegerRange.from_xsdata(model.to_xsdata(version), version) == model


class TestValidIntegerRange(VersionedModelTestMixin[xtce.ValidIntegerRange]):
    """Test `xtce.ValidIntegerRange`."""

    def _make_model(self) -> xtce.ValidIntegerRange:
        """Build a calibrated integer range."""
        return xtce.ValidIntegerRange(min_inclusive=5, max_inclusive=15)

    def _make_raw_model(self, version: XtceVersion) -> object:
        """Build the corresponding raw range for each version."""
        module = VERSION_MODULES[version]
        if version is XtceVersion.V1_1:
            return module.IntegerRangeType(min_inclusive=5, max_inclusive=15)
        return module.IntegerDataType.ValidRange(
            min_inclusive=5, max_inclusive=15, valid_range_applies_to_calibrated=True
        )

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import a calibrated range from each version."""
        self._assert_from_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export a calibrated range to each version."""
        self._assert_to_xsdata(version)

    def test_defaults_to_calibrated(self) -> None:
        """Default the range to calibrated values."""
        assert xtce.ValidIntegerRange(min_inclusive=0).applies_to_calibrated is True

    @pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
    def test_maps_raw_value_flag(self, version: XtceVersion) -> None:
        """Import and export the raw-value flag in XTCE 1.2 and later."""
        model = xtce.ValidIntegerRange(
            min_inclusive=5, max_inclusive=15, applies_to_calibrated=False
        )
        raw = VERSION_MODULES[version].IntegerDataType.ValidRange(
            min_inclusive=5, max_inclusive=15, valid_range_applies_to_calibrated=False
        )

        assert xtce.ValidIntegerRange.from_xsdata(raw, version) == model
        assert model.to_xsdata(version) == raw

    def test_v1_1_uses_parent_calibration_flag(self) -> None:
        """Handle the 1.1 calibration flag separately from the raw range."""
        raw = xtce_1_1.IntegerRangeType(min_inclusive=5, max_inclusive=15)
        model = xtce.ValidIntegerRange(
            min_inclusive=5, max_inclusive=15, applies_to_calibrated=False
        )

        assert model.to_xsdata(XtceVersion.V1_1) == raw
        assert xtce.ValidIntegerRange.from_xsdata(
            raw, XtceVersion.V1_1
        ) == xtce.ValidIntegerRange(min_inclusive=5, max_inclusive=15)
        assert (
            xtce.ValidIntegerRange(
                **xtce.ValidIntegerRange._from_v1_1_kwargs(
                    raw, applies_to_calibrated=False
                )
            )
            == model
        )

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_round_trip(self, version: XtceVersion) -> None:
        """Preserve a calibrated range through each version."""
        model = self._make_model()

        assert (
            xtce.ValidIntegerRange.from_xsdata(model.to_xsdata(version), version)
            == model
        )


class TestValidIntegerRanges(VersionedModelTestMixin[xtce.ValidIntegerRanges]):
    """Test `xtce.ValidIntegerRanges`."""

    def _make_model(self) -> xtce.ValidIntegerRanges:
        """Build distinct non-contiguous integer ranges."""
        return xtce.ValidIntegerRanges(
            valid_ranges=[
                xtce.IntegerRange(min_inclusive=-5, max_inclusive=1),
                xtce.IntegerRange(min_inclusive=10, max_inclusive=20),
            ],
            applies_to_calibrated=False,
        )

    def _make_raw_model(self, version: XtceVersion) -> object:
        """Build the corresponding raw range set."""
        module = VERSION_MODULES[version]
        raw_type = (
            module.ArgumentTypeSetType.IntegerArgumentType.ValidRangeSet
            if version is XtceVersion.V1_1
            else module.ValidIntegerRangeSetType
        )
        return raw_type(
            valid_range=[
                module.IntegerRangeType(min_inclusive=-5, max_inclusive=1),
                module.IntegerRangeType(min_inclusive=10, max_inclusive=20),
            ],
            valid_range_applies_to_calibrated=False,
        )

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import integer ranges and the calibration flag from each version."""
        self._assert_from_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export integer ranges and the calibration flag to each version."""
        self._assert_to_xsdata(version)

    def test_requires_ranges(self) -> None:
        """Require a non-empty range collection."""
        with pytest.raises(ValidationError) as error:
            xtce.ValidIntegerRanges(valid_ranges=[])

        assert error.value.errors()[0]["loc"] == ("valid_ranges",)
        assert error.value.errors()[0]["type"] == "too_short"

    def test_rejects_invalid_range(self) -> None:
        """Reject an invalid range inside the collection."""
        with pytest.raises(ValidationError) as error:
            xtce.ValidIntegerRanges.model_validate(
                {"valid_ranges": [{"min_inclusive": 3, "max_inclusive": 2}]}
            )

        assert error.value.errors()[0]["loc"] == ("valid_ranges", 0)

    def test_defaults_to_calibrated(self) -> None:
        """Default the collection to calibrated values."""
        model = xtce.ValidIntegerRanges(
            valid_ranges=[xtce.IntegerRange(min_inclusive=0)]
        )

        assert model.applies_to_calibrated is True

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_exports_nested_integer_literals(self, version: XtceVersion) -> None:
        """Preserve or normalize nested literals according to the XTCE version."""
        model = xtce.ValidIntegerRanges(
            valid_ranges=[xtce.IntegerRange(min_inclusive="0x1", max_inclusive="0x5")]
        )
        module = VERSION_MODULES[version]
        if version is XtceVersion.V1_1:
            expected = module.ArgumentTypeSetType.IntegerArgumentType.ValidRangeSet(
                valid_range=[
                    module.IntegerRangeType(min_inclusive="0x1", max_inclusive="0x5")
                ],
                valid_range_applies_to_calibrated=True,
            )
        else:
            expected = module.ValidIntegerRangeSetType(
                valid_range=[module.IntegerRangeType(min_inclusive=1, max_inclusive=5)],
                valid_range_applies_to_calibrated=True,
            )

        assert model.to_xsdata(version) == expected

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_round_trip(self, version: XtceVersion) -> None:
        """Preserve distinct integer ranges through each version."""
        model = self._make_model()

        assert (
            xtce.ValidIntegerRanges.from_xsdata(model.to_xsdata(version), version)
            == model
        )


class TestFloatRange(VersionedModelTestMixin[xtce.FloatRange]):
    """Test `xtce.FloatRange`."""

    def _make_model(self) -> xtce.FloatRange:
        """Build a float range with mixed bound types."""
        return xtce.FloatRange(min_inclusive=-1.25, max_exclusive=4.5)

    def _make_raw_model(self, version: XtceVersion) -> object:
        """Build the corresponding raw float range."""
        return VERSION_MODULES[version].FloatRangeType(
            min_inclusive=-1.25, max_exclusive=4.5
        )

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import inclusive and exclusive bounds from each version."""
        self._assert_from_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export inclusive and exclusive bounds to each version."""
        self._assert_to_xsdata(version)

    @pytest.mark.parametrize(
        "bounds",
        [
            pytest.param({"min_inclusive": 0.0, "max_inclusive": 0.0}, id="equal"),
            pytest.param({"min_inclusive": 1.0, "max_inclusive": 2.0}, id="inclusive"),
            pytest.param({"min_exclusive": 1.0, "max_inclusive": 2.0}, id="open-min"),
            pytest.param({"min_inclusive": 1.0, "max_exclusive": 2.0}, id="open-max"),
            pytest.param({"min_exclusive": 1.0, "max_exclusive": 2.0}, id="exclusive"),
            pytest.param({"min_exclusive": -1.0}, id="minimum-only"),
            pytest.param({"max_inclusive": 2.0}, id="maximum-only"),
        ],
    )
    def test_accepts_valid_bounds(self, bounds: dict[str, float]) -> None:
        """Accept supported combinations of float bounds."""
        model = xtce.FloatRange(**bounds)

        assert all(getattr(model, name) == value for name, value in bounds.items())

    @pytest.mark.parametrize(
        ("bounds", "message"),
        [
            pytest.param({}, "at least one of the minimum", id="no-bounds"),
            pytest.param(
                {"min_inclusive": 1.0, "min_exclusive": 2.0},
                "only one of min_inclusive and min_exclusive",
                id="duplicate-min",
            ),
            pytest.param(
                {"max_inclusive": 3.0, "max_exclusive": 2.0},
                "only one of max_inclusive and max_exclusive",
                id="duplicate-max",
            ),
            pytest.param(
                {"min_exclusive": 10.0, "max_inclusive": 1.0},
                "cannot be greater than maximum",
                id="reversed",
            ),
        ],
    )
    def test_rejects_invalid_bounds(
        self, bounds: dict[str, float], message: str
    ) -> None:
        """Reject missing, conflicting, or reversed float bounds."""
        with pytest.raises(ValidationError, match=message):
            xtce.FloatRange(**bounds)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_maps_other_bound_types(self, version: XtceVersion) -> None:
        """Map an exclusive minimum and inclusive maximum in each version."""
        model = xtce.FloatRange(min_exclusive=1.5, max_inclusive=8.5)
        raw = VERSION_MODULES[version].FloatRangeType(
            min_exclusive=1.5, max_inclusive=8.5
        )

        assert xtce.FloatRange.from_xsdata(raw, version) == model
        assert model.to_xsdata(version) == raw

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_round_trip(self, version: XtceVersion) -> None:
        """Preserve float bounds through each version."""
        model = self._make_model()

        assert xtce.FloatRange.from_xsdata(model.to_xsdata(version), version) == model

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    @pytest.mark.parametrize(
        "bounds",
        [
            pytest.param({"min_exclusive": -1.0}, id="minimum-only"),
            pytest.param({"max_inclusive": 2.0}, id="maximum-only"),
        ],
    )
    def test_round_trip_one_sided(
        self, version: XtceVersion, bounds: dict[str, float]
    ) -> None:
        """Preserve a missing bound through each version."""
        model = xtce.FloatRange(**bounds)

        assert xtce.FloatRange.from_xsdata(model.to_xsdata(version), version) == model


class TestValidFloatRange(VersionedModelTestMixin[xtce.ValidFloatRange]):
    """Test `xtce.ValidFloatRange`."""

    def _make_model(self) -> xtce.ValidFloatRange:
        """Build a calibrated float range."""
        return xtce.ValidFloatRange(min_exclusive=1.5, max_inclusive=10.0)

    def _make_raw_model(self, version: XtceVersion) -> object:
        """Build the corresponding raw float range."""
        module = VERSION_MODULES[version]
        if version is XtceVersion.V1_1:
            return module.FloatRangeType(min_exclusive=1.5, max_inclusive=10.0)
        return module.FloatDataType.ValidRange(
            min_exclusive=1.5,
            max_inclusive=10.0,
            valid_range_applies_to_calibrated=True,
        )

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import a calibrated float range from each version."""
        self._assert_from_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export a calibrated float range to each version."""
        self._assert_to_xsdata(version)

    def test_defaults_to_calibrated(self) -> None:
        """Default the range to calibrated values."""
        assert xtce.ValidFloatRange(min_inclusive=0.0).applies_to_calibrated is True

    @pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
    def test_maps_raw_value_flag(self, version: XtceVersion) -> None:
        """Import and export the raw-value flag in XTCE 1.2 and later."""
        model = xtce.ValidFloatRange(
            min_inclusive=1.0, max_exclusive=5.0, applies_to_calibrated=False
        )
        raw = VERSION_MODULES[version].FloatDataType.ValidRange(
            min_inclusive=1.0,
            max_exclusive=5.0,
            valid_range_applies_to_calibrated=False,
        )

        assert xtce.ValidFloatRange.from_xsdata(raw, version) == model
        assert model.to_xsdata(version) == raw

    def test_v1_1_uses_parent_calibration_flag(self) -> None:
        """Handle the 1.1 calibration flag separately from the raw range."""
        raw = xtce_1_1.FloatRangeType(min_inclusive=1.0, max_exclusive=5.0)
        model = xtce.ValidFloatRange(
            min_inclusive=1.0, max_exclusive=5.0, applies_to_calibrated=False
        )

        assert model.to_xsdata(XtceVersion.V1_1) == raw
        assert xtce.ValidFloatRange.from_xsdata(
            raw, XtceVersion.V1_1
        ) == xtce.ValidFloatRange(min_inclusive=1.0, max_exclusive=5.0)
        assert (
            xtce.ValidFloatRange(
                **xtce.ValidFloatRange._from_v1_1_kwargs(
                    raw, applies_to_calibrated=False
                )
            )
            == model
        )

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_round_trip(self, version: XtceVersion) -> None:
        """Preserve a calibrated float range through each version."""
        model = self._make_model()

        assert (
            xtce.ValidFloatRange.from_xsdata(model.to_xsdata(version), version) == model
        )


class TestValidFloatRanges(VersionedModelTestMixin[xtce.ValidFloatRanges]):
    """Test `xtce.ValidFloatRanges`."""

    def _make_model(self) -> xtce.ValidFloatRanges:
        """Build distinct non-contiguous float ranges."""
        return xtce.ValidFloatRanges(
            valid_ranges=[
                xtce.FloatRange(min_inclusive=0.0, max_inclusive=1.0),
                xtce.FloatRange(min_exclusive=5.0, max_exclusive=6.0),
            ],
            applies_to_calibrated=False,
        )

    def _make_raw_model(self, version: XtceVersion) -> object:
        """Build the corresponding raw float range set."""
        module = VERSION_MODULES[version]
        raw_type = (
            module.ArgumentTypeSetType.FloatArgumentType.ValidRangeSet
            if version is XtceVersion.V1_1
            else module.ValidFloatRangeSetType
        )
        return raw_type(
            valid_range=[
                module.FloatRangeType(min_inclusive=0.0, max_inclusive=1.0),
                module.FloatRangeType(min_exclusive=5.0, max_exclusive=6.0),
            ],
            valid_range_applies_to_calibrated=False,
        )

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import float ranges and the calibration flag from each version."""
        self._assert_from_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export float ranges and the calibration flag to each version."""
        self._assert_to_xsdata(version)

    def test_requires_ranges(self) -> None:
        """Require a non-empty range collection."""
        with pytest.raises(ValidationError) as error:
            xtce.ValidFloatRanges(valid_ranges=[])

        assert error.value.errors()[0]["loc"] == ("valid_ranges",)
        assert error.value.errors()[0]["type"] == "too_short"

    def test_rejects_invalid_range(self) -> None:
        """Reject an invalid range inside the collection."""
        with pytest.raises(ValidationError) as error:
            xtce.ValidFloatRanges.model_validate(
                {"valid_ranges": [{"min_exclusive": 3.0, "max_inclusive": 2.0}]}
            )

        assert error.value.errors()[0]["loc"] == ("valid_ranges", 0)

    def test_defaults_to_calibrated(self) -> None:
        """Default the collection to calibrated values."""
        model = xtce.ValidFloatRanges(valid_ranges=[xtce.FloatRange(min_inclusive=0.0)])

        assert model.applies_to_calibrated is True

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_maps_default_calibration_flag(self, version: XtceVersion) -> None:
        """Import and export the default calibrated-value flag."""
        model = xtce.ValidFloatRanges(valid_ranges=[xtce.FloatRange(min_inclusive=0.0)])
        module = VERSION_MODULES[version]
        raw_type = (
            module.ArgumentTypeSetType.FloatArgumentType.ValidRangeSet
            if version is XtceVersion.V1_1
            else module.ValidFloatRangeSetType
        )
        raw = raw_type(
            valid_range=[module.FloatRangeType(min_inclusive=0.0)],
            valid_range_applies_to_calibrated=True,
        )

        assert xtce.ValidFloatRanges.from_xsdata(raw, version) == model
        assert model.to_xsdata(version) == raw

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_round_trip(self, version: XtceVersion) -> None:
        """Preserve distinct float ranges through each version."""
        model = self._make_model()

        assert (
            xtce.ValidFloatRanges.from_xsdata(model.to_xsdata(version), version)
            == model
        )


class TestMultiRange(VersionedModelTestMixin[xtce.MultiRange]):
    """Test `xtce.MultiRange`."""

    def _make_model(self) -> xtce.MultiRange:
        """Build a multi-range with non-default form and level."""
        return xtce.MultiRange(
            min_exclusive=-1.5,
            max_inclusive=5.0,
            range_form=xtce.RangeForm.INSIDE,
            level=xtce.ConcernLevel.CRITICAL,
        )

    def _make_raw_model(self, version: XtceVersion) -> object:
        """Build the corresponding raw multi-range."""
        module = VERSION_MODULES[version]
        return module.MultiRangeType(
            min_exclusive=-1.5,
            max_inclusive=5.0,
            range_form=module.RangeFormType.INSIDE,
            level=module.ConcernLevelsType.CRITICAL,
        )

    @pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import a multi-range from each supported version."""
        self._assert_from_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export a multi-range to each supported version."""
        self._assert_to_xsdata(version)

    def test_defaults_to_outside(self) -> None:
        """Default the range form to outside."""
        model = xtce.MultiRange(min_inclusive=0.0, level=xtce.ConcernLevel.WARNING)

        assert model.range_form == xtce.RangeForm.OUTSIDE

    def test_requires_level(self) -> None:
        """Require a concern level."""
        with pytest.raises(ValidationError) as error:
            xtce.MultiRange(min_inclusive=0.0)  # type: ignore[reportCallIssue]

        assert error.value.errors()[0]["loc"] == ("level",)
        assert error.value.errors()[0]["type"] == "missing"

    def test_rejects_invalid_level(self) -> None:
        """Reject an unknown concern level."""
        with pytest.raises(ValidationError) as error:
            xtce.MultiRange(min_inclusive=0.0, level="unknown")  # type: ignore[arg-type]

        assert error.value.errors()[0]["loc"] == ("level",)
        assert error.value.errors()[0]["type"] == "enum"

    def test_from_xsdata_rejects_v1_1(self) -> None:
        """Reject importing a multi-range as XTCE 1.1."""
        raw = xtce_1_2.MultiRangeType(
            min_inclusive=0.0, level=xtce_1_2.ConcernLevelsType.WARNING
        )

        with pytest.raises(XtceUnsupportedError):
            xtce.MultiRange.from_xsdata(raw, XtceVersion.V1_1)

    def test_to_xsdata_rejects_v1_1(self) -> None:
        """Reject exporting a multi-range as XTCE 1.1."""
        with pytest.raises(XtceUnsupportedError):
            self._make_model().to_xsdata(XtceVersion.V1_1)

    @pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
    def test_round_trip(self, version: XtceVersion) -> None:
        """Preserve the range form and level through supported versions."""
        model = self._make_model()

        assert xtce.MultiRange.from_xsdata(model.to_xsdata(version), version) == model
