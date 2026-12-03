"""Tests for the `xtce_lib.xtce.parameter` module."""

import datetime
import json
import logging

import pytest
from constants import VERSION_MODULES, XtceTestVersions
from pydantic import ValidationError
from xsdata.models.datatype import XmlDateTime, XmlDuration

from xtce_lib import DowngradePolicy, XtceDowngradeError, XtcePath, XtceVersion, xtce
from xtce_lib.generated import xtce_1_1, xtce_1_3
from xtce_lib.xtce._base import XtceBaseModel


def _check_conversion(
    model: XtceBaseModel, raw: object, version: XtceVersion, direction: str
) -> None:
    """Compare conversion with an independently constructed object."""
    if direction == "import":
        assert type(model).from_xsdata(raw, version) == model
    elif direction == "export":
        assert model.to_xsdata(version) == raw
    else:
        assert type(model).from_xsdata(model.to_xsdata(version), version) == model


def _context(value: int) -> xtce.ContextMatch:
    """Build a context with a distinct comparison."""
    return xtce.ContextMatch(
        criteria=xtce.Comparison(ref=XtcePath("/System/Mode"), value=value)
    )


def _raw_context(version: XtceVersion, value: int) -> object:
    """Build a version-specific context independently."""
    module = VERSION_MODULES[version]
    raw_type = (
        module.MatchCriteriaType
        if version is XtceVersion.V1_1
        else module.ContextMatchType
    )
    return raw_type(
        choice=module.ComparisonType(parameter_ref="/System/Mode", value=str(value))
    )


def _alarm_fields(version: XtceVersion, count: int) -> dict[str, object]:
    """Build common raw alarm attributes."""
    result: dict[str, object] = {"min_violations": count}
    if version is not XtceVersion.V1_1:
        result["min_conformance"] = count
    return result


_PRIMITIVES = [
    xtce.IntegerParameter,
    xtce.FloatParameter,
    xtce.StringParameter,
    xtce.BinaryParameter,
    xtce.BooleanParameter,
    xtce.EnumeratedParameter,
]


def _primitive_pair(
    model_type: type[XtceBaseModel], version: XtceVersion
) -> tuple[XtceBaseModel, object]:
    """Build a parameter type and raw representation with inherited values."""
    module = VERSION_MODULES[version]
    kind = model_type.__name__.removesuffix("Parameter")
    raw_type = (
        getattr(module.ParameterTypeSetType, kind + "ParameterType")
        if version is XtceVersion.V1_1
        else getattr(module, kind + "ParameterType")
    )
    fields: dict[str, object] = {
        "name": "Value",
        "short_description": "Telemetry value",
        "encoding_type": xtce.IntegerDataEncoding(size_in_bits=8),
    }
    raw_fields: dict[str, object] = {
        "name": "Value",
        "short_description": "Telemetry value",
        "unit_set": (
            module.BaseDataType.UnitSet()
            if version is XtceVersion.V1_1
            else module.UnitSetType()
        ),
        "choice": module.IntegerDataEncodingType(size_in_bits=8),
    }
    if kind == "Integer":
        fields.update(initial_value=7, size_in_bits=16, signed=False)
        raw_fields.update(initial_value=7, size_in_bits=16, signed=False)
    elif kind == "Float":
        fields.update(initial_value=1.5, size_in_bits=64)
        raw_fields.update(
            initial_value=1.5,
            size_in_bits=(
                module.FloatDataTypeSizeInBits(64)
                if version is XtceVersion.V1_1
                else module.FloatSizeInBitsType(64)
            ),
        )
    elif kind == "String":
        fields.update(initial_value="ready", restriction_pattern="[a-z]+")
        raw_fields.update(initial_value="ready", restriction_pattern="[a-z]+")
    elif kind == "Binary":
        fields["initial_value"] = b"\x12\xab"
        raw_fields["initial_value"] = b"\x12\xab"
    elif kind == "Boolean":
        fields.update(
            initial_value="On", one_string_value="On", zero_string_value="Off"
        )
        raw_fields.update(
            initial_value="On", one_string_value="On", zero_string_value="Off"
        )
    else:
        fields.update(
            initial_value="On",
            enumerations=[
                xtce.ValueEnumeration(value=1, label="Off"),
                xtce.ValueEnumeration(value=4, label="On"),
            ],
        )
        list_type = (
            module.EnumeratedDataType.EnumerationList
            if version is XtceVersion.V1_1
            else module.EnumerationListType
        )
        raw_fields.update(
            initial_value="On",
            enumeration_list=list_type(
                enumeration=[
                    module.ValueEnumerationType(value=1, label="Off"),
                    module.ValueEnumerationType(value=4, label="On"),
                ]
            ),
        )
    if kind in {"Integer", "Float"} and version is XtceVersion.V1_1:
        raw_fields["valid_range_applies_to_calibrated"] = None
    return model_type.model_validate(fields), raw_type(**raw_fields)


@pytest.mark.parametrize("model_type", _PRIMITIVES, ids=lambda c: c.__name__)
@pytest.mark.parametrize("version", XtceTestVersions.ALL)
@pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
def test_primitive_parameter_conversion(
    model_type: type[XtceBaseModel], version: XtceVersion, direction: str
) -> None:
    """Preserve inherited values and each concrete parameter raw type."""
    model, raw = _primitive_pair(model_type, version)
    _check_conversion(model, raw, version, direction)


