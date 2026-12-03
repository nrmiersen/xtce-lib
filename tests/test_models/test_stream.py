"""Tests for the `xtce_lib.xtce.stream` module."""

import pytest
from constants import VERSION_MODULES, XtceTestVersions
from pydantic import ValidationError

from xtce_lib import DowngradePolicy, XtcePath, XtceUnsupportedError, XtceVersion, xtce
from xtce_lib.xtce._base import XtceBaseModel


def _check_conversion(
    model: XtceBaseModel, raw: object, version: XtceVersion, direction: str
) -> None:
    """Compare conversions with an independently constructed object."""
    if direction == "import":
        assert type(model).from_xsdata(raw, version) == model
    elif direction == "export":
        assert model.to_xsdata(version) == raw
    else:
        assert type(model).from_xsdata(model.to_xsdata(version), version) == model


def _pattern() -> xtce.SyncPattern:
    """Build a sync pattern with distinct mask and length values."""
    return xtce.SyncPattern(
        pattern=b"\xaa\x55",
        bit_location_from_start_of_container=-3,
        mask=b"\xf0\x0f",
        mask_length_in_bits=12,
        pattern_length_in_bits=15,
    )


def _raw_pattern(version: XtceVersion) -> object:
    """Build the corresponding versioned sync pattern."""
    module = VERSION_MODULES[version]
    raw_type = (
        module.FixedFrameStreamType.SyncStrategy.SyncPattern
        if version is XtceVersion.V1_1
        else module.SyncPatternType
    )
    return raw_type(
        pattern=b"\xaa\x55",
        bit_location_from_start_of_container=-3,
        mask=b"\xf0\x0f",
        mask_length_in_bits=12,
        pattern_length_in_bits=15,
    )


def _auto_invert() -> xtce.AutoInvert:
    """Build an auto-invert configuration with an algorithm."""
    return xtce.AutoInvert(
        invert_algorithm=xtce.InputAlgorithm(name="Invert"),
        bad_frames_to_auto_invert=17,
    )


def _raw_auto_invert(version: XtceVersion) -> object:
    """Build the corresponding versioned auto-invert configuration."""
    module = VERSION_MODULES[version]
    raw_type = (
        module.SyncStrategyType.AutoInvert
        if version is XtceVersion.V1_1
        else module.AutoInvertType
    )
    return raw_type(
        invert_algorithm=module.InputAlgorithmType(name="Invert"),
        bad_frames_to_auto_invert=17,
    )


def _flag() -> xtce.Flag:
    """Build a non-default flag."""
    return xtce.Flag(flag_size_bits=9, flag_bit_type=xtce.FlagBit.ZEROS)


def _raw_flag(version: XtceVersion) -> object:
    """Build the corresponding versioned flag."""
    module = VERSION_MODULES[version]
    if version is XtceVersion.V1_1:
        return module.VariableFrameStreamType.SyncStrategy.Flag(
            flag_size_in_bits=9, flag_bit_type=module.FlagFlagBitType.ZEROS
        )
    return module.FlagType(flag_size_in_bits=9, flag_bit_type=module.FlagBitType.ZEROS)


def _fixed_strategy() -> xtce.FixedFrameSyncStrategy:
    """Build a fixed strategy with distinct transition counts."""
    return xtce.FixedFrameSyncStrategy(
        auto_invert=_auto_invert(),
        verify_to_lock_good_frames=7,
        check_to_lock_good_frames=3,
        max_bit_errors_in_sync_pattern=2,
        sync_pattern=_pattern(),
    )


def _variable_strategy() -> xtce.VariableFrameSyncStrategy:
    """Build a variable strategy with distinct transition counts."""
    return xtce.VariableFrameSyncStrategy(
        auto_invert=_auto_invert(),
        verify_to_lock_good_frames=7,
        check_to_lock_good_frames=3,
        max_bit_errors_in_sync_pattern=2,
        flag=_flag(),
    )


