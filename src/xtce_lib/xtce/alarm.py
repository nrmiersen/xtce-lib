"""Alarm models."""

import math
from abc import ABC
from typing import Any, Self

from pydantic import Field, model_validator

from xtce_lib.common.validation import SemanticValidationContext
from xtce_lib.common.xtce_version import XtceVersion
from xtce_lib.exceptions import DowngradePolicy
from xtce_lib.generated import xtce_1_1, xtce_1_2, xtce_1_3

from ._base import XtceBaseModel
from .algorithm import InputAlgorithm
from .common import AncillaryData
from .condition import ContextMatch, MatchCriteria
from .enum import ChangeBasis, ChangeSpan, ConcernLevel, RangeForm, TimeUnits
from .range import FloatRange, MultiRange


def _range_is_subset(
    inner: FloatRange,
    outer: FloatRange,
    range_form: RangeForm,
) -> bool:
    """Return whether the value set defined by `inner` is contained in `outer`."""
    inner_min = (
        inner.min_inclusive if inner.min_inclusive is not None else inner.min_exclusive
    )
    outer_min = (
        outer.min_inclusive if outer.min_inclusive is not None else outer.min_exclusive
    )
    inner_max = (
        inner.max_inclusive if inner.max_inclusive is not None else inner.max_exclusive
    )
    outer_max = (
        outer.max_inclusive if outer.max_inclusive is not None else outer.max_exclusive
    )

    inner_min_inclusive = inner.min_inclusive is not None
    outer_min_inclusive = outer.min_inclusive is not None
    inner_max_inclusive = inner.max_inclusive is not None
    outer_max_inclusive = outer.max_inclusive is not None

    if range_form is RangeForm.OUTSIDE:
        if inner_min is not None:
            if outer_min is None or inner_min > outer_min:
                return False
            if (
                inner_min == outer_min
                and inner_min_inclusive
                and not outer_min_inclusive
            ):
                return False
        if inner_max is not None:
            if outer_max is None or inner_max < outer_max:
                return False
            if (
                inner_max == outer_max
                and inner_max_inclusive
                and not outer_max_inclusive
            ):
                return False
        return True

    if inner_min is None:
        if outer_min is not None:
            return False
    elif outer_min is not None:
        if inner_min < outer_min:
            return False
        if inner_min == outer_min and inner_min_inclusive and not outer_min_inclusive:
            return False

    if inner_max is None:
        if outer_max is not None:
            return False
    elif outer_max is not None:
        if inner_max > outer_max:
            return False
        if inner_max == outer_max and inner_max_inclusive and not outer_max_inclusive:
            return False
    return True


class BaseAlarm(XtceBaseModel, ABC):
    """Abstract base class for alarms."""

    name: str | None = Field(
        default=None,
        examples=[
            "BatteryVoltageDifferenceAlarm",
            "RadiatorTemperatureAlarm",
            "PayloadStatusAlarm",
        ],
    )
    """An optional name for the alarm.

    ---

    **XTCE versions:** `1.2`, `1.3`

    """

    description: str | None = Field(
        default=None,
        examples=[
            "Alarm triggered when battery voltage difference exceeds 1 V",
            "Alarm triggered when radiator outlet temperature exceeds inlet by 5 degrees",
            "Alarm triggered when payload status is abnormal",
        ],
    )
    """An optional description for the alarm.

    ---

    **XTCE versions:** `1.2`, `1.3`

    """

    ancillary_data: list[AncillaryData] = Field(default_factory=list)
    """Ancillary data associated with this alarm.

    ---

    **XTCE versions:** `1.2`, `1.3`

    """

    _v1_1_type = None
    _v1_2_type = xtce_1_2.BaseAlarmType
    _v1_3_type = xtce_1_3.BaseAlarmType

    @classmethod
    def _from_v1_2_kwargs(cls, obj: xtce_1_2.BaseAlarmType) -> dict[str, Any]:
        kwargs = super()._from_v1_2_kwargs(obj)
        kwargs["name"] = obj.name
        kwargs["description"] = obj.short_description
        kwargs["ancillary_data"] = (
            [
                AncillaryData._from_v1_2_kwargs(ad)
                for ad in obj.ancillary_data_set.ancillary_data
            ]
            if obj.ancillary_data_set
            else []
        )
        return kwargs

    @classmethod
    def _from_v1_3_kwargs(cls, obj: xtce_1_3.BaseAlarmType) -> dict[str, Any]:
        kwargs = super()._from_v1_3_kwargs(obj)
        kwargs["name"] = obj.name
        kwargs["description"] = obj.short_description
        kwargs["ancillary_data"] = (
            [
                AncillaryData._from_v1_3_kwargs(ad)
                for ad in obj.ancillary_data_set.ancillary_data
            ]
            if obj.ancillary_data_set
            else []
        )
        return kwargs

    def _to_v1_1_kwargs(self, policy: DowngradePolicy) -> dict[str, Any]:
        version = XtceVersion.V1_1

        self._enforce_unsupported_field(
            field_name="name",
            current_value=self.name,
            empty_value=None,
            target_version=version,
            policy=policy,
        )
        self._enforce_unsupported_field(
            field_name="description",
            current_value=self.description,
            empty_value=None,
            target_version=version,
            policy=policy,
        )
        self._enforce_unsupported_field(
            field_name="ancillary_data",
            current_value=self.ancillary_data,
            empty_value=[],
            target_version=version,
            policy=policy,
        )
        return super()._to_v1_1_kwargs(policy)

    def _to_v1_2_kwargs(self, policy: DowngradePolicy) -> dict[str, Any]:
        kwargs = super()._to_v1_2_kwargs(policy)
        kwargs["name"] = self.name
        kwargs["short_description"] = self.description
        kwargs["ancillary_data_set"] = self._build_set(
            items=self.ancillary_data,
            set_class=xtce_1_2.AncillaryDataSetType,
            kwarg_name="ancillary_data",
            converter=lambda ad: ad._to_v1_2(policy),
        )
        return kwargs

    def _to_v1_3_kwargs(self, policy: DowngradePolicy) -> dict[str, Any]:
        kwargs = super()._to_v1_3_kwargs(policy)
        kwargs["name"] = self.name
        kwargs["short_description"] = self.description
        kwargs["ancillary_data_set"] = self._build_set(
            items=self.ancillary_data,
            set_class=xtce_1_3.AncillaryDataSetType,
            kwarg_name="ancillary_data",
            converter=lambda ad: ad._to_v1_3(policy),
        )
        return kwargs


class AlarmConditions(XtceBaseModel):
    """Define alarms that will be triggered when specific conditions are met.

    Each level is optional and the alarm level should be the highest level that
    evaluates to true.

    Examples:
        A warning alarm level applies when the battery voltage falls below 22.0, and a
        severe alarm level applies when the battery voltage falls below 20.0:

        >>> from xtce_lib import XtcePath, xtce
        >>> alarm_conditions = xtce.AlarmConditions(
        ...     warning_alarm=xtce.MatchCriteria(
        ...         criteria=xtce.Comparison(
        ...             ref=XtcePath("BatteryVoltage"),
        ...             comparison_operator=xtce.ComparisonOperator.LT,
        ...             value=22.0,
        ...         )
        ...     ),
        ...     severe_alarm=xtce.MatchCriteria(
        ...         criteria=xtce.Comparison(
        ...             ref=XtcePath("BatteryVoltage"),
        ...             comparison_operator=xtce.ComparisonOperator.LT,
        ...             value=20.0,
        ...         )
        ...     ),
        ... )

        A watch alarm level applies when the radiator outlet temperature exceeds the
        radiator inlet temperature, indicating that the radiator may not be cooling the
        fluid as expected:

        >>> from xtce_lib import XtcePath, xtce
        >>> alarm_conditions = xtce.AlarmConditions(
        ...     watch_alarm=xtce.MatchCriteria(
        ...         criteria=xtce.BooleanExpression(
        ...             comparison=xtce.ComparisonCheck(
        ...                 left=xtce.ParameterInstanceRef(
        ...                     ref=XtcePath("RadiatorOutletTemperature")
        ...                 ),
        ...                 comparison_operator=xtce.ComparisonOperator.GT,
        ...                 right=xtce.ParameterInstanceRef(
        ...                     ref=XtcePath("RadiatorInletTemperature")
        ...                 ),
        ...             )
        ...         )
        ...     )
        ... )

    """

    watch_alarm: MatchCriteria | None = None
    """The lowest concern level alarm condition.

    Used to indicate an issue that is worth monitoring.

    ---

    **XTCE versions:** `1.1`, `1.2`, `1.3`

    """

    warning_alarm: MatchCriteria | None = None
    """The second lowest concern level alarm condition.

    Used to indicate that an issue may be developing.

    ---

    **XTCE versions:** `1.1`, `1.2`, `1.3`

    """

    distress_alarm: MatchCriteria | None = None
    """A concern level between warning and critical.

    Used to indicate an issue that requires attention.

    ---

    **XTCE versions:** `1.1`, `1.2`, `1.3`

    """

    critical_alarm: MatchCriteria | None = None
    """The second highest concern level alarm condition.

    Used to indicate an issue that requires prompt attention.

    ---

    **XTCE versions:** `1.1`, `1.2`, `1.3`

    """

    severe_alarm: MatchCriteria | None = None
    """The highest concern level alarm condition.

    Used to indicate an issue that requires immediate attention.

    ---

    **XTCE versions:** `1.1`, `1.2`, `1.3`

    """

    _v1_1_type = xtce_1_1.AlarmConditionsType
    _v1_2_type = xtce_1_2.AlarmConditionsType
    _v1_3_type = xtce_1_3.AlarmConditionsType

    @classmethod
    def _from_v1_1_kwargs(cls, obj: xtce_1_1.AlarmConditionsType) -> dict[str, Any]:
        kwargs = super()._from_v1_1_kwargs(obj)
        kwargs["watch_alarm"] = (
            MatchCriteria._from_v1_1(obj.watch_alarm)
            if obj.watch_alarm is not None
            else None
        )
        kwargs["warning_alarm"] = (
            MatchCriteria._from_v1_1(obj.warning_alarm)
            if obj.warning_alarm is not None
            else None
        )
        kwargs["distress_alarm"] = (
            MatchCriteria._from_v1_1(obj.distress_alarm)
            if obj.distress_alarm is not None
            else None
        )
        kwargs["critical_alarm"] = (
            MatchCriteria._from_v1_1(obj.critical_alarm)
            if obj.critical_alarm is not None
            else None
        )
        kwargs["severe_alarm"] = (
            MatchCriteria._from_v1_1(obj.severe_alarm)
            if obj.severe_alarm is not None
            else None
        )
        return kwargs

    @classmethod
    def _from_v1_2_kwargs(cls, obj: xtce_1_2.AlarmConditionsType) -> dict[str, Any]:
        kwargs = super()._from_v1_2_kwargs(obj)
        kwargs["watch_alarm"] = (
            MatchCriteria._from_v1_2(obj.watch_alarm)
            if obj.watch_alarm is not None
            else None
        )
        kwargs["warning_alarm"] = (
            MatchCriteria._from_v1_2(obj.warning_alarm)
            if obj.warning_alarm is not None
            else None
        )
        kwargs["distress_alarm"] = (
            MatchCriteria._from_v1_2(obj.distress_alarm)
            if obj.distress_alarm is not None
            else None
        )
        kwargs["critical_alarm"] = (
            MatchCriteria._from_v1_2(obj.critical_alarm)
            if obj.critical_alarm is not None
            else None
        )
        kwargs["severe_alarm"] = (
            MatchCriteria._from_v1_2(obj.severe_alarm)
            if obj.severe_alarm is not None
            else None
        )
        return kwargs

    @classmethod
    def _from_v1_3_kwargs(cls, obj: xtce_1_3.AlarmConditionsType) -> dict[str, Any]:
        kwargs = super()._from_v1_3_kwargs(obj)
        kwargs["watch_alarm"] = (
            MatchCriteria._from_v1_3(obj.watch_alarm)
            if obj.watch_alarm is not None
            else None
        )
        kwargs["warning_alarm"] = (
            MatchCriteria._from_v1_3(obj.warning_alarm)
            if obj.warning_alarm is not None
            else None
        )
        kwargs["distress_alarm"] = (
            MatchCriteria._from_v1_3(obj.distress_alarm)
            if obj.distress_alarm is not None
            else None
        )
        kwargs["critical_alarm"] = (
            MatchCriteria._from_v1_3(obj.critical_alarm)
            if obj.critical_alarm is not None
            else None
        )
        kwargs["severe_alarm"] = (
            MatchCriteria._from_v1_3(obj.severe_alarm)
            if obj.severe_alarm is not None
            else None
        )
        return kwargs

    def _to_v1_1_kwargs(self, policy: DowngradePolicy) -> dict[str, Any]:
        kwargs = super()._to_v1_1_kwargs(policy)
        kwargs["watch_alarm"] = (
            self.watch_alarm._to_v1_1(policy) if self.watch_alarm is not None else None
        )
        kwargs["warning_alarm"] = (
            self.warning_alarm._to_v1_1(policy)
            if self.warning_alarm is not None
            else None
        )
        kwargs["distress_alarm"] = (
            self.distress_alarm._to_v1_1(policy)
            if self.distress_alarm is not None
            else None
        )
        kwargs["critical_alarm"] = (
            self.critical_alarm._to_v1_1(policy)
            if self.critical_alarm is not None
            else None
        )
        kwargs["severe_alarm"] = (
            self.severe_alarm._to_v1_1(policy)
            if self.severe_alarm is not None
            else None
        )
        return kwargs

    def _to_v1_2_kwargs(self, policy: DowngradePolicy) -> dict[str, Any]:
        kwargs = super()._to_v1_2_kwargs(policy)
        kwargs["watch_alarm"] = (
            self.watch_alarm._to_v1_2(policy) if self.watch_alarm is not None else None
        )
        kwargs["warning_alarm"] = (
            self.warning_alarm._to_v1_2(policy)
            if self.warning_alarm is not None
            else None
        )
        kwargs["distress_alarm"] = (
            self.distress_alarm._to_v1_2(policy)
            if self.distress_alarm is not None
            else None
        )
        kwargs["critical_alarm"] = (
            self.critical_alarm._to_v1_2(policy)
            if self.critical_alarm is not None
            else None
        )
        kwargs["severe_alarm"] = (
            self.severe_alarm._to_v1_2(policy)
            if self.severe_alarm is not None
            else None
        )
        return kwargs

    def _to_v1_3_kwargs(self, policy: DowngradePolicy) -> dict[str, Any]:
        kwargs = super()._to_v1_3_kwargs(policy)
        kwargs["watch_alarm"] = (
            self.watch_alarm._to_v1_3(policy) if self.watch_alarm is not None else None
        )
        kwargs["warning_alarm"] = (
            self.warning_alarm._to_v1_3(policy)
            if self.warning_alarm is not None
            else None
        )
        kwargs["distress_alarm"] = (
            self.distress_alarm._to_v1_3(policy)
            if self.distress_alarm is not None
            else None
        )
        kwargs["critical_alarm"] = (
            self.critical_alarm._to_v1_3(policy)
            if self.critical_alarm is not None
            else None
        )
        kwargs["severe_alarm"] = (
            self.severe_alarm._to_v1_3(policy)
            if self.severe_alarm is not None
            else None
        )
        return kwargs


