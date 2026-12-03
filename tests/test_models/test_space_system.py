"""Tests for the `xtce_lib.xtce.space_system` module."""

import logging

import pytest
from _versioned_model_tests import VersionedModelTestMixin
from constants import VERSION_MODULES, XtceTestVersions
from pydantic import ValidationError
from xsdata.formats.dataclass.parsers import XmlParser
from xsdata.formats.dataclass.serializers import XmlSerializer

from xtce_lib import (
    DowngradePolicy,
    ValidationReport,
    XtceDowngradeError,
    XtcePath,
    XtceRegistry,
    XtceSemanticError,
    XtceVersion,
    xtce,
)
from xtce_lib.common.validation import validate_xml


def _raw_header(version: XtceVersion) -> object:
    """Build a header with distinct ordered values."""
    module = VERSION_MODULES[version]
    legacy = version is XtceVersion.V1_1
    author_type = module.HeaderType.AuthorSet if legacy else module.AuthorSetType
    note_type = module.HeaderType.NoteSet if legacy else module.NoteSetType
    history_type = module.HeaderType.HistorySet if legacy else module.HistorySetType
    status_type = (
        module.HeaderTypeValidationStatus if legacy else module.ValidationStatusType
    )
    return module.HeaderType(
        author_set=author_type(author=["Alice", "Bob"]),
        note_set=note_type(note=["First note", "Second note"]),
        history_set=history_type(history=["Created", "Revised"]),
        version="2.1",
        date="2026-03-04",
        classification="Restricted",
        classification_instructions="Handle carefully",
        validation_status=status_type("Validated"),
    )


def _header() -> xtce.Header:
    """Build a header corresponding to the raw fixture."""
    return xtce.Header(
        authors=["Alice", "Bob"],
        notes=["First note", "Second note"],
        history=["Created", "Revised"],
        version="2.1",
        date="2026-03-04",
        classification="Restricted",
        classification_instructions="Handle carefully",
        validation_status=xtce.ValidationStatus.VALIDATED,
    )


def _service(kind: str) -> xtce.Service:
    """Build a service with one of its two reference alternatives."""
    if kind == "message":
        return xtce.Service(
            name="Messages",
            short_description="Message routes",
            refs=[
                xtce.MessageRef(ref=XtcePath("/System/First")),
                xtce.MessageRef(ref=XtcePath("../Second")),
            ],
        )
    return xtce.Service(
        name="Containers",
        short_description="Container routes",
        refs=[
            xtce.ContainerRef(ref=XtcePath("/System/FirstContainer")),
            xtce.ContainerRef(ref=XtcePath("../SecondContainer")),
        ],
    )


def _raw_service(version: XtceVersion, kind: str) -> object:
    """Build the corresponding versioned service."""
    module = VERSION_MODULES[version]
    legacy = version is XtceVersion.V1_1
    if kind == "message":
        set_type = (
            module.ServiceType.MessageRefSet if legacy else module.MessageRefSetType
        )
        return module.ServiceType(
            name="Messages",
            short_description="Message routes",
            choice=set_type(
                message_ref=[
                    module.MessageRefType(message_ref="/System/First"),
                    module.MessageRefType(message_ref="../Second"),
                ]
            ),
        )
    set_type = (
        module.ServiceType.ContainerRefSet if legacy else module.ContainerRefSetType
    )
    return module.ServiceType(
        name="Containers",
        short_description="Container routes",
        choice=set_type(
            container_ref=[
                module.ContainerRefType(container_ref="/System/FirstContainer"),
                module.ContainerRefType(container_ref="../SecondContainer"),
            ]
        ),
    )


def _system() -> xtce.SpaceSystem:
    """Build a system with independent metadata, services, and children."""
    return xtce.SpaceSystem(
        name="Satellite",
        short_description="Spacecraft",
        long_description="Primary spacecraft",
        header=_header(),
        telemetry_metadata=xtce.TelemetryMetadata(
            parameters=[xtce.ParameterRef(ref=XtcePath("/Shared/Voltage"))]
        ),
        command_metadata=xtce.CommandMetadata(
            meta_commands=[xtce.MetaCommand(name="Reset")]
        ),
        services=[_service("message"), _service("container")],
        space_systems=[
            xtce.SpaceSystem(name="Power", operational_status="active"),
            xtce.SpaceSystem(name="Payload", header=xtce.Header(version="0.5")),
        ],
        operational_status="operational",
    )


