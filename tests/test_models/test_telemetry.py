"""Tests for the `xtce_lib.xtce.telemetry` module."""

import logging
import xml.etree.ElementTree as ET

import pytest
from constants import VERSION_MODULES, XtceTestVersions
from pydantic import ValidationError
from xsdata.formats.dataclass.parsers import XmlParser
from xsdata.formats.dataclass.serializers import XmlSerializer

from xtce_lib import DowngradePolicy, XtceDowngradeError, XtcePath, XtceVersion, xtce
from xtce_lib.xtce._base import XtceBaseModel


def _check_conversion(
    model: XtceBaseModel, raw: object, version: XtceVersion, direction: str
) -> None:
    """Compare conversions with an independently constructed raw object."""
    if direction == "import":
        assert type(model).from_xsdata(raw, version) == model
    elif direction == "export":
        assert model.to_xsdata(version) == raw
    else:
        assert type(model).from_xsdata(model.to_xsdata(version), version) == model


def _message(name: str, value: int, container: str) -> xtce.Message:
    """Build a message with a distinct comparison and container."""
    return xtce.Message(
        name=name,
        short_description="Telemetry message",
        match_criteria=xtce.MatchCriteria(
            criteria=xtce.Comparison(ref=XtcePath("/System/Mode"), value=value)
        ),
        container_ref=xtce.ContainerRef(ref=XtcePath(container)),
    )


def _raw_message(version: XtceVersion, name: str, value: int, container: str) -> object:
    """Build the corresponding message in the target schema."""
    module = VERSION_MODULES[version]
    legacy = version is XtceVersion.V1_1
    message_type = (
        module.TelemetryMetaDataType.MessageSet.Message
        if legacy
        else module.MessageType
    )
    return message_type(
        name=name,
        short_description="Telemetry message",
        match_criteria=module.MatchCriteriaType(
            choice=module.ComparisonType(parameter_ref="/System/Mode", value=str(value))
        ),
        **{
            "contain_ref" if legacy else "container_ref": module.ContainerRefType(
                container_ref=container
            )
        },
    )


def _messages() -> list[xtce.Message]:
    """Build two ordered messages."""
    return [
        _message("First", 7, "/System/PacketA"),
        _message("Second", 9, "../PacketB"),
    ]


def _raw_message_set(version: XtceVersion, **fields: object) -> object:
    """Build an ordered raw message set."""
    module = VERSION_MODULES[version]
    set_type = (
        module.TelemetryMetaDataType.MessageSet
        if version is XtceVersion.V1_1
        else module.MessageSetType
    )
    return set_type(
        name="Messages",
        message=[
            _raw_message(version, "First", 7, "/System/PacketA"),
            _raw_message(version, "Second", 9, "../PacketB"),
        ],
        **fields,
    )


class TestMessage:
    """Test `xtce.Message`."""

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    @pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
    def test_conversion(self, version: XtceVersion, direction: str) -> None:
        """Preserve the match, container reference, and description."""
        _check_conversion(
            _message("First", 7, "/System/PacketA"),
            _raw_message(version, "First", 7, "/System/PacketA"),
            version,
            direction,
        )

    @pytest.mark.parametrize("field", ["name", "match_criteria", "container_ref"])
    def test_requires_fields(self, field: str) -> None:
        """Require the message name, criteria, and container reference."""
        values: dict[str, object] = {
            "name": "First",
            "match_criteria": xtce.MatchCriteria(
                criteria=xtce.Comparison(ref=XtcePath("Mode"), value=7)
            ),
            "container_ref": xtce.ContainerRef(ref=XtcePath("Packet")),
        }
        del values[field]
        with pytest.raises(ValidationError) as error:
            xtce.Message.model_validate(values)
        assert any(
            e["loc"] == (field,) and e["type"] == "missing"
            for e in error.value.errors()
        )