class CustomAlarm(BaseAlarm):
    """Define a custom alarm based on an input algorithm.

    Examples:
        Raise an alarm for a voltage difference greater than 1 V between two batteries:

        >>> from textwrap import dedent
        >>> from xtce_lib import XtcePath, xtce
        >>> battery_alarm = xtce.CustomAlarm(
        ...     name="BatteryVoltageDifferenceAlarm",
        ...     description="Alarm triggered when battery voltage difference "
        ...     "exceeds 1 V",
        ...     input_algorithm=xtce.InputAlgorithm(
        ...         name="BatteryVoltageDifferenceAlgorithm",
        ...         inputs=[
        ...             xtce.InputParameterInstanceRef(
        ...                 input_name="battery_a",
        ...                 ref=XtcePath("BatteryAVoltage"),
        ...             ),
        ...             xtce.InputParameterInstanceRef(
        ...                 input_name="battery_b",
        ...                 ref=XtcePath("BatteryBVoltage"),
        ...             ),
        ...         ],
        ...         algorithm_text=xtce.AlgorithmText(
        ...             language="python",
        ...             text=dedent('''
        ...             def alarm(battery_a, battery_b) -> bool:
        ...                 return abs(battery_a - battery_b) > 1.0
        ...             '''),
        ...         ),
        ...     ),
        ... )

        Raise an alarm when the radiator outlet temperature exceeds the inlet
        temperature by more than 5 degrees:

        >>> from textwrap import dedent
        >>> from xtce_lib import XtcePath, xtce
        >>> custom_alarm = xtce.CustomAlarm(
        ...     name="RadiatorAlarm",
        ...     description="Alarm triggered when radiator outlet temperature exceeds "
        ...     "inlet by 5 degrees",
        ...     input_algorithm=xtce.InputAlgorithm(
        ...         name="RadiatorTemperatureDifferenceAlgorithm",
        ...         inputs=[
        ...             xtce.InputParameterInstanceRef(
        ...                 input_name="inlet",
        ...                 ref=XtcePath("RadiatorInletTemperature"),
        ...             ),
        ...             xtce.InputParameterInstanceRef(
        ...                 input_name="outlet",
        ...                 ref=XtcePath("RadiatorOutletTemperature"),
        ...             ),
        ...         ],
        ...         algorithm_text=xtce.AlgorithmText(
        ...             language="python",
        ...             text=dedent('''
        ...             def alarm(inlet, outlet) -> bool:
        ...                 return outlet > inlet + 5.0
        ...             '''),
        ...         ),
        ...     ),
        ... )

    """

    input_algorithm: InputAlgorithm
    """The input algorithm used to define the custom alarm.

    Should return a boolean value.

    ---

    **XTCE versions:** `1.2`, `1.3`

    """

    # TODO semantic validation to ensure return is bool
    # Not needed for 1.0. Plan is to revisit later and add Pyright as an optional
    # dependency, then use it to do static type checking for the return value of the
    # input algorithm.

    _v1_1_type = None
    _v1_2_type = xtce_1_2.CustomAlarmType
    _v1_3_type = xtce_1_3.CustomAlarmType

    @classmethod
    def _from_v1_2_kwargs(cls, obj: xtce_1_2.CustomAlarmType) -> dict[str, Any]:
        kwargs = super()._from_v1_2_kwargs(obj)
        kwargs["input_algorithm"] = InputAlgorithm._from_v1_2_kwargs(
            obj.input_algorithm
        )
        return kwargs

    @classmethod
    def _from_v1_3_kwargs(cls, obj: xtce_1_3.CustomAlarmType) -> dict[str, Any]:
        kwargs = super()._from_v1_3_kwargs(obj)
        kwargs["input_algorithm"] = InputAlgorithm._from_v1_3_kwargs(
            obj.input_algorithm
        )
        return kwargs

    def _to_v1_2_kwargs(self, policy: DowngradePolicy) -> dict[str, Any]:
        kwargs = super()._to_v1_2_kwargs(policy)
        kwargs["input_algorithm"] = self.input_algorithm._to_v1_2(policy)
        return kwargs

    def _to_v1_3_kwargs(self, policy: DowngradePolicy) -> dict[str, Any]:
        kwargs = super()._to_v1_3_kwargs(policy)
        kwargs["input_algorithm"] = self.input_algorithm._to_v1_3(policy)
        return kwargs


class Alarm(BaseAlarm, ABC):
    """Abstract base class for all alarms."""

    alarm: AlarmConditions | CustomAlarm | None = None
    """The alarm conditions or custom alarm associated with this alarm.

    ---

    **XTCE versions:** `1.1`, `1.2`, `1.3`

    """

    min_violations: int = Field(default=1, ge=1)
    """The minimum number of consecutive violations required to trigger the alarm.

    ---

    **XTCE versions:** `1.1`, `1.2`, `1.3`

    """

    min_conformances: int | None = Field(default=None, ge=1)
    """The minimum number of consecutive instances that do not meet the alarm conditions
    required to leave the alarm state.

    If not set, the default value will match the value of `min_violations`.

    ---

    **XTCE versions:** `1.2`, `1.3`

    """

    disabled: bool = False
    """The initial state of the alarm.

    When True, no alarm will be triggered regardless of the alarm conditions.

    ---

    **XTCE versions:** `1.3`

    """

    _v1_1_type = xtce_1_1.AlarmType
    _v1_2_type = xtce_1_2.AlarmType
    _v1_3_type = xtce_1_3.AlarmType

    @model_validator(mode="after")
    def check_min_conformances(self) -> Self:
        """If `min_conformances` is not set, assign it the value of `min_violations`."""
        if self.min_conformances is None:
            self.min_conformances = self.min_violations
        return self

    @classmethod
    def _from_v1_1_kwargs(cls, obj: xtce_1_1.AlarmType) -> dict[str, Any]:
        kwargs = super()._from_v1_1_kwargs(obj)
        kwargs["alarm"] = (
            AlarmConditions._from_v1_1_kwargs(obj.choice)
            if isinstance(obj.choice, xtce_1_1.AlarmConditionsType)
            else CustomAlarm(input_algorithm=InputAlgorithm._from_v1_1(obj.choice))
            if isinstance(obj.choice, xtce_1_1.InputAlgorithmType)
            else None
        )
        kwargs["min_violations"] = obj.min_violations
        return kwargs

    @classmethod
    def _from_v1_2_kwargs(cls, obj: xtce_1_2.AlarmType) -> dict[str, Any]:
        kwargs = super()._from_v1_2_kwargs(obj)
        kwargs["alarm"] = (
            AlarmConditions._from_v1_2_kwargs(obj.choice)
            if isinstance(obj.choice, xtce_1_2.AlarmConditionsType)
            else CustomAlarm._from_v1_2_kwargs(obj.choice)
            if isinstance(obj.choice, xtce_1_2.CustomAlarmType)
            else None
        )
        kwargs["min_violations"] = obj.min_violations
        kwargs["min_conformances"] = obj.min_conformance
        return kwargs

    @classmethod
    def _from_v1_3_kwargs(cls, obj: xtce_1_3.AlarmType) -> dict[str, Any]:
        kwargs = super()._from_v1_3_kwargs(obj)
        kwargs["alarm"] = (
            AlarmConditions._from_v1_3_kwargs(obj.choice)
            if isinstance(obj.choice, xtce_1_3.AlarmConditionsType)
            else CustomAlarm._from_v1_3_kwargs(obj.choice)
            if isinstance(obj.choice, xtce_1_3.CustomAlarmType)
            else None
        )
        kwargs["min_violations"] = obj.min_violations
        kwargs["min_conformances"] = obj.min_conformance
        kwargs["disabled"] = obj.disabled
        return kwargs

    def _to_v1_1_kwargs(self, policy: DowngradePolicy) -> dict[str, Any]:
        self._enforce_unsupported_field(
            field_name="min_conformances",
            current_value=self.min_conformances,
            empty_value=self.min_violations,
            target_version=XtceVersion.V1_1,
            policy=policy,
        )
        self._enforce_unsupported_field(
            field_name="disabled",
            current_value=self.disabled,
            empty_value=False,
            target_version=XtceVersion.V1_1,
            policy=policy,
        )
        kwargs = super()._to_v1_1_kwargs(policy)
        if isinstance(self.alarm, CustomAlarm):
            self.alarm._to_v1_1_kwargs(policy)
        kwargs["choice"] = (
            self.alarm._to_v1_1(policy)
            if isinstance(self.alarm, AlarmConditions)
            else self.alarm.input_algorithm._to_v1_1(policy)
            if isinstance(self.alarm, CustomAlarm)
            else None
        )
        kwargs["min_violations"] = self.min_violations
        return kwargs

    def _to_v1_2_kwargs(self, policy: DowngradePolicy) -> dict[str, Any]:
        self._enforce_unsupported_field(
            field_name="disabled",
            current_value=self.disabled,
            empty_value=False,
            target_version=XtceVersion.V1_2,
            policy=policy,
        )

        kwargs = super()._to_v1_2_kwargs(policy)
        kwargs["choice"] = (
            self.alarm._to_v1_2(policy) if self.alarm is not None else None
        )
        kwargs["min_violations"] = self.min_violations
        kwargs["min_conformance"] = self.min_conformances
        return kwargs

    def _to_v1_3_kwargs(self, policy: DowngradePolicy) -> dict[str, Any]:
        kwargs = super()._to_v1_3_kwargs(policy)
        kwargs["choice"] = (
            self.alarm._to_v1_3(policy) if self.alarm is not None else None
        )
        kwargs["min_violations"] = self.min_violations
        kwargs["min_conformance"] = self.min_conformances
        kwargs["disabled"] = self.disabled
        return kwargs