def _raw_strategy(version: XtceVersion, *, fixed: bool) -> object:
    """Build a versioned fixed or variable synchronization strategy."""
    module = VERSION_MODULES[version]
    if version is XtceVersion.V1_1:
        raw_type = (
            module.FixedFrameStreamType.SyncStrategy
            if fixed
            else module.VariableFrameStreamType.SyncStrategy
        )
    else:
        raw_type = (
            module.FixedFrameSyncStrategyType
            if fixed
            else module.VariableFrameSyncStrategyType
        )
    choice = (
        {"sync_pattern": _raw_pattern(version)}
        if fixed
        else {"flag": _raw_flag(version)}
    )
    return raw_type(
        auto_invert=_raw_auto_invert(version),
        verify_to_lock_good_frames=7,
        check_to_lock_good_frames=3,
        max_bit_errors_in_sync_pattern=2,
        **choice,
    )


class TestCustomStream:
    """Test `xtce.CustomStream`."""

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    @pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
    def test_conversion(self, version: XtceVersion, direction: str) -> None:
        """Preserve algorithms, references, and non-default PCM settings."""
        module = VERSION_MODULES[version]
        pcm_type = (
            module.PcmstreamTypePcmType.BI_PHASE_M
            if version is XtceVersion.V1_1
            else module.Pcmtype.BI_PHASE_M
        )
        model = xtce.CustomStream(
            name="Custom",
            short_description="Processed stream",
            bit_rate_bps=1200.5,
            pcm_type=xtce.PcmType.BI_PHASE_M,
            inverted=True,
            encoding_algorithm=xtce.InputAlgorithm(name="Encode"),
            decoding_algorithm=xtce.InputOutputAlgorithm(name="Decode", thread=True),
            encoded_stream_ref=xtce.StreamRef(ref=XtcePath("Encoded")),
            decoded_stream_ref=xtce.StreamRef(ref=XtcePath("Decoded")),
        )
        raw = module.CustomStreamType(
            name="Custom",
            short_description="Processed stream",
            bit_rate_in_bps=1200.5,
            pcm_type=pcm_type,
            inverted=True,
            encoding_algorithm=module.InputAlgorithmType(name="Encode"),
            decoding_algorithm=module.InputOutputAlgorithmType(
                name="Decode", thread=True
            ),
            encoded_stream_ref="Encoded",
            decoded_stream_ref="Decoded",
        )
        _check_conversion(model, raw, version, direction)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    @pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
    @pytest.mark.parametrize("field", ["encoded", "decoded"])
    def test_path_qualified_stream_refs(
        self, version: XtceVersion, direction: str, field: str
    ) -> None:
        """Preserve a path-qualified reference in either stream field."""
        module = VERSION_MODULES[version]
        encoded = "/System/Encoded" if field == "encoded" else "Encoded"
        decoded = "../Decoded" if field == "decoded" else "Decoded"
        model = xtce.CustomStream(
            name="Custom",
            encoding_algorithm=xtce.InputAlgorithm(name="Encode"),
            decoding_algorithm=xtce.InputOutputAlgorithm(name="Decode"),
            encoded_stream_ref=xtce.StreamRef(ref=XtcePath(encoded)),
            decoded_stream_ref=xtce.StreamRef(ref=XtcePath(decoded)),
        )
        raw = module.CustomStreamType(
            name="Custom",
            encoding_algorithm=module.InputAlgorithmType(name="Encode"),
            decoding_algorithm=module.InputOutputAlgorithmType(
                name="Decode", thread=False
            ),
            encoded_stream_ref=encoded,
            decoded_stream_ref=decoded,
        )
        _check_conversion(model, raw, version, direction)

    @pytest.mark.parametrize(
        "field",
        [
            "encoding_algorithm",
            "decoding_algorithm",
            "encoded_stream_ref",
            "decoded_stream_ref",
        ],
    )
    def test_requires_custom_fields(self, field: str) -> None:
        """Require both algorithms and both stream references."""
        values: dict[str, object] = {
            "name": "Custom",
            "encoding_algorithm": xtce.InputAlgorithm(name="Encode"),
            "decoding_algorithm": xtce.InputOutputAlgorithm(name="Decode"),
            "encoded_stream_ref": xtce.StreamRef(ref=XtcePath("Encoded")),
            "decoded_stream_ref": xtce.StreamRef(ref=XtcePath("Decoded")),
        }
        del values[field]
        with pytest.raises(ValidationError) as error:
            xtce.CustomStream.model_validate(values)
        assert any(
            e["loc"] == (field,) and e["type"] == "missing"
            for e in error.value.errors()
        )


