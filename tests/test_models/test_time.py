"""Tests for the `xtce_lib.xtce.time` module."""

import datetime
import logging

import pytest
from _versioned_model_tests import VersionedModelTestMixin
from constants import VERSION_MODULES, XtceTestVersions
from pydantic import ValidationError
from xsdata.models.datatype import XmlDate, XmlDateTime

from xtce_lib import (
    DowngradePolicy,
    ValidationReport,
    XtceDowngradeError,
    XtcePath,
    XtceRegistry,
    XtceSemanticError,
    XtceUnsupportedError,
    XtceVersion,
    xtce,
)
from xtce_lib.generated import xtce_1_1, xtce_1_2, xtce_1_3
from xtce_lib.xtce._base import XtceBaseModel


@pytest.fixture
def time_registry() -> XtceRegistry:
    """Build a registry containing parameter and non-parameter targets."""
    registry = XtceRegistry()
    registry.register(
        XtcePath("/System/Clock"),
        xtce.Parameter(name="Clock", parameter_type_ref=XtcePath("ClockType")),
    )
    registry.register(
        XtcePath("/System/Container"),
        xtce.SequenceContainer(name="Container", entries=[]),
    )
    return registry


def _validate_time(
    model: XtceBaseModel, registry: XtceRegistry
) -> ValidationReport[XtceSemanticError]:
    """Validate a time model against the test scope."""
    report = ValidationReport[XtceSemanticError](title="Time validation")
    model._run_semantic_validation(report, registry, XtcePath("/System"))
    return report