class AlarmRanges(BaseAlarm):
    """Define the ranges for different alarm levels.

    All range values are in calibrated engineering units.

    Alarm ranges must be nested by severity: each more severe configured range must be
    contained within the next less severe configured range. This allows for overlap. The
    most severe matching level should be used as the effective alarm level.

    Examples:
        At 25.0, no alarm level applies. At 41.0, the distress level applies. At -1.0,
        the severe level applies:

        >>> from xtce_lib import xtce
        >>> outside_ranges = xtce.AlarmRanges(
        ...     watch_range=xtce.FloatRange(min_inclusive=20.0, max_inclusive=30.0),
        ...     warning_range=xtce.FloatRange(min_inclusive=15.0, max_inclusive=35.0),
        ...     distress_range=xtce.FloatRange(min_inclusive=10.0, max_inclusive=40.0),
        ...     critical_range=xtce.FloatRange(min_inclusive=5.0, max_inclusive=45.0),
        ...     severe_range=xtce.FloatRange(min_inclusive=0.0, max_inclusive=50.0),
        ...     range_form=xtce.RangeForm.OUTSIDE,
        ... )

        At -1.0, no alarm level applies. At 25.0, the severe level applies. At 41.0, the
        warning level applies:

        >>> from xtce_lib import xtce
        >>> inside_ranges = xtce.AlarmRanges(
        ...     watch_range=xtce.FloatRange(min_inclusive=0.0, max_inclusive=50.0),
        ...     warning_range=xtce.FloatRange(min_inclusive=5.0, max_inclusive=45.0),
        ...     distress_range=xtce.FloatRange(min_inclusive=10.0, max_inclusive=40.0),
        ...     critical_range=xtce.FloatRange(min_inclusive=15.0, max_inclusive=35.0),
        ...     severe_range=xtce.FloatRange(min_inclusive=20.0, max_inclusive=30.0),
        ...     range_form=xtce.RangeForm.INSIDE,
        ... )

    """

    watch_range: FloatRange | None = None
    """The lowest concern level range.

    Used to indicate an issue that is worth monitoring.

    ---

    **XTCE versions:** `1.1`, `1.2`, `1.3`

    """

    warning_range: FloatRange | None = None
    """The second lowest concern level range.

    Used to indicate that an issue may be developing.

    ---

    **XTCE versions:** `1.1`, `1.2`, `1.3`

    """

    distress_range: FloatRange | None = None
    """A concern level between warning and critical range.

    Used to indicate an issue that requires attention.

    ---

    **XTCE versions:** `1.1`, `1.2`, `1.3`

    """

    critical_range: FloatRange | None = None
    """The second highest concern level range.

    Used to indicate an issue that requires prompt attention.

    ---

    **XTCE versions:** `1.1`, `1.2`, `1.3`

    """

    severe_range: FloatRange | None = None
    """The highest concern level range.

    Used to indicate an issue that requires immediate attention.

    ---

    **XTCE versions:** `1.1`, `1.2`, `1.3`

    """

    range_form: RangeForm = RangeForm.OUTSIDE
    """The form of the ranges.

    A value of `OUTSIDE` specifies that the most severe range is outside all the other
    ranges:

        -severe -critical -distress -warning -watch
        normal
        +watch +warning +distress +critical +severe

    This means each min, max pair are a range: `(-inf, min)` or `(-inf, min]`, and
    `[max, inf)` or `(max, inf)`. However a value of `INSIDE` "inverts" these bands:

        -normal -watch -warning -distress -critical
        severe
        +critical +distress +warning +watch +normal

    This means each min, max pair form a range of `(min, max)` or `[min, max)` or
    `(min, max]` or `[min, max]`. The most common form used is `OUTSIDE` and it is the
    default (The set notation used defines parenthesis as exclusive and square brackets
    as inclusive).

    ---

    **XTCE versions:** `1.2`, `1.3`

    """

    _v1_1_type = xtce_1_1.AlarmRangesType
    _v1_2_type = xtce_1_2.AlarmRangesType
    _v1_3_type = xtce_1_3.AlarmRangesType

    def _validate_semantics(self, context: SemanticValidationContext) -> None:
        """Validate that alarm ranges are nested in order of severity."""
        super()._validate_semantics(context)

        levels = (
            ("watch", self.watch_range),
            ("warning", self.warning_range),
            ("distress", self.distress_range),
            ("critical", self.critical_range),
            ("severe", self.severe_range),
        )
        configured_ranges = [
            (name, value) for name, value in levels if value is not None
        ]
        invalid_ranges: set[str] = set()

        for name, value in configured_ranges:
            assert value is not None
            if any(
                bound is not None and math.isnan(bound)
                for bound in (
                    value.min_inclusive,
                    value.min_exclusive,
                    value.max_inclusive,
                    value.max_exclusive,
                )
            ):
                invalid_ranges.add(name)
                context.error(f"{name} range contains NaN, which cannot be ordered")
                continue

            min_bound = (
                value.min_inclusive
                if value.min_inclusive is not None
                else value.min_exclusive
            )
            max_bound = (
                value.max_inclusive
                if value.max_inclusive is not None
                else value.max_exclusive
            )
            if (
                self.range_form is RangeForm.INSIDE
                and min_bound is not None
                and min_bound == max_bound
                and not (
                    value.min_inclusive is not None and value.max_inclusive is not None
                )
            ):
                invalid_ranges.add(name)
                context.error(f"{name} range is empty for range_form 'inside'")

        for (less_severe_name, less_severe_range), (
            more_severe_name,
            more_severe_range,
        ) in zip(configured_ranges, configured_ranges[1:]):
            if less_severe_name in invalid_ranges or more_severe_name in invalid_ranges:
                continue
            assert less_severe_range is not None
            assert more_severe_range is not None
            if not _range_is_subset(
                more_severe_range, less_severe_range, self.range_form
            ):
                context.error(
                    f"the more severe '{more_severe_name}' range must be contained in "
                    f"the less severe '{less_severe_name}' range"
                )

    @classmethod
    def _from_v1_1_kwargs(cls, obj: xtce_1_1.AlarmRangesType) -> dict[str, Any]:
        kwargs = super()._from_v1_1_kwargs(obj)
        kwargs["watch_range"] = (
            FloatRange._from_v1_1_kwargs(obj.watch_range)
            if obj.watch_range is not None
            else None
        )
        kwargs["warning_range"] = (
            FloatRange._from_v1_1_kwargs(obj.warning_range)
            if obj.warning_range is not None
            else None
        )
        kwargs["distress_range"] = (
            FloatRange._from_v1_1_kwargs(obj.distress_range)
            if obj.distress_range is not None
            else None
        )
        kwargs["critical_range"] = (
            FloatRange._from_v1_1_kwargs(obj.critical_range)
            if obj.critical_range is not None
            else None
        )
        kwargs["severe_range"] = (
            FloatRange._from_v1_1_kwargs(obj.severe_range)
            if obj.severe_range is not None
            else None
        )
        return kwargs

    @classmethod
    def _from_v1_2_kwargs(cls, obj: xtce_1_2.AlarmRangesType) -> dict[str, Any]:
        kwargs = super()._from_v1_2_kwargs(obj)
        kwargs["watch_range"] = (
            FloatRange._from_v1_2_kwargs(obj.watch_range)
            if obj.watch_range is not None
            else None
        )
        kwargs["warning_range"] = (
            FloatRange._from_v1_2_kwargs(obj.warning_range)
            if obj.warning_range is not None
            else None
        )
        kwargs["distress_range"] = (
            FloatRange._from_v1_2_kwargs(obj.distress_range)
            if obj.distress_range is not None
            else None
        )
        kwargs["critical_range"] = (
            FloatRange._from_v1_2_kwargs(obj.critical_range)
            if obj.critical_range is not None
            else None
        )
        kwargs["severe_range"] = (
            FloatRange._from_v1_2_kwargs(obj.severe_range)
            if obj.severe_range is not None
            else None
        )
        kwargs["range_form"] = RangeForm(obj.range_form.value)
        return kwargs

    @classmethod
    def _from_v1_3_kwargs(cls, obj: xtce_1_3.AlarmRangesType) -> dict[str, Any]:
        kwargs = super()._from_v1_3_kwargs(obj)
        kwargs["watch_range"] = (
            FloatRange._from_v1_3_kwargs(obj.watch_range)
            if obj.watch_range is not None
            else None
        )
        kwargs["warning_range"] = (
            FloatRange._from_v1_3_kwargs(obj.warning_range)
            if obj.warning_range is not None
            else None
        )
        kwargs["distress_range"] = (
            FloatRange._from_v1_3_kwargs(obj.distress_range)
            if obj.distress_range is not None
            else None
        )
        kwargs["critical_range"] = (
            FloatRange._from_v1_3_kwargs(obj.critical_range)
            if obj.critical_range is not None
            else None
        )
        kwargs["severe_range"] = (
            FloatRange._from_v1_3_kwargs(obj.severe_range)
            if obj.severe_range is not None
            else None
        )
        kwargs["range_form"] = RangeForm(obj.range_form.value)
        return kwargs

    def _to_v1_1_kwargs(self, policy: DowngradePolicy) -> dict[str, Any]:
        self._enforce_unsupported_field(
            field_name="range_form",
            current_value=self.range_form,
            empty_value=RangeForm.OUTSIDE,
            target_version=XtceVersion.V1_1,
            policy=policy,
        )

        kwargs = super()._to_v1_1_kwargs(policy)
        kwargs["watch_range"] = (
            self.watch_range._to_v1_1(policy) if self.watch_range is not None else None
        )
        kwargs["warning_range"] = (
            self.warning_range._to_v1_1(policy)
            if self.warning_range is not None
            else None
        )
        kwargs["distress_range"] = (
            self.distress_range._to_v1_1(policy)
            if self.distress_range is not None
            else None
        )
        kwargs["critical_range"] = (
            self.critical_range._to_v1_1(policy)
            if self.critical_range is not None
            else None
        )
        kwargs["severe_range"] = (
            self.severe_range._to_v1_1(policy)
            if self.severe_range is not None
            else None
        )
        return kwargs

    def _to_v1_2_kwargs(self, policy: DowngradePolicy) -> dict[str, Any]:
        kwargs = super()._to_v1_2_kwargs(policy)
        kwargs["watch_range"] = (
            self.watch_range._to_v1_2(policy) if self.watch_range is not None else None
        )
        kwargs["warning_range"] = (
            self.warning_range._to_v1_2(policy)
            if self.warning_range is not None
            else None
        )
        kwargs["distress_range"] = (
            self.distress_range._to_v1_2(policy)
            if self.distress_range is not None
            else None
        )
        kwargs["critical_range"] = (
            self.critical_range._to_v1_2(policy)
            if self.critical_range is not None
            else None
        )
        kwargs["severe_range"] = (
            self.severe_range._to_v1_2(policy)
            if self.severe_range is not None
            else None
        )
        kwargs["range_form"] = xtce_1_2.RangeFormType(self.range_form.value)
        return kwargs

    def _to_v1_3_kwargs(self, policy: DowngradePolicy) -> dict[str, Any]:
        kwargs = super()._to_v1_3_kwargs(policy)
        kwargs["watch_range"] = (
            self.watch_range._to_v1_3(policy) if self.watch_range is not None else None
        )
        kwargs["warning_range"] = (
            self.warning_range._to_v1_3(policy)
            if self.warning_range is not None
            else None
        )
        kwargs["distress_range"] = (
            self.distress_range._to_v1_3(policy)
            if self.distress_range is not None
            else None
        )
        kwargs["critical_range"] = (
            self.critical_range._to_v1_3(policy)
            if self.critical_range is not None
            else None
        )
        kwargs["severe_range"] = (
            self.severe_range._to_v1_3(policy)
            if self.severe_range is not None
            else None
        )
        kwargs["range_form"] = xtce_1_3.RangeFormType(self.range_form.value)
        return kwargs