@pytest.mark.parametrize(
    "model_type", [xtce.IntegerParameter, xtce.FloatParameter], ids=lambda c: c.__name__
)
@pytest.mark.parametrize("version", XtceTestVersions.ALL)
@pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
def test_numeric_parameter_alarms(
    model_type: type[xtce.IntegerParameter] | type[xtce.FloatParameter],
    version: XtceVersion,
    direction: str,
) -> None:
    """Preserve default and ordered context alarms on numeric parameters."""
    module = VERSION_MODULES[version]
    model = model_type(
        name="Value",
        encoding_type=None,
        default_alarm=xtce.NumericAlarm(min_violations=4),
        context_alarms=[
            xtce.NumericContextAlarm(context_match=_context(7), min_violations=2),
            xtce.NumericContextAlarm(context_match=_context(9), min_violations=3),
        ],
    )
    kind = model_type.__name__.removesuffix("Parameter")
    raw_type = (
        getattr(module.ParameterTypeSetType, kind + "ParameterType")
        if version is XtceVersion.V1_1
        else getattr(module, kind + "ParameterType")
    )
    context_list = (
        raw_type.ContextAlarmList
        if version is XtceVersion.V1_1
        else module.NumericContextAlarmListType
    )
    raw = raw_type(
        name="Value",
        unit_set=(
            module.BaseDataType.UnitSet()
            if version is XtceVersion.V1_1
            else module.UnitSetType()
        ),
        default_alarm=module.NumericAlarmType(**_alarm_fields(version, 4)),
        **(
            {"valid_range_applies_to_calibrated": None}
            if version is XtceVersion.V1_1
            else {}
        ),
        context_alarm_list=context_list(
            context_alarm=[
                module.NumericContextAlarmType(
                    context_match=_raw_context(version, value),
                    **_alarm_fields(version, count),
                )
                for value, count in [(7, 2), (9, 3)]
            ]
        ),
    )
    _check_conversion(model, raw, version, direction)


@pytest.mark.parametrize("model_type", [xtce.BinaryParameter, xtce.BooleanParameter])
@pytest.mark.parametrize("version", XtceTestVersions.ALL)
@pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
def test_binary_and_boolean_parameter_alarms(
    model_type: type[xtce.BinaryParameter] | type[xtce.BooleanParameter],
    version: XtceVersion,
    direction: str,
) -> None:
    """Preserve default and contextual binary or boolean alarms."""
    module = VERSION_MODULES[version]
    binary = model_type is xtce.BinaryParameter
    kind = "Binary" if binary else "Boolean"
    alarm_model = xtce.BinaryAlarm if binary else xtce.BooleanAlarm
    context_model = xtce.BinaryContextAlarm if binary else xtce.BooleanContextAlarm
    model = model_type.model_validate(
        {
            "name": "Value",
            "encoding_type": None,
            "default_alarm": alarm_model(min_violations=4),
            "context_alarms": [
                context_model(context_match=_context(7), min_violations=2),
                context_model(context_match=_context(9), min_violations=3),
            ],
        }
    )
    raw_type = (
        getattr(module.ParameterTypeSetType, kind + "ParameterType")
        if version is XtceVersion.V1_1
        else getattr(module, kind + "ParameterType")
    )
    if version is XtceVersion.V1_1:
        alarm_type = (
            module.BinaryAlarmConditionType if binary else module.BooleanAlarmType
        )
        list_type = raw_type.ContextAlarmList
        context_type = list_type.ContextAlarm
    else:
        alarm_type = getattr(module, kind + "AlarmType")
        list_type = getattr(module, kind + "ContextAlarmListType")
        context_type = getattr(module, kind + "ContextAlarmType")
    field = (
        "binary_context_alarm_list"
        if binary and version is XtceVersion.V1_2
        else "context_alarm_list"
    )
    raw = raw_type(
        name="Value",
        unit_set=(
            module.BaseDataType.UnitSet()
            if version is XtceVersion.V1_1
            else module.UnitSetType()
        ),
        default_alarm=alarm_type(**_alarm_fields(version, 4)),
        **{
            field: list_type(
                context_alarm=[
                    context_type(
                        context_match=_raw_context(version, value),
                        **_alarm_fields(version, count),
                    )
                    for value, count in [(7, 2), (9, 3)]
                ]
            )
        },
    )
    _check_conversion(model, raw, version, direction)