class TestFrameStream:
    """Test `xtce.FrameStream`."""

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    @pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
    @pytest.mark.parametrize("service", [False, True], ids=["container", "service"])
    def test_reference_choice(
        self, version: XtceVersion, direction: str, service: bool
    ) -> None:
        """Preserve the selected reference type and optional connecting stream."""
        module = VERSION_MODULES[version]
        ref = (
            xtce.ServiceRef(ref=XtcePath("/System/Service"))
            if service
            else xtce.ContainerRef(ref=XtcePath("/System/Container"))
        )
        raw_ref = (
            module.ServiceRefType(service_ref="/System/Service")
            if service
            else module.ContainerRefType(container_ref="/System/Container")
        )
        model = xtce.FrameStream(
            name="Frame", ref=ref, stream_ref=xtce.StreamRef(ref=XtcePath("../Link"))
        )
        raw = module.FrameStreamType(
            name="Frame",
            choice=raw_ref,
            stream_ref=module.StreamRefType(stream_ref="../Link"),
        )
        _check_conversion(model, raw, version, direction)

    def test_requires_reference(self) -> None:
        """Require a container or service reference."""
        with pytest.raises(ValidationError) as error:
            xtce.FrameStream.model_validate({"name": "Frame"})
        assert any(
            e["loc"] == ("ref",) and e["type"] == "missing"
            for e in error.value.errors()
        )

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_absent_connecting_stream(self, version: XtceVersion) -> None:
        """Keep an absent connecting stream absent."""
        module = VERSION_MODULES[version]
        raw = module.FrameStreamType(
            name="Frame", choice=module.ServiceRefType(service_ref="Service")
        )
        model = xtce.FrameStream(
            name="Frame", ref=xtce.ServiceRef(ref=XtcePath("Service"))
        )
        assert xtce.FrameStream.from_xsdata(raw, version) == model
        assert model.to_xsdata(version) == raw

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    @pytest.mark.parametrize("pcm_type", list(xtce.PcmType))
    def test_pcm_type_values(
        self, version: XtceVersion, pcm_type: xtce.PcmType
    ) -> None:
        """Preserve every supported PCM encoding."""
        module = VERSION_MODULES[version]
        raw_enum = (
            module.PcmstreamTypePcmType
            if version is XtceVersion.V1_1
            else module.Pcmtype
        )
        model = xtce.FrameStream(
            name="Frame",
            ref=xtce.ContainerRef(ref=XtcePath("Packet")),
            pcm_type=pcm_type,
        )
        raw = module.FrameStreamType(
            name="Frame",
            choice=module.ContainerRefType(container_ref="Packet"),
            pcm_type=raw_enum(pcm_type.value),
        )
        _check_conversion(model, raw, version, "import")
        _check_conversion(model, raw, version, "export")