class ChangeAlarmRanges(AlarmRanges):
    """Define an alarm that is triggered when the parameter value's rate of change is
    either too fast or too slow.

    The change rate may be with respect to time or with respect to samples (see
    `change_type`). The change may also be either relative (percentage change) or
    absolute (see `change_basis`).

    Examples:
        Raise a warning alarm when the temperature changes by more than 2 degrees
        Celsius per sample:

        >>> from xtce_lib import xtce
        >>> temperature_change_ranges = xtce.ChangeAlarmRanges(
        ...     warning_range=xtce.FloatRange(max_inclusive=2.0),  # degC
        ...     range_form=xtce.RangeForm.OUTSIDE,
        ...     change_type=xtce.ChangeSpan.CHANGE_PER_SAMPLE,
        ...     change_basis=xtce.ChangeBasis.ABSOLUTE_CHANGE,
        ...     span_of_interest_samples=1,
        ... )

        Raise a warning alarm when the reaction wheel speed changes by more than 1% per
        second, measured over 10 seconds:

        >>> from xtce_lib import xtce
        >>> wheel_speed_change_ranges = xtce.ChangeAlarmRanges(
        ...     warning_range=xtce.FloatRange(max_inclusive=1.0),  # %
        ...     range_form=xtce.RangeForm.OUTSIDE,
        ...     change_type=xtce.ChangeSpan.CHANGE_PER_SECOND,
        ...     change_basis=xtce.ChangeBasis.PERCENTAGE_CHANGE,
        ...     span_of_interest_seconds=10.0,
        ... )

    """

    change_type: ChangeSpan = ChangeSpan.CHANGE_PER_SECOND
    """The type of change rate.

    The alarm level will be evaluated over the specified span of interest, either in
    samples or in seconds, depending on the `change_type`.

    ---

    **XTCE versions:** `1.1`, `1.2`, `1.3`

    """

    change_basis: ChangeBasis = ChangeBasis.ABSOLUTE_CHANGE
    """The basis of the change.

    This determines whether the change over the span of interest is measured as an
    absolute value or as a percentage change.

    ---

    **XTCE versions:** `1.1`, `1.2`, `1.3`

    """

    span_of_interest_samples: int = Field(default=1, ge=1)
    """The number of samples that the change is measured over.

    ---

    **XTCE versions:** `1.1`, `1.2`, `1.3`

    """

    span_of_interest_seconds: float = Field(default=0.0, ge=0.0)
    """The time duration over which the change is measured.

    ---

    **XTCE versions:** `1.1`, `1.2`, `1.3`

    """

    _v1_1_type = xtce_1_1.NumericAlarmType.ChangeAlarmRanges
    _v1_2_type = xtce_1_2.ChangeAlarmRangesType
    _v1_3_type = xtce_1_3.ChangeAlarmRangesType

    @classmethod
    def _from_v1_1_kwargs(
        cls, obj: xtce_1_1.NumericAlarmType.ChangeAlarmRanges
    ) -> dict[str, Any]:
        kwargs = super()._from_v1_1_kwargs(obj)
        kwargs["change_type"] = ChangeSpan(obj.change_type.value)
        kwargs["change_basis"] = ChangeBasis(obj.change_basis.value)
        kwargs["span_of_interest_samples"] = obj.span_of_interest_in_samples
        kwargs["span_of_interest_seconds"] = obj.span_of_interest_in_seconds
        return kwargs

    @classmethod
    def _from_v1_2_kwargs(cls, obj: xtce_1_2.ChangeAlarmRangesType) -> dict[str, Any]:
        kwargs = super()._from_v1_2_kwargs(obj)
        kwargs["change_type"] = ChangeSpan(obj.change_type.value)
        kwargs["change_basis"] = ChangeBasis(obj.change_basis.value)
        kwargs["span_of_interest_samples"] = obj.span_of_interest_in_samples
        kwargs["span_of_interest_seconds"] = obj.span_of_interest_in_seconds
        return kwargs

    @classmethod
    def _from_v1_3_kwargs(cls, obj: xtce_1_3.ChangeAlarmRangesType) -> dict[str, Any]:
        kwargs = super()._from_v1_3_kwargs(obj)
        kwargs["change_type"] = ChangeSpan(obj.change_type.value)
        kwargs["change_basis"] = ChangeBasis(obj.change_basis.value)
        kwargs["span_of_interest_samples"] = obj.span_of_interest_in_samples
        kwargs["span_of_interest_seconds"] = obj.span_of_interest_in_seconds
        return kwargs

    def _to_v1_1_kwargs(self, policy: DowngradePolicy) -> dict[str, Any]:
        kwargs = super()._to_v1_1_kwargs(policy)
        kwargs["change_type"] = xtce_1_1.ChangeAlarmRangesChangeType(
            self.change_type.value
        )
        kwargs["change_basis"] = xtce_1_1.ChangeAlarmRangesChangeBasis(
            self.change_basis.value
        )
        kwargs["span_of_interest_in_samples"] = self.span_of_interest_samples
        kwargs["span_of_interest_in_seconds"] = self.span_of_interest_seconds
        return kwargs

    def _to_v1_2_kwargs(self, policy: DowngradePolicy) -> dict[str, Any]:
        kwargs = super()._to_v1_2_kwargs(policy)
        kwargs["change_type"] = xtce_1_2.ChangeSpanType(self.change_type.value)
        kwargs["change_basis"] = xtce_1_2.ChangeBasisType(self.change_basis.value)
        kwargs["span_of_interest_in_samples"] = self.span_of_interest_samples
        kwargs["span_of_interest_in_seconds"] = self.span_of_interest_seconds
        return kwargs

    def _to_v1_3_kwargs(self, policy: DowngradePolicy) -> dict[str, Any]:
        kwargs = super()._to_v1_3_kwargs(policy)
        kwargs["change_type"] = xtce_1_3.ChangeSpanType(self.change_type.value)
        kwargs["change_basis"] = xtce_1_3.ChangeBasisType(self.change_basis.value)
        kwargs["span_of_interest_in_samples"] = self.span_of_interest_samples
        kwargs["span_of_interest_in_seconds"] = self.span_of_interest_seconds
        return kwargs


class TimeAlarmRanges(AlarmRanges):
    """Define alarm ranges for time-based alarms.

    Use these ranges in a `TimeAlarm` to monitor a time parameter's value or its rate
    of change. They do not measure elapsed time themselves.

    Examples:
        Raise a warning when a maneuver duration exceeds 60 seconds and a critical
        alarm when it exceeds 120 seconds:

        >>> from xtce_lib import xtce
        >>> duration_alarm = xtce.TimeAlarm(
        ...     static_alarm_ranges=xtce.TimeAlarmRanges(
        ...         warning_range=xtce.FloatRange(max_inclusive=60.0),  # seconds
        ...         critical_range=xtce.FloatRange(max_inclusive=120.0),  # seconds
        ...         time_units=xtce.TimeUnits.SECONDS,
        ...     ),
        ... )

        Raise a warning when a clock time parameter advances slower than 0.9 or faster
        than 1.1 seconds per second:

        >>> from xtce_lib import xtce
        >>> clock_alarm = xtce.TimeAlarm(
        ...     change_per_second_alarm_ranges=xtce.TimeAlarmRanges(
        ...         warning_range=xtce.FloatRange(
        ...             min_inclusive=0.9,  # seconds
        ...             max_inclusive=1.1,  # seconds
        ...         ),
        ...         time_units=xtce.TimeUnits.SECONDS,
        ...     ),
        ... )

    """

    time_units: TimeUnits = TimeUnits.SECONDS
    """The units of time for the time-based alarm ranges.

    ---

    **XTCE versions:** `1.2`, `1.3`

    """

    _v1_1_type = None  # Defined as separate child classes TimeAlarmType
    _v1_2_type = xtce_1_2.TimeAlarmRangesType
    _v1_3_type = xtce_1_3.TimeAlarmRangesType

    @classmethod
    def _from_v1_2_kwargs(cls, obj: xtce_1_2.TimeAlarmRangesType) -> dict[str, Any]:
        kwargs = super()._from_v1_2_kwargs(obj)
        kwargs["time_units"] = TimeUnits._from_v1_2(obj.time_units)
        return kwargs

    @classmethod
    def _from_v1_3_kwargs(cls, obj: xtce_1_3.TimeAlarmRangesType) -> dict[str, Any]:
        kwargs = super()._from_v1_3_kwargs(obj)
        kwargs["time_units"] = TimeUnits._from_v1_3(obj.time_units)
        return kwargs

    def _to_v1_2_kwargs(self, policy: DowngradePolicy) -> dict[str, Any]:
        kwargs = super()._to_v1_2_kwargs(policy)
        kwargs["time_units"] = self.time_units._to_v1_2(policy)
        return kwargs

    def _to_v1_3_kwargs(self, policy: DowngradePolicy) -> dict[str, Any]:
        kwargs = super()._to_v1_3_kwargs(policy)
        kwargs["time_units"] = self.time_units._to_v1_3(policy)
        return kwargs


class AlarmMultiRanges(BaseAlarm):
    """Define any number of alarm ranges.

    Examples:
        Raise a critical alarm in either of two separate wheel speed bands:

        >>> from xtce_lib import xtce
        >>> speed_ranges = xtce.AlarmMultiRanges(
        ...     ranges=[
        ...         xtce.MultiRange(
        ...             min_inclusive=1000.0,
        ...             max_inclusive=1200.0,
        ...             range_form=xtce.RangeForm.INSIDE,
        ...             level=xtce.ConcernLevel.CRITICAL,
        ...         ),
        ...         xtce.MultiRange(
        ...             min_inclusive=2000.0,
        ...             max_inclusive=2200.0,
        ...             range_form=xtce.RangeForm.INSIDE,
        ...             level=xtce.ConcernLevel.CRITICAL,
        ...         ),
        ...     ]
        ... )

        Use overlapping temperature ranges. A value of 42 matches both, so the
        critical level applies:

        >>> from xtce_lib import xtce
        >>> temperature_ranges = xtce.AlarmMultiRanges(
        ...     ranges=[
        ...         xtce.MultiRange(
        ...             min_inclusive=35.0,
        ...             max_inclusive=45.0,
        ...             range_form=xtce.RangeForm.INSIDE,
        ...             level=xtce.ConcernLevel.WARNING,
        ...         ),
        ...         xtce.MultiRange(
        ...             min_inclusive=40.0,
        ...             max_inclusive=50.0,
        ...             range_form=xtce.RangeForm.INSIDE,
        ...             level=xtce.ConcernLevel.CRITICAL,
        ...         ),
        ...     ]
        ... )

    """

    ranges: list[MultiRange] = Field(default_factory=list)
    """List of multiple alarm ranges.

    ---

    **XTCE versions:** `1.2`, `1.3`

    """

    _v1_1_type = None
    _v1_2_type = xtce_1_2.AlarmMultiRangesType
    _v1_3_type = xtce_1_3.AlarmMultiRangesType

    @classmethod
    def _from_v1_2_kwargs(cls, obj: xtce_1_2.AlarmMultiRangesType) -> dict[str, Any]:
        kwargs = super()._from_v1_2_kwargs(obj)
        kwargs["ranges"] = [MultiRange._from_v1_2(r) for r in obj.range]
        return kwargs

    @classmethod
    def _from_v1_3_kwargs(cls, obj: xtce_1_3.AlarmMultiRangesType) -> dict[str, Any]:
        kwargs = super()._from_v1_3_kwargs(obj)
        kwargs["ranges"] = [MultiRange._from_v1_3(r) for r in obj.range]
        return kwargs

    def _to_v1_2_kwargs(self, policy: DowngradePolicy) -> dict[str, Any]:
        kwargs = super()._to_v1_2_kwargs(policy)
        kwargs["range"] = [r._to_v1_2(policy) for r in self.ranges]
        return kwargs

    def _to_v1_3_kwargs(self, policy: DowngradePolicy) -> dict[str, Any]:
        kwargs = super()._to_v1_3_kwargs(policy)
        kwargs["range"] = [r._to_v1_3(policy) for r in self.ranges]
        return kwargs


class StringAlarmLevel(XtceBaseModel):
    """Define a string alarm condition based on a regular expression.

    Examples:
        Match a warning status:

        >>> from xtce_lib import xtce
        >>> warning = xtce.StringAlarmLevel(
        ...     level=xtce.ConcernLevel.WARNING,
        ...     match_pattern="^WARN.*",
        ... )

        Match a critical fault status:

        >>> from xtce_lib import xtce
        >>> critical = xtce.StringAlarmLevel(
        ...     level=xtce.ConcernLevel.CRITICAL,
        ...     match_pattern="^FAULT.*",
        ... )

    """

    level: ConcernLevel
    """The level of concern for this alarm.

    ---

    **XTCE versions:** `1.1`, `1.2`, `1.3`

    """

    match_pattern: str
    """The regular expression pattern to match for this alarm.

    ---

    **XTCE versions:** `1.1`, `1.2`, `1.3`

    """

    _v1_1_type = xtce_1_1.StringAlarmType.StringAlarmList.StringAlarm
    _v1_2_type = xtce_1_2.StringAlarmLevelType
    _v1_3_type = xtce_1_3.StringAlarmLevelType

    @classmethod
    def _from_v1_1_kwargs(
        cls, obj: xtce_1_1.StringAlarmType.StringAlarmList.StringAlarm
    ) -> dict[str, Any]:
        kwargs = super()._from_v1_1_kwargs(obj)
        kwargs["level"] = ConcernLevel(obj.alarm_level.value)
        kwargs["match_pattern"] = obj.match_pattern
        return kwargs

    @classmethod
    def _from_v1_2_kwargs(cls, obj: xtce_1_2.StringAlarmLevelType) -> dict[str, Any]:
        kwargs = super()._from_v1_2_kwargs(obj)
        kwargs["level"] = ConcernLevel(obj.alarm_level.value)
        kwargs["match_pattern"] = obj.match_pattern
        return kwargs

    @classmethod
    def _from_v1_3_kwargs(cls, obj: xtce_1_3.StringAlarmLevelType) -> dict[str, Any]:
        kwargs = super()._from_v1_3_kwargs(obj)
        kwargs["level"] = ConcernLevel(obj.alarm_level.value)
        kwargs["match_pattern"] = obj.match_pattern
        return kwargs

    def _to_v1_1_kwargs(self, policy: DowngradePolicy) -> dict[str, Any]:
        kwargs = super()._to_v1_1_kwargs(policy)
        kwargs["alarm_level"] = xtce_1_1.AlarmLevels(self.level.value)
        kwargs["match_pattern"] = self.match_pattern
        return kwargs

    def _to_v1_2_kwargs(self, policy: DowngradePolicy) -> dict[str, Any]:
        kwargs = super()._to_v1_2_kwargs(policy)
        kwargs["alarm_level"] = xtce_1_2.ConcernLevelsType(self.level.value)
        kwargs["match_pattern"] = self.match_pattern
        return kwargs

    def _to_v1_3_kwargs(self, policy: DowngradePolicy) -> dict[str, Any]:
        kwargs = super()._to_v1_3_kwargs(policy)
        kwargs["alarm_level"] = xtce_1_3.ConcernLevelsType(self.level.value)
        kwargs["match_pattern"] = self.match_pattern
        return kwargs