@pytest.mark.parametrize("kind", ["String", "Enumerated"])
@pytest.mark.parametrize("version", XtceTestVersions.ALL)
@pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
def test_string_and_enumerated_parameter_alarms(
    kind: str, version: XtceVersion, direction: str
) -> None:
    """Preserve default and contextual string or enumeration alarms."""
    module = VERSION_MODULES[version]
    legacy = version is XtceVersion.V1_1
    raw_type = (
        getattr(module.ParameterTypeSetType, kind + "ParameterType")
        if legacy
        else getattr(module, kind + "ParameterType")
    )
    list_type = (
        raw_type.ContextAlarmList
        if legacy
        else getattr(
            module,
            "StringContextAlarmListType"
            if kind == "String"
            else "EnumerationContextAlarmListType",
        )
    )
    context_type = (
        list_type.ContextAlarm
        if legacy
        else getattr(
            module,
            "StringContextAlarmType"
            if kind == "String"
            else "EnumerationContextAlarmType",
        )
    )
    level_type = module.AlarmLevels if legacy else module.ConcernLevelsType
    if kind == "String":
        default = xtce.StringAlarm(
            min_violations=4,
            alarms=[
                xtce.StringAlarmLevel(
                    level=xtce.ConcernLevel.WARNING, match_pattern="A"
                )
            ],
        )
        contexts = [
            xtce.StringContextAlarm(
                context_match=_context(value),
                min_violations=count,
                alarms=[
                    xtce.StringAlarmLevel(
                        level=xtce.ConcernLevel.CRITICAL, match_pattern="B"
                    )
                ],
            )
            for value, count in [(7, 2), (9, 3)]
        ]
        model = xtce.StringParameter(
            name="Value",
            encoding_type=None,
            default_alarm=default,
            context_alarms=contexts,
        )
        alarm_list_type = (
            module.StringAlarmType.StringAlarmList
            if legacy
            else module.StringAlarmListType
        )
        alarm_level_type = (
            module.StringAlarmType.StringAlarmList.StringAlarm
            if legacy
            else module.StringAlarmLevelType
        )
        default_list = alarm_list_type(
            string_alarm=[
                alarm_level_type(alarm_level=level_type("warning"), match_pattern="A")
            ]
        )
        context_list = alarm_list_type(
            string_alarm=[
                alarm_level_type(alarm_level=level_type("critical"), match_pattern="B")
            ]
        )
        alarm_type = module.StringAlarmType
        list_field = "string_alarm_list"
        extra: dict[str, object] = {}
    else:
        default = xtce.EnumerationAlarm(
            min_violations=4,
            alarms=[
                xtce.EnumerationAlarmLevel(
                    level=xtce.ConcernLevel.WARNING, enumeration_label="Off"
                )
            ],
        )
        contexts = [
            xtce.EnumerationContextAlarm(
                context_match=_context(value),
                min_violations=count,
                alarms=[
                    xtce.EnumerationAlarmLevel(
                        level=xtce.ConcernLevel.CRITICAL, enumeration_label="On"
                    )
                ],
            )
            for value, count in ([(7, 2)] if legacy else [(7, 2), (9, 3)])
        ]
        model = xtce.EnumeratedParameter(
            name="Value",
            encoding_type=None,
            enumerations=[
                xtce.ValueEnumeration(value=1, label="Off"),
                xtce.ValueEnumeration(value=4, label="On"),
            ],
            default_alarm=default,
            context_alarms=contexts,
        )
        alarm_list_type = (
            module.EnumerationAlarmType.EnumerationAlarmList
            if legacy
            else module.EnumerationAlarmListType
        )
        alarm_level_type = (
            module.EnumerationAlarmType.EnumerationAlarmList.EnumerationAlarm
            if legacy
            else module.EnumerationAlarmLevelType
        )
        label_field = "enumeration_value" if legacy else "enumeration_label"
        default_list = alarm_list_type(
            enumeration_alarm=[
                alarm_level_type(
                    alarm_level=level_type("warning"), **{label_field: "Off"}
                )
            ]
        )
        context_list = alarm_list_type(
            enumeration_alarm=[
                alarm_level_type(
                    alarm_level=level_type("critical"), **{label_field: "On"}
                )
            ]
        )
        enumeration_list_type = (
            module.EnumeratedDataType.EnumerationList
            if legacy
            else module.EnumerationListType
        )
        extra = {
            "enumeration_list": enumeration_list_type(
                enumeration=[
                    module.ValueEnumerationType(value=1, label="Off"),
                    module.ValueEnumerationType(value=4, label="On"),
                ]
            )
        }
        alarm_type = module.EnumerationAlarmType
        list_field = "enumeration_alarm_list"
    raw_contexts = [
        context_type(
            context_match=_raw_context(version, value),
            **_alarm_fields(version, count),
            **{list_field: context_list},
        )
        for value, count in (
            [(7, 2)] if legacy and kind == "Enumerated" else [(7, 2), (9, 3)]
        )
    ]
    raw = raw_type(
        name="Value",
        unit_set=module.BaseDataType.UnitSet() if legacy else module.UnitSetType(),
        default_alarm=alarm_type(
            **_alarm_fields(version, 4), **{list_field: default_list}
        ),
        context_alarm_list=list_type(
            context_alarm=raw_contexts[0]
            if legacy and kind == "Enumerated"
            else raw_contexts
        ),
        **extra,
    )
    _check_conversion(model, raw, version, direction)