class TestAutoInvert:
    """Test `xtce.AutoInvert`."""

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    @pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
    def test_conversion(self, version: XtceVersion, direction: str) -> None:
        """Preserve an invert algorithm and the failure threshold."""
        _check_conversion(_auto_invert(), _raw_auto_invert(version), version, direction)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_defaults_without_algorithm(self, version: XtceVersion) -> None:
        """Preserve the default threshold and absent optional algorithm."""
        module = VERSION_MODULES[version]
        raw_type = (
            module.SyncStrategyType.AutoInvert
            if version is XtceVersion.V1_1
            else module.AutoInvertType
        )
        model = xtce.AutoInvert()
        assert model.bad_frames_to_auto_invert == 1024
        assert model.invert_algorithm is None
        _check_conversion(model, raw_type(), version, "import")
        _check_conversion(model, raw_type(), version, "export")

    @pytest.mark.parametrize("value", [0, -1])
    def test_rejects_nonpositive_threshold(self, value: int) -> None:
        """Reject a nonpositive bad-frame threshold."""
        with pytest.raises(ValidationError) as error:
            xtce.AutoInvert(bad_frames_to_auto_invert=value)
        assert error.value.errors()[0]["loc"] == ("bad_frames_to_auto_invert",)

    def test_accepts_minimum_threshold(self) -> None:
        """Accept a threshold of one bad frame."""
        assert (
            xtce.AutoInvert(bad_frames_to_auto_invert=1).bad_frames_to_auto_invert == 1
        )


class TestSyncPattern:
    """Test `xtce.SyncPattern`."""

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    @pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
    def test_conversion(self, version: XtceVersion, direction: str) -> None:
        """Preserve pattern, mask, lengths, and signed offset."""
        _check_conversion(_pattern(), _raw_pattern(version), version, direction)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_optional_mask_absent(self, version: XtceVersion) -> None:
        """Preserve an absent mask and default offset."""
        module = VERSION_MODULES[version]
        raw_type = (
            module.FixedFrameStreamType.SyncStrategy.SyncPattern
            if version is XtceVersion.V1_1
            else module.SyncPatternType
        )
        model = xtce.SyncPattern(pattern=b"\xaa", pattern_length_in_bits=8)
        raw = raw_type(pattern=b"\xaa", pattern_length_in_bits=8)
        _check_conversion(model, raw, version, "import")
        _check_conversion(model, raw, version, "export")

    @pytest.mark.parametrize("field", ["pattern", "pattern_length_in_bits"])
    def test_requires_pattern_fields(self, field: str) -> None:
        """Require the pattern and its bit length."""
        values: dict[str, object] = {"pattern": b"\xaa", "pattern_length_in_bits": 8}
        del values[field]
        with pytest.raises(ValidationError) as error:
            xtce.SyncPattern.model_validate(values)
        assert any(
            e["loc"] == (field,) and e["type"] == "missing"
            for e in error.value.errors()
        )

    @pytest.mark.parametrize(
        ("field", "value"),
        [
            ("pattern", b""),
            ("pattern_length_in_bits", 0),
            ("pattern_length_in_bits", -1),
            ("mask_length_in_bits", 0),
            ("mask_length_in_bits", -1),
        ],
    )
    def test_rejects_invalid_pattern_fields(self, field: str, value: object) -> None:
        """Reject empty patterns and nonpositive bit lengths."""
        values: dict[str, object] = {
            "pattern": b"\xaa",
            "pattern_length_in_bits": 8,
            field: value,
        }
        with pytest.raises(ValidationError) as error:
            xtce.SyncPattern.model_validate(values)
        assert error.value.errors()[0]["loc"] == (field,)

    def test_accepts_minimum_bit_lengths(self) -> None:
        """Accept one-bit pattern and mask lengths."""
        model = xtce.SyncPattern(
            pattern=b"\x01", pattern_length_in_bits=1, mask_length_in_bits=1
        )
        assert model.pattern_length_in_bits == model.mask_length_in_bits == 1