class EnumerationAlarmLevel(XtceBaseModel):
    """Define an enumeration alarm condition based on a specific enumeration label.

    Examples:
        Map a degraded state to warning:

        >>> from xtce_lib import xtce
        >>> degraded = xtce.EnumerationAlarmLevel(
        ...     level=xtce.ConcernLevel.WARNING,
        ...     enumeration_label="DEGRADED",
        ... )

        Map a failed state to critical:

        >>> from xtce_lib import xtce
        >>> failed = xtce.EnumerationAlarmLevel(
        ...     level=xtce.ConcernLevel.CRITICAL,
        ...     enumeration_label="FAILED",
        ... )

    """

    level: ConcernLevel
    """The level of concern for this alarm.

    ---

    **XTCE versions:** `1.1`, `1.2`, `1.3`

    """

    enumeration_label: str
    """The specific enumeration label that triggers this alarm.

    ---

    **XTCE versions:** `1.1`, `1.2`, `1.3`

    """

    _v1_1_type = xtce_1_1.EnumerationAlarmType.EnumerationAlarmList.EnumerationAlarm
    _v1_2_type = xtce_1_2.EnumerationAlarmLevelType
    _v1_3_type = xtce_1_3.EnumerationAlarmLevelType

    @classmethod
    def _from_v1_1_kwargs(
        cls, obj: xtce_1_1.EnumerationAlarmType.EnumerationAlarmList.EnumerationAlarm
    ) -> dict[str, Any]:
        kwargs = super()._from_v1_1_kwargs(obj)
        kwargs["level"] = ConcernLevel(obj.alarm_level.value)
        kwargs["enumeration_label"] = obj.enumeration_value
        return kwargs

    @classmethod
    def _from_v1_2_kwargs(
        cls, obj: xtce_1_2.EnumerationAlarmLevelType
    ) -> dict[str, Any]:
        kwargs = super()._from_v1_2_kwargs(obj)
        kwargs["level"] = ConcernLevel(obj.alarm_level.value)
        kwargs["enumeration_label"] = obj.enumeration_label
        return kwargs

    @classmethod
    def _from_v1_3_kwargs(
        cls, obj: xtce_1_3.EnumerationAlarmLevelType
    ) -> dict[str, Any]:
        kwargs = super()._from_v1_3_kwargs(obj)
        kwargs["level"] = ConcernLevel(obj.alarm_level.value)
        kwargs["enumeration_label"] = obj.enumeration_label
        return kwargs

    def _to_v1_1_kwargs(self, policy: DowngradePolicy) -> dict[str, Any]:
        kwargs = super()._to_v1_1_kwargs(policy)
        kwargs["alarm_level"] = xtce_1_1.AlarmLevels(self.level.value)
        kwargs["enumeration_value"] = self.enumeration_label
        return kwargs

    def _to_v1_2_kwargs(self, policy: DowngradePolicy) -> dict[str, Any]:
        kwargs = super()._to_v1_2_kwargs(policy)
        kwargs["alarm_level"] = xtce_1_2.ConcernLevelsType(self.level.value)
        kwargs["enumeration_label"] = self.enumeration_label
        return kwargs

    def _to_v1_3_kwargs(self, policy: DowngradePolicy) -> dict[str, Any]:
        kwargs = super()._to_v1_3_kwargs(policy)
        kwargs["alarm_level"] = xtce_1_3.ConcernLevelsType(self.level.value)
        kwargs["enumeration_label"] = self.enumeration_label
        return kwargs


class NumericAlarm(Alarm):
    """Define an alarm for numeric data types.

    Examples:
        Monitor static temperature limits:

        >>> from xtce_lib import xtce
        >>> temperature_alarm = xtce.NumericAlarm(
        ...     static_alarm_ranges=xtce.AlarmRanges(
        ...         warning_range=xtce.FloatRange(max_inclusive=40.0),
        ...         critical_range=xtce.FloatRange(max_inclusive=50.0),
        ...     ),
        ...     min_violations=2,
        ... )

        Monitor temperature change per sample:

        >>> from xtce_lib import xtce
        >>> change_alarm = xtce.NumericAlarm(
        ...     change_alarm_ranges=xtce.ChangeAlarmRanges(
        ...         warning_range=xtce.FloatRange(max_inclusive=2.0),
        ...         change_type=xtce.ChangeSpan.CHANGE_PER_SAMPLE,
        ...         span_of_interest_samples=1,
        ...     )
        ... )

        Monitor a prohibited speed band:

        >>> from xtce_lib import xtce
        >>> band_alarm = xtce.NumericAlarm(
        ...     alarm_multi_ranges=xtce.AlarmMultiRanges(
        ...         ranges=[
        ...             xtce.MultiRange(
        ...                 min_inclusive=1000.0,
        ...                 max_inclusive=1200.0,
        ...                 range_form=xtce.RangeForm.INSIDE,
        ...                 level=xtce.ConcernLevel.WARNING,
        ...             ),
        ...         ]
        ...     )
        ... )

    """

    static_alarm_ranges: AlarmRanges | None = None
    """Ranges where the alarm is triggered when the parameter value passes some
    threshold value.
    """

    change_alarm_ranges: ChangeAlarmRanges | None = None
    """Ranges where the alarm is triggered when the parameter value changes by a rate or
    quantity from a reference.
    """

    alarm_multi_ranges: AlarmMultiRanges | None = None
    """Similar to `static_alarm_ranges`, but more lenient."""

    _v1_1_type = xtce_1_1.NumericAlarmType
    _v1_2_type = xtce_1_2.NumericAlarmType
    _v1_3_type = xtce_1_3.NumericAlarmType

    @classmethod
    def _from_v1_1_kwargs(cls, obj: xtce_1_1.NumericAlarmType) -> dict[str, Any]:
        kwargs = super()._from_v1_1_kwargs(obj)
        kwargs["static_alarm_ranges"] = (
            AlarmRanges._from_v1_1_kwargs(obj.static_alarm_ranges)
            if obj.static_alarm_ranges is not None
            else None
        )
        kwargs["change_alarm_ranges"] = (
            ChangeAlarmRanges._from_v1_1_kwargs(obj.change_alarm_ranges)
            if obj.change_alarm_ranges is not None
            else None
        )
        return kwargs

    @classmethod
    def _from_v1_2_kwargs(cls, obj: xtce_1_2.NumericAlarmType) -> dict[str, Any]:
        kwargs = super()._from_v1_2_kwargs(obj)
        kwargs["static_alarm_ranges"] = (
            AlarmRanges._from_v1_2_kwargs(obj.static_alarm_ranges)
            if obj.static_alarm_ranges is not None
            else None
        )
        kwargs["change_alarm_ranges"] = (
            ChangeAlarmRanges._from_v1_2_kwargs(obj.change_alarm_ranges)
            if obj.change_alarm_ranges is not None
            else None
        )
        kwargs["alarm_multi_ranges"] = (
            AlarmMultiRanges._from_v1_2_kwargs(obj.alarm_multi_ranges)
            if obj.alarm_multi_ranges is not None
            else None
        )
        return kwargs

    @classmethod
    def _from_v1_3_kwargs(cls, obj: xtce_1_3.NumericAlarmType) -> dict[str, Any]:
        kwargs = super()._from_v1_3_kwargs(obj)
        kwargs["static_alarm_ranges"] = (
            AlarmRanges._from_v1_3_kwargs(obj.static_alarm_ranges)
            if obj.static_alarm_ranges is not None
            else None
        )
        kwargs["change_alarm_ranges"] = (
            ChangeAlarmRanges._from_v1_3_kwargs(obj.change_alarm_ranges)
            if obj.change_alarm_ranges is not None
            else None
        )
        kwargs["alarm_multi_ranges"] = (
            AlarmMultiRanges._from_v1_3_kwargs(obj.alarm_multi_ranges)
            if obj.alarm_multi_ranges is not None
            else None
        )
        return kwargs

    def _to_v1_1_kwargs(self, policy: DowngradePolicy) -> dict[str, Any]:
        self._enforce_unsupported_field(
            field_name="alarm_multi_ranges",
            current_value=self.alarm_multi_ranges,
            empty_value=None,
            target_version=XtceVersion.V1_1,
            policy=policy,
        )

        kwargs = super()._to_v1_1_kwargs(policy)
        kwargs["static_alarm_ranges"] = (
            self.static_alarm_ranges._to_v1_1(policy)
            if self.static_alarm_ranges is not None
            else None
        )
        kwargs["change_alarm_ranges"] = (
            self.change_alarm_ranges._to_v1_1(policy)
            if self.change_alarm_ranges is not None
            else None
        )
        return kwargs

    def _to_v1_2_kwargs(self, policy: DowngradePolicy) -> dict[str, Any]:
        kwargs = super()._to_v1_2_kwargs(policy)
        kwargs["static_alarm_ranges"] = (
            self.static_alarm_ranges._to_v1_2(policy)
            if self.static_alarm_ranges is not None
            else None
        )
        kwargs["change_alarm_ranges"] = (
            self.change_alarm_ranges._to_v1_2(policy)
            if self.change_alarm_ranges is not None
            else None
        )
        kwargs["alarm_multi_ranges"] = (
            self.alarm_multi_ranges._to_v1_2(policy)
            if self.alarm_multi_ranges is not None
            else None
        )
        return kwargs

    def _to_v1_3_kwargs(self, policy: DowngradePolicy) -> dict[str, Any]:
        kwargs = super()._to_v1_3_kwargs(policy)
        kwargs["static_alarm_ranges"] = (
            self.static_alarm_ranges._to_v1_3(policy)
            if self.static_alarm_ranges is not None
            else None
        )
        kwargs["change_alarm_ranges"] = (
            self.change_alarm_ranges._to_v1_3(policy)
            if self.change_alarm_ranges is not None
            else None
        )
        kwargs["alarm_multi_ranges"] = (
            self.alarm_multi_ranges._to_v1_3(policy)
            if self.alarm_multi_ranges is not None
            else None
        )
        return kwargs


class StringAlarm(Alarm):
    """Define an alarm for string data types.

    Examples:
        Map status patterns to alarm levels:

        >>> from xtce_lib import xtce
        >>> status_alarm = xtce.StringAlarm(
        ...     alarms=[
        ...         xtce.StringAlarmLevel(
        ...             level=xtce.ConcernLevel.CRITICAL,
        ...             match_pattern="^FAULT.*",
        ...         ),
        ...         xtce.StringAlarmLevel(
        ...             level=xtce.ConcernLevel.WARNING,
        ...             match_pattern="^WARN.*",
        ...         ),
        ...     ]
        ... )

        Treat unrecognized status strings as warnings:

        >>> from xtce_lib import xtce
        >>> unknown_status_alarm = xtce.StringAlarm(
        ...     alarms=[
        ...         xtce.StringAlarmLevel(
        ...             level=xtce.ConcernLevel.NORMAL,
        ...             match_pattern="^OK$",
        ...         )
        ...     ],
        ...     default_level=xtce.ConcernLevel.WARNING,
        ... )

    """

    alarms: list[StringAlarmLevel] = Field(default_factory=list)
    """List of alarm levels for the alarm.

    Alarms are processed in the order they appear in the list.

    """

    default_level: ConcernLevel = ConcernLevel.NORMAL
    """Default alarm level for the alarm."""

    _v1_1_type = xtce_1_1.StringAlarmType
    _v1_2_type = xtce_1_2.StringAlarmType
    _v1_3_type = xtce_1_3.StringAlarmType

    @classmethod
    def _from_v1_1_kwargs(cls, obj: xtce_1_1.StringAlarmType) -> dict[str, Any]:
        kwargs = super()._from_v1_1_kwargs(obj)
        kwargs["alarms"] = [
            StringAlarmLevel._from_v1_1(a) for a in obj.string_alarm_list.string_alarm
        ]
        kwargs["default_level"] = ConcernLevel(obj.default_alarm_level.value)
        return kwargs

    @classmethod
    def _from_v1_2_kwargs(cls, obj: xtce_1_2.StringAlarmType) -> dict[str, Any]:
        kwargs = super()._from_v1_2_kwargs(obj)
        kwargs["alarms"] = (
            [StringAlarmLevel._from_v1_2(a) for a in obj.string_alarm_list.string_alarm]
            if obj.string_alarm_list is not None
            else []
        )
        kwargs["default_level"] = ConcernLevel(obj.default_alarm_level.value)
        return kwargs

    @classmethod
    def _from_v1_3_kwargs(cls, obj: xtce_1_3.StringAlarmType) -> dict[str, Any]:
        kwargs = super()._from_v1_3_kwargs(obj)
        kwargs["alarms"] = (
            [StringAlarmLevel._from_v1_3(a) for a in obj.string_alarm_list.string_alarm]
            if obj.string_alarm_list is not None
            else []
        )
        kwargs["default_level"] = ConcernLevel(obj.default_alarm_level.value)
        return kwargs

    def _to_v1_1_kwargs(self, policy: DowngradePolicy) -> dict[str, Any]:
        kwargs = super()._to_v1_1_kwargs(policy)
        kwargs["string_alarm_list"] = self._build_set(
            items=self.alarms,
            set_class=xtce_1_1.StringAlarmType.StringAlarmList,
            kwarg_name="string_alarm",
            converter=lambda a: a._to_v1_1(policy),
        )
        kwargs["default_alarm_level"] = xtce_1_1.AlarmLevels(self.default_level.value)
        return kwargs

    def _to_v1_2_kwargs(self, policy: DowngradePolicy) -> dict[str, Any]:
        kwargs = super()._to_v1_2_kwargs(policy)
        kwargs["string_alarm_list"] = self._build_set(
            items=self.alarms,
            set_class=xtce_1_2.StringAlarmListType,
            kwarg_name="string_alarm",
            converter=lambda a: a._to_v1_2(policy),
        )
        kwargs["default_alarm_level"] = xtce_1_2.ConcernLevelsType(
            self.default_level.value
        )
        return kwargs

    def _to_v1_3_kwargs(self, policy: DowngradePolicy) -> dict[str, Any]:
        kwargs = super()._to_v1_3_kwargs(policy)
        kwargs["string_alarm_list"] = self._build_set(
            items=self.alarms,
            set_class=xtce_1_3.StringAlarmListType,
            kwarg_name="string_alarm",
            converter=lambda a: a._to_v1_3(policy),
        )
        kwargs["default_alarm_level"] = xtce_1_3.ConcernLevelsType(
            self.default_level.value
        )
        return kwargs