@pytest.mark.parametrize("policy", tuple(DowngradePolicy))
def test_legacy_enumerated_parameter_context_limit(
    policy: DowngradePolicy, caplog: pytest.LogCaptureFixture
) -> None:
    """Report extra contextual enumeration alarms that XTCE 1.1 cannot retain."""
    level = xtce.EnumerationAlarmLevel(
        level=xtce.ConcernLevel.WARNING, enumeration_label="On"
    )
    model = xtce.EnumeratedParameter(
        name="Value",
        encoding_type=None,
        enumerations=[xtce.ValueEnumeration(value=1, label="On")],
        context_alarms=[
            xtce.EnumerationContextAlarm(context_match=_context(7), alarms=[level]),
            xtce.EnumerationContextAlarm(context_match=_context(9), alarms=[level]),
        ],
    )
    if policy is DowngradePolicy.STRICT:
        with pytest.raises(XtceDowngradeError, match="context_alarms"):
            model.to_xsdata(XtceVersion.V1_1, policy)
        return
    raw = xtce_1_1.ParameterTypeSetType.EnumeratedParameterType(
        name="Value",
        unit_set=xtce_1_1.BaseDataType.UnitSet(),
        enumeration_list=xtce_1_1.EnumeratedDataType.EnumerationList(
            enumeration=[xtce_1_1.ValueEnumerationType(value=1, label="On")]
        ),
        context_alarm_list=xtce_1_1.ParameterTypeSetType.EnumeratedParameterType.ContextAlarmList(
            context_alarm=xtce_1_1.ParameterTypeSetType.EnumeratedParameterType.ContextAlarmList.ContextAlarm(
                context_match=xtce_1_1.MatchCriteriaType(
                    choice=xtce_1_1.ComparisonType(
                        parameter_ref="/System/Mode", value="7"
                    )
                ),
                enumeration_alarm_list=xtce_1_1.EnumerationAlarmType.EnumerationAlarmList(
                    enumeration_alarm=[
                        xtce_1_1.EnumerationAlarmType.EnumerationAlarmList.EnumerationAlarm(
                            alarm_level=xtce_1_1.AlarmLevels("warning"),
                            enumeration_value="On",
                        )
                    ]
                ),
            )
        ),
    )
    with caplog.at_level(logging.WARNING, logger="xtce_lib.xtce._base"):
        assert model.to_xsdata(XtceVersion.V1_1, policy) == raw
    warnings = [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING]
    assert len(warnings) == (1 if policy is DowngradePolicy.WARN else 0)
    if warnings:
        assert "context_alarms" in warnings[0]