def _raw_system(version: XtceVersion) -> object:
    """Build the corresponding independent versioned system."""
    module = VERSION_MODULES[version]
    legacy = version is XtceVersion.V1_1
    command_set_type = (
        module.CommandMetaDataType.MetaCommandSet
        if legacy
        else module.MetaCommandSetType
    )
    service_set_type = (
        module.SpaceSystemType.ServiceSet if legacy else module.ServiceSetType
    )
    status_type = (
        module.HeaderTypeValidationStatus if legacy else module.ValidationStatusType
    )
    return module.SpaceSystem(
        name="Satellite",
        short_description="Spacecraft",
        long_description="Primary spacecraft",
        header=_raw_header(version),
        telemetry_meta_data=module.TelemetryMetaDataType(
            parameter_set=module.ParameterSetType(
                choice=[module.ParameterRefType(parameter_ref="/Shared/Voltage")]
            )
        ),
        command_meta_data=module.CommandMetaDataType(
            meta_command_set=command_set_type(
                choice=[module.MetaCommandType(name="Reset")]
            )
        ),
        service_set=service_set_type(
            service=[
                _raw_service(version, "message"),
                _raw_service(version, "container"),
            ]
        ),
        space_system=[
            module.SpaceSystem(name="Power", operational_status="active"),
            module.SpaceSystem(
                name="Payload",
                header=module.HeaderType(
                    version="0.5", validation_status=status_type("Unknown")
                ),
            ),
        ],
        operational_status="operational",
    )