class BinaryAlarm(Alarm):
    """Define an alarm for binary data types.

    Examples:
        Raise a warning when a binary status matches a fault value:

        >>> from xtce_lib import XtcePath, xtce
        >>> status_alarm = xtce.BinaryAlarm(
        ...     alarm=xtce.AlarmConditions(
        ...         warning_alarm=xtce.MatchCriteria(
        ...             criteria=xtce.Comparison(
        ...                 # This is a reference to an xtce.BinaryParameter
        ...                 ref=XtcePath("BinaryStatus"),
        ...                 value=bytes.fromhex("0a"),
        ...             )
        ...         )
        ...     )
        ... )

        Require two consecutive critical conditions for the same parameter:

        >>> from xtce_lib import XtcePath, xtce
        >>> persistent_alarm = xtce.BinaryAlarm(
        ...     alarm=xtce.AlarmConditions(
        ...         critical_alarm=xtce.MatchCriteria(
        ...             criteria=xtce.Comparison(
        ...                 # This is a reference to an xtce.BinaryParameter
        ...                 ref=XtcePath("BinaryStatus"),
        ...                 value=bytes.fromhex("ff"),
        ...             )
        ...         )
        ...     ),
        ...     min_violations=2,
        ... )

    """

    _v1_1_type = xtce_1_1.BinaryAlarmConditionType
    _v1_2_type = xtce_1_2.BinaryAlarmType
    _v1_3_type = xtce_1_3.BinaryAlarmType

    @classmethod
    def _from_v1_1_kwargs(
        cls, obj: xtce_1_1.BinaryAlarmConditionType | xtce_1_1.AlarmType
    ) -> dict[str, Any]:
        return super()._from_v1_1_kwargs(obj)

    @classmethod
    def _from_v1_2_kwargs(cls, obj: xtce_1_2.BinaryAlarmType) -> dict[str, Any]:
        return super()._from_v1_2_kwargs(obj)

    @classmethod
    def _from_v1_3_kwargs(cls, obj: xtce_1_3.BinaryAlarmType) -> dict[str, Any]:
        return super()._from_v1_3_kwargs(obj)

    def _to_v1_1_kwargs(self, policy: DowngradePolicy) -> dict[str, Any]:
        return super()._to_v1_1_kwargs(policy)

    def _to_v1_2_kwargs(self, policy: DowngradePolicy) -> dict[str, Any]:
        return super()._to_v1_2_kwargs(policy)

    def _to_v1_3_kwargs(self, policy: DowngradePolicy) -> dict[str, Any]:
        return super()._to_v1_3_kwargs(policy)


class BooleanAlarm(Alarm):
    """Define an alarm for boolean data types.

    Examples:
        Raise a warning when a fault flag is true:

        >>> from xtce_lib import XtcePath, xtce
        >>> fault_alarm = xtce.BooleanAlarm(
        ...     alarm=xtce.AlarmConditions(
        ...         warning_alarm=xtce.MatchCriteria(
        ...             criteria=xtce.Comparison(
        ...                 ref=XtcePath("FaultFlag"),
        ...                 value=True,
        ...             )
        ...         )
        ...     )
        ... )

        Raise a critical alarm when a ready flag is false:

        >>> from xtce_lib import XtcePath, xtce
        >>> ready_alarm = xtce.BooleanAlarm(
        ...     alarm=xtce.AlarmConditions(
        ...         critical_alarm=xtce.MatchCriteria(
        ...             criteria=xtce.Comparison(
        ...                 ref=XtcePath("ReadyFlag"),
        ...                 value=False,
        ...             )
        ...         )
        ...     )
        ... )

    """

    _v1_1_type = xtce_1_1.BooleanAlarmType
    _v1_2_type = xtce_1_2.BooleanAlarmType
    _v1_3_type = xtce_1_3.BooleanAlarmType

    @classmethod
    def _from_v1_1_kwargs(cls, obj: xtce_1_1.BooleanAlarmType) -> dict[str, Any]:
        return super()._from_v1_1_kwargs(obj)

    @classmethod
    def _from_v1_2_kwargs(cls, obj: xtce_1_2.BooleanAlarmType) -> dict[str, Any]:
        return super()._from_v1_2_kwargs(obj)

    @classmethod
    def _from_v1_3_kwargs(cls, obj: xtce_1_3.BooleanAlarmType) -> dict[str, Any]:
        return super()._from_v1_3_kwargs(obj)

    def _to_v1_1_kwargs(self, policy: DowngradePolicy) -> dict[str, Any]:
        return super()._to_v1_1_kwargs(policy)

    def _to_v1_2_kwargs(self, policy: DowngradePolicy) -> dict[str, Any]:
        return super()._to_v1_2_kwargs(policy)

    def _to_v1_3_kwargs(self, policy: DowngradePolicy) -> dict[str, Any]:
        return super()._to_v1_3_kwargs(policy)


class EnumerationAlarm(Alarm):
    """Define an alarm for enumeration data types.

    Examples:
        Map device states to alarm levels:

        >>> from xtce_lib import xtce
        >>> state_alarm = xtce.EnumerationAlarm(
        ...     alarms=[
        ...         xtce.EnumerationAlarmLevel(
        ...             level=xtce.ConcernLevel.WARNING,
        ...             enumeration_label="DEGRADED",
        ...         ),
        ...         xtce.EnumerationAlarmLevel(
        ...             level=xtce.ConcernLevel.CRITICAL,
        ...             enumeration_label="FAILED",
        ...         ),
        ...     ]
        ... )

        Treat unlisted states as warnings:

        >>> from xtce_lib import xtce
        >>> unknown_state_alarm = xtce.EnumerationAlarm(
        ...     alarms=[
        ...         xtce.EnumerationAlarmLevel(
        ...             level=xtce.ConcernLevel.NORMAL,
        ...             enumeration_label="READY",
        ...         )
        ...     ],
        ...     default_alarm_level=xtce.ConcernLevel.WARNING,
        ... )

    """

    alarms: list[EnumerationAlarmLevel] = Field(default_factory=list)
    """List of alarm levels for the alarm.

    Alarms are processed in the order they appear in the list.

    """

    default_alarm_level: ConcernLevel = ConcernLevel.NORMAL
    """The default alarm level for the alarm."""

    _v1_1_type = xtce_1_1.EnumerationAlarmType
    _v1_2_type = xtce_1_2.EnumerationAlarmType
    _v1_3_type = xtce_1_3.EnumerationAlarmType

    @classmethod
    def _from_v1_1_kwargs(cls, obj: xtce_1_1.EnumerationAlarmType) -> dict[str, Any]:
        kwargs = super()._from_v1_1_kwargs(obj)
        kwargs["alarms"] = [
            EnumerationAlarmLevel._from_v1_1(alarm)
            for alarm in obj.enumeration_alarm_list.enumeration_alarm
        ]
        kwargs["default_alarm_level"] = ConcernLevel(obj.default_alarm_level.value)
        return kwargs

    @classmethod
    def _from_v1_2_kwargs(cls, obj: xtce_1_2.EnumerationAlarmType) -> dict[str, Any]:
        kwargs = super()._from_v1_2_kwargs(obj)
        kwargs["alarms"] = (
            [
                EnumerationAlarmLevel._from_v1_2(alarm)
                for alarm in obj.enumeration_alarm_list.enumeration_alarm
            ]
            if obj.enumeration_alarm_list is not None
            else []
        )
        kwargs["default_alarm_level"] = ConcernLevel(obj.default_alarm_level.value)
        return kwargs

    @classmethod
    def _from_v1_3_kwargs(cls, obj: xtce_1_3.EnumerationAlarmType) -> dict[str, Any]:
        kwargs = super()._from_v1_3_kwargs(obj)
        kwargs["alarms"] = (
            [
                EnumerationAlarmLevel._from_v1_3(alarm)
                for alarm in obj.enumeration_alarm_list.enumeration_alarm
            ]
            if obj.enumeration_alarm_list is not None
            else []
        )
        kwargs["default_alarm_level"] = ConcernLevel(obj.default_alarm_level.value)
        return kwargs

    def _to_v1_1_kwargs(self, policy: DowngradePolicy) -> dict[str, Any]:
        kwargs = super()._to_v1_1_kwargs(policy)
        kwargs["enumeration_alarm_list"] = self._build_set(
            items=self.alarms,
            set_class=xtce_1_1.EnumerationAlarmType.EnumerationAlarmList,
            kwarg_name="enumeration_alarm",
            converter=lambda alarm: alarm._to_v1_1(policy),
        )
        kwargs["default_alarm_level"] = xtce_1_1.AlarmLevels(
            self.default_alarm_level.value
        )
        return kwargs

    def _to_v1_2_kwargs(self, policy: DowngradePolicy) -> dict[str, Any]:
        kwargs = super()._to_v1_2_kwargs(policy)
        kwargs["enumeration_alarm_list"] = self._build_set(
            items=self.alarms,
            set_class=xtce_1_2.EnumerationAlarmListType,
            kwarg_name="enumeration_alarm",
            converter=lambda alarm: alarm._to_v1_2(policy),
        )
        kwargs["default_alarm_level"] = xtce_1_2.ConcernLevelsType(
            self.default_alarm_level.value
        )
        return kwargs

    def _to_v1_3_kwargs(self, policy: DowngradePolicy) -> dict[str, Any]:
        kwargs = super()._to_v1_3_kwargs(policy)
        kwargs["enumeration_alarm_list"] = self._build_set(
            items=self.alarms,
            set_class=xtce_1_3.EnumerationAlarmListType,
            kwarg_name="enumeration_alarm",
            converter=lambda alarm: alarm._to_v1_3(policy),
        )
        kwargs["default_alarm_level"] = xtce_1_3.ConcernLevelsType(
            self.default_alarm_level.value
        )
        return kwargs