class TestTimeAssociation(VersionedModelTestMixin[xtce.TimeAssociation]):
    """Test `xtce.TimeAssociation`."""

    def _make_model(self) -> xtce.TimeAssociation:
        """Build a time association supported by every version."""
        return xtce.TimeAssociation(
            ref=XtcePath("/System/Clock"),
            instance=-2,
            use_calibrated_value=False,
            interpolate_time=False,
        )

    def _make_raw_model(self, version: XtceVersion) -> object:
        """Build the corresponding raw time association."""
        return VERSION_MODULES[version].TimeAssociationType(
            parameter_ref="/System/Clock",
            instance=-2,
            use_calibrated_value=False,
            interpolate_time=False,
        )

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import inherited and association fields from each version."""
        self._assert_from_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export inherited and association fields to each version."""
        self._assert_to_xsdata(version)

    def test_defaults(self) -> None:
        """Default interpolation, offset, and units."""
        model = xtce.TimeAssociation(ref=XtcePath("Clock"))

        assert model.interpolate_time is True
        assert model.offset is None
        assert model.unit is xtce.TimeAssociationUnits.SECONDS
        assert model.instance == 0
        assert model.use_calibrated_value is True

    def test_json_schema_exposes_unit_default(self) -> None:
        """Expose the default unit in the JSON schema."""
        unit = xtce.TimeAssociation.model_json_schema()["properties"]["unit"]

        assert unit["default"] == "seconds"

    def test_maps_v1_1_date_offset(self) -> None:
        """Import and export a date offset in XTCE 1.1."""
        model = xtce.TimeAssociation(
            ref=XtcePath("/System/Clock"),
            instance=1,
            use_calibrated_value=False,
            interpolate_time=False,
            offset=datetime.date(2020, 1, 2),
        )
        raw = xtce_1_1.TimeAssociationType(
            parameter_ref="/System/Clock",
            instance=1,
            use_calibrated_value=False,
            interpolate_time=False,
            offset=XmlDate(2020, 1, 2),
        )

        assert xtce.TimeAssociation.from_xsdata(raw, XtceVersion.V1_1) == model
        assert model.to_xsdata(XtceVersion.V1_1) == raw
        assert (
            xtce.TimeAssociation.from_xsdata(
                model.to_xsdata(XtceVersion.V1_1), XtceVersion.V1_1
            )
            == model
        )

    @pytest.mark.parametrize(
        ("version", "unit", "raw_unit"),
        [
            (
                XtceVersion.V1_2,
                xtce.TimeAssociationUnits.MINUTES,
                xtce_1_2.TimeAssociationUnitType.MINUTE,
            ),
            (
                XtceVersion.V1_2,
                xtce.TimeAssociationUnits.NANOSECONDS,
                xtce_1_2.TimeAssociationUnitType.SI_NANOSECOND,
            ),
            (
                XtceVersion.V1_3,
                xtce.TimeAssociationUnits.HOURS,
                xtce_1_3.TimeAssociationUnitType.HOURS,
            ),
            (
                XtceVersion.V1_3,
                xtce.TimeAssociationUnits.MONTHS,
                xtce_1_3.TimeAssociationUnitType.MONTHS,
            ),
        ],
    )
    def test_maps_float_offset_and_unit(
        self, version: XtceVersion, unit: xtce.TimeAssociationUnits, raw_unit: object
    ) -> None:
        """Import and export float offsets with version-specific units."""
        model = xtce.TimeAssociation(
            ref=XtcePath("/System/Clock"),
            instance=2,
            use_calibrated_value=False,
            interpolate_time=False,
            offset=5.25,
            unit=unit,
        )
        raw = VERSION_MODULES[version].TimeAssociationType(
            parameter_ref="/System/Clock",
            instance=2,
            use_calibrated_value=False,
            interpolate_time=False,
            offset=5.25,
            unit=raw_unit,
        )

        assert xtce.TimeAssociation.from_xsdata(raw, version) == model
        assert model.to_xsdata(version) == raw
        assert (
            xtce.TimeAssociation.from_xsdata(model.to_xsdata(version), version) == model
        )

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_round_trip_without_offset(self, version: XtceVersion) -> None:
        """Preserve an absent offset through each version."""
        model = self._make_model()

        assert (
            xtce.TimeAssociation.from_xsdata(model.to_xsdata(version), version) == model
        )

    @pytest.mark.parametrize("policy", list(DowngradePolicy))
    def test_v1_1_unsupported_unit_policy(
        self, policy: DowngradePolicy, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Enforce the downgrade policy for units absent from XTCE 1.1."""
        model = xtce.TimeAssociation(
            ref=XtcePath("/System/Clock"), unit=xtce.TimeAssociationUnits.MINUTES
        )
        if policy is DowngradePolicy.STRICT:
            with pytest.raises(XtceDowngradeError, match="unit"):
                model.to_xsdata(XtceVersion.V1_1, policy)
            return

        with caplog.at_level(logging.WARNING, logger="xtce_lib.xtce._base"):
            raw = model.to_xsdata(XtceVersion.V1_1, policy)

        assert raw == xtce_1_1.TimeAssociationType(parameter_ref="/System/Clock")
        warnings = [
            record.getMessage()
            for record in caplog.records
            if record.levelno == logging.WARNING
        ]
        if policy is DowngradePolicy.WARN:
            assert len(warnings) == 1
            assert "unit" in warnings[0]
        else:
            assert warnings == []

    @pytest.mark.parametrize("policy", list(DowngradePolicy))
    def test_v1_2_unmapped_unit_policy(
        self, policy: DowngradePolicy, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Reject or replace a unit unavailable in XTCE 1.2."""
        model = xtce.TimeAssociation(
            ref=XtcePath("/System/Clock"),
            offset=1.0,
            unit=xtce.TimeAssociationUnits.HOURS,
        )
        if policy is DowngradePolicy.STRICT:
            with pytest.raises(XtceDowngradeError, match="HOURS"):
                model.to_xsdata(XtceVersion.V1_2, policy)
            return

        with caplog.at_level(logging.WARNING, logger="xtce_lib.xtce._base"):
            raw = model.to_xsdata(XtceVersion.V1_2, policy)

        assert raw == xtce_1_2.TimeAssociationType(
            parameter_ref="/System/Clock",
            offset=1.0,
            unit=xtce_1_2.TimeAssociationUnitType.SI_SECOND,
        )
        warnings = [
            record.getMessage()
            for record in caplog.records
            if record.levelno == logging.WARNING
        ]
        if policy is DowngradePolicy.WARN:
            assert len(warnings) == 1
            assert "HOURS" in warnings[0]
        else:
            assert warnings == []

    @pytest.mark.parametrize(
        ("version", "offset"),
        [
            (XtceVersion.V1_1, 1.5),
            (XtceVersion.V1_2, datetime.date(2020, 1, 2)),
            (XtceVersion.V1_3, datetime.date(2020, 1, 2)),
        ],
    )
    @pytest.mark.parametrize("policy", list(DowngradePolicy))
    def test_incompatible_offset_type_policy(
        self,
        version: XtceVersion,
        offset: float | datetime.date,
        policy: DowngradePolicy,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Reject offsets that cannot be represented in the target version."""
        model = xtce.TimeAssociation(ref=XtcePath("/System/Clock"), offset=offset)
        if policy is DowngradePolicy.STRICT:
            with pytest.raises(XtceDowngradeError, match="offset"):
                model.to_xsdata(version, policy)
            return

        with caplog.at_level(logging.WARNING, logger="xtce_lib.xtce._base"):
            with pytest.raises(TypeError, match="offset"):
                model.to_xsdata(version, policy)

        warnings = [
            record.getMessage()
            for record in caplog.records
            if record.levelno == logging.WARNING
        ]
        if policy is DowngradePolicy.WARN:
            assert len(warnings) == 1
            assert "offset" in warnings[0]
        else:
            assert warnings == []

    @pytest.mark.parametrize("ref", ["/System/Clock", "Clock"])
    def test_accepts_resolved_parameter(
        self, ref: str, time_registry: XtceRegistry
    ) -> None:
        """Accept a reference that resolves to a parameter."""
        model = xtce.TimeAssociation(ref=XtcePath(ref))

        assert _validate_time(model, time_registry).is_valid

    @pytest.mark.parametrize(
        ("ref", "message"),
        [
            ("/System/Missing", "does not resolve to a valid object"),
            ("/System/Container", "'Parameter' type was expected"),
        ],
    )
    def test_reports_invalid_target(
        self, ref: str, message: str, time_registry: XtceRegistry
    ) -> None:
        """Report unresolved or non-parameter targets."""
        report = _validate_time(xtce.TimeAssociation(ref=XtcePath(ref)), time_registry)

        assert len(report.errors) == 1
        assert message in report.errors[0].message


class TestReferenceTime(VersionedModelTestMixin[xtce.ReferenceTime]):
    """Test `xtce.ReferenceTime`."""

    def _make_model(self) -> xtce.ReferenceTime:
        """Build a reference time based on a parameter instance."""
        return xtce.ReferenceTime(
            offset_from=xtce.ParameterInstanceRef(
                ref=XtcePath("/System/Clock"),
                instance=-2,
                use_calibrated_value=False,
            )
        )

    def _make_raw_model(self, version: XtceVersion) -> object:
        """Build the corresponding raw parameter-based reference time."""
        module = VERSION_MODULES[version]
        return module.ReferenceTimeType(
            choice=module.ParameterInstanceRefType(
                parameter_ref="/System/Clock",
                instance=-2,
                use_calibrated_value=False,
            )
        )

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import an offset-from reference from each version."""
        self._assert_from_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export an offset-from reference to each version."""
        self._assert_to_xsdata(version)

    def test_accepts_epoch_or_offset_from(self) -> None:
        """Accept either an epoch or an offset reference."""
        epoch = xtce.ReferenceTime(epoch=datetime.date(2020, 1, 1))
        offset = self._make_model()

        assert epoch.epoch == datetime.date(2020, 1, 1)
        assert epoch.offset_from is None
        assert offset.epoch is None
        assert offset.offset_from == xtce.ParameterInstanceRef(
            ref=XtcePath("/System/Clock"), instance=-2, use_calibrated_value=False
        )

    def test_rejects_missing_epoch_and_offset(self) -> None:
        """Require one of an epoch or offset reference."""
        with pytest.raises(ValidationError, match="one of 'offset_from' and 'epoch'"):
            xtce.ReferenceTime()

    def test_rejects_both_epoch_and_offset(self) -> None:
        """Reject an epoch combined with an offset reference."""
        with pytest.raises(
            ValidationError, match="only one of 'offset_from' and 'epoch'"
        ):
            xtce.ReferenceTime(
                epoch=xtce.EpochTime.UNIX,
                offset_from=xtce.ParameterInstanceRef(ref=XtcePath("/System/Clock")),
            )

    def test_json_schema_exposes_epoch_examples(self) -> None:
        """Expose date, datetime, and named epoch examples in the schema."""
        epoch = xtce.ReferenceTime.model_json_schema()["properties"]["epoch"]

        assert epoch["examples"] == ["2020-01-01", "2020-01-01T12:00:00", "J2000"]

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_maps_date_epoch(self, version: XtceVersion) -> None:
        """Import and export a date epoch in each version."""
        model = xtce.ReferenceTime(epoch=datetime.date(2022, 4, 5))
        raw = VERSION_MODULES[version].ReferenceTimeType(choice=XmlDate(2022, 4, 5))

        assert xtce.ReferenceTime.from_xsdata(raw, version) == model
        assert model.to_xsdata(version) == raw
        assert (
            xtce.ReferenceTime.from_xsdata(model.to_xsdata(version), version) == model
        )

    @pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
    def test_maps_datetime_epoch(self, version: XtceVersion) -> None:
        """Import and export a datetime epoch in XTCE 1.2 and later."""
        model = xtce.ReferenceTime(epoch=datetime.datetime(2022, 4, 5, 6, 7, 8))
        raw = VERSION_MODULES[version].ReferenceTimeType(
            choice=XmlDateTime(2022, 4, 5, 6, 7, 8)
        )

        assert xtce.ReferenceTime.from_xsdata(raw, version) == model
        assert model.to_xsdata(version) == raw
        assert (
            xtce.ReferenceTime.from_xsdata(model.to_xsdata(version), version) == model
        )

    @pytest.mark.parametrize(
        ("version", "raw_epoch"),
        [
            (XtceVersion.V1_1, xtce_1_1.EpochTypeValue.TAI),
            (XtceVersion.V1_2, xtce_1_2.EpochTimeEnumsType.TAI),
            (XtceVersion.V1_3, xtce_1_3.EpochTimeEnumsType.TAI),
        ],
    )
    def test_maps_common_named_epoch(
        self, version: XtceVersion, raw_epoch: object
    ) -> None:
        """Import and export the named TAI epoch in each version."""
        model = xtce.ReferenceTime(epoch=xtce.EpochTime.TAI)
        raw = VERSION_MODULES[version].ReferenceTimeType(choice=raw_epoch)

        assert xtce.ReferenceTime.from_xsdata(raw, version) == model
        assert model.to_xsdata(version) == raw
        assert (
            xtce.ReferenceTime.from_xsdata(model.to_xsdata(version), version) == model
        )

    @pytest.mark.parametrize(
        ("version", "epoch", "raw_epoch"),
        [
            (XtceVersion.V1_2, xtce.EpochTime.J2000, xtce_1_2.EpochTimeEnumsType.J2000),
            (XtceVersion.V1_2, xtce.EpochTime.UNIX, xtce_1_2.EpochTimeEnumsType.UNIX),
            (XtceVersion.V1_2, xtce.EpochTime.GPS, xtce_1_2.EpochTimeEnumsType.GPS),
            (XtceVersion.V1_3, xtce.EpochTime.J2000, xtce_1_3.EpochTimeEnumsType.J2000),
            (XtceVersion.V1_3, xtce.EpochTime.UNIX, xtce_1_3.EpochTimeEnumsType.UNIX),
            (XtceVersion.V1_3, xtce.EpochTime.GPS, xtce_1_3.EpochTimeEnumsType.GPS),
        ],
    )
    def test_maps_newer_named_epochs(
        self, version: XtceVersion, epoch: xtce.EpochTime, raw_epoch: object
    ) -> None:
        """Import and export named epochs supported by XTCE 1.2 and later."""
        model = xtce.ReferenceTime(epoch=epoch)
        raw = VERSION_MODULES[version].ReferenceTimeType(choice=raw_epoch)

        assert xtce.ReferenceTime.from_xsdata(raw, version) == model
        assert model.to_xsdata(version) == raw

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_rejects_missing_raw_choice(self, version: XtceVersion) -> None:
        """Reject an XML reference time without an epoch or offset."""
        raw = VERSION_MODULES[version].ReferenceTimeType(choice=None)

        with pytest.raises(
            ValueError, match="missing a value for OffsetFrom and Epoch"
        ):
            xtce.ReferenceTime.from_xsdata(raw, version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_round_trip_offset_from(self, version: XtceVersion) -> None:
        """Preserve an offset reference through each version."""
        model = self._make_model()

        assert (
            xtce.ReferenceTime.from_xsdata(model.to_xsdata(version), version) == model
        )

    @pytest.mark.parametrize("policy", list(DowngradePolicy))
    @pytest.mark.parametrize(
        ("epoch", "raw_date"),
        [
            pytest.param(
                datetime.datetime(2020, 1, 1, 12, 0), XmlDate(2020, 1, 1), id="naive"
            ),
            pytest.param(
                datetime.datetime(
                    2020, 1, 1, tzinfo=datetime.timezone(datetime.timedelta(hours=2))
                ),
                XmlDate(2020, 1, 1, offset=120),
                id="midnight-with-offset",
            ),
        ],
    )
    def test_v1_1_datetime_epoch_policy(
        self,
        policy: DowngradePolicy,
        epoch: datetime.datetime,
        raw_date: XmlDate,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Enforce the downgrade policy when a datetime becomes a date."""
        model = xtce.ReferenceTime(epoch=epoch)

        if policy is DowngradePolicy.STRICT:
            with pytest.raises(XtceDowngradeError, match="epoch"):
                model.to_xsdata(XtceVersion.V1_1, policy)
            return

        with caplog.at_level(logging.WARNING, logger="xtce_lib.xtce._base"):
            raw = model.to_xsdata(XtceVersion.V1_1, policy)

        assert raw == xtce_1_1.ReferenceTimeType(choice=raw_date)
        warnings = [
            record.getMessage()
            for record in caplog.records
            if record.levelno == logging.WARNING
        ]
        if policy is DowngradePolicy.WARN:
            assert len(warnings) == 1
            assert "epoch" in warnings[0]
            assert "time" in warnings[0]
        else:
            assert warnings == []

    @pytest.mark.parametrize("policy", list(DowngradePolicy))
    @pytest.mark.parametrize(
        "epoch", [xtce.EpochTime.J2000, xtce.EpochTime.UNIX, xtce.EpochTime.GPS]
    )
    def test_v1_1_rejects_unsupported_named_epoch(
        self, policy: DowngradePolicy, epoch: xtce.EpochTime
    ) -> None:
        """Reject an epoch not representable by the 1.1 enum."""
        model = xtce.ReferenceTime(epoch=epoch)

        with pytest.raises(XtceUnsupportedError, match=f"{epoch.value} epoch"):
            model.to_xsdata(XtceVersion.V1_1, policy)

    @pytest.mark.parametrize("policy", list(DowngradePolicy))
    @pytest.mark.parametrize(
        ("epoch", "raw_epoch"),
        [
            (datetime.date(2020, 1, 1), XmlDate(2020, 1, 1)),
            (xtce.EpochTime.TAI, xtce_1_1.EpochTypeValue.TAI),
        ],
    )
    def test_v1_1_supported_epoch_is_lossless(
        self,
        policy: DowngradePolicy,
        epoch: datetime.date | xtce.EpochTime,
        raw_epoch: XmlDate | xtce_1_1.EpochTypeValue,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Export supported epochs without downgrade warnings."""
        model = xtce.ReferenceTime(epoch=epoch)

        with caplog.at_level(logging.WARNING, logger="xtce_lib.xtce._base"):
            raw = model.to_xsdata(XtceVersion.V1_1, policy)

        assert raw == xtce_1_1.ReferenceTimeType(choice=raw_epoch)
        assert not [
            record for record in caplog.records if record.levelno >= logging.WARNING
        ]

    @pytest.mark.parametrize("policy", list(DowngradePolicy))
    def test_nested_datetime_epoch_policy(
        self, policy: DowngradePolicy, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Apply the downgrade policy to an epoch nested in a time parameter."""
        model = xtce.AbsoluteTimeParameter(
            name="Clock",
            encoding=xtce.TimeEncoding(encoding_type=xtce.IntegerDataEncoding()),
            reference_time=xtce.ReferenceTime(epoch=datetime.datetime(2020, 1, 1, 12)),
        )
        if policy is DowngradePolicy.STRICT:
            with pytest.raises(XtceDowngradeError, match="epoch"):
                model.to_xsdata(XtceVersion.V1_1, policy)
            return

        with caplog.at_level(logging.WARNING, logger="xtce_lib.xtce._base"):
            raw = model.to_xsdata(XtceVersion.V1_1, policy)

        assert raw.reference_time == xtce_1_1.ReferenceTimeType(
            choice=XmlDate(2020, 1, 1)
        )
        warnings = [
            record.getMessage()
            for record in caplog.records
            if record.levelno == logging.WARNING
        ]
        if policy is DowngradePolicy.WARN:
            assert len(warnings) == 1
            assert "epoch" in warnings[0]
        else:
            assert warnings == []

    def test_epoch_needs_no_registry_target(self, time_registry: XtceRegistry) -> None:
        """Accept an epoch without resolving a parameter."""
        assert _validate_time(
            xtce.ReferenceTime(epoch=xtce.EpochTime.TAI), time_registry
        ).is_valid

    @pytest.mark.parametrize("ref", ["/System/Clock", "Clock"])
    def test_accepts_resolved_parameter(
        self, ref: str, time_registry: XtceRegistry
    ) -> None:
        """Accept an offset reference that resolves to a parameter."""
        model = xtce.ReferenceTime(
            offset_from=xtce.ParameterInstanceRef(ref=XtcePath(ref))
        )

        assert _validate_time(model, time_registry).is_valid

    @pytest.mark.parametrize(
        ("ref", "message"),
        [
            ("/System/Missing", "does not resolve to a valid object"),
            ("/System/Container", "'Parameter' type was expected"),
        ],
    )
    def test_reports_invalid_target(
        self, ref: str, message: str, time_registry: XtceRegistry
    ) -> None:
        """Report unresolved or non-parameter offset references."""
        model = xtce.ReferenceTime(
            offset_from=xtce.ParameterInstanceRef(ref=XtcePath(ref))
        )
        report = _validate_time(model, time_registry)

        assert len(report.errors) == 1
        assert message in report.errors[0].message
