"""Tests for the `xtce_lib.xtce.array` module."""

import logging

import pytest
from _versioned_model_tests import VersionedModelTestMixin
from constants import VERSION_MODULES, XtceTestVersions
from pydantic import ValidationError

from xtce_lib import DowngradePolicy, XtceDowngradeError, XtcePath, XtceVersion, xtce

DimensionType = type[xtce.Dimension] | type[xtce.ArgumentDimension]


def _raw_dimension(
    version: XtceVersion, start: object, end: object, *, argument: bool
) -> object:
    """Build raw dimension indices without using model conversion."""
    module = VERSION_MODULES[version]
    if version is XtceVersion.V1_1:
        dimension_type = module.ArrayParameterRefEntryType.DimensionList.Dimension
        index_type = module.IntegerValueType
    elif argument:
        dimension_type = module.ArgumentDimensionType
        index_type = module.ArgumentIntegerValueType
    else:
        dimension_type = module.DimensionType
        index_type = module.IntegerValueType
    return dimension_type(
        starting_index=index_type(choice=start), ending_index=index_type(choice=end)
    )


def _dynamic(
    *, argument: bool, argument_ref: bool = False
) -> xtce.DynamicValue | xtce.ArgumentDynamicValue:
    """Build a dynamic index with a non-default reference and adjustment."""
    instance = (
        xtce.ArgumentInstanceRef(ref="Length", use_calibrated_value=False)
        if argument_ref
        else xtce.ParameterInstanceRef(
            ref=XtcePath("/System/Length"), instance=-2, use_calibrated_value=False
        )
    )
    adjustment = xtce.LinearAdjustment(slope=2, intercept=-3)
    if argument:
        return xtce.ArgumentDynamicValue(
            instance=instance, linear_adjustment=adjustment
        )
    assert isinstance(instance, xtce.ParameterInstanceRef)
    return xtce.DynamicValue(instance=instance, linear_adjustment=adjustment)


def _raw_dynamic(
    version: XtceVersion, *, argument: bool, argument_ref: bool = False
) -> object:
    """Build a version-specific raw dynamic index."""
    module = VERSION_MODULES[version]
    instance = (
        module.ArgumentInstanceRefType(
            argument_ref="Length", use_calibrated_value=False
        )
        if argument_ref
        else module.ParameterInstanceRefType(
            parameter_ref="/System/Length", instance=-2, use_calibrated_value=False
        )
    )
    if version is XtceVersion.V1_1:
        return module.IntegerValueType.DynamicValue(
            parameter_instance_ref=instance,
            linear_adjustment=module.IntegerValueType.DynamicValue.LinearAdjustment(
                slope=2, intercept=-3
            ),
        )
    adjustment = module.LinearAdjustmentType(slope=2, intercept=-3)
    if argument:
        return module.ArgumentDynamicValueType(
            choice=instance, linear_adjustment=adjustment
        )
    return module.DynamicValueType(
        parameter_instance_ref=instance, linear_adjustment=adjustment
    )


def _lookup(
    *, argument: bool, default: int | None
) -> xtce.DiscreteLookupList | xtce.ArgumentDiscreteLookupList:
    """Build a lookup with a parameter-based criterion and an optional default."""
    if argument:
        return xtce.ArgumentDiscreteLookupList(
            lookups=[
                xtce.ArgumentDiscreteLookup(
                    criteria=xtce.ArgumentComparison(
                        instance_ref=xtce.ParameterInstanceRef(
                            ref=XtcePath("/System/Mode")
                        ),
                        value=1,
                    ),
                    value=4,
                )
            ],
            default_value=default,
        )
    return xtce.DiscreteLookupList(
        lookups=[
            xtce.DiscreteLookup(
                criteria=xtce.Comparison(ref=XtcePath("/System/Mode"), value=1),
                value=4,
            )
        ],
        default_value=default,
    )