class TestFlag:
    """Test `xtce.Flag`."""

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    @pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
    def test_conversion(self, version: XtceVersion, direction: str) -> None:
        """Preserve the flag size and bit type."""
        _check_conversion(_flag(), _raw_flag(version), version, direction)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_defaults(self, version: XtceVersion) -> None:
        """Preserve the default six one bits."""
        model = xtce.Flag()
        module = VERSION_MODULES[version]
        raw_type = (
            module.VariableFrameStreamType.SyncStrategy.Flag
            if version is XtceVersion.V1_1
            else module.FlagType
        )
        assert model.flag_size_bits == 6
        assert model.flag_bit_type is xtce.FlagBit.ONES
        _check_conversion(model, raw_type(), version, "import")
        _check_conversion(model, raw_type(), version, "export")

    @pytest.mark.parametrize("value", [0, -1])
    def test_rejects_nonpositive_size(self, value: int) -> None:
        """Reject a nonpositive flag size."""
        with pytest.raises(ValidationError) as error:
            xtce.Flag(flag_size_bits=value)
        assert error.value.errors()[0]["loc"] == ("flag_size_bits",)

    def test_accepts_one_bit(self) -> None:
        """Accept a one-bit flag."""
        assert xtce.Flag(flag_size_bits=1).flag_size_bits == 1

    def test_rejects_unknown_bit_type(self) -> None:
        """Reject a flag bit type outside the schema enumeration."""
        with pytest.raises(ValidationError) as error:
            xtce.Flag.model_validate({"flag_bit_type": "alternating"})
        assert error.value.errors()[0]["loc"] == ("flag_bit_type",)


@pytest.mark.parametrize("fixed", [True, False], ids=["fixed", "variable"])
@pytest.mark.parametrize("version", XtceTestVersions.ALL)
@pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
def test_sync_strategy_conversion(
    fixed: bool, version: XtceVersion, direction: str
) -> None:
    """Preserve nested synchronization data and distinct transition counts."""
    model = _fixed_strategy() if fixed else _variable_strategy()
    _check_conversion(model, _raw_strategy(version, fixed=fixed), version, direction)


@pytest.mark.parametrize(
    ("model_type", "required_field"),
    [
        (xtce.FixedFrameSyncStrategy, "sync_pattern"),
        (xtce.VariableFrameSyncStrategy, "flag"),
    ],
)
def test_sync_strategy_requires_marker(
    model_type: type[xtce.FixedFrameSyncStrategy]
    | type[xtce.VariableFrameSyncStrategy],
    required_field: str,
) -> None:
    """Require the synchronization marker for each strategy."""
    with pytest.raises(ValidationError) as error:
        model_type.model_validate({})
    assert any(
        e["loc"] == (required_field,) and e["type"] == "missing"
        for e in error.value.errors()
    )


@pytest.mark.parametrize("fixed", [True, False], ids=["fixed", "variable"])
@pytest.mark.parametrize(
    "field",
    [
        "verify_to_lock_good_frames",
        "check_to_lock_good_frames",
        "max_bit_errors_in_sync_pattern",
    ],
)
@pytest.mark.parametrize("value", [0, -1])
def test_sync_strategy_count_boundaries(fixed: bool, field: str, value: int) -> None:
    """Accept zero and reject negative synchronization counters."""
    values: dict[str, object] = (
        {"sync_pattern": _pattern()} if fixed else {"flag": _flag()}
    )
    values[field] = value
    model_type = (
        xtce.FixedFrameSyncStrategy if fixed else xtce.VariableFrameSyncStrategy
    )
    if value == 0:
        assert getattr(model_type.model_validate(values), field) == 0
    else:
        with pytest.raises(ValidationError) as error:
            model_type.model_validate(values)
        assert error.value.errors()[0]["loc"] == (field,)


@pytest.mark.parametrize("fixed", [True, False], ids=["fixed", "variable"])
@pytest.mark.parametrize("version", XtceTestVersions.ALL)
def test_sync_strategy_without_auto_invert(fixed: bool, version: XtceVersion) -> None:
    """Preserve an absent auto-invert configuration and default counters."""
    module = VERSION_MODULES[version]
    if fixed:
        model = xtce.FixedFrameSyncStrategy(sync_pattern=_pattern())
        raw_type = (
            module.FixedFrameStreamType.SyncStrategy
            if version is XtceVersion.V1_1
            else module.FixedFrameSyncStrategyType
        )
        raw = raw_type(sync_pattern=_raw_pattern(version))
    else:
        model = xtce.VariableFrameSyncStrategy(flag=_flag())
        raw_type = (
            module.VariableFrameStreamType.SyncStrategy
            if version is XtceVersion.V1_1
            else module.VariableFrameSyncStrategyType
        )
        raw = raw_type(flag=_raw_flag(version))
    _check_conversion(model, raw, version, "import")
    _check_conversion(model, raw, version, "export")


