"""Unit tests for XtceDatabase."""

from __future__ import annotations

import logging
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree

import pytest
from constants import XtceTestVersions
from pydantic import ValidationError

from xtce_lib import (
    DowngradePolicy,
    XtceDatabase,
    XtceDowngradeError,
    XtceFile,
    XtcePath,
    XtceValidationError,
    XtceVersion,
    xtce,
)
from xtce_lib.common.validation import XtceSchemaError, XtceSemanticError


def _make_sample_database() -> XtceDatabase:
    """Create a sample XtceDatabase with telemetry and command metadata."""
    db = XtceDatabase(name="Sat1")
    db.short_description = "Sat1 short description"
    db.long_description = "Sat1 long description"
    db.aliases = [xtce.Alias(namespace="Ground", alias="Satellite-1")]
    db.ancillary_data = [xtce.AncillaryData(name="Source", value="Test")]
    db.header = xtce.Header(
        version="1.0",
        authors=["Flight Dynamics Team"],
        notes=["Test DB Note"],
        history=["Initial release"],
        date="2026-08-29",
        classification="Unclassified",
        validation_status=xtce.ValidationStatus.WORKING,
    )

    # Telemetry metadata
    param_type = xtce.IntegerParameter(name="VoltageType", encoding_type=None)
    param = xtce.Parameter(
        name="BatteryVoltage", parameter_type_ref=XtcePath("VoltageType")
    )
    container = xtce.SequenceContainer(
        name="HkContainer",
        entries=[xtce.ParameterRefEntry(parameter_ref=XtcePath("BatteryVoltage"))],
    )
    msg = xtce.Message(
        name="HkMessage",
        match_criteria=xtce.MatchCriteria(
            criteria=xtce.Comparison(
                ref=XtcePath("BatteryVoltage"),
                comparison_operator=xtce.ComparisonOperator.EQ,
                value=1,
            )
        ),
        container_ref=xtce.ContainerRef(ref=XtcePath("HkContainer")),
    )
    msg_set = xtce.MessageSet(name="HkMessageSet", messages=[msg])

    db.telemetry_metadata = xtce.TelemetryMetadata(
        parameter_types=[param_type],
        parameters=[param],
        containers=[container],
        message_set=msg_set,
    )

    # Command metadata
    cmd_param_type = xtce.IntegerParameter(name="CommandStatusType", encoding_type=None)
    cmd_param = xtce.Parameter(
        name="CommandStatus", parameter_type_ref=XtcePath("CommandStatusType")
    )
    arg_type = xtce.IntegerArgument(name="PowerLevelType", encoding_type=None)
    cmd = xtce.MetaCommand(
        name="SetPower",
        arguments=[
            xtce.Argument(name="Level", argument_type_ref=XtcePath("PowerLevelType"))
        ],
    )
    block_cmd = xtce.BlockMetaCommand(
        name="PowerSequence",
        meta_command_steps=[
            xtce.MetaCommandStep(meta_command_ref=XtcePath("SetPower"))
        ],
    )

    db.command_metadata = xtce.CommandMetadata(
        parameter_types=[cmd_param_type],
        parameters=[cmd_param],
        argument_types=[arg_type],
        meta_commands=[cmd, block_cmd, xtce.MetaCommandRef(name=XtcePath("SetPower"))],
    )

    # Service
    db.services = [
        xtce.Service(
            name="HkService",
            refs=[xtce.ContainerRef(ref=XtcePath("HkContainer"))],
        )
    ]

    # Child SpaceSystem
    child = xtce.SpaceSystem(name="SubsystemA")
    child.telemetry_metadata = xtce.TelemetryMetadata(
        parameter_types=[xtce.FloatParameter(name="TempType", encoding_type=None)],
        parameters=[
            xtce.Parameter(name="SensorTemp", parameter_type_ref=XtcePath("TempType"))
        ],
    )
    db.space_systems = [child]

    return db