def _raw_lookup(
    version: XtceVersion, *, argument: bool, default: int | None = None
) -> object:
    """Build a lookup index independently of the model exporter."""
    module = VERSION_MODULES[version]
    if version is XtceVersion.V1_1:
        lookup_type = module.IntegerValueType.DiscreteLookupList.DiscreteLookup
        list_type = module.IntegerValueType.DiscreteLookupList
    elif argument:
        lookup_type = module.ArgumentDiscreteLookupType
        list_type = module.ArgumentDiscreteLookupListType
    else:
        lookup_type = module.DiscreteLookupType
        list_type = module.DiscreteLookupListType
    if argument and version is not XtceVersion.V1_1:
        criterion = module.ArgumentComparisonType(
            choice=module.ParameterInstanceRefType(parameter_ref="/System/Mode"),
            value="1",
        )
    else:
        criterion = module.ComparisonType(parameter_ref="/System/Mode", value="1")
    kwargs: dict[str, object] = {
        "discrete_lookup": [lookup_type(choice=criterion, value=4)]
    }
    if version is XtceVersion.V1_3:
        kwargs["default_value"] = default
    return list_type(**kwargs)


class TestDimension(VersionedModelTestMixin[xtce.Dimension]):
    """Test `xtce.Dimension`."""

    def _make_model(self) -> xtce.Dimension:
        """Build a dimension with distinct fixed indices."""
        return xtce.Dimension(start_index=1, end_index=7)

    def _make_raw_model(self, version: XtceVersion) -> object:
        """Build the corresponding raw dimension."""
        return _raw_dimension(version, 1, 7, argument=False)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import fixed indices."""
        self._assert_from_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export fixed indices."""
        self._assert_to_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_round_trip(self, version: XtceVersion) -> None:
        """Preserve distinct fixed indices."""
        model = self._make_model()
        assert xtce.Dimension.from_xsdata(model.to_xsdata(version), version) == model


class TestArgumentDimension(VersionedModelTestMixin[xtce.ArgumentDimension]):
    """Test `xtce.ArgumentDimension`."""

    def _make_model(self) -> xtce.ArgumentDimension:
        """Build a dimension with distinct fixed indices."""
        return xtce.ArgumentDimension(start_index=2, end_index=9)

    def _make_raw_model(self, version: XtceVersion) -> object:
        """Build the corresponding raw argument dimension."""
        return _raw_dimension(version, 2, 9, argument=True)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import fixed argument indices."""
        self._assert_from_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export fixed argument indices."""
        self._assert_to_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_round_trip(self, version: XtceVersion) -> None:
        """Preserve distinct fixed argument indices."""
        model = self._make_model()
        assert (
            xtce.ArgumentDimension.from_xsdata(model.to_xsdata(version), version)
            == model
        )


@pytest.mark.parametrize("model_type", [xtce.Dimension, xtce.ArgumentDimension])
@pytest.mark.parametrize("field", ["start_index", "end_index"])
def test_indices_are_required(model_type: DimensionType, field: str) -> None:
    """Require both indices."""
    values = {"start_index": 0, "end_index": 1}
    del values[field]
    with pytest.raises(ValidationError) as error:
        model_type.model_validate(values)
    assert any(
        e["loc"] == (field,) and e["type"] == "missing" for e in error.value.errors()
    )


@pytest.mark.parametrize("model_type", [xtce.Dimension, xtce.ArgumentDimension])
@pytest.mark.parametrize(("start", "end"), [(0, 0), (0, 1), (7, 7)])
def test_accepts_fixed_boundaries(
    model_type: DimensionType, start: int, end: int
) -> None:
    """Accept nonnegative fixed indices including equal bounds."""
    model = model_type(start_index=start, end_index=end)
    assert (model.start_index, model.end_index) == (start, end)


@pytest.mark.parametrize("model_type", [xtce.Dimension, xtce.ArgumentDimension])
@pytest.mark.parametrize(("start", "end"), [(-1, 1), (0, -1), (5, 4)])
def test_rejects_invalid_fixed_indices(
    model_type: DimensionType, start: int, end: int
) -> None:
    """Reject negative or descending fixed indices."""
    with pytest.raises(ValidationError, match="index"):
        model_type(start_index=start, end_index=end)