class TestFixedFrameStream:
    """Test `xtce.FixedFrameStream`."""

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    @pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
    def test_conversion(self, version: XtceVersion, direction: str) -> None:
        """Preserve frame length, aperture, PCM settings, and nested strategy."""
        module = VERSION_MODULES[version]
        pcm_type = (
            module.PcmstreamTypePcmType.NRZS
            if version is XtceVersion.V1_1
            else module.Pcmtype.NRZS
        )
        model = xtce.FixedFrameStream(
            name="Fixed",
            bit_rate_bps=2048.5,
            pcm_type=xtce.PcmType.NRZS,
            inverted=True,
            ref=xtce.ContainerRef(ref=XtcePath("/System/Packet")),
            stream_ref=xtce.StreamRef(ref=XtcePath("../Link")),
            sync_strategy=_fixed_strategy(),
            sync_aperture_bits=5,
            frame_length_bits=1024,
        )
        raw = module.FixedFrameStreamType(
            name="Fixed",
            bit_rate_in_bps=2048.5,
            pcm_type=pcm_type,
            inverted=True,
            choice=module.ContainerRefType(container_ref="/System/Packet"),
            stream_ref=module.StreamRefType(stream_ref="../Link"),
            sync_strategy=_raw_strategy(version, fixed=True),
            sync_aperture_in_bits=5,
            frame_length_in_bits=1024,
        )
        _check_conversion(model, raw, version, direction)

    @pytest.mark.parametrize("field", ["sync_strategy", "frame_length_bits"])
    def test_requires_fixed_frame_fields(self, field: str) -> None:
        """Require the sync strategy and frame length."""
        values: dict[str, object] = {
            "name": "Fixed",
            "ref": xtce.ContainerRef(ref=XtcePath("Packet")),
            "sync_strategy": _fixed_strategy(),
            "frame_length_bits": 1024,
        }
        del values[field]
        with pytest.raises(ValidationError) as error:
            xtce.FixedFrameStream.model_validate(values)
        assert any(
            e["loc"] == (field,) and e["type"] == "missing"
            for e in error.value.errors()
        )

    @pytest.mark.parametrize("value", [0, -1])
    def test_sync_aperture_boundary(self, value: int) -> None:
        """Accept zero and reject negative sync aperture."""
        values = {
            "name": "Fixed",
            "ref": xtce.ContainerRef(ref=XtcePath("Packet")),
            "sync_strategy": _fixed_strategy(),
            "frame_length_bits": 1024,
            "sync_aperture_bits": value,
        }
        if value == 0:
            assert xtce.FixedFrameStream.model_validate(values).sync_aperture_bits == 0
        else:
            with pytest.raises(ValidationError) as error:
                xtce.FixedFrameStream.model_validate(values)
            assert error.value.errors()[0]["loc"] == ("sync_aperture_bits",)


class TestVariableFrameStream:
    """Test `xtce.VariableFrameStream`."""

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    @pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
    def test_conversion(self, version: XtceVersion, direction: str) -> None:
        """Preserve a service reference and nested variable sync strategy."""
        module = VERSION_MODULES[version]
        model = xtce.VariableFrameStream(
            name="Variable",
            ref=xtce.ServiceRef(ref=XtcePath("/System/Service")),
            sync_strategy=_variable_strategy(),
        )
        raw = module.VariableFrameStreamType(
            name="Variable",
            choice=module.ServiceRefType(service_ref="/System/Service"),
            sync_strategy=_raw_strategy(version, fixed=False),
        )
        _check_conversion(model, raw, version, direction)

    def test_requires_strategy(self) -> None:
        """Require a variable frame synchronization strategy."""
        with pytest.raises(ValidationError) as error:
            xtce.VariableFrameStream.model_validate(
                {"name": "Variable", "ref": xtce.ServiceRef(ref=XtcePath("Service"))}
            )
        assert any(
            e["loc"] == ("sync_strategy",) and e["type"] == "missing"
            for e in error.value.errors()
        )