class TestArrayParameter:
    """Test `xtce.ArrayParameter`."""

    @pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
    @pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
    def test_dimension_conversion(self, version: XtceVersion, direction: str) -> None:
        """Preserve distinct array dimension bounds."""
        module = VERSION_MODULES[version]
        model = xtce.ArrayParameter(
            name="Samples",
            array_type_ref=XtcePath("/System/Element"),
            dimensions=[
                xtce.Dimension(start_index=1, end_index=3),
                xtce.Dimension(start_index=4, end_index=8),
            ],
        )
        raw = module.ArrayParameterType(
            name="Samples",
            array_type_ref="/System/Element",
            dimension_list=module.DimensionListType(
                dimension=[
                    module.DimensionType(
                        starting_index=module.IntegerValueType(choice=start),
                        ending_index=module.IntegerValueType(choice=end),
                    )
                    for start, end in [(1, 3), (4, 8)]
                ]
            ),
        )
        _check_conversion(model, raw, version, direction)

    @pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
    @pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
    def test_dynamic_dimension(self, version: XtceVersion, direction: str) -> None:
        """Preserve a parameter-backed array bound."""
        module = VERSION_MODULES[version]
        model = xtce.ArrayParameter(
            name="Samples",
            array_type_ref=XtcePath("Element"),
            dimensions=[
                xtce.Dimension(
                    start_index=0,
                    end_index=xtce.DynamicValue(
                        instance=xtce.ParameterInstanceRef(
                            ref=XtcePath("/System/Length")
                        )
                    ),
                )
            ],
        )
        raw = module.ArrayParameterType(
            name="Samples",
            array_type_ref="Element",
            dimension_list=module.DimensionListType(
                dimension=[
                    module.DimensionType(
                        starting_index=module.IntegerValueType(choice=0),
                        ending_index=module.IntegerValueType(
                            choice=module.DynamicValueType(
                                parameter_instance_ref=module.ParameterInstanceRefType(
                                    parameter_ref="/System/Length"
                                )
                            )
                        ),
                    )
                ]
            ),
        )
        _check_conversion(model, raw, version, direction)

    @pytest.mark.parametrize("dimensions", [None, []], ids=["missing", "empty"])
    def test_requires_dimensions(self, dimensions: list[object] | None) -> None:
        """Require at least one array dimension."""
        values: dict[str, object] = {"name": "Samples", "array_type_ref": "Element"}
        if dimensions is not None:
            values["dimensions"] = dimensions
        with pytest.raises(ValidationError) as error:
            xtce.ArrayParameter.model_validate(values)
        assert any(e["loc"] == ("dimensions",) for e in error.value.errors())

    @pytest.mark.parametrize("policy", tuple(DowngradePolicy))
    def test_legacy_import_preserves_unknown_bounds(
        self, policy: DowngradePolicy, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Preserve unknown XTCE 1.1 bounds and their count without a warning."""
        raw = xtce_1_1.ArrayDataTypeType(
            name="Samples", array_type_ref="Element", number_of_dimensions=2
        )
        model = xtce.ArrayParameter.from_xsdata(raw, XtceVersion.V1_1)
        assert model.dimensions == [None, None]
        with caplog.at_level(logging.WARNING, logger="xtce_lib.xtce._base"):
            assert model.to_xsdata(XtceVersion.V1_1, policy) == raw
        assert not [r for r in caplog.records if r.levelno == logging.WARNING]

    @pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
    @pytest.mark.parametrize("policy", tuple(DowngradePolicy))
    def test_modern_export_requires_legacy_bounds(
        self, version: XtceVersion, policy: DowngradePolicy
    ) -> None:
        """Reject modern exports until unknown legacy bounds are supplied."""
        raw = xtce_1_1.ArrayDataTypeType(
            name="Samples", array_type_ref="Element", number_of_dimensions=2
        )
        model = xtce.ArrayParameter.from_xsdata(raw, XtceVersion.V1_1)
        with pytest.raises(ValueError, match="dimensions"):
            model.to_xsdata(version, policy)

    @pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
    def test_modern_export_requires_all_bounds(self, version: XtceVersion) -> None:
        """Reject a mixture of known and unknown bounds."""
        model = xtce.ArrayParameter.model_validate(
            {
                "name": "Samples",
                "array_type_ref": "Element",
                "dimensions": [xtce.Dimension(start_index=1, end_index=3), None],
            }
        )
        with pytest.raises(ValueError, match="dimensions"):
            model.to_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
    def test_supply_legacy_bounds(self, version: XtceVersion) -> None:
        """Allow modern export once all legacy dimension bounds are supplied."""
        raw = xtce_1_1.ArrayDataTypeType(
            name="Samples", array_type_ref="Element", number_of_dimensions=2
        )
        model = xtce.ArrayParameter.from_xsdata(raw, XtceVersion.V1_1)
        model.dimensions = [
            xtce.Dimension(start_index=0, end_index=3),
            xtce.Dimension(start_index=1, end_index=5),
        ]
        module = VERSION_MODULES[version]
        assert model.to_xsdata(version) == module.ArrayParameterType(
            name="Samples",
            array_type_ref="Element",
            dimension_list=module.DimensionListType(
                dimension=[
                    module.DimensionType(
                        starting_index=module.IntegerValueType(choice=start),
                        ending_index=module.IntegerValueType(choice=end),
                    )
                    for start, end in [(0, 3), (1, 5)]
                ]
            ),
        )

    @pytest.mark.parametrize("policy", tuple(DowngradePolicy))
    def test_legacy_bounds_downgrade(
        self, policy: DowngradePolicy, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Report known bounds that cannot be represented in XTCE 1.1."""
        model = xtce.ArrayParameter(
            name="Samples",
            array_type_ref=XtcePath("Element"),
            dimensions=[
                xtce.Dimension(start_index=1, end_index=3),
                xtce.Dimension(start_index=4, end_index=8),
            ],
        )
        expected = xtce_1_1.ArrayDataTypeType(
            name="Samples", array_type_ref="Element", number_of_dimensions=2
        )
        if policy is DowngradePolicy.STRICT:
            with pytest.raises(XtceDowngradeError, match="dimensions"):
                model.to_xsdata(XtceVersion.V1_1, policy)
            return
        with caplog.at_level(logging.WARNING, logger="xtce_lib.xtce._base"):
            assert model.to_xsdata(XtceVersion.V1_1, policy) == expected
        warnings = [
            r.getMessage() for r in caplog.records if r.levelno == logging.WARNING
        ]
        assert len(warnings) == (1 if policy is DowngradePolicy.WARN else 0)
        if warnings:
            assert "dimensions" in warnings[0]

    @pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
    def test_initial_value_v1_3(self, direction: str) -> None:
        """Preserve a JSON array initial value and its dimensions."""
        model = xtce.ArrayParameter(
            name="Samples",
            array_type_ref=XtcePath("Element"),
            dimensions=[xtce.Dimension(start_index=0, end_index=1)],
            initial_value=[1, 2],
        )
        raw = xtce_1_3.ArrayParameterType(
            name="Samples",
            array_type_ref="Element",
            initial_value=json.dumps([1, 2]),
            dimension_list=xtce_1_3.DimensionListType(
                dimension=[
                    xtce_1_3.DimensionType(
                        starting_index=xtce_1_3.IntegerValueType(choice=0),
                        ending_index=xtce_1_3.IntegerValueType(choice=1),
                    )
                ]
            ),
        )
        _check_conversion(model, raw, XtceVersion.V1_3, direction)


class TestAggregateParameter:
    """Test `xtce.AggregateParameter`."""

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    @pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
    def test_members(self, version: XtceVersion, direction: str) -> None:
        """Preserve ordered aggregate members."""
        module = VERSION_MODULES[version]
        model = xtce.AggregateParameter(
            name="Status",
            members=[
                xtce.Member(name="voltage", type_ref=XtcePath("/System/Voltage")),
                xtce.Member(name="count", type_ref=XtcePath("Count")),
            ],
        )
        if version is XtceVersion.V1_1:
            raw_type = module.AggregateDataType
            list_type = module.AggregateDataType.MemberList
            member_type = module.AggregateDataType.MemberList.Member
        else:
            raw_type = module.AggregateParameterType
            list_type = module.MemberListType
            member_type = module.MemberType
        raw = raw_type(
            name="Status",
            member_list=list_type(
                member=[
                    member_type(name="voltage", type_ref="/System/Voltage"),
                    member_type(name="count", type_ref="Count"),
                ]
            ),
        )
        _check_conversion(model, raw, version, direction)

    @pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
    def test_initial_value_v1_3(self, direction: str) -> None:
        """Preserve an aggregate's JSON initial value."""
        model = xtce.AggregateParameter(
            name="Status",
            members=[xtce.Member(name="count", type_ref=XtcePath("Count"))],
            initial_value={"count": 2},
        )
        raw = xtce_1_3.AggregateParameterType(
            name="Status",
            member_list=xtce_1_3.MemberListType(
                member=[xtce_1_3.MemberType(name="count", type_ref="Count")]
            ),
            initial_value=json.dumps({"count": 2}),
        )
        _check_conversion(model, raw, XtceVersion.V1_3, direction)


@pytest.mark.parametrize(
    "model_type", [xtce.RelativeTimeParameter, xtce.AbsoluteTimeParameter]
)
@pytest.mark.parametrize("version", XtceTestVersions.ALL)
@pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
def test_time_parameter_conversion(
    model_type: type[XtceBaseModel], version: XtceVersion, direction: str
) -> None:
    """Preserve time encoding, reference epoch, and initial value."""
    module = VERSION_MODULES[version]
    relative = model_type is xtce.RelativeTimeParameter
    name = "RelativeTime" if relative else "AbsoluteTime"
    if version is XtceVersion.V1_1:
        raw_type = (
            module.ParameterTypeSetType.RelativeTimeParameterType
            if relative
            else module.AbsoluteTimeDataType
        )
        encoding_type = module.BaseTimeDataType.Encoding
        epoch = module.EpochTypeValue.TAI
    else:
        raw_type = getattr(module, name + "ParameterType")
        encoding_type = module.EncodingType
        epoch = module.EpochTimeEnumsType.TAI
    initial = (
        datetime.timedelta(days=1, seconds=5)
        if relative
        else datetime.datetime(2024, 1, 2, 3, 4, 5)
    )
    raw_initial = (
        XmlDuration("P1DT5S") if relative else XmlDateTime(2024, 1, 2, 3, 4, 5)
    )
    model = model_type.model_validate(
        {
            "name": "Time",
            "encoding": xtce.TimeEncoding(
                encoding_type=xtce.IntegerDataEncoding(size_in_bits=8),
                scale=2.5,
                offset=-1.0,
            ),
            "reference_time": xtce.ReferenceTime(epoch=xtce.EpochTime.TAI),
            "initial_value": initial,
        }
    )
    raw = raw_type(
        name="Time",
        encoding=encoding_type(
            choice=module.IntegerDataEncodingType(size_in_bits=8),
            scale=2.5,
            offset=-1.0,
        ),
        reference_time=module.ReferenceTimeType(choice=epoch),
        initial_value=raw_initial,
    )
    _check_conversion(model, raw, version, direction)


@pytest.mark.parametrize("version", XtceTestVersions.ALL)
@pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
def test_relative_time_parameter_alarms(version: XtceVersion, direction: str) -> None:
    """Preserve default and ordered contextual time alarms."""
    module = VERSION_MODULES[version]
    model = xtce.RelativeTimeParameter(
        name="Time",
        encoding=xtce.TimeEncoding(
            encoding_type=xtce.IntegerDataEncoding(size_in_bits=8)
        ),
        default_alarm=xtce.TimeAlarm(min_violations=4),
        context_alarms=[
            xtce.TimeContextAlarm(context_match=_context(7), min_violations=2),
            xtce.TimeContextAlarm(context_match=_context(9), min_violations=3),
        ],
    )
    legacy = version is XtceVersion.V1_1
    raw_type = (
        module.ParameterTypeSetType.RelativeTimeParameterType
        if legacy
        else module.RelativeTimeParameterType
    )
    encoding_type = module.BaseTimeDataType.Encoding if legacy else module.EncodingType
    list_type = raw_type.ContextAlarmList if legacy else module.TimeContextAlarmListType
    raw = raw_type(
        name="Time",
        encoding=encoding_type(choice=module.IntegerDataEncodingType(size_in_bits=8)),
        default_alarm=module.TimeAlarmType(**_alarm_fields(version, 4)),
        context_alarm_list=list_type(
            context_alarm=[
                module.TimeContextAlarmType(
                    context_match=_raw_context(version, value),
                    **_alarm_fields(version, count),
                )
                for value, count in [(7, 2), (9, 3)]
            ]
        ),
    )
    _check_conversion(model, raw, version, direction)


class TestPhysicalAddress:
    """Test `xtce.PhysicalAddress`."""

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    @pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
    def test_recursive_conversion(self, version: XtceVersion, direction: str) -> None:
        """Preserve distinct address and sub-address fields."""
        module = VERSION_MODULES[version]
        model = xtce.PhysicalAddress(
            source_name="BUS",
            source_address="0x20",
            sub_address=xtce.PhysicalAddress(
                source_name="CHANNEL", source_address="0x04"
            ),
        )
        raw = module.PhysicalAddressType(
            source_name="BUS",
            source_address="0x20",
            sub_address=module.PhysicalAddressType(
                source_name="CHANNEL", source_address="0x04"
            ),
        )
        _check_conversion(model, raw, version, direction)


class TestParameterProperties:
    """Test `xtce.ParameterProperties`."""

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    @pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
    def test_full_conversion(self, version: XtceVersion, direction: str) -> None:
        """Preserve properties and nested address and time data."""
        module = VERSION_MODULES[version]
        legacy = version is XtceVersion.V1_1
        model = xtce.ParameterProperties(
            system_name="System A",
            validity_condition=xtce.MatchCriteria(
                criteria=xtce.Comparison(ref=XtcePath("/System/Mode"), value=7)
            ),
            physical_addresses=[
                xtce.PhysicalAddress(
                    source_name="BUS",
                    source_address="0x20",
                    sub_address=xtce.PhysicalAddress(source_address="0x04"),
                ),
                xtce.PhysicalAddress(source_name="RAM", source_address="0x80"),
            ],
            time_association=xtce.TimeAssociation(
                ref=XtcePath("/System/Clock"), instance=-2, interpolate_time=False
            ),
            data_source=xtce.TelemetryDataSource.DERIVED,
            read_only=True,
        )
        address_set_type = (
            module.ParameterPropertiesType.PhysicalAddressSet
            if legacy
            else module.PhysicalAddressSetType
        )
        source_type = (
            module.ParameterPropertiesTypeDataSource
            if legacy
            else module.TelemetryDataSourceType
        )
        raw = module.ParameterPropertiesType(
            system_name="System A",
            validity_condition=module.MatchCriteriaType(
                choice=module.ComparisonType(parameter_ref="/System/Mode", value="7")
            ),
            physical_address_set=address_set_type(
                physical_address=[
                    module.PhysicalAddressType(
                        source_name="BUS",
                        source_address="0x20",
                        sub_address=module.PhysicalAddressType(source_address="0x04"),
                    ),
                    module.PhysicalAddressType(
                        source_name="RAM", source_address="0x80"
                    ),
                ]
            ),
            time_association=module.TimeAssociationType(
                parameter_ref="/System/Clock", instance=-2, interpolate_time=False
            ),
            data_source=source_type.DERIVED,
            read_only=True,
        )
        _check_conversion(model, raw, version, direction)

    @pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
    @pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
    def test_modern_properties(self, version: XtceVersion, direction: str) -> None:
        """Preserve modern ground source and disabled persistence."""
        module = VERSION_MODULES[version]
        model = xtce.ParameterProperties(
            data_source=xtce.TelemetryDataSource.GROUND, persistence=False
        )
        raw = module.ParameterPropertiesType(
            data_source=module.TelemetryDataSourceType.GROUND, persistence=False
        )
        _check_conversion(model, raw, version, direction)

    @pytest.mark.parametrize("field", ["persistence", "data_source"])
    @pytest.mark.parametrize("policy", tuple(DowngradePolicy))
    def test_legacy_property_downgrade(
        self, field: str, policy: DowngradePolicy, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Apply the downgrade policy to unsupported legacy properties."""
        model = xtce.ParameterProperties.model_validate(
            {
                field: False
                if field == "persistence"
                else xtce.TelemetryDataSource.GROUND
            }
        )
        if policy is DowngradePolicy.STRICT:
            with pytest.raises(XtceDowngradeError, match=field):
                model.to_xsdata(XtceVersion.V1_1, policy)
            return
        with caplog.at_level(logging.WARNING, logger="xtce_lib.xtce._base"):
            assert model.to_xsdata(XtceVersion.V1_1, policy) == (
                xtce_1_1.ParameterPropertiesType()
            )
        warnings = [
            r.getMessage() for r in caplog.records if r.levelno == logging.WARNING
        ]
        assert len(warnings) == (1 if policy is DowngradePolicy.WARN else 0)
        if warnings:
            assert field in warnings[0]


class TestParameter:
    """Test `xtce.Parameter`."""

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    @pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
    @pytest.mark.parametrize(
        ("initial", "raw_initial"),
        [
            (42, "42"),
            (3.25, "3.25"),
            ("ACTIVE", "ACTIVE"),
            (True, "true"),
            (False, "false"),
            (b"\xde\xad\xbe\xef", "deadbeef"),
            (datetime.timedelta(seconds=10), "PT10S"),
            (datetime.datetime(2024, 1, 2, 3, 4, 5), "2024-01-02T03:04:05"),
        ],
        ids=[
            "integer",
            "float",
            "string",
            "true",
            "false",
            "binary",
            "duration",
            "datetime",
        ],
    )
    def test_scalar_conversion(
        self, version: XtceVersion, direction: str, initial: object, raw_initial: str
    ) -> None:
        """Preserve scalar initial values and nested properties."""
        module = VERSION_MODULES[version]
        legacy = version is XtceVersion.V1_1
        model = xtce.Parameter.model_validate(
            {
                "name": "Voltage",
                "parameter_type_ref": "/System/VoltageType",
                "initial_value": initial,
                "properties": xtce.ParameterProperties(
                    system_name="Power", data_source=xtce.TelemetryDataSource.DERIVED
                ),
            }
        )
        raw_type = module.ParameterSetType.Parameter if legacy else module.ParameterType
        source_type = (
            module.ParameterPropertiesTypeDataSource
            if legacy
            else module.TelemetryDataSourceType
        )
        if legacy and isinstance(initial, bool):
            raw_initial = str(initial)
        raw = raw_type(
            name="Voltage",
            parameter_type_ref="/System/VoltageType",
            initial_value=raw_initial,
            parameter_properties=module.ParameterPropertiesType(
                system_name="Power", data_source=source_type.DERIVED
            ),
        )
        _check_conversion(model, raw, version, direction)

    @pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
    @pytest.mark.parametrize(
        ("initial", "raw_initial"),
        [
            (["ACTIVE", True], '["ACTIVE", true]'),
            (
                {"state": "ACTIVE", "enabled": True},
                '{"state": "ACTIVE", "enabled": true}',
            ),
        ],
        ids=["array", "aggregate"],
    )
    def test_composite_initial_value_v1_3(
        self, direction: str, initial: object, raw_initial: str
    ) -> None:
        """Use JSON for array and aggregate initial values in XTCE 1.3."""
        model = xtce.Parameter.model_validate(
            {
                "name": "Status",
                "parameter_type_ref": "StatusType",
                "initial_value": initial,
            }
        )
        raw = xtce_1_3.ParameterType(
            name="Status", parameter_type_ref="StatusType", initial_value=raw_initial
        )
        _check_conversion(model, raw, XtceVersion.V1_3, direction)

    @pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
    def test_nested_composite_initial_value_v1_3(self, direction: str) -> None:
        """Preserve nested JSON values without coercing strings inside them."""
        model = xtce.Parameter(
            name="Status",
            parameter_type_ref=XtcePath("StatusType"),
            initial_value={"readings": [2, {"label": "123", "enabled": False}]},
        )
        raw = xtce_1_3.ParameterType(
            name="Status",
            parameter_type_ref="StatusType",
            initial_value='{"readings": [2, {"label": "123", "enabled": false}]}',
        )
        _check_conversion(model, raw, XtceVersion.V1_3, direction)

    @pytest.mark.parametrize(
        "value", ["[not JSON]", "{unfinished", "[1,]", "[NaN]", '{"value": Infinity}']
    )
    def test_non_json_string_initial_value_v1_3(self, value: str) -> None:
        """Preserve strings that start like composites but are not valid JSON."""
        raw = xtce_1_3.ParameterType(
            name="Status", parameter_type_ref="StatusType", initial_value=value
        )
        assert xtce.Parameter.from_xsdata(raw, XtceVersion.V1_3).initial_value == value

    @pytest.mark.parametrize(
        ("initial", "expected"),
        [
            ([b"\xde\xad", datetime.timedelta(seconds=5)], '["dead", "PT5S"]'),
            (
                {"time": datetime.datetime(2024, 1, 2)},
                '{"time": "2024-01-02T00:00:00"}',
            ),
        ],
        ids=["array", "aggregate"],
    )
    def test_composite_non_json_native_export(
        self, initial: object, expected: str
    ) -> None:
        """Export binary and time values using their XTCE string encodings."""
        model = xtce.Parameter.model_validate(
            {
                "name": "Status",
                "parameter_type_ref": "StatusType",
                "initial_value": initial,
            }
        )
        assert model.to_xsdata(XtceVersion.V1_3) == xtce_1_3.ParameterType(
            name="Status", parameter_type_ref="StatusType", initial_value=expected
        )

    def test_composite_export_rejects_non_json_float(self) -> None:
        """Reject non-finite floats instead of emitting invalid JSON."""
        model = xtce.Parameter(
            name="Status",
            parameter_type_ref=XtcePath("StatusType"),
            initial_value=[float("nan")],
        )
        with pytest.raises(ValueError, match="JSON"):
            model.to_xsdata(XtceVersion.V1_3)

    @pytest.mark.parametrize("version", [XtceVersion.V1_1, XtceVersion.V1_2])
    @pytest.mark.parametrize("policy", tuple(DowngradePolicy))
    @pytest.mark.parametrize(
        "initial", [[], {"state": "ACTIVE"}], ids=["empty-array", "aggregate"]
    )
    def test_composite_initial_value_downgrade(
        self,
        version: XtceVersion,
        policy: DowngradePolicy,
        initial: object,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Apply downgrade policy when composite values are unavailable."""
        model = xtce.Parameter.model_validate(
            {
                "name": "Status",
                "parameter_type_ref": "StatusType",
                "initial_value": initial,
            }
        )
        if policy is DowngradePolicy.STRICT:
            with pytest.raises(XtceDowngradeError, match="initial_value"):
                model.to_xsdata(version, policy)
            return
        module = VERSION_MODULES[version]
        raw_type = (
            module.ParameterSetType.Parameter
            if version is XtceVersion.V1_1
            else module.ParameterType
        )
        with caplog.at_level(logging.WARNING, logger="xtce_lib.xtce._base"):
            assert model.to_xsdata(version, policy) == raw_type(
                name="Status", parameter_type_ref="StatusType"
            )
        warnings = [
            r.getMessage() for r in caplog.records if r.levelno == logging.WARNING
        ]
        assert len(warnings) == (1 if policy is DowngradePolicy.WARN else 0)
        if warnings:
            assert "initial_value" in warnings[0]

    @pytest.mark.parametrize("ref", ["", "invalid name"])
    def test_invalid_type_reference(self, ref: str) -> None:
        """Reject invalid type-reference paths."""
        with pytest.raises(ValidationError) as error:
            xtce.Parameter(name="Value", parameter_type_ref=XtcePath(ref))
        assert any(e["loc"] == ("parameter_type_ref",) for e in error.value.errors())

    def test_required_type_reference(self) -> None:
        """Require a parameter type reference."""
        with pytest.raises(ValidationError) as error:
            xtce.Parameter.model_validate({"name": "Value"})
        assert any(e["loc"] == ("parameter_type_ref",) for e in error.value.errors())