@pytest.mark.parametrize("model_type", [xtce.Dimension, xtce.ArgumentDimension])
@pytest.mark.parametrize("field", ["start_index", "end_index"])
def test_rejects_invalid_index_type(model_type: DimensionType, field: str) -> None:
    """Reject an index that is not a fixed, dynamic, or lookup value."""
    values: dict[str, object] = {"start_index": 0, "end_index": 1}
    values[field] = object()
    with pytest.raises(ValidationError) as error:
        model_type.model_validate(values)
    assert any(e["loc"][0] == field for e in error.value.errors())


@pytest.mark.parametrize("version", XtceTestVersions.ALL)
@pytest.mark.parametrize("argument", [False, True], ids=["parameter", "argument"])
@pytest.mark.parametrize("dynamic_start", [False, True], ids=["end", "start"])
def test_parameter_dynamic_index_conversion(
    version: XtceVersion, argument: bool, dynamic_start: bool
) -> None:
    """Import and export parameter-backed dynamic indices on either bound."""
    model_type = xtce.ArgumentDimension if argument else xtce.Dimension
    dynamic = _dynamic(argument=argument)
    raw_dynamic = _raw_dynamic(version, argument=argument)
    model = model_type.model_validate(
        {
            "start_index": dynamic if dynamic_start else 1,
            "end_index": 8 if dynamic_start else dynamic,
        }
    )
    raw = _raw_dimension(
        version,
        raw_dynamic if dynamic_start else 1,
        8 if dynamic_start else raw_dynamic,
        argument=argument,
    )
    assert model_type.from_xsdata(raw, version) == model
    assert model.to_xsdata(version) == raw
    assert model_type.from_xsdata(model.to_xsdata(version), version) == model


@pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
@pytest.mark.parametrize("dynamic_start", [False, True], ids=["end", "start"])
def test_argument_dynamic_index_conversion(
    version: XtceVersion, dynamic_start: bool
) -> None:
    """Preserve an argument-backed dynamic index in supported versions."""
    dynamic = _dynamic(argument=True, argument_ref=True)
    raw_dynamic = _raw_dynamic(version, argument=True, argument_ref=True)
    model = xtce.ArgumentDimension.model_validate(
        {
            "start_index": dynamic if dynamic_start else 1,
            "end_index": 8 if dynamic_start else dynamic,
        }
    )
    raw = _raw_dimension(
        version,
        raw_dynamic if dynamic_start else 1,
        8 if dynamic_start else raw_dynamic,
        argument=True,
    )
    assert xtce.ArgumentDimension.from_xsdata(raw, version) == model
    assert model.to_xsdata(version) == raw


@pytest.mark.parametrize("policy", tuple(DowngradePolicy))
def test_v1_1_argument_dynamic_index_policy(
    policy: DowngradePolicy, caplog: pytest.LogCaptureFixture
) -> None:
    """Reject an argument reference that XTCE 1.1 cannot represent."""
    model = xtce.ArgumentDimension.model_validate(
        {"start_index": _dynamic(argument=True, argument_ref=True), "end_index": 8}
    )
    error = XtceDowngradeError if policy is DowngradePolicy.STRICT else TypeError
    with caplog.at_level(logging.WARNING, logger="xtce_lib.xtce._base"):
        with pytest.raises(error, match="instance"):
            model.to_xsdata(XtceVersion.V1_1, policy)
    warnings = [
        record for record in caplog.records if record.levelno == logging.WARNING
    ]
    assert len(warnings) == (1 if policy is DowngradePolicy.WARN else 0)
    if warnings:
        assert "instance" in warnings[0].message


@pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
@pytest.mark.parametrize("argument", [False, True], ids=["parameter", "argument"])
def test_fractional_dynamic_adjustment(version: XtceVersion, argument: bool) -> None:
    """Preserve fractional adjustments on dynamic indices."""
    module = VERSION_MODULES[version]
    instance = xtce.ParameterInstanceRef(ref=XtcePath("/System/Length"))
    adjustment = xtce.LinearAdjustment(slope=2.5, intercept=-1.5)
    raw_instance = module.ParameterInstanceRefType(parameter_ref="/System/Length")
    raw_adjustment = module.LinearAdjustmentType(slope=2.5, intercept=-1.5)
    if argument:
        model = xtce.ArgumentDimension(
            start_index=xtce.ArgumentDynamicValue(
                instance=instance, linear_adjustment=adjustment
            ),
            end_index=8,
        )
        raw_dynamic = module.ArgumentDynamicValueType(
            choice=raw_instance, linear_adjustment=raw_adjustment
        )
    else:
        model = xtce.Dimension(
            start_index=xtce.DynamicValue(
                instance=instance, linear_adjustment=adjustment
            ),
            end_index=8,
        )
        raw_dynamic = module.DynamicValueType(
            parameter_instance_ref=raw_instance, linear_adjustment=raw_adjustment
        )
    raw = _raw_dimension(version, raw_dynamic, 8, argument=argument)
    assert type(model).from_xsdata(raw, version) == model
    assert model.to_xsdata(version) == raw


@pytest.mark.parametrize("argument", [False, True], ids=["parameter", "argument"])
@pytest.mark.parametrize("lookup_start", [False, True], ids=["end", "start"])
def test_v1_3_lookup_index_conversion(argument: bool, lookup_start: bool) -> None:
    """Import and export a lookup index with its default."""
    model_type = xtce.ArgumentDimension if argument else xtce.Dimension
    lookup = _lookup(argument=argument, default=3)
    raw_lookup = _raw_lookup(XtceVersion.V1_3, argument=argument, default=3)
    model = model_type.model_validate(
        {
            "start_index": lookup if lookup_start else 1,
            "end_index": 8 if lookup_start else lookup,
        }
    )
    raw = _raw_dimension(
        XtceVersion.V1_3,
        raw_lookup if lookup_start else 1,
        8 if lookup_start else raw_lookup,
        argument=argument,
    )
    assert model_type.from_xsdata(raw, XtceVersion.V1_3) == model
    assert model.to_xsdata(XtceVersion.V1_3) == raw
    assert (
        model_type.from_xsdata(model.to_xsdata(XtceVersion.V1_3), XtceVersion.V1_3)
        == model
    )


@pytest.mark.parametrize("argument", [False, True], ids=["parameter", "argument"])
@pytest.mark.parametrize("lookup_start", [False, True], ids=["end", "start"])
def test_lookup_without_default_is_a_valid_index(
    argument: bool, lookup_start: bool
) -> None:
    """Accept a lookup without a default when its runtime result is unknown."""
    model_type = xtce.ArgumentDimension if argument else xtce.Dimension
    lookup = _lookup(argument=argument, default=None)
    model = model_type.model_validate(
        {
            "start_index": lookup if lookup_start else 1,
            "end_index": 8 if lookup_start else lookup,
        }
    )
    assert (model.start_index if lookup_start else model.end_index) == lookup


@pytest.mark.parametrize("version", (XtceVersion.V1_1, XtceVersion.V1_2))
@pytest.mark.parametrize("argument", [False, True], ids=["parameter", "argument"])
@pytest.mark.parametrize("lookup_start", [False, True], ids=["end", "start"])
def test_import_lookup_without_default(
    version: XtceVersion, argument: bool, lookup_start: bool
) -> None:
    """Import a lookup index from versions that do not support defaults."""
    model_type = xtce.ArgumentDimension if argument else xtce.Dimension
    lookup = _lookup(argument=argument, default=None)
    raw_lookup = _raw_lookup(version, argument=argument)
    raw = _raw_dimension(
        version,
        raw_lookup if lookup_start else 1,
        8 if lookup_start else raw_lookup,
        argument=argument,
    )
    model = model_type.from_xsdata(raw, version)
    assert (model.start_index if lookup_start else model.end_index) == lookup
    assert (model.end_index if lookup_start else model.start_index) == (
        8 if lookup_start else 1
    )