class TestXtceDatabase:
    """Unit tests for the XtceDatabase class."""

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_metadata_xml_serialization(
        self, version: XtceVersion, tmp_path: Path
    ) -> None:
        """Serialize omitted and populated telemetry metadata."""
        db = XtceDatabase(name="Sat1")
        output = tmp_path / "database.xml"

        db.to_file(output, xtce_version=version)
        root = ElementTree.parse(output).getroot()
        assert root.find("{*}CommandMetaData") is None
        assert root.find("{*}TelemetryMetaData") is None
        assert db.validate_schema(version).is_valid

        db.telemetry_metadata.message_set = xtce.MessageSet(
            name="Messages",
            messages=[
                xtce.Message(
                    name="Status",
                    match_criteria=xtce.MatchCriteria(
                        criteria=xtce.Comparison(ref=XtcePath("StatusId"), value=1)
                    ),
                    container_ref=xtce.ContainerRef(ref=XtcePath("StatusContainer")),
                )
            ],
        )
        db.to_file(output, xtce_version=version)
        root = ElementTree.parse(output).getroot()
        assert root.find("{*}TelemetryMetaData/{*}MessageSet") is not None
        assert root.find("{*}TelemetryMetaData/{*}MessageSet/{*}Message") is not None
        assert root.find("{*}CommandMetaData") is None
        assert db.validate_schema(version).is_valid

    def test_init_and_name_property(self) -> None:
        """Test constructor and name property getters/setters."""
        db = XtceDatabase(name="MySystem")
        assert db.name == "MySystem"
        assert db.root_system.name == "MySystem"

        db.name = "NewSystemName"
        assert db.name == "NewSystemName"
        assert db.root_system.name == "NewSystemName"

    def test_init_rejects_invalid_name(self) -> None:
        """Constructor validates name."""
        with pytest.raises(ValidationError):
            XtceDatabase(name="")  # type: ignore[arg-type]

    def test_from_space_system(self) -> None:
        """Test from_space_system factory method."""
        ss = xtce.SpaceSystem(name="ExistingSystem")
        db = XtceDatabase.from_space_system(ss)
        assert db.name == "ExistingSystem"
        assert db.root_system is ss

    def test_root_system_properties_passthrough(self) -> None:
        """Test that properties on XtceDatabase correctly proxy to the root SpaceSystem."""
        db = XtceDatabase(name="ProxyTest")

        # short_description / long_description
        assert db.short_description is None
        db.short_description = "Short desc"
        assert db.short_description == "Short desc"
        assert db.root_system.short_description == "Short desc"

        assert db.long_description is None
        db.long_description = "Long desc"
        assert db.long_description == "Long desc"
        assert db.root_system.long_description == "Long desc"

        # aliases
        assert db.aliases == []
        aliases = [xtce.Alias(namespace="Ground", alias="A1")]
        db.aliases = aliases
        assert db.aliases == aliases
        assert db.root_system.aliases == aliases

        # ancillary_data
        assert db.ancillary_data == []
        ancillary = [xtce.AncillaryData(name="key", value="val")]
        db.ancillary_data = ancillary
        assert db.ancillary_data == ancillary
        assert db.root_system.ancillary_data == ancillary

        # header
        assert db.header is None
        header = xtce.Header(version="2.0")
        db.header = header
        assert db.header == header
        assert db.root_system.header == header

        # telemetry_metadata
        assert db.telemetry_metadata == xtce.TelemetryMetadata()
        tlm = xtce.TelemetryMetadata()
        db.telemetry_metadata = tlm
        assert db.telemetry_metadata == tlm
        assert db.root_system.telemetry_metadata == tlm

        # command_metadata
        assert db.command_metadata == xtce.CommandMetadata()
        cmd = xtce.CommandMetadata()
        db.command_metadata = cmd
        assert db.command_metadata == cmd
        assert db.root_system.command_metadata == cmd

        # services
        assert db.services == []
        services = [xtce.Service(name="S1")]
        db.services = services
        assert db.services == services
        assert db.root_system.services == services

        # space_systems
        assert db.space_systems == []
        children = [xtce.SpaceSystem(name="Child1")]
        db.space_systems = children
        assert db.space_systems == children
        assert db.root_system.space_systems == children

        # system_type
        assert db.system_type == xtce.SystemType.UNKNOWN
        db.system_type = xtce.SystemType.ASSET
        assert db.system_type == xtce.SystemType.ASSET
        assert db.root_system.system_type == xtce.SystemType.ASSET

        # asset_type
        assert db.asset_type == "unknown"
        db.asset_type = "satellite"
        assert db.asset_type == "satellite"
        assert db.root_system.asset_type == "satellite"

        # operational_status
        assert db.operational_status is None
        db.operational_status = "active"
        assert db.operational_status == "active"
        assert db.root_system.operational_status == "active"

        # base
        assert db.base is None
        db.base = "http://example.com"
        assert db.base == "http://example.com"
        assert db.root_system.base == "http://example.com"

    def test_registry_indexing_and_rebuild(self) -> None:
        """Test registry indexing of root and child elements."""
        db = _make_sample_database()

        registry = db.registry
        assert registry is not None

        # Check root SpaceSystem is indexed
        assert registry.get_by_path(XtcePath("/Sat1")) is db.root_system

        # Check telemetry items
        assert registry.get_by_path(XtcePath("/Sat1/VoltageType")).name == "VoltageType"
        assert (
            registry.get_by_path(XtcePath("/Sat1/BatteryVoltage")).name
            == "BatteryVoltage"
        )
        assert registry.get_by_path(XtcePath("/Sat1/HkContainer")).name == "HkContainer"
        assert registry.get_by_path(XtcePath("/Sat1/HkMessage")).name == "HkMessage"

        # Check command items
        assert (
            registry.get_by_path(XtcePath("/Sat1/PowerLevelType")).name
            == "PowerLevelType"
        )
        assert (
            registry.get_by_path(XtcePath("/Sat1/CommandStatusType")).name
            == "CommandStatusType"
        )
        assert (
            registry.get_by_path(XtcePath("/Sat1/CommandStatus")).name
            == "CommandStatus"
        )
        assert registry.get_by_path(XtcePath("/Sat1/SetPower")).name == "SetPower"
        assert (
            registry.get_by_path(XtcePath("/Sat1/PowerSequence")).name
            == "PowerSequence"
        )

        # Check child space system and its items
        assert registry.get_by_path(XtcePath("/Sat1/SubsystemA")).name == "SubsystemA"
        assert (
            registry.get_by_path(XtcePath("/Sat1/SubsystemA/TempType")).name
            == "TempType"
        )
        assert (
            registry.get_by_path(XtcePath("/Sat1/SubsystemA/SensorTemp")).name
            == "SensorTemp"
        )

        # Rebuild registry after adding a new parameter
        db.telemetry_metadata.parameters.append(  # type: ignore[reportOptionalMemberAccess]
            xtce.Parameter(
                name="SolarArrayCurrent", parameter_type_ref=XtcePath("VoltageType")
            )
        )
        db.rebuild_registry()

        assert (
            db.registry.get_by_path(XtcePath("/Sat1/SolarArrayCurrent")).name
            == "SolarArrayCurrent"
        )

    @pytest.mark.parametrize(
        "metadata_name", ["command_metadata", "telemetry_metadata"]
    )
    def test_registry_skips_parameter_refs(self, metadata_name: str) -> None:
        """Parameter references are not definitions and must not be indexed."""
        db = _make_sample_database()
        parameter_ref = xtce.ParameterRef(ref=XtcePath("BatteryVoltage"))
        metadata = getattr(db, metadata_name)
        metadata.parameters.append(parameter_ref)

        registry = db.registry

        assert (
            registry.get_by_path(XtcePath("/Sat1/BatteryVoltage"))
            is (
                db.telemetry_metadata.parameters[0]  # type: ignore[union-attr]
            )
        )
        with pytest.raises(KeyError, match="object not registered"):
            registry.get_path(parameter_ref)  # type: ignore[reportArgumentType]

    def test_validate_semantics_returns_report(self) -> None:
        """Test validate_semantics returns a ValidationReport."""
        db = _make_sample_database()
        report = db.validate_semantics()
        assert report.title == "Semantic Validation"
        assert report.is_valid

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_validate_combined_valid(self, version: XtceVersion) -> None:
        """Test validate passes schema and semantic checks for a valid database."""
        db = _make_sample_database()
        report = db.validate(version)
        assert report.title == "Validation"
        assert report.is_valid

    # The XTCE 1.1 schema's duplicate-name selector omits the ParameterSet namespace.
    @pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
    def test_validate_reports_schema_errors(self, version: XtceVersion) -> None:
        """Test validate always reports XSD errors, even with semantic=False."""
        db = _make_sample_database()
        db.command_metadata = xtce.CommandMetadata()
        db.telemetry_metadata = xtce.TelemetryMetadata()
        for metadata in (db.command_metadata, db.telemetry_metadata):
            metadata.parameters.append(
                xtce.Parameter(name="Dup", parameter_type_ref=XtcePath("VoltageType"))
            )

        report = db.validate(version, semantic=False)
        assert not report.is_valid
        assert all(isinstance(e, XtceSchemaError) for e in report.errors)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_validate_semantic_flag(self, version: XtceVersion) -> None:
        """Test semantic errors are only reported when semantic=True."""
        db = _make_sample_database()
        db.telemetry_metadata.parameters.append(  # type: ignore[union-attr]
            xtce.ParameterRef(ref=XtcePath("Missing"))
        )

        without = db.validate(version, semantic=False)
        with_semantic = db.validate(version)

        assert without.is_valid
        assert any(isinstance(e, XtceSemanticError) for e in with_semantic.errors)

    def test_validate_semantics_error_source_identifies_metadata(self) -> None:
        """Test errors record the chain of models leading to them."""
        db = XtceDatabase("Sat")
        db.telemetry_metadata = xtce.TelemetryMetadata(
            parameters=[xtce.ParameterRef(ref=XtcePath("MissingTm"))]
        )

        report = db.validate_semantics()

        assert [e.source for e in report.errors] == [
            ("SpaceSystem(Sat)", "TelemetryMetadata", "ParameterRef")
        ]
        assert (
            "SpaceSystem(Sat) > TelemetryMetadata > ParameterRef:" in report.summary()
        )

    def test_validate_semantics_logs_full_source(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Log each nested model's full source, including for sibling systems."""
        db = XtceDatabase("Sat")
        db.space_systems = [
            xtce.SpaceSystem(
                name=name,
                telemetry_metadata=xtce.TelemetryMetadata(
                    parameters=[xtce.ParameterRef(ref=XtcePath("Missing"))]
                ),
            )
            for name in ("One", "Two")
        ]

        with caplog.at_level(logging.DEBUG, logger="xtce_lib.xtce._base"):
            report = db.validate_semantics()

        assert len(report.errors) == 2
        messages = [record.getMessage() for record in caplog.records]
        for error in report.errors:
            source = " > ".join(error.source)
            assert f"Starting semantic validation for {source}" in messages
            assert f"Completed semantic validation for {source}" in messages
        assert report.errors[0].source[1] == "SpaceSystem(One)"
        assert report.errors[1].source[1] == "SpaceSystem(Two)"

    def test_validate_semantics_logs_each_reference_error(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Log each reference error once with its full report context."""
        db = XtceDatabase("Sat")
        db.space_systems = [
            xtce.SpaceSystem(
                name=name,
                telemetry_metadata=xtce.TelemetryMetadata(
                    parameters=[xtce.ParameterRef(ref=XtcePath("Missing[0]"))]
                ),
            )
            for name in ("One", "Two")
        ]

        with caplog.at_level(logging.INFO):
            report = db.validate_semantics()

        warnings = [
            record.getMessage()
            for record in caplog.records
            if record.name == "xtce_lib.xtce.reference"
            and record.levelno == logging.WARNING
        ]
        assert len(report.errors) == 4
        assert warnings == [error.format() for error in report.errors]
        assert [str(error.scope) for error in report.errors] == [
            "/Sat/One",
            "/Sat/One",
            "/Sat/Two",
            "/Sat/Two",
        ]

    def test_semantic_log_source_is_reset_after_exception(
        self, caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Do not leak an interrupted validation's source into later calls."""
        db = XtceDatabase("Sat")
        db.telemetry_metadata = xtce.TelemetryMetadata(
            parameters=[xtce.ParameterRef(ref=XtcePath("Missing"))]
        )

        def fail(*args: object, **kwargs: object) -> None:
            """Interrupt validation to exercise source cleanup."""
            raise RuntimeError("validation failed")

        with monkeypatch.context() as patch:
            patch.setattr(xtce.ParameterRef, "_validate_semantics", fail)
            with pytest.raises(RuntimeError, match="validation failed"):
                db.validate_semantics()

        with caplog.at_level(logging.DEBUG, logger="xtce_lib.xtce._base"):
            report = db.validate_semantics()

        source = " > ".join(report.errors[0].source)
        messages = [record.getMessage() for record in caplog.records]
        assert f"Starting semantic validation for {source}" in messages
        assert f"Completed semantic validation for {source}" in messages

    def test_validate_semantics_visits_child_space_systems(self) -> None:
        """Test semantic validation recurses into child SpaceSystems."""
        db = _make_sample_database()
        child = xtce.SpaceSystem(
            name="Child",
            telemetry_metadata=xtce.TelemetryMetadata(
                parameters=[xtce.ParameterRef(ref=XtcePath("Missing"))]
            ),
        )
        db.space_systems = [child]

        report = db.validate_semantics()

        assert [str(e.scope) for e in report.errors] == ["/Sat1/Child"]

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_to_file_round_trip(self, tmp_path: Path, version: XtceVersion) -> None:
        """Test to_file writes a valid XML file that can be read back by XtceFile."""
        db = _make_sample_database()

        out_file = tmp_path / f"test_output_{version.name}.xml"
        xtce_file = db.to_file(
            out_file,
            xtce_version=version,
            downgrade_policy=DowngradePolicy.IGNORE,
        )

        assert isinstance(xtce_file, XtceFile)
        assert out_file.exists()
        assert out_file.stat().st_size > 0

        # Parse back through XtceFile
        read_db = xtce_file.database
        assert read_db.name == db.name
        assert read_db.root_system.name == db.root_system.name

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_to_file_validates_rendered_xml_once(
        self, tmp_path: Path, version: XtceVersion
    ) -> None:
        """Validate and write the same rendered XML for each version."""
        db = _make_sample_database()
        output = tmp_path / "validated.xml"

        with (
            patch.object(db, "_render_xml", wraps=db._render_xml) as render,
            patch.object(
                db, "_validate_rendered_xml", wraps=db._validate_rendered_xml
            ) as validate_xml,
        ):
            result = db.to_file(
                output,
                version,
                downgrade_policy=DowngradePolicy.IGNORE,
                validate_schema=True,
                validate_semantics=True,
                indent="  ",
            )

        assert render.call_count == 1
        validate_xml.assert_called_once_with(output.read_text(encoding="utf-8"), version)
        assert result.validate().is_valid
        assert "\n  <" in output.read_text(encoding="utf-8")

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_validate_schema_uses_rendered_xml(self, version: XtceVersion) -> None:
        """Schema validation uses the rendered XML and requested serializer options."""
        db = _make_sample_database()

        with (
            patch.object(db, "_render_xml", wraps=db._render_xml) as render,
            patch.object(
                db, "_validate_rendered_xml", wraps=db._validate_rendered_xml
            ) as validate_xml,
        ):
            report = db.validate_schema(version, indent="  ")

        assert report.is_valid
        assert render.call_count == 1
        xml, validated_version = validate_xml.call_args.args
        assert "\n  <" in xml
        assert validated_version == version

    @pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
    @pytest.mark.parametrize("existing", [False, True])
    def test_to_file_schema_failure_preserves_destination(
        self, tmp_path: Path, existing: bool, version: XtceVersion
    ) -> None:
        """Schema errors must not create or overwrite the destination."""
        db = XtceDatabase("Sat")
        db.command_metadata = xtce.CommandMetadata(
            parameters=[
                xtce.Parameter(name="Dup", parameter_type_ref=XtcePath("Missing"))
            ]
        )
        db.telemetry_metadata = xtce.TelemetryMetadata(
            parameters=[
                xtce.Parameter(name="Dup", parameter_type_ref=XtcePath("Missing"))
            ]
        )
        output = tmp_path / "invalid.xml"
        if existing:
            output.write_text("original", encoding="utf-8")

        with pytest.raises(XtceValidationError) as exc:
            db.to_file(output, version, validate_schema=True)

        assert any(isinstance(error, XtceSchemaError) for error in exc.value.report.errors)
        assert str(exc.value) == exc.value.report.summary()
        if existing:
            assert output.read_text(encoding="utf-8") == "original"
        else:
            assert not output.exists()

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_to_file_semantic_validation_is_independent(
        self, tmp_path: Path, version: XtceVersion
    ) -> None:
        """Schema and semantic checks can be requested independently."""
        db = _make_sample_database()
        db.telemetry_metadata.parameters.append(
            xtce.ParameterRef(ref=XtcePath("Missing"))
        )
        output = tmp_path / "semantic.xml"

        db.to_file(output, version, validate_schema=True)
        original = output.read_bytes()
        with pytest.raises(XtceValidationError) as exc:
            db.to_file(output, version, validate_semantics=True)

        assert any(
            isinstance(error, XtceSemanticError) for error in exc.value.report.errors
        )
        assert output.read_bytes() == original
        db.to_file(output, version)

    @pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
    @pytest.mark.parametrize("validate_semantics", [False, True])
    def test_to_file_does_not_validate_schema_unless_requested(
        self, tmp_path: Path, validate_semantics: bool, version: XtceVersion
    ) -> None:
        """Schema-invalid XML can be written when schema validation is disabled."""
        db = XtceDatabase("Sat")
        db.command_metadata = xtce.CommandMetadata(
            parameters=[xtce.Parameter(name="Dup", parameter_type_ref=XtcePath("Type"))]
        )
        db.telemetry_metadata = xtce.TelemetryMetadata(
            parameters=[xtce.Parameter(name="Dup", parameter_type_ref=XtcePath("Type"))]
        )

        assert db.validate_semantics().is_valid
        result = db.to_file(
            tmp_path / "schema-invalid.xml",
            version,
            validate_semantics=validate_semantics,
        )
        assert not result.validate().is_valid

    @pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
    def test_to_file_combines_validation_errors(
        self, tmp_path: Path, version: XtceVersion
    ) -> None:
        """Both requested checks contribute errors to the exception report."""
        db = XtceDatabase("Sat")
        parameter = xtce.Parameter(name="Dup", parameter_type_ref=XtcePath("Missing"))
        db.command_metadata = xtce.CommandMetadata(parameters=[parameter])
        db.telemetry_metadata = xtce.TelemetryMetadata(
            parameters=[parameter, xtce.ParameterRef(ref=XtcePath("Missing"))]
        )

        with pytest.raises(XtceValidationError) as exc:
            db.to_file(
                tmp_path / "invalid.xml",
                version,
                validate_schema=True,
                validate_semantics=True,
            )

        assert any(isinstance(error, XtceSchemaError) for error in exc.value.report.errors)
        assert any(
            isinstance(error, XtceSemanticError) for error in exc.value.report.errors
        )

    @pytest.mark.parametrize("version", XtceTestVersions.V1_1)
    def test_to_file_downgrade_strict_raises(
        self, tmp_path: Path, version: XtceVersion
    ) -> None:
        """Test to_file raises XtceDowngradeError under STRICT policy when v1.3 fields are used with v1.1."""
        db = XtceDatabase(name="StrictTest")
        db.system_type = xtce.SystemType.ASSET

        out_file = tmp_path / "strict_fail.xml"
        with pytest.raises(XtceDowngradeError):
            db.to_file(
                out_file,
                xtce_version=version,
                downgrade_policy=DowngradePolicy.STRICT,
            )