class TestHeader(VersionedModelTestMixin[xtce.Header]):
    """Test `xtce.Header`."""

    def _make_model(self) -> xtce.Header:
        """Build a complete header."""
        return _header()

    def _make_raw_model(self, version: XtceVersion) -> object:
        """Build the corresponding raw header."""
        return _raw_header(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import all header fields in order."""
        self._assert_from_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export all header fields in order."""
        self._assert_to_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    @pytest.mark.parametrize("status", tuple(xtce.ValidationStatus))
    def test_validation_status(
        self, version: XtceVersion, status: xtce.ValidationStatus
    ) -> None:
        """Preserve each validation status in both directions."""
        module = VERSION_MODULES[version]
        status_type = (
            module.HeaderTypeValidationStatus
            if version is XtceVersion.V1_1
            else module.ValidationStatusType
        )
        model = xtce.Header(validation_status=status)
        raw = module.HeaderType(validation_status=status_type(status.value))
        assert model.to_xsdata(version) == raw
        assert xtce.Header.from_xsdata(raw, version) == model

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_empty_sets_are_accepted(self, version: XtceVersion) -> None:
        """Import schema-valid empty header sets as empty lists."""
        module = VERSION_MODULES[version]
        legacy = version is XtceVersion.V1_1
        raw = module.HeaderType(
            author_set=(
                module.HeaderType.AuthorSet if legacy else module.AuthorSetType
            )(),
            note_set=(module.HeaderType.NoteSet if legacy else module.NoteSetType)(),
            history_set=(
                module.HeaderType.HistorySet if legacy else module.HistorySetType
            )(),
            validation_status=(
                module.HeaderTypeValidationStatus("Unknown")
                if legacy
                else module.ValidationStatusType("Unknown")
            ),
        )
        assert xtce.Header.from_xsdata(raw, version) == xtce.Header()

    def test_defaults_are_independent(self) -> None:
        """Keep header lists independent across instances."""
        first, second = xtce.Header(), xtce.Header()
        first.authors.append("Alice")
        first.notes.append("Note")
        first.history.append("History")
        assert second == xtce.Header()

    @pytest.mark.parametrize("field", ["authors", "notes", "history"])
    def test_rejects_invalid_list_members(self, field: str) -> None:
        """Reject non-string header entries."""
        with pytest.raises(ValidationError) as error:
            xtce.Header.model_validate({field: [42]})
        assert error.value.errors()[0]["loc"] == (field, 0)

    def test_rejects_invalid_status(self) -> None:
        """Reject unknown validation statuses."""
        with pytest.raises(ValidationError) as error:
            xtce.Header.model_validate({"validation_status": "Finished"})
        assert error.value.errors()[0]["loc"] == ("validation_status",)


class TestMessageRef(VersionedModelTestMixin[xtce.MessageRef]):
    """Test `xtce.MessageRef`."""

    def _make_model(self) -> xtce.MessageRef:
        """Build a message reference."""
        return xtce.MessageRef(ref=XtcePath("../Bus/Status"))

    def _make_raw_model(self, version: XtceVersion) -> object:
        """Build the corresponding raw message reference."""
        return VERSION_MODULES[version].MessageRefType(message_ref="../Bus/Status")

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import a message reference."""
        self._assert_from_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export a message reference."""
        self._assert_to_xsdata(version)

    @pytest.mark.parametrize("ref", ["Message", "/System/Message", "../Bus/Message"])
    def test_accepts_paths(self, ref: str) -> None:
        """Accept absolute and relative references."""
        assert xtce.MessageRef.model_validate({"ref": ref}).ref == XtcePath(ref)

    @pytest.mark.parametrize("ref", ["", ".", "..", "/", "\t"])
    def test_rejects_invalid_paths(self, ref: str) -> None:
        """Reject malformed references."""
        with pytest.raises(ValidationError) as error:
            xtce.MessageRef(ref=XtcePath(ref))
        assert error.value.errors()[0]["loc"] == ("ref",)

    def test_requires_ref(self) -> None:
        """Require a message reference."""
        with pytest.raises(ValidationError) as error:
            xtce.MessageRef.model_validate({})
        assert error.value.errors()[0]["loc"] == ("ref",)


class TestService:
    """Test `xtce.Service`."""

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    @pytest.mark.parametrize("kind", ["message", "container"])
    def test_from_xsdata(self, version: XtceVersion, kind: str) -> None:
        """Import each reference alternative in order."""
        assert xtce.Service.from_xsdata(
            _raw_service(version, kind), version
        ) == _service(kind)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    @pytest.mark.parametrize("kind", ["message", "container"])
    def test_to_xsdata(self, version: XtceVersion, kind: str) -> None:
        """Export each reference alternative in order."""
        assert _service(kind).to_xsdata(version) == _raw_service(version, kind)

    @pytest.mark.parametrize("first_kind", ["message", "container"])
    def test_rejects_mixed_refs(self, first_kind: str) -> None:
        """Reject mixed message and container references on construction."""
        message = xtce.MessageRef(ref=XtcePath("Message"))
        container = xtce.ContainerRef(ref=XtcePath("Container"))
        refs = [message, container] if first_kind == "message" else [container, message]
        with pytest.raises(ValidationError) as error:
            xtce.Service.model_validate({"name": "Mixed", "refs": refs})
        assert any(e["loc"][0] == "refs" for e in error.value.errors())

    def test_rejects_invalid_ref_member(self) -> None:
        """Reject an invalid item in the reference list."""
        with pytest.raises(ValidationError) as error:
            xtce.Service.model_validate({"name": "Routes", "refs": [42]})
        assert any(e["loc"][0] == "refs" for e in error.value.errors())

    def test_rejects_other_reference_models(self) -> None:
        """Do not reinterpret another XTCE reference as a service reference."""
        with pytest.raises(ValidationError) as error:
            xtce.Service.model_validate(
                {"name": "Routes", "refs": [xtce.ParameterRef(ref=XtcePath("P"))]}
            )
        assert any(e["loc"][0] == "refs" for e in error.value.errors())

    @pytest.mark.parametrize("kind", ["message", "container"])
    @pytest.mark.parametrize("typed_first", [False, True])
    def test_typed_ref_selects_kind_for_mapping(
        self, kind: str, typed_first: bool
    ) -> None:
        """Preserve typed references when their siblings are mappings."""
        reference = (
            xtce.MessageRef(ref=XtcePath("Typed"))
            if kind == "message"
            else xtce.ContainerRef(ref=XtcePath("Typed"))
        )
        mapping = {"ref": "Mapped"}
        refs = [reference, mapping] if typed_first else [mapping, reference]
        model = xtce.Service.model_validate({"name": "Routes", "refs": refs})
        assert all(type(ref) is type(reference) for ref in model.refs)
        assert [str(ref.ref) for ref in model.refs] == (
            ["Typed", "Mapped"] if typed_first else ["Mapped", "Typed"]
        )

    def test_rejects_mixed_ref_generator(self) -> None:
        """Reject mixed references provided by an iterator."""
        refs = iter(
            [
                xtce.MessageRef(ref=XtcePath("Message")),
                xtce.ContainerRef(ref=XtcePath("Container")),
            ]
        )
        with pytest.raises(ValidationError):
            xtce.Service.model_validate({"name": "Routes", "refs": refs})

    def test_container_ref_generator_is_preserved(self) -> None:
        """Preserve container references supplied by a one-shot iterator."""
        refs = iter([xtce.ContainerRef(ref=XtcePath("Container"))])
        model = xtce.Service.model_validate({"name": "Routes", "refs": refs})
        assert model.refs == [xtce.ContainerRef(ref=XtcePath("Container"))]
        assert isinstance(model.refs[0], xtce.ContainerRef)

    def test_rejects_mixed_ref_assignment(self) -> None:
        """Reject mixed references assigned after construction."""
        model = _service("message")
        with pytest.raises(ValidationError):
            setattr(
                model,
                "refs",
                [
                    xtce.MessageRef(ref=XtcePath("Message")),
                    xtce.ContainerRef(ref=XtcePath("Container")),
                ],
            )

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    @pytest.mark.parametrize("policy", tuple(DowngradePolicy))
    def test_empty_refs_cannot_be_exported(
        self, version: XtceVersion, policy: DowngradePolicy
    ) -> None:
        """Reject a service without its required nonempty reference choice."""
        with pytest.raises(ValueError, match="refs"):
            xtce.Service(name="Empty").to_xsdata(version, policy)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_mixed_mutated_refs_cannot_be_exported(self, version: XtceVersion) -> None:
        """Reject a reference list made heterogeneous after construction."""
        model = xtce.Service(
            name="Mixed", refs=[xtce.MessageRef(ref=XtcePath("Message"))]
        )
        model.refs.append(xtce.ContainerRef(ref=XtcePath("Container")))  # type: ignore[reportArgumentType]
        with pytest.raises(ValueError, match="refs"):
            model.to_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    @pytest.mark.parametrize("kind", ["missing", "message", "container"])
    def test_rejects_missing_or_empty_raw_choice(
        self, version: XtceVersion, kind: str
    ) -> None:
        """Reject a missing choice or a reference set without entries."""
        module = VERSION_MODULES[version]
        legacy = version is XtceVersion.V1_1
        choice = None
        if kind == "message":
            choice = (
                module.ServiceType.MessageRefSet if legacy else module.MessageRefSetType
            )()
        elif kind == "container":
            choice = (
                module.ServiceType.ContainerRefSet
                if legacy
                else module.ContainerRefSetType
            )()
        raw = module.ServiceType(name="Empty", choice=choice)
        with pytest.raises(ValueError, match="refs|choice"):
            xtce.Service.from_xsdata(raw, version)


class TestSpaceSystem(VersionedModelTestMixin[xtce.SpaceSystem]):
    """Test `xtce.SpaceSystem`."""

    def _make_model(self) -> xtce.SpaceSystem:
        """Build a populated system."""
        return _system()

    def _make_raw_model(self, version: XtceVersion) -> object:
        """Build the corresponding raw system."""
        return _raw_system(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import metadata, services, descriptions, and hierarchy."""
        self._assert_from_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export metadata, services, descriptions, and hierarchy."""
        self._assert_to_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_xml_round_trip(self, version: XtceVersion) -> None:
        """Render schema-valid XML and restore the complete hierarchy."""
        model = _system()
        document = XmlSerializer().render(model.to_xsdata(version))  # type: ignore[reportUnknownMemberType]
        report = validate_xml(document.encode(), version)
        assert report.is_valid, report.summary()
        raw = XmlParser().from_string(document, VERSION_MODULES[version].SpaceSystem)  # type: ignore[reportUnknownMemberType]
        assert xtce.SpaceSystem.from_xsdata(raw, version) == model

    def test_mutable_defaults_are_independent(self) -> None:
        """Keep metadata and collections independent across systems."""
        first, second = xtce.SpaceSystem(name="First"), xtce.SpaceSystem(name="Second")
        first.telemetry_metadata.parameters.append(xtce.ParameterRef(ref=XtcePath("P")))
        first.command_metadata.meta_commands.append(xtce.MetaCommand(name="Command"))
        first.services.append(_service("message"))
        first.space_systems.append(xtce.SpaceSystem(name="Child"))
        assert second == xtce.SpaceSystem(name="Second")

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_default_metadata_is_omitted_and_restored(
        self, version: XtceVersion
    ) -> None:
        """Omit empty metadata in the root and children, restoring defaults on import."""
        module = VERSION_MODULES[version]
        model = xtce.SpaceSystem(
            name="Root", space_systems=[xtce.SpaceSystem(name="Child")]
        )
        raw = module.SpaceSystem(
            name="Root", space_system=[module.SpaceSystem(name="Child")]
        )
        assert model.to_xsdata(version) == raw
        assert xtce.SpaceSystem.from_xsdata(raw, version) == model

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_empty_nested_message_set_cannot_be_exported(
        self, version: XtceVersion
    ) -> None:
        """Reject a present message set without the schema-required messages."""
        model = xtce.SpaceSystem(
            name="Root",
            telemetry_metadata=xtce.TelemetryMetadata(
                message_set=xtce.MessageSet(name="Messages")
            ),
        )
        with pytest.raises(ValueError, match="messages"):
            model.to_xsdata(version)

    def test_legacy_nonempty_command_metadata_requires_commands(self) -> None:
        """Reject XTCE 1.1 command metadata without a required command set."""
        model = xtce.SpaceSystem(
            name="Root",
            command_metadata=xtce.CommandMetadata(
                parameters=[xtce.ParameterRef(ref=XtcePath("P"))]
            ),
        )
        with pytest.raises(ValueError, match="meta_commands"):
            model.to_xsdata(XtceVersion.V1_1)

    @pytest.mark.parametrize("field", ["services", "space_systems"])
    def test_rejects_invalid_collection_members(self, field: str) -> None:
        """Reject invalid members of system collections."""
        with pytest.raises(ValidationError) as error:
            xtce.SpaceSystem.model_validate({"name": "Root", field: [42]})
        assert any(e["loc"][:2] == (field, 0) for e in error.value.errors())

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_rejects_empty_raw_service_set(self, version: XtceVersion) -> None:
        """Reject a present service set without its required service."""
        module = VERSION_MODULES[version]
        set_type = (
            module.SpaceSystemType.ServiceSet
            if version is XtceVersion.V1_1
            else module.ServiceSetType
        )
        raw = module.SpaceSystem(name="Root", service_set=set_type())
        with pytest.raises(ValueError, match="services|service"):
            xtce.SpaceSystem.from_xsdata(raw, version)

    @pytest.mark.parametrize("system_type", tuple(xtce.SystemType))
    def test_v1_3_attributes(self, system_type: xtce.SystemType) -> None:
        """Preserve the 1.3 system type and other non-default attributes."""
        module = VERSION_MODULES[XtceVersion.V1_3]
        model = xtce.SpaceSystem(
            name="Root",
            system_type=system_type,
            asset_type="spacecraft",
            operational_status="active",
            base="https://example.org/xtce/",
        )
        raw = module.SpaceSystem(
            name="Root",
            system_type=module.SystemTypeType(system_type.value),
            asset_type="spacecraft",
            operational_status="active",
            base="https://example.org/xtce/",
        )
        assert model.to_xsdata(XtceVersion.V1_3) == raw
        assert xtce.SpaceSystem.from_xsdata(raw, XtceVersion.V1_3) == model

    @pytest.mark.parametrize("version", [XtceVersion.V1_1, XtceVersion.V1_2])
    @pytest.mark.parametrize("policy", tuple(DowngradePolicy))
    @pytest.mark.parametrize(
        ("field", "value"),
        [("system_type", xtce.SystemType.ASSET), ("asset_type", "spacecraft")],
    )
    def test_unsupported_v1_3_fields_obey_policy(
        self,
        version: XtceVersion,
        policy: DowngradePolicy,
        field: str,
        value: str,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Handle each unavailable 1.3 field according to downgrade policy."""
        model = xtce.SpaceSystem.model_validate({"name": "Root", field: value})
        with caplog.at_level(logging.WARNING, logger="xtce_lib.xtce._base"):
            if policy is DowngradePolicy.STRICT:
                with pytest.raises(XtceDowngradeError, match=field):
                    model.to_xsdata(version, policy)
            else:
                assert model.to_xsdata(version, policy) == VERSION_MODULES[
                    version
                ].SpaceSystem(name="Root")
        records = [r for r in caplog.records if field in r.message]
        assert len(records) == (0 if policy is DowngradePolicy.IGNORE else 1)
        if records:
            assert records[0].levelno == (
                logging.ERROR if policy is DowngradePolicy.STRICT else logging.WARNING
            )

    @pytest.mark.parametrize("policy", tuple(DowngradePolicy))
    def test_v1_2_base_is_exported(
        self, policy: DowngradePolicy, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Export xml:base without a downgrade in XTCE 1.2."""
        module = VERSION_MODULES[XtceVersion.V1_2]
        model = xtce.SpaceSystem(name="Root", base="https://example.org/xtce/")
        raw = module.SpaceSystem(name="Root", base="https://example.org/xtce/")
        with caplog.at_level(logging.WARNING, logger="xtce_lib.xtce._base"):
            assert model.to_xsdata(XtceVersion.V1_2, policy) == raw
        assert not caplog.records

    def test_v1_2_base_is_imported(self) -> None:
        """Import xml:base from XTCE 1.2."""
        module = VERSION_MODULES[XtceVersion.V1_2]
        raw = module.SpaceSystem(name="Root", base="https://example.org/xtce/")
        model = xtce.SpaceSystem(name="Root", base="https://example.org/xtce/")
        assert xtce.SpaceSystem.from_xsdata(raw, XtceVersion.V1_2) == model

    def test_v1_2_base_xml_round_trip(self) -> None:
        """Preserve xml:base in schema-valid XTCE 1.2 XML."""
        version = XtceVersion.V1_2
        model = xtce.SpaceSystem(name="Root", base="https://example.org/xtce/")
        document = XmlSerializer().render(model.to_xsdata(version))  # type: ignore[reportUnknownMemberType]
        report = validate_xml(document.encode(), version)
        assert report.is_valid, report.summary()
        raw = XmlParser().from_string(document, VERSION_MODULES[version].SpaceSystem)  # type: ignore[reportUnknownMemberType]
        assert xtce.SpaceSystem.from_xsdata(raw, version) == model

    @pytest.mark.parametrize("policy", tuple(DowngradePolicy))
    def test_v1_1_base_downgrade(
        self, policy: DowngradePolicy, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Apply downgrade policy when XTCE 1.1 cannot represent xml:base."""
        model = xtce.SpaceSystem(name="Root", base="https://example.org/xtce/")
        with caplog.at_level(logging.WARNING, logger="xtce_lib.xtce._base"):
            if policy is DowngradePolicy.STRICT:
                with pytest.raises(XtceDowngradeError, match="base"):
                    model.to_xsdata(XtceVersion.V1_1, policy)
            else:
                assert model.to_xsdata(XtceVersion.V1_1, policy) == VERSION_MODULES[
                    XtceVersion.V1_1
                ].SpaceSystem(name="Root")
        records = [r for r in caplog.records if "base" in r.message]
        assert len(records) == (0 if policy is DowngradePolicy.IGNORE else 1)
        if records:
            assert records[0].levelno == (
                logging.ERROR if policy is DowngradePolicy.STRICT else logging.WARNING
            )

    @pytest.mark.parametrize("version", [XtceVersion.V1_1, XtceVersion.V1_2])
    @pytest.mark.parametrize("policy", tuple(DowngradePolicy))
    def test_nested_downgrade_propagates(
        self,
        version: XtceVersion,
        policy: DowngradePolicy,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Apply the requested policy to unsupported fields in child systems."""
        model = xtce.SpaceSystem(
            name="Root",
            space_systems=[xtce.SpaceSystem(name="Child", asset_type="sensor")],
        )
        module = VERSION_MODULES[version]
        with caplog.at_level(logging.WARNING, logger="xtce_lib.xtce._base"):
            if policy is DowngradePolicy.STRICT:
                with pytest.raises(XtceDowngradeError, match="asset_type"):
                    model.to_xsdata(version, policy)
            else:
                assert model.to_xsdata(version, policy) == module.SpaceSystem(
                    name="Root", space_system=[module.SpaceSystem(name="Child")]
                )
        records = [r for r in caplog.records if "asset_type" in r.message]
        assert len(records) == (0 if policy is DowngradePolicy.IGNORE else 1)
        if records:
            assert records[0].levelno == (
                logging.ERROR if policy is DowngradePolicy.STRICT else logging.WARNING
            )

    def test_child_references_use_child_scope(self) -> None:
        """Resolve nested service references within the child system."""
        model = xtce.SpaceSystem(
            name="Root",
            space_systems=[
                xtce.SpaceSystem(
                    name="Child",
                    services=[
                        xtce.Service(
                            name="Routes",
                            refs=[xtce.ContainerRef(ref=XtcePath("Container"))],
                        )
                    ],
                )
            ],
        )
        registry = XtceRegistry()
        registry.register(
            XtcePath("/Root/Child/Container"),
            xtce.SequenceContainer(name="Container", entries=[]),
        )
        report = ValidationReport[XtceSemanticError](title="Semantic validation")
        model._run_semantic_validation(report, registry, XtcePath("/Root"))
        assert report.is_valid, report.summary()