class TestRateInStream:
    """Test `xtce.RateInStream`."""

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    @pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
    def test_conversion(self, version: XtceVersion, direction: str) -> None:
        """Preserve the basis and distinct minimum and maximum rates."""
        module = VERSION_MODULES[version]
        basis = (
            module.RateInStreamTypeBasis.PER_CONTAINER_UPDATE
            if version is XtceVersion.V1_1
            else module.BasisType.PER_CONTAINER_UPDATE
        )
        model = xtce.RateInStream(
            basis=xtce.Basis.PER_CONTAINER_UPDATE, minimum_value=1.5, maximum_value=12.5
        )
        raw = module.RateInStreamType(
            basis=basis, minimum_value=1.5, maximum_value=12.5
        )
        _check_conversion(model, raw, version, direction)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_default_rate(self, version: XtceVersion) -> None:
        """Preserve the default basis and absent limits."""
        model = xtce.RateInStream()
        raw = VERSION_MODULES[version].RateInStreamType()
        assert model.basis is xtce.Basis.PER_SECOND
        assert model.minimum_value is None
        assert model.maximum_value is None
        _check_conversion(model, raw, version, "import")
        _check_conversion(model, raw, version, "export")

    def test_rejects_invalid_basis(self) -> None:
        """Reject a basis outside the schema enumeration."""
        with pytest.raises(ValidationError) as error:
            xtce.RateInStream.model_validate({"basis": "perMinute"})
        assert error.value.errors()[0]["loc"] == ("basis",)


class TestRateInStreamWithStreamName:
    """Test `xtce.RateInStreamWithStreamName`."""

    @pytest.mark.parametrize("version", XtceTestVersions.POST_V1_1)
    @pytest.mark.parametrize("direction", ["import", "export", "round_trip"])
    def test_conversion(self, version: XtceVersion, direction: str) -> None:
        """Preserve the named stream and its non-default rate."""
        module = VERSION_MODULES[version]
        model = xtce.RateInStreamWithStreamName(
            stream_ref=XtcePath("/System/Stream"),
            basis=xtce.Basis.PER_CONTAINER_UPDATE,
            minimum_value=1.5,
            maximum_value=12.5,
        )
        raw = module.RateInStreamWithStreamNameType(
            stream_ref="/System/Stream",
            basis=module.BasisType.PER_CONTAINER_UPDATE,
            minimum_value=1.5,
            maximum_value=12.5,
        )
        _check_conversion(model, raw, version, direction)

    def test_requires_stream_reference(self) -> None:
        """Require a stream reference."""
        with pytest.raises(ValidationError) as error:
            xtce.RateInStreamWithStreamName.model_validate({})
        assert any(
            e["loc"] == ("stream_ref",) and e["type"] == "missing"
            for e in error.value.errors()
        )

    def test_v1_1_import_unsupported(self) -> None:
        """Reject import of the unavailable XTCE 1.1 model."""
        with pytest.raises(XtceUnsupportedError):
            xtce.RateInStreamWithStreamName.from_xsdata(object(), XtceVersion.V1_1)

    @pytest.mark.parametrize("policy", tuple(DowngradePolicy))
    def test_v1_1_export_unsupported(self, policy: DowngradePolicy) -> None:
        """Reject export of the unavailable model under every policy."""
        model = xtce.RateInStreamWithStreamName(stream_ref=XtcePath("Stream"))
        with pytest.raises(XtceUnsupportedError):
            model.to_xsdata(XtceVersion.V1_1, policy)