@pytest.mark.parametrize("version", (XtceVersion.V1_1, XtceVersion.V1_2))
@pytest.mark.parametrize("argument", [False, True], ids=["parameter", "argument"])
def test_export_lookup_without_default(version: XtceVersion, argument: bool) -> None:
    """Export a lookup without a default to versions that do not support defaults."""
    model_type = xtce.ArgumentDimension if argument else xtce.Dimension
    model = model_type.model_validate(
        {"start_index": _lookup(argument=argument, default=None), "end_index": 8}
    )
    raw = _raw_dimension(
        version, _raw_lookup(version, argument=argument), 8, argument=argument
    )
    assert model.to_xsdata(version) == raw
    assert model_type.from_xsdata(model.to_xsdata(version), version) == model


@pytest.mark.parametrize("version", (XtceVersion.V1_1, XtceVersion.V1_2))
@pytest.mark.parametrize("argument", [False, True], ids=["parameter", "argument"])
@pytest.mark.parametrize("policy", tuple(DowngradePolicy))
def test_lookup_default_downgrade_policy(
    version: XtceVersion,
    argument: bool,
    policy: DowngradePolicy,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Report loss of a nested lookup default when downgrading."""
    model_type = xtce.ArgumentDimension if argument else xtce.Dimension
    model = model_type.model_validate(
        {"start_index": _lookup(argument=argument, default=3), "end_index": 8}
    )
    raw = _raw_dimension(
        version, _raw_lookup(version, argument=argument), 8, argument=argument
    )
    with caplog.at_level(logging.WARNING, logger="xtce_lib.xtce._base"):
        if policy is DowngradePolicy.STRICT:
            with pytest.raises(XtceDowngradeError, match="default_value"):
                model.to_xsdata(version, policy)
        else:
            assert model.to_xsdata(version, policy) == raw
    warnings = [
        record for record in caplog.records if record.levelno == logging.WARNING
    ]
    assert len(warnings) == (1 if policy is DowngradePolicy.WARN else 0)
    if warnings:
        assert "default_value" in warnings[0].message


@pytest.mark.parametrize("argument", [False, True], ids=["parameter", "argument"])
@pytest.mark.parametrize("lookup_start", [False, True], ids=["end", "start"])
@pytest.mark.parametrize("default", [-1, 9])
def test_rejects_invalid_lookup_default(
    argument: bool, lookup_start: bool, default: int
) -> None:
    """Reject negative defaults and defaults outside the fixed bound."""
    model_type = xtce.ArgumentDimension if argument else xtce.Dimension
    lookup = _lookup(argument=argument, default=default)
    with pytest.raises(ValidationError, match="index"):
        model_type.model_validate(
            {
                "start_index": lookup if lookup_start else 10,
                "end_index": 8 if lookup_start else lookup,
            }
        )


@pytest.mark.parametrize("argument", [False, True], ids=["parameter", "argument"])
@pytest.mark.parametrize("lookup_start", [False, True], ids=["end", "start"])
def test_rejects_negative_lookup_result(argument: bool, lookup_start: bool) -> None:
    """Reject a lookup that can produce a negative array index."""
    model_type = xtce.ArgumentDimension if argument else xtce.Dimension
    lookup = _lookup(argument=argument, default=3)
    lookup.lookups[0].value = -1
    with pytest.raises(ValidationError, match="index"):
        model_type.model_validate(
            {
                "start_index": lookup if lookup_start else 1,
                "end_index": 8 if lookup_start else lookup,
            }
        )


@pytest.mark.parametrize("argument", [False, True], ids=["parameter", "argument"])
@pytest.mark.parametrize("lookup_start", [False, True], ids=["end", "start"])
def test_rejects_lookup_result_outside_fixed_bound(
    argument: bool, lookup_start: bool
) -> None:
    """Reject a lookup result that can invert the fixed and lookup bounds."""
    model_type = xtce.ArgumentDimension if argument else xtce.Dimension
    lookup = _lookup(argument=argument, default=3 if lookup_start else 7)
    lookup.lookups[0].value = 9 if lookup_start else 4
    with pytest.raises(ValidationError, match="index"):
        model_type.model_validate(
            {
                "start_index": lookup if lookup_start else 5,
                "end_index": 8 if lookup_start else lookup,
            }
        )


@pytest.mark.parametrize("argument", [False, True], ids=["parameter", "argument"])
@pytest.mark.parametrize("lookup_start", [False, True], ids=["end", "start"])
@pytest.mark.parametrize("default", [None, 3])
def test_rejects_negative_lookup_result_with_dynamic_bound(
    argument: bool, lookup_start: bool, default: int | None
) -> None:
    """Reject a negative lookup result even when the opposite bound is dynamic."""
    model_type = xtce.ArgumentDimension if argument else xtce.Dimension
    lookup = _lookup(argument=argument, default=default)
    lookup.lookups[0].value = -1
    dynamic = _dynamic(argument=argument)
    with pytest.raises(ValidationError, match="index"):
        model_type.model_validate(
            {
                "start_index": lookup if lookup_start else dynamic,
                "end_index": dynamic if lookup_start else lookup,
            }
        )


@pytest.mark.parametrize("argument", [False, True], ids=["parameter", "argument"])
@pytest.mark.parametrize("lookup_start", [False, True], ids=["end", "start"])
def test_checks_every_lookup_result(argument: bool, lookup_start: bool) -> None:
    """Reject an invalid later lookup result even when the first is in bounds."""
    model_type = xtce.ArgumentDimension if argument else xtce.Dimension
    lookup = _lookup(argument=argument, default=None)
    later = lookup.lookups[0].model_copy(update={"value": 9 if lookup_start else 0})
    lookup = type(lookup).model_validate({"lookups": [lookup.lookups[0], later]})
    with pytest.raises(ValidationError, match="index"):
        model_type.model_validate(
            {
                "start_index": lookup if lookup_start else 1,
                "end_index": 8 if lookup_start else lookup,
            }
        )


@pytest.mark.parametrize("argument", [False, True], ids=["parameter", "argument"])
def test_accepts_correlated_lookup_bounds(argument: bool) -> None:
    """Avoid comparing independent lookup possibilities as if all could coincide."""
    model_type = xtce.ArgumentDimension if argument else xtce.Dimension
    start = _lookup(argument=argument, default=1)
    end = _lookup(argument=argument, default=2)
    start.lookups[0].value = 10
    end.lookups[0].value = 12
    model = model_type.model_validate({"start_index": start, "end_index": end})
    assert model.start_index == start
    assert model.end_index == end


@pytest.mark.parametrize("argument", [False, True], ids=["parameter", "argument"])
def test_rejects_descending_lookup_defaults(argument: bool) -> None:
    """Continue rejecting descending defaults when both indices are lookups."""
    model_type = xtce.ArgumentDimension if argument else xtce.Dimension
    with pytest.raises(ValidationError, match="index"):
        model_type.model_validate(
            {
                "start_index": _lookup(argument=argument, default=5),
                "end_index": _lookup(argument=argument, default=3),
            }
        )


@pytest.mark.parametrize("version", XtceTestVersions.ALL)
@pytest.mark.parametrize("argument", [False, True], ids=["parameter", "argument"])
@pytest.mark.parametrize("missing_start", [False, True], ids=["end", "start"])
def test_rejects_raw_index_without_choice(
    version: XtceVersion, argument: bool, missing_start: bool
) -> None:
    """Reject a raw index wrapper that contains no value."""
    module = VERSION_MODULES[version]
    model_type = xtce.ArgumentDimension if argument else xtce.Dimension
    if version is XtceVersion.V1_1:
        raw_type = module.ArrayParameterRefEntryType.DimensionList.Dimension
        index_type = module.IntegerValueType
    elif argument:
        raw_type = module.ArgumentDimensionType
        index_type = module.ArgumentIntegerValueType
    else:
        raw_type = module.DimensionType
        index_type = module.IntegerValueType
    raw = raw_type(
        starting_index=index_type(choice=None if missing_start else 1),
        ending_index=index_type(choice=8 if missing_start else None),
    )
    with pytest.raises(ValueError, match="index"):
        model_type.from_xsdata(raw, version)