class TimeAlarm(Alarm):
    """Define an alarm for time data types.

    Examples:
        Monitor a duration:

        >>> from xtce_lib import xtce
        >>> duration_alarm = xtce.TimeAlarm(
        ...     static_alarm_ranges=xtce.TimeAlarmRanges(
        ...         warning_range=xtce.FloatRange(max_inclusive=60.0),
        ...         time_units=xtce.TimeUnits.SECONDS,
        ...     )
        ... )

        Monitor the rate of a clock:

        >>> from xtce_lib import xtce
        >>> clock_alarm = xtce.TimeAlarm(
        ...     change_per_second_alarm_ranges=xtce.TimeAlarmRanges(
        ...         warning_range=xtce.FloatRange(
        ...             min_inclusive=0.9,
        ...             max_inclusive=1.1,
        ...         ),
        ...         time_units=xtce.TimeUnits.SECONDS,
        ...     )
        ... )

    """

    static_alarm_ranges: TimeAlarmRanges | None = None
    """Used to trigger alarms when the parameter value passes some threshold."""

    change_per_second_alarm_ranges: TimeAlarmRanges | None = None
    """Used to trigger alarms when the rate of change of the parameter value passes some
    threshold.
    """

    _v1_1_type = xtce_1_1.TimeAlarmType
    _v1_2_type = xtce_1_2.TimeAlarmType
    _v1_3_type = xtce_1_3.TimeAlarmType

    @classmethod
    def _from_v1_1_kwargs(cls, obj: xtce_1_1.TimeAlarmType) -> dict[str, Any]:
        # XTCE 1.1 doesn't have a TimeAlarmRangesType. StaticAlarmRanges and
        # ChangePerSecondAlarmRanges are children of TimeAlarmType, but only inherit
        # from AlarmRangesType, so time_units has to be set manually
        static_alarm_ranges = (
            TimeAlarmRanges(
                **TimeAlarmRanges._from_v1_1_kwargs(obj.static_alarm_ranges)
            )
            if obj.static_alarm_ranges is not None
            else None
        )
        if static_alarm_ranges is not None and obj.static_alarm_ranges is not None:
            static_alarm_ranges.time_units = TimeUnits._from_v1_1(
                obj.static_alarm_ranges.time_units
            )
        change_per_second_alarm_ranges = (
            TimeAlarmRanges(
                **TimeAlarmRanges._from_v1_1_kwargs(obj.change_per_second_alarm_ranges)
            )
            if obj.change_per_second_alarm_ranges is not None
            else None
        )
        if (
            change_per_second_alarm_ranges is not None
            and obj.change_per_second_alarm_ranges is not None
        ):
            change_per_second_alarm_ranges.time_units = TimeUnits._from_v1_1(
                obj.change_per_second_alarm_ranges.time_units
            )

        kwargs = super()._from_v1_1_kwargs(obj)
        kwargs["static_alarm_ranges"] = static_alarm_ranges
        kwargs["change_per_second_alarm_ranges"] = change_per_second_alarm_ranges
        return kwargs

    @classmethod
    def _from_v1_2_kwargs(cls, obj: xtce_1_2.TimeAlarmType) -> dict[str, Any]:
        kwargs = super()._from_v1_2_kwargs(obj)
        kwargs["static_alarm_ranges"] = (
            TimeAlarmRanges._from_v1_2_kwargs(obj.static_alarm_ranges)
            if obj.static_alarm_ranges is not None
            else None
        )
        kwargs["change_per_second_alarm_ranges"] = (
            TimeAlarmRanges._from_v1_2_kwargs(obj.change_per_second_alarm_ranges)
            if obj.change_per_second_alarm_ranges is not None
            else None
        )
        return kwargs

    @classmethod
    def _from_v1_3_kwargs(cls, obj: xtce_1_3.TimeAlarmType) -> dict[str, Any]:
        kwargs = super()._from_v1_3_kwargs(obj)
        kwargs["static_alarm_ranges"] = (
            TimeAlarmRanges._from_v1_3_kwargs(obj.static_alarm_ranges)
            if obj.static_alarm_ranges is not None
            else None
        )
        kwargs["change_per_second_alarm_ranges"] = (
            TimeAlarmRanges._from_v1_3_kwargs(obj.change_per_second_alarm_ranges)
            if obj.change_per_second_alarm_ranges is not None
            else None
        )
        return kwargs

    def _to_v1_1_kwargs(self, policy: DowngradePolicy) -> dict[str, Any]:
        # XTCE 1.1 doesn't have a TimeAlarmRangesType. StaticAlarmRanges and
        # ChangePerSecondAlarmRanges are children of TimeAlarmType, so they need to be
        # instantiated manually
        static_alarm_ranges = (
            xtce_1_1.TimeAlarmType.StaticAlarmRanges(
                **self.static_alarm_ranges._to_v1_1_kwargs(policy),
                time_units=self.static_alarm_ranges.time_units._to_v1_1(policy),
            )
            if self.static_alarm_ranges is not None
            else None
        )
        change_per_second_alarm_ranges = (
            xtce_1_1.TimeAlarmType.ChangePerSecondAlarmRanges(
                **self.change_per_second_alarm_ranges._to_v1_1_kwargs(policy),
                time_units=self.change_per_second_alarm_ranges.time_units._to_v1_1(
                    policy
                ),
            )
            if self.change_per_second_alarm_ranges is not None
            else None
        )
        kwargs = super()._to_v1_1_kwargs(policy)
        kwargs["static_alarm_ranges"] = static_alarm_ranges
        kwargs["change_per_second_alarm_ranges"] = change_per_second_alarm_ranges
        return kwargs

    def _to_v1_2_kwargs(self, policy: DowngradePolicy) -> dict[str, Any]:
        kwargs = super()._to_v1_2_kwargs(policy)
        kwargs["static_alarm_ranges"] = (
            self.static_alarm_ranges._to_v1_2(policy)
            if self.static_alarm_ranges is not None
            else None
        )
        kwargs["change_per_second_alarm_ranges"] = (
            self.change_per_second_alarm_ranges._to_v1_2(policy)
            if self.change_per_second_alarm_ranges is not None
            else None
        )
        return kwargs

    def _to_v1_3_kwargs(self, policy: DowngradePolicy) -> dict[str, Any]:
        kwargs = super()._to_v1_3_kwargs(policy)
        kwargs["static_alarm_ranges"] = (
            self.static_alarm_ranges._to_v1_3(policy)
            if self.static_alarm_ranges is not None
            else None
        )
        kwargs["change_per_second_alarm_ranges"] = (
            self.change_per_second_alarm_ranges._to_v1_3(policy)
            if self.change_per_second_alarm_ranges is not None
            else None
        )
        return kwargs


class NumericContextAlarm(NumericAlarm):
    """Define a numeric alarm that is only activated under certain context conditions.

    Examples:
        Use different temperature limits in operating and standby modes:

        >>> from xtce_lib import XtcePath, xtce
        >>> operating_alarm = xtce.NumericContextAlarm(
        ...     context_match=xtce.ContextMatch(
        ...         criteria=xtce.Comparison(
        ...             ref=XtcePath("Mode"),
        ...             value="OPERATING",
        ...         )
        ...     ),
        ...     static_alarm_ranges=xtce.AlarmRanges(
        ...         warning_range=xtce.FloatRange(max_inclusive=50.0)
        ...     ),
        ... )
        >>> standby_alarm = xtce.NumericContextAlarm(
        ...     context_match=xtce.ContextMatch(
        ...         criteria=xtce.Comparison(
        ...             ref=XtcePath("Mode"),
        ...             value="STANDBY",
        ...         )
        ...     ),
        ...     static_alarm_ranges=xtce.AlarmRanges(
        ...         warning_range=xtce.FloatRange(max_inclusive=30.0)
        ...     ),
        ... )

    """

    context_match: ContextMatch
    """The match condition that determines when this alarm is active."""

    _v1_1_type = xtce_1_1.NumericContextAlarmType
    _v1_2_type = xtce_1_2.NumericContextAlarmType
    _v1_3_type = xtce_1_3.NumericContextAlarmType

    @classmethod
    def _from_v1_1_kwargs(cls, obj: xtce_1_1.NumericContextAlarmType) -> dict[str, Any]:
        kwargs = super()._from_v1_1_kwargs(obj)
        kwargs["context_match"] = ContextMatch._from_v1_1_kwargs(obj.context_match)
        return kwargs

    @classmethod
    def _from_v1_2_kwargs(cls, obj: xtce_1_2.NumericContextAlarmType) -> dict[str, Any]:
        kwargs = super()._from_v1_2_kwargs(obj)
        kwargs["context_match"] = ContextMatch._from_v1_2_kwargs(obj.context_match)
        return kwargs

    @classmethod
    def _from_v1_3_kwargs(cls, obj: xtce_1_3.NumericContextAlarmType) -> dict[str, Any]:
        kwargs = super()._from_v1_3_kwargs(obj)
        kwargs["context_match"] = ContextMatch._from_v1_3_kwargs(obj.context_match)
        return kwargs

    def _to_v1_1_kwargs(self, policy: DowngradePolicy) -> dict[str, Any]:
        kwargs = super()._to_v1_1_kwargs(policy)
        kwargs["context_match"] = self.context_match._to_v1_1(policy)
        return kwargs

    def _to_v1_2_kwargs(self, policy: DowngradePolicy) -> dict[str, Any]:
        kwargs = super()._to_v1_2_kwargs(policy)
        kwargs["context_match"] = self.context_match._to_v1_2(policy)
        return kwargs

    def _to_v1_3_kwargs(self, policy: DowngradePolicy) -> dict[str, Any]:
        kwargs = super()._to_v1_3_kwargs(policy)
        kwargs["context_match"] = self.context_match._to_v1_3(policy)
        return kwargs


class StringContextAlarm(StringAlarm):
    """Define a string alarm that is only activated under certain context conditions.

    Examples:
        Apply different status patterns in operating and standby modes:

        >>> from xtce_lib import XtcePath, xtce
        >>> operating = xtce.ContextMatch(
        ...     criteria=xtce.Comparison(
        ...         ref=XtcePath("Mode"),
        ...         value="OPERATING",
        ...     )
        ... )
        >>> standby = xtce.ContextMatch(
        ...     criteria=xtce.Comparison(
        ...         ref=XtcePath("Mode"),
        ...         value="STANDBY",
        ...     )
        ... )
        >>> operating_alarm = xtce.StringContextAlarm(
        ...     context_match=operating,
        ...     alarms=[
        ...         xtce.StringAlarmLevel(
        ...             level=xtce.ConcernLevel.CRITICAL,
        ...             match_pattern="^FAULT.*",
        ...         )
        ...     ],
        ... )
        >>> standby_alarm = xtce.StringContextAlarm(
        ...     context_match=standby,
        ...     alarms=[
        ...         xtce.StringAlarmLevel(
        ...             level=xtce.ConcernLevel.WARNING,
        ...             match_pattern="^WARN.*",
        ...         )
        ...     ],
        ... )

    """

    context_match: ContextMatch
    """The match condition that determines when this alarm is active."""

    _v1_1_type = (
        xtce_1_1.ParameterTypeSetType.StringParameterType.ContextAlarmList.ContextAlarm
    )
    _v1_2_type = xtce_1_2.StringContextAlarmType
    _v1_3_type = xtce_1_3.StringContextAlarmType

    @classmethod
    def _from_v1_1_kwargs(
        cls,
        obj: xtce_1_1.ParameterTypeSetType.StringParameterType.ContextAlarmList.ContextAlarm,
    ) -> dict[str, Any]:
        kwargs = super()._from_v1_1_kwargs(obj)
        kwargs["context_match"] = ContextMatch._from_v1_1(obj.context_match)
        return kwargs

    @classmethod
    def _from_v1_2_kwargs(cls, obj: xtce_1_2.StringContextAlarmType) -> dict[str, Any]:
        kwargs = super()._from_v1_2_kwargs(obj)
        kwargs["context_match"] = ContextMatch._from_v1_2_kwargs(obj.context_match)
        return kwargs

    @classmethod
    def _from_v1_3_kwargs(cls, obj: xtce_1_3.StringContextAlarmType) -> dict[str, Any]:
        kwargs = super()._from_v1_3_kwargs(obj)
        kwargs["context_match"] = ContextMatch._from_v1_3_kwargs(obj.context_match)
        return kwargs

    def _to_v1_1_kwargs(self, policy: DowngradePolicy) -> dict[str, Any]:
        kwargs = super()._to_v1_1_kwargs(policy)
        kwargs["context_match"] = self.context_match._to_v1_1(policy)
        return kwargs

    def _to_v1_2_kwargs(self, policy: DowngradePolicy) -> dict[str, Any]:
        kwargs = super()._to_v1_2_kwargs(policy)
        kwargs["context_match"] = self.context_match._to_v1_2(policy)
        return kwargs

    def _to_v1_3_kwargs(self, policy: DowngradePolicy) -> dict[str, Any]:
        kwargs = super()._to_v1_3_kwargs(policy)
        kwargs["context_match"] = self.context_match._to_v1_3(policy)
        return kwargs