class TestMessageSet:
    """Test `xtce.MessageSet`."""

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    @pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
    def test_ordered_messages(self, version: XtceVersion, direction: str) -> None:
        """Preserve ordered messages and an optional set name."""
        model = xtce.MessageSet(name="Messages", messages=_messages())
        _check_conversion(model, _raw_message_set(version), version, direction)

    @pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
    @pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
    def test_modern_description(self, version: XtceVersion, direction: str) -> None:
        """Preserve descriptions supported by modern message sets."""
        module = VERSION_MODULES[version]
        model = xtce.MessageSet(
            name="Messages",
            short_description="Routes",
            long_description="Telemetry routing",
            aliases=[xtce.Alias(namespace="OPS", alias="Routes")],
            ancillary_data=[xtce.AncillaryData(name="source", value="ops")],
            messages=_messages(),
        )
        raw = _raw_message_set(
            version,
            short_description="Routes",
            long_description="Telemetry routing",
            alias_set=module.AliasSetType(
                alias=[module.AliasType(name_space="OPS", alias="Routes")]
            ),
            ancillary_data_set=module.AncillaryDataSetType(
                ancillary_data=[module.AncillaryDataType(name="source", value="ops")]
            ),
        )
        _check_conversion(model, raw, version, direction)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    @pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
    def test_unnamed_set(self, version: XtceVersion, direction: str) -> None:
        """Preserve a set without an optional name."""
        module = VERSION_MODULES[version]
        set_type = (
            module.TelemetryMetaDataType.MessageSet
            if version is XtceVersion.V1_1
            else module.MessageSetType
        )
        model = xtce.MessageSet(messages=[_message("First", 7, "Packet")])
        raw = set_type(message=[_raw_message(version, "First", 7, "Packet")])
        _check_conversion(model, raw, version, direction)

    @pytest.mark.parametrize(
        "name", ["Power messages", "System/Routes", "", "Line\nBreak"]
    )
    @pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
    def test_legacy_unrestricted_name(self, name: str, direction: str) -> None:
        """Preserve unrestricted XTCE 1.1 message-set names."""
        module = VERSION_MODULES[XtceVersion.V1_1]
        model = xtce.MessageSet(name=name, messages=[_message("First", 7, "Packet")])
        raw = module.TelemetryMetaDataType.MessageSet(
            name=name,
            message=[_raw_message(XtceVersion.V1_1, "First", 7, "Packet")],
        )
        _check_conversion(model, raw, XtceVersion.V1_1, direction)

    @pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
    @pytest.mark.parametrize("policy", tuple(DowngradePolicy))
    @pytest.mark.parametrize(
        "name",
        [
            "Power messages",
            "System/Routes",
            "",
            "Line\nBreak",
            "Line\rBreak",
            "Tab\tName",
            "a.b",
            "a:b",
            "a[1]",
        ],
    )
    def test_modern_export_rejects_legacy_name(
        self, version: XtceVersion, policy: DowngradePolicy, name: str
    ) -> None:
        """Reject legacy names that are invalid in modern schemas."""
        model = xtce.MessageSet(name=name, messages=[_message("First", 7, "Packet")])
        with pytest.raises(ValueError, match="name"):
            model.to_xsdata(version, policy)

    @pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
    @pytest.mark.parametrize(
        "name",
        ["Power messages", "System/Routes", "", "Line\nBreak", "Line\rBreak", "a[1]"],
    )
    def test_modern_import_rejects_invalid_name(
        self, version: XtceVersion, name: str
    ) -> None:
        """Reject invalid modern raw message-set names."""
        module = VERSION_MODULES[version]
        raw = module.MessageSetType(
            name=name, message=[_raw_message(version, "First", 7, "Packet")]
        )
        with pytest.raises(ValueError, match="name"):
            xtce.MessageSet.from_xsdata(raw, version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    @pytest.mark.parametrize("policy", tuple(DowngradePolicy))
    def test_empty_set_cannot_be_exported(
        self, version: XtceVersion, policy: DowngradePolicy
    ) -> None:
        """Reject a message set without the schema-required message."""
        with pytest.raises(ValueError, match="messages"):
            xtce.MessageSet(name="Messages").to_xsdata(version, policy)

    @pytest.mark.parametrize(
        ("field", "value"),
        [
            ("short_description", "Routes"),
            ("long_description", "Telemetry routing"),
            ("aliases", [xtce.Alias(namespace="OPS", alias="Routes")]),
            ("ancillary_data", [xtce.AncillaryData(name="source", value="ops")]),
        ],
    )
    @pytest.mark.parametrize("policy", tuple(DowngradePolicy))
    def test_legacy_description_downgrade(
        self,
        field: str,
        value: object,
        policy: DowngradePolicy,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Apply downgrade policies to message-set metadata unavailable in 1.1."""
        model = xtce.MessageSet.model_validate(
            {"name": "Messages", "messages": _messages(), field: value}
        )
        if policy is DowngradePolicy.STRICT:
            with pytest.raises(XtceDowngradeError, match=field):
                model.to_xsdata(XtceVersion.V1_1, policy)
            return
        with caplog.at_level(logging.WARNING, logger="xtce_lib.xtce._base"):
            assert model.to_xsdata(XtceVersion.V1_1, policy) == _raw_message_set(
                XtceVersion.V1_1
            )
        warnings = [
            r.getMessage() for r in caplog.records if r.levelno == logging.WARNING
        ]
        assert len(warnings) == (1 if policy is DowngradePolicy.WARN else 0)
        if warnings:
            assert field in warnings[0]


class TestTelemetryMetadata:
    """Test `xtce.TelemetryMetadata`."""

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    @pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
    def test_empty_metadata(self, version: XtceVersion, direction: str) -> None:
        """Preserve absent optional sets."""
        _check_conversion(
            xtce.TelemetryMetadata(),
            VERSION_MODULES[version].TelemetryMetaDataType(),
            version,
            direction,
        )

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_nested_empty_message_set_cannot_be_exported(
        self, version: XtceVersion
    ) -> None:
        """Reject a present message set with no messages when nested."""
        model = xtce.TelemetryMetadata(message_set=xtce.MessageSet(name="Messages"))
        with pytest.raises(ValueError, match="messages"):
            model.to_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_stream_and_algorithm_xml_round_trip(self, version: XtceVersion) -> None:
        """Serialize both choice sets using their schema element names."""
        model = xtce.TelemetryMetadata(
            streams=[
                xtce.CustomStream(
                    name="Custom",
                    encoding_algorithm=xtce.InputAlgorithm(name="Encode"),
                    decoding_algorithm=xtce.InputOutputAlgorithm(name="Decode"),
                    encoded_stream_ref=xtce.StreamRef(ref=XtcePath("Encoded")),
                    decoded_stream_ref=xtce.StreamRef(ref=XtcePath("Decoded")),
                )
            ],
            algorithms=[xtce.InputOutputTriggerAlgorithm(name="Transform")],
        )
        document = XmlSerializer().render(model.to_xsdata(version))  # type: ignore[reportUnknownMemberType]
        root = ET.fromstring(document)
        namespace = f"{{{version.value.namespace}}}"
        stream_set = root.find(f"{namespace}StreamSet")
        algorithm_set = root.find(f"{namespace}AlgorithmSet")
        assert stream_set is not None
        assert [element.tag for element in stream_set] == [f"{namespace}CustomStream"]
        assert algorithm_set is not None
        assert [element.tag for element in algorithm_set] == [
            f"{namespace}CustomAlgorithm"
        ]
        raw = XmlParser().from_string(  # type: ignore[reportUnknownMemberType]
            document, VERSION_MODULES[version].TelemetryMetaDataType
        )
        assert xtce.TelemetryMetadata.from_xsdata(raw, version) == model

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    @pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
    def test_parameters_containers_and_messages(
        self, version: XtceVersion, direction: str
    ) -> None:
        """Preserve parameter definitions, references, containers, and messages."""
        module = VERSION_MODULES[version]
        legacy = version is XtceVersion.V1_1
        model = xtce.TelemetryMetadata(
            parameters=[
                xtce.Parameter(
                    name="Voltage", parameter_type_ref=XtcePath("VoltageType")
                ),
                xtce.ParameterRef(ref=XtcePath("/System/Shared")),
            ],
            containers=[
                xtce.SequenceContainer(
                    name="Packet",
                    entries=[xtce.ParameterRefEntry(parameter_ref=XtcePath("Voltage"))],
                )
            ],
            message_set=xtce.MessageSet(name="Messages", messages=_messages()),
        )
        parameter_type = (
            module.ParameterSetType.Parameter if legacy else module.ParameterType
        )
        raw = module.TelemetryMetaDataType(
            parameter_set=module.ParameterSetType(
                choice=[
                    parameter_type(name="Voltage", parameter_type_ref="VoltageType"),
                    module.ParameterRefType(parameter_ref="/System/Shared"),
                ]
            ),
            container_set=module.ContainerSetType(
                sequence_container=[
                    module.SequenceContainerType(
                        name="Packet",
                        entry_list=module.EntryListType(
                            choice=[
                                module.ParameterRefEntryType(parameter_ref="Voltage")
                            ]
                        ),
                        abstract=False,
                        idle_pattern=0,
                    )
                ]
            ),
            message_set=_raw_message_set(version),
        )
        _check_conversion(model, raw, version, direction)

    @pytest.mark.parametrize("policy", tuple(DowngradePolicy))
    def test_nested_legacy_array_bounds_downgrade(
        self, policy: DowngradePolicy, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Propagate downgrade policy to nested parameter types."""
        module = VERSION_MODULES[XtceVersion.V1_1]
        model = xtce.TelemetryMetadata(
            parameter_types=[
                xtce.ArrayParameter(
                    name="Samples",
                    array_type_ref=XtcePath("Element"),
                    dimensions=[xtce.Dimension(start_index=1, end_index=3)],
                )
            ]
        )
        if policy is DowngradePolicy.STRICT:
            with pytest.raises(XtceDowngradeError, match="dimensions"):
                model.to_xsdata(XtceVersion.V1_1, policy)
            return
        raw = module.TelemetryMetaDataType(
            parameter_type_set=module.ParameterTypeSetType(
                choice=[
                    module.ArrayDataTypeType(
                        name="Samples", array_type_ref="Element", number_of_dimensions=1
                    )
                ]
            )
        )
        with caplog.at_level(logging.WARNING, logger="xtce_lib.xtce._base"):
            assert model.to_xsdata(XtceVersion.V1_1, policy) == raw
        warnings = [
            r.getMessage() for r in caplog.records if r.levelno == logging.WARNING
        ]
        assert len(warnings) == (1 if policy is DowngradePolicy.WARN else 0)
        if warnings:
            assert "dimensions" in warnings[0]

    @pytest.mark.parametrize("policy", tuple(DowngradePolicy))
    def test_nested_message_set_downgrade(
        self, policy: DowngradePolicy, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Propagate downgrade policy to a nested message set."""
        module = VERSION_MODULES[XtceVersion.V1_1]
        model = xtce.TelemetryMetadata(
            message_set=xtce.MessageSet(
                name="Messages", short_description="Routes", messages=_messages()
            )
        )
        if policy is DowngradePolicy.STRICT:
            with pytest.raises(XtceDowngradeError, match="short_description"):
                model.to_xsdata(XtceVersion.V1_1, policy)
            return
        raw = module.TelemetryMetaDataType(
            message_set=_raw_message_set(XtceVersion.V1_1)
        )
        with caplog.at_level(logging.WARNING, logger="xtce_lib.xtce._base"):
            assert model.to_xsdata(XtceVersion.V1_1, policy) == raw
        warnings = [
            r.getMessage() for r in caplog.records if r.levelno == logging.WARNING
        ]
        assert len(warnings) == (1 if policy is DowngradePolicy.WARN else 0)
        if warnings:
            assert "short_description" in warnings[0]

    @pytest.mark.parametrize(
        "field",
        ["parameter_types", "parameters", "containers", "streams", "algorithms"],
    )
    def test_rejects_invalid_set_members(self, field: str) -> None:
        """Reject invalid members in each metadata collection."""
        with pytest.raises(ValidationError) as error:
            xtce.TelemetryMetadata.model_validate({field: [42]})
        assert any(e["loc"][:2] == (field, 0) for e in error.value.errors())

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    @pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
    def test_parameter_type_choices(self, version: XtceVersion, direction: str) -> None:
        """Preserve each parameter type and the ordering of the choice set."""
        module = VERSION_MODULES[version]
        legacy = version is XtceVersion.V1_1
        primitive_types = [
            xtce.StringParameter,
            xtce.IntegerParameter,
            xtce.FloatParameter,
            xtce.BinaryParameter,
            xtce.BooleanParameter,
        ]
        model_types: list[
            xtce.IntegerParameter
            | xtce.FloatParameter
            | xtce.StringParameter
            | xtce.BinaryParameter
            | xtce.BooleanParameter
            | xtce.EnumeratedParameter
            | xtce.ArrayParameter
            | xtce.AggregateParameter
            | xtce.RelativeTimeParameter
            | xtce.AbsoluteTimeParameter
        ] = [typ(name=typ.__name__, encoding_type=None) for typ in primitive_types]
        model_types.extend(
            [
                xtce.EnumeratedParameter(
                    name="Enum",
                    encoding_type=None,
                    enumerations=[xtce.ValueEnumeration(value=1, label="On")],
                ),
                xtce.ArrayParameter(
                    name="Array",
                    array_type_ref=XtcePath("Element"),
                    dimensions=(
                        [None]
                        if legacy
                        else [xtce.Dimension(start_index=0, end_index=3)]
                    ),
                ),
                xtce.AggregateParameter(
                    name="Aggregate",
                    members=[xtce.Member(name="field", type_ref=XtcePath("Element"))],
                ),
                xtce.RelativeTimeParameter(
                    name="Relative",
                    encoding=xtce.TimeEncoding(
                        encoding_type=xtce.IntegerDataEncoding(size_in_bits=8)
                    ),
                ),
                xtce.AbsoluteTimeParameter(
                    name="Absolute",
                    encoding=xtce.TimeEncoding(
                        encoding_type=xtce.IntegerDataEncoding(size_in_bits=8)
                    ),
                ),
            ]
        )
        unit_set = module.BaseDataType.UnitSet() if legacy else module.UnitSetType()
        raw_types: list[object] = []
        for typ in primitive_types:
            raw_type = (
                getattr(module.ParameterTypeSetType, typ.__name__ + "Type")
                if legacy
                else getattr(module, typ.__name__ + "Type")
            )
            extra: dict[str, object] = {}
            if legacy and typ in (xtce.IntegerParameter, xtce.FloatParameter):
                extra["valid_range_applies_to_calibrated"] = None
            raw_types.append(raw_type(name=typ.__name__, unit_set=unit_set, **extra))
        enum_type = (
            module.ParameterTypeSetType.EnumeratedParameterType
            if legacy
            else module.EnumeratedParameterType
        )
        enum_list_type = (
            module.EnumeratedDataType.EnumerationList
            if legacy
            else module.EnumerationListType
        )
        raw_types.append(
            enum_type(
                name="Enum",
                unit_set=unit_set,
                enumeration_list=enum_list_type(
                    enumeration=[module.ValueEnumerationType(value=1, label="On")]
                ),
            )
        )
        if legacy:
            raw_types.extend(
                [
                    module.ArrayDataTypeType(
                        name="Array", array_type_ref="Element", number_of_dimensions=1
                    ),
                    module.AggregateDataType(
                        name="Aggregate",
                        member_list=module.AggregateDataType.MemberList(
                            member=[
                                module.AggregateDataType.MemberList.Member(
                                    name="field", type_ref="Element"
                                )
                            ]
                        ),
                    ),
                ]
            )
            time_types = [
                module.ParameterTypeSetType.RelativeTimeParameterType,
                module.AbsoluteTimeDataType,
            ]
            encoding_type = module.BaseTimeDataType.Encoding
        else:
            raw_types.extend(
                [
                    module.ArrayParameterType(
                        name="Array",
                        array_type_ref="Element",
                        dimension_list=module.DimensionListType(
                            dimension=[
                                module.DimensionType(
                                    starting_index=module.IntegerValueType(choice=0),
                                    ending_index=module.IntegerValueType(choice=3),
                                )
                            ]
                        ),
                    ),
                    module.AggregateParameterType(
                        name="Aggregate",
                        member_list=module.MemberListType(
                            member=[module.MemberType(name="field", type_ref="Element")]
                        ),
                    ),
                ]
            )
            time_types = [
                module.RelativeTimeParameterType,
                module.AbsoluteTimeParameterType,
            ]
            encoding_type = module.EncodingType
        raw_types.extend(
            [
                typ(
                    name=name,
                    encoding=encoding_type(
                        choice=module.IntegerDataEncodingType(size_in_bits=8)
                    ),
                )
                for typ, name in zip(time_types, ["Relative", "Absolute"])
            ]
        )
        model = xtce.TelemetryMetadata(parameter_types=model_types)
        raw = module.TelemetryMetaDataType(
            parameter_type_set=module.ParameterTypeSetType(choice=raw_types)
        )
        _check_conversion(model, raw, version, direction)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    @pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
    def test_stream_choices(self, version: XtceVersion, direction: str) -> None:
        """Preserve each stream choice and its order."""
        module = VERSION_MODULES[version]
        legacy = version is XtceVersion.V1_1
        model = xtce.TelemetryMetadata(
            streams=[
                xtce.FixedFrameStream(
                    name="Fixed",
                    ref=xtce.ContainerRef(ref=XtcePath("Packet")),
                    sync_strategy=xtce.FixedFrameSyncStrategy(
                        sync_pattern=xtce.SyncPattern(
                            pattern=b"\xaa", pattern_length_in_bits=8
                        )
                    ),
                    frame_length_bits=128,
                ),
                xtce.VariableFrameStream(
                    name="Variable",
                    ref=xtce.ServiceRef(ref=XtcePath("Service")),
                    sync_strategy=xtce.VariableFrameSyncStrategy(flag=xtce.Flag()),
                ),
                xtce.CustomStream(
                    name="Custom",
                    encoding_algorithm=xtce.InputAlgorithm(name="Encode"),
                    decoding_algorithm=xtce.InputOutputAlgorithm(name="Decode"),
                    encoded_stream_ref=xtce.StreamRef(ref=XtcePath("Encoded")),
                    decoded_stream_ref=xtce.StreamRef(ref=XtcePath("Decoded")),
                ),
            ]
        )
        fixed_strategy = (
            module.FixedFrameStreamType.SyncStrategy
            if legacy
            else module.FixedFrameSyncStrategyType
        )
        pattern_type = (
            module.FixedFrameStreamType.SyncStrategy.SyncPattern
            if legacy
            else module.SyncPatternType
        )
        variable_strategy = (
            module.VariableFrameStreamType.SyncStrategy
            if legacy
            else module.VariableFrameSyncStrategyType
        )
        flag_type = (
            module.VariableFrameStreamType.SyncStrategy.Flag
            if legacy
            else module.FlagType
        )
        raw = module.TelemetryMetaDataType(
            stream_set=module.StreamSetType(
                choice=[
                    module.FixedFrameStreamType(
                        name="Fixed",
                        choice=module.ContainerRefType(container_ref="Packet"),
                        sync_strategy=fixed_strategy(
                            sync_pattern=pattern_type(
                                pattern=b"\xaa", pattern_length_in_bits=8
                            )
                        ),
                        frame_length_in_bits=128,
                    ),
                    module.VariableFrameStreamType(
                        name="Variable",
                        choice=module.ServiceRefType(service_ref="Service"),
                        sync_strategy=variable_strategy(flag=flag_type()),
                    ),
                    module.CustomStreamType(
                        name="Custom",
                        encoding_algorithm=module.InputAlgorithmType(name="Encode"),
                        decoding_algorithm=module.InputOutputAlgorithmType(
                            name="Decode", thread=False
                        ),
                        encoded_stream_ref="Encoded",
                        decoded_stream_ref="Decoded",
                    ),
                ]
            )
        )
        _check_conversion(model, raw, version, direction)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    @pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
    def test_algorithm_choices(self, version: XtceVersion, direction: str) -> None:
        """Preserve triggered and mathematical algorithms in order."""
        module = VERSION_MODULES[version]
        legacy = version is XtceVersion.V1_1
        trigger_type = (
            module.TriggerSetType.OnParameterUpdateTrigger
            if legacy
            else module.OnParameterUpdateTriggerType
        )
        operation_type = (
            module.MathAlgorithmType.MathOperation
            if legacy
            else module.TriggeredMathOperationType
        )
        model = xtce.TelemetryMetadata(
            algorithms=[
                xtce.InputOutputTriggerAlgorithm(name="Transform", thread=True),
                xtce.MathAlgorithm(
                    name="Calculate",
                    math_operation=xtce.TriggeredMathOperation(
                        operation=[xtce.ParameterInstanceRef(ref=XtcePath("Input"))],
                        trigger_set=xtce.TriggerSet(
                            triggers=[
                                xtce.OnParameterUpdateTrigger(ref=XtcePath("Input"))
                            ]
                        ),
                        output_parameter_ref=XtcePath("Result"),
                    ),
                ),
            ]
        )
        raw = module.TelemetryMetaDataType(
            algorithm_set=module.AlgorithmSetType(
                choice=[
                    module.InputOutputTriggerAlgorithmType(
                        name="Transform", thread=True
                    ),
                    module.MathAlgorithmType(
                        name="Calculate",
                        math_operation=operation_type(
                            choice=[
                                module.ParameterInstanceRefType(parameter_ref="Input")
                            ],
                            trigger_set=module.TriggerSetType(
                                choice=[trigger_type(parameter_ref="Input")]
                            ),
                            output_parameter_ref="Result",
                        ),
                    ),
                ]
            )
        )
        _check_conversion(model, raw, version, direction)