class BinaryContextAlarm(BinaryAlarm):
    """Define a binary alarm that is only activated under certain context conditions.

    Examples:
        Check different binary status values in operating and standby modes:

        >>> from xtce_lib import XtcePath, xtce
        >>> operating = xtce.ContextMatch(
        ...     criteria=xtce.Comparison(
        ...         ref=XtcePath("Mode"),
        ...         value="OPERATING",
        ...     )
        ... )
        >>> standby = xtce.ContextMatch(
        ...     criteria=xtce.Comparison(
        ...         ref=XtcePath("Mode"),
        ...         value="STANDBY",
        ...     )
        ... )
        >>> operating_alarm = xtce.BinaryContextAlarm(
        ...     context_match=operating,
        ...     alarm=xtce.AlarmConditions(
        ...         critical_alarm=xtce.MatchCriteria(
        ...             criteria=xtce.Comparison(
        ...                 ref=XtcePath("BinaryStatus"),
        ...                 value=bytes.fromhex("ff"),
        ...             )
        ...         )
        ...     ),
        ... )
        >>> standby_alarm = xtce.BinaryContextAlarm(
        ...     context_match=standby,
        ...     alarm=xtce.AlarmConditions(
        ...         warning_alarm=xtce.MatchCriteria(
        ...             criteria=xtce.Comparison(
        ...                 ref=XtcePath("BinaryStatus"),
        ...                 value=bytes.fromhex("0a"),
        ...             )
        ...         )
        ...     ),
        ... )

    """

    context_match: ContextMatch
    """The match condition that determines when this alarm is active."""

    _v1_1_type = (
        xtce_1_1.ParameterTypeSetType.BinaryParameterType.ContextAlarmList.ContextAlarm
    )
    _v1_2_type = xtce_1_2.BinaryContextAlarmType
    _v1_3_type = xtce_1_3.BinaryContextAlarmType

    @classmethod
    def _from_v1_1_kwargs(
        cls,
        obj: xtce_1_1.ParameterTypeSetType.BinaryParameterType.ContextAlarmList.ContextAlarm,
    ) -> dict[str, Any]:
        kwargs = super(BinaryAlarm, cls)._from_v1_1_kwargs(obj)
        kwargs["context_match"] = ContextMatch._from_v1_1(obj.context_match)
        return kwargs

    @classmethod
    def _from_v1_2_kwargs(cls, obj: xtce_1_2.BinaryContextAlarmType) -> dict[str, Any]:
        kwargs = super(BinaryAlarm, cls)._from_v1_2_kwargs(obj)
        kwargs["context_match"] = ContextMatch._from_v1_2(obj.context_match)
        return kwargs

    @classmethod
    def _from_v1_3_kwargs(cls, obj: xtce_1_3.BinaryContextAlarmType) -> dict[str, Any]:
        kwargs = super()._from_v1_3_kwargs(obj)
        kwargs["context_match"] = ContextMatch._from_v1_3(obj.context_match)
        return kwargs

    def _to_v1_1_kwargs(self, policy: DowngradePolicy) -> dict[str, Any]:
        kwargs = super(BinaryAlarm, self)._to_v1_1_kwargs(policy)
        kwargs["context_match"] = self.context_match._to_v1_1(policy)
        return kwargs

    def _to_v1_2_kwargs(self, policy: DowngradePolicy) -> dict[str, Any]:
        kwargs = super(BinaryAlarm, self)._to_v1_2_kwargs(policy)
        kwargs["context_match"] = self.context_match._to_v1_2(policy)
        return kwargs

    def _to_v1_3_kwargs(self, policy: DowngradePolicy) -> dict[str, Any]:
        kwargs = super()._to_v1_3_kwargs(policy)
        kwargs["context_match"] = self.context_match._to_v1_3(policy)
        return kwargs


class BooleanContextAlarm(BooleanAlarm):
    """Define a boolean alarm that is only activated under certain context conditions.

    Examples:
        Check a ready flag in operating mode and a fault flag in standby mode:

        >>> from xtce_lib import XtcePath, xtce
        >>> operating = xtce.ContextMatch(
        ...     criteria=xtce.Comparison(
        ...         ref=XtcePath("Mode"),
        ...         value="OPERATING",
        ...     )
        ... )
        >>> standby = xtce.ContextMatch(
        ...     criteria=xtce.Comparison(
        ...         ref=XtcePath("Mode"),
        ...         value="STANDBY",
        ...     )
        ... )
        >>> ready_alarm = xtce.BooleanContextAlarm(
        ...     context_match=operating,
        ...     alarm=xtce.AlarmConditions(
        ...         critical_alarm=xtce.MatchCriteria(
        ...             criteria=xtce.Comparison(
        ...                 ref=XtcePath("ReadyFlag"),
        ...                 value=False,
        ...             )
        ...         )
        ...     ),
        ... )
        >>> fault_alarm = xtce.BooleanContextAlarm(
        ...     context_match=standby,
        ...     alarm=xtce.AlarmConditions(
        ...         warning_alarm=xtce.MatchCriteria(
        ...             criteria=xtce.Comparison(
        ...                 ref=XtcePath("FaultFlag"),
        ...                 value=True,
        ...             )
        ...         )
        ...     ),
        ... )

    """

    context_match: ContextMatch
    """The match condition that determines when this alarm is active."""

    _v1_1_type = (
        xtce_1_1.ParameterTypeSetType.BooleanParameterType.ContextAlarmList.ContextAlarm
    )
    _v1_2_type = xtce_1_2.BooleanContextAlarmType
    _v1_3_type = xtce_1_3.BooleanContextAlarmType

    @classmethod
    def _from_v1_1_kwargs(
        cls,
        obj: xtce_1_1.ParameterTypeSetType.BooleanParameterType.ContextAlarmList.ContextAlarm,
    ) -> dict[str, Any]:
        kwargs = super()._from_v1_1_kwargs(obj)
        kwargs["context_match"] = ContextMatch._from_v1_1(obj.context_match)
        return kwargs

    @classmethod
    def _from_v1_2_kwargs(cls, obj: xtce_1_2.BooleanContextAlarmType) -> dict[str, Any]:
        kwargs = super()._from_v1_2_kwargs(obj)
        kwargs["context_match"] = ContextMatch._from_v1_2_kwargs(obj.context_match)
        return kwargs

    @classmethod
    def _from_v1_3_kwargs(cls, obj: xtce_1_3.BooleanContextAlarmType) -> dict[str, Any]:
        kwargs = super()._from_v1_3_kwargs(obj)
        kwargs["context_match"] = ContextMatch._from_v1_3_kwargs(obj.context_match)
        return kwargs

    def _to_v1_1_kwargs(self, policy: DowngradePolicy) -> dict[str, Any]:
        kwargs = super()._to_v1_1_kwargs(policy)
        kwargs["context_match"] = self.context_match._to_v1_1(policy)
        return kwargs

    def _to_v1_2_kwargs(self, policy: DowngradePolicy) -> dict[str, Any]:
        kwargs = super()._to_v1_2_kwargs(policy)
        kwargs["context_match"] = self.context_match._to_v1_2(policy)
        return kwargs

    def _to_v1_3_kwargs(self, policy: DowngradePolicy) -> dict[str, Any]:
        kwargs = super()._to_v1_3_kwargs(policy)
        kwargs["context_match"] = self.context_match._to_v1_3(policy)
        return kwargs


class EnumerationContextAlarm(EnumerationAlarm):
    """Define an enumeration alarm that is only activated under certain context conditions.

    Examples:
        Use different device state alarms in operating and standby modes:

        >>> from xtce_lib import XtcePath, xtce
        >>> operating = xtce.ContextMatch(
        ...     criteria=xtce.Comparison(
        ...         ref=XtcePath("Mode"),
        ...         value="OPERATING",
        ...     )
        ... )
        >>> standby = xtce.ContextMatch(
        ...     criteria=xtce.Comparison(
        ...         ref=XtcePath("Mode"),
        ...         value="STANDBY",
        ...     )
        ... )
        >>> operating_alarm = xtce.EnumerationContextAlarm(
        ...     context_match=operating,
        ...     alarms=[
        ...         xtce.EnumerationAlarmLevel(
        ...             level=xtce.ConcernLevel.CRITICAL,
        ...             enumeration_label="FAILED",
        ...         )
        ...     ],
        ... )
        >>> standby_alarm = xtce.EnumerationContextAlarm(
        ...     context_match=standby,
        ...     alarms=[
        ...         xtce.EnumerationAlarmLevel(
        ...             level=xtce.ConcernLevel.WARNING,
        ...             enumeration_label="DEGRADED",
        ...         )
        ...     ],
        ... )

    """

    context_match: ContextMatch
    """The match condition that determines when this alarm is active."""

    _v1_1_type = xtce_1_1.ParameterTypeSetType.EnumeratedParameterType.ContextAlarmList.ContextAlarm
    _v1_2_type = xtce_1_2.EnumerationContextAlarmType
    _v1_3_type = xtce_1_3.EnumerationContextAlarmType

    @classmethod
    def _from_v1_1_kwargs(
        cls,
        obj: xtce_1_1.ParameterTypeSetType.EnumeratedParameterType.ContextAlarmList.ContextAlarm,
    ) -> dict[str, Any]:
        kwargs = super()._from_v1_1_kwargs(obj)
        kwargs["context_match"] = ContextMatch._from_v1_1(obj.context_match)
        return kwargs

    @classmethod
    def _from_v1_2_kwargs(
        cls, obj: xtce_1_2.EnumerationContextAlarmType
    ) -> dict[str, Any]:
        kwargs = super()._from_v1_2_kwargs(obj)
        kwargs["context_match"] = ContextMatch._from_v1_2_kwargs(obj.context_match)
        return kwargs

    @classmethod
    def _from_v1_3_kwargs(
        cls, obj: xtce_1_3.EnumerationContextAlarmType
    ) -> dict[str, Any]:
        kwargs = super()._from_v1_3_kwargs(obj)
        kwargs["context_match"] = ContextMatch._from_v1_3_kwargs(obj.context_match)
        return kwargs

    def _to_v1_1_kwargs(self, policy: DowngradePolicy) -> dict[str, Any]:
        kwargs = super()._to_v1_1_kwargs(policy)
        kwargs["context_match"] = self.context_match._to_v1_1(policy)
        return kwargs

    def _to_v1_2_kwargs(self, policy: DowngradePolicy) -> dict[str, Any]:
        kwargs = super()._to_v1_2_kwargs(policy)
        kwargs["context_match"] = self.context_match._to_v1_2(policy)
        return kwargs

    def _to_v1_3_kwargs(self, policy: DowngradePolicy) -> dict[str, Any]:
        kwargs = super()._to_v1_3_kwargs(policy)
        kwargs["context_match"] = self.context_match._to_v1_3(policy)
        return kwargs


class TimeContextAlarm(TimeAlarm):
    """Define a time alarm that is only activated under certain context conditions.

    Examples:
        Use different duration limits for two maneuver modes:

        >>> from xtce_lib import XtcePath, xtce
        >>> short_alarm = xtce.TimeContextAlarm(
        ...     context_match=xtce.ContextMatch(
        ...         criteria=xtce.Comparison(
        ...             ref=XtcePath("ManeuverMode"),
        ...             value="SHORT",
        ...         )
        ...     ),
        ...     static_alarm_ranges=xtce.TimeAlarmRanges(
        ...         warning_range=xtce.FloatRange(max_inclusive=60.0),
        ...         time_units=xtce.TimeUnits.SECONDS,
        ...     ),
        ... )
        >>> long_alarm = xtce.TimeContextAlarm(
        ...     context_match=xtce.ContextMatch(
        ...         criteria=xtce.Comparison(
        ...             ref=XtcePath("ManeuverMode"),
        ...             value="LONG",
        ...         )
        ...     ),
        ...     static_alarm_ranges=xtce.TimeAlarmRanges(
        ...         warning_range=xtce.FloatRange(max_inclusive=120.0),
        ...         time_units=xtce.TimeUnits.SECONDS,
        ...     ),
        ... )

    """

    context_match: ContextMatch
    """The match condition that determines when this alarm is active."""

    _v1_1_type = xtce_1_1.TimeContextAlarmType
    _v1_2_type = xtce_1_2.TimeContextAlarmType
    _v1_3_type = xtce_1_3.TimeContextAlarmType

    @classmethod
    def _from_v1_1_kwargs(cls, obj: xtce_1_1.TimeContextAlarmType) -> dict[str, Any]:
        kwargs = super()._from_v1_1_kwargs(obj)
        kwargs["context_match"] = ContextMatch._from_v1_1(obj.context_match)
        return kwargs

    @classmethod
    def _from_v1_2_kwargs(cls, obj: xtce_1_2.TimeContextAlarmType) -> dict[str, Any]:
        kwargs = super()._from_v1_2_kwargs(obj)
        kwargs["context_match"] = ContextMatch._from_v1_2_kwargs(obj.context_match)
        return kwargs

    @classmethod
    def _from_v1_3_kwargs(cls, obj: xtce_1_3.TimeContextAlarmType) -> dict[str, Any]:
        kwargs = super()._from_v1_3_kwargs(obj)
        kwargs["context_match"] = ContextMatch._from_v1_3_kwargs(obj.context_match)
        return kwargs

    def _to_v1_1_kwargs(self, policy: DowngradePolicy) -> dict[str, Any]:
        kwargs = super()._to_v1_1_kwargs(policy)
        kwargs["context_match"] = self.context_match._to_v1_1(policy)
        return kwargs

    def _to_v1_2_kwargs(self, policy: DowngradePolicy) -> dict[str, Any]:
        kwargs = super()._to_v1_2_kwargs(policy)
        kwargs["context_match"] = self.context_match._to_v1_2(policy)
        return kwargs

    def _to_v1_3_kwargs(self, policy: DowngradePolicy) -> dict[str, Any]:
        kwargs = super()._to_v1_3_kwargs(policy)
        kwargs["context_match"] = self.context_match._to_v1_3(policy)
        return kwargs
