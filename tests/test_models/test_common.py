"""Tests for the `xtce_lib.xtce.common` module."""

import pytest
from _versioned_model_tests import VersionedModelTestMixin
from constants import VERSION_MODULES, XtceTestVersions
from pydantic import ValidationError

from xtce_lib import XtceVersion, xtce


def _make_raw_alias(version: XtceVersion, namespace: str, alias: str) -> object:
    """Build a version-specific raw alias."""
    module = VERSION_MODULES[version]
    raw_type = (
        module.AliasSetType.Alias if version is XtceVersion.V1_1 else module.AliasType
    )
    return raw_type(name_space=namespace, alias=alias)


def _make_raw_ancillary_data(
    version: XtceVersion, name: str, value: str, mime_type: str, href: str | None
) -> object:
    """Build a version-specific raw ancillary data item."""
    module = VERSION_MODULES[version]
    raw_type = (
        module.DescriptionType.AncillaryDataSet.AncillaryData
        if version is XtceVersion.V1_1
        else module.AncillaryDataType
    )
    return raw_type(name=name, value=value, mime_type=mime_type, href=href)


def _make_raw_ancillary_set(version: XtceVersion, items: list[object]) -> object:
    """Build an ancillary data set for the given version."""
    module = VERSION_MODULES[version]
    raw_type = (
        module.DescriptionType.AncillaryDataSet
        if version is XtceVersion.V1_1
        else module.AncillaryDataSetType
    )
    return raw_type(ancillary_data=items)


class TestAlias(VersionedModelTestMixin[xtce.Alias]):
    """Test `xtce.Alias`."""

    def _make_model(self) -> xtce.Alias:
        """Build an alias with distinct namespace and alias values."""
        return xtce.Alias(namespace="Bus", alias="BatteryVoltage")

    def _make_raw_model(self, version: XtceVersion) -> object:
        """Build the corresponding raw alias."""
        return _make_raw_alias(version, "Bus", "BatteryVoltage")

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import an alias from each version."""
        self._assert_from_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export an alias to each version."""
        self._assert_to_xsdata(version)

    def test_requires_namespace_and_alias(self) -> None:
        """Require both alias fields."""
        with pytest.raises(ValidationError) as error:
            xtce.Alias()  # type: ignore[reportCallIssue]

        assert {item["loc"] for item in error.value.errors()} == {
            ("namespace",),
            ("alias",),
        }
        assert all(item["type"] == "missing" for item in error.value.errors())

    def test_accepts_alias_without_name_restrictions(self) -> None:
        """Accept an alias containing characters forbidden in model names."""
        alias = "Battery Voltage: [1]/raw"

        assert xtce.Alias(namespace="Ground", alias=alias).alias == alias

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_round_trip(self, version: XtceVersion) -> None:
        """Preserve both alias fields through each version."""
        model = self._make_model()

        assert xtce.Alias.from_xsdata(model.to_xsdata(version), version) == model

    def test_json_schema_exposes_examples(self) -> None:
        """Expose documented namespace and alias examples in the schema."""
        properties = xtce.Alias.model_json_schema()["properties"]

        assert properties["namespace"]["examples"] == ["Bus", "Payload", "Ground"]
        assert properties["alias"]["examples"] == [
            "BatteryVoltage",
            "BusBatteryVoltage",
            "BattVolt",
        ]


class TestAncillaryData(VersionedModelTestMixin[xtce.AncillaryData]):
    """Test `xtce.AncillaryData`."""

    def _make_model(self) -> xtce.AncillaryData:
        """Build ancillary data with every field populated."""
        return xtce.AncillaryData(
            name="source",
            value='{"origin":"ground"}',
            mime_type="application/json",
            href="https://example.com/data",
        )

    def _make_raw_model(self, version: XtceVersion) -> object:
        """Build the corresponding raw ancillary data."""
        return _make_raw_ancillary_data(
            version,
            "source",
            '{"origin":"ground"}',
            "application/json",
            "https://example.com/data",
        )

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import all ancillary fields from each version."""
        self._assert_from_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export all ancillary fields to each version."""
        self._assert_to_xsdata(version)

    def test_defaults(self) -> None:
        """Default the value, MIME type, and URL."""
        model = xtce.AncillaryData(name="source")

        assert model.value == ""
        assert model.mime_type == "text/plain"
        assert model.href is None

    def test_requires_name(self) -> None:
        """Require an ancillary data name."""
        with pytest.raises(ValidationError) as error:
            xtce.AncillaryData()  # type: ignore[reportCallIssue]

        assert error.value.errors()[0]["loc"] == ("name",)
        assert error.value.errors()[0]["type"] == "missing"

    def test_rejects_non_string_value(self) -> None:
        """Reject a non-string ancillary data value."""
        with pytest.raises(ValidationError) as error:
            xtce.AncillaryData(name="source", value=42)  # type: ignore[arg-type]

        assert error.value.errors()[0]["loc"] == ("value",)
        assert error.value.errors()[0]["type"] == "string_type"

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_round_trip(self, version: XtceVersion) -> None:
        """Preserve populated ancillary fields through each version."""
        model = self._make_model()

        assert (
            xtce.AncillaryData.from_xsdata(model.to_xsdata(version), version) == model
        )

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_round_trip_defaults(self, version: XtceVersion) -> None:
        """Preserve default ancillary values through each version."""
        model = xtce.AncillaryData(name="source")

        assert (
            xtce.AncillaryData.from_xsdata(model.to_xsdata(version), version) == model
        )

    def test_json_schema_exposes_examples(self) -> None:
        """Expose documented ancillary data examples in the schema."""
        properties = xtce.AncillaryData.model_json_schema()["properties"]

        assert properties["name"]["examples"] == [
            "ContainerSize",
            "SizeRangeDict",
            "SizeRangeXml",
        ]
        assert properties["value"]["examples"] == [
            "123 bytes",
            '{"min_size": 1, "max_size": 10}',
            "<SizeRange><MinSize>1</MinSize><MaxSize>10</MaxSize></SizeRange>",
        ]
        assert properties["mime_type"]["examples"] == [
            "text/plain",
            "application/json",
            "application/xml",
        ]


class TestDescriptionBase(VersionedModelTestMixin[xtce.DescriptionBase]):
    """Test `xtce.DescriptionBase`."""

    def _make_model(self) -> xtce.DescriptionBase:
        """Build a description with distinct aliases and ancillary data."""
        return xtce.DescriptionBase(
            short_description="Battery voltage",
            long_description="Measured battery voltage.",
            aliases=[
                xtce.Alias(namespace="Bus", alias="Voltage"),
                xtce.Alias(namespace="Ground", alias="Battery"),
            ],
            ancillary_data=[
                xtce.AncillaryData(name="source", value="sensor"),
                xtce.AncillaryData(
                    name="units",
                    value="volts",
                    mime_type="application/json",
                    href="https://example.com/units",
                ),
            ],
        )

    def _make_raw_model(self, version: XtceVersion) -> object:
        """Build a raw description with independently constructed nested sets."""
        module = VERSION_MODULES[version]
        return module.DescriptionType(
            short_description="Battery voltage",
            long_description="Measured battery voltage.",
            alias_set=module.AliasSetType(
                alias=[
                    _make_raw_alias(version, "Bus", "Voltage"),
                    _make_raw_alias(version, "Ground", "Battery"),
                ]
            ),
            ancillary_data_set=_make_raw_ancillary_set(
                version,
                [
                    _make_raw_ancillary_data(
                        version, "source", "sensor", "text/plain", None
                    ),
                    _make_raw_ancillary_data(
                        version,
                        "units",
                        "volts",
                        "application/json",
                        "https://example.com/units",
                    ),
                ],
            ),
        )

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import description text and nested sets from each version."""
        self._assert_from_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export description text and nested sets to each version."""
        self._assert_to_xsdata(version)

    def test_defaults(self) -> None:
        """Default optional descriptions and nested collections."""
        model = xtce.DescriptionBase()

        assert model.short_description is None
        assert model.long_description is None
        assert model.aliases == []
        assert model.ancillary_data == []

    def test_default_collections_are_independent(self) -> None:
        """Keep default aliases and ancillary data independent between models."""
        first = xtce.DescriptionBase()
        second = xtce.DescriptionBase()

        first.aliases.append(xtce.Alias(namespace="Bus", alias="Voltage"))
        first.ancillary_data.append(xtce.AncillaryData(name="source"))

        assert second.aliases == []
        assert second.ancillary_data == []

    @pytest.mark.parametrize("length", (0, 80))
    def test_accepts_short_description_boundaries(self, length: int) -> None:
        """Accept short descriptions up to 80 characters."""
        description = "x" * length

        assert (
            xtce.DescriptionBase(short_description=description).short_description
            == description
        )

    def test_rejects_short_description_over_80_characters(self) -> None:
        """Reject a short description longer than 80 characters."""
        with pytest.raises(ValidationError) as error:
            xtce.DescriptionBase(short_description="x" * 81)

        assert error.value.errors()[0]["loc"] == ("short_description",)
        assert error.value.errors()[0]["type"] == "string_too_long"

    @pytest.mark.parametrize("field", ("aliases", "ancillary_data"))
    def test_rejects_invalid_nested_item(self, field: str) -> None:
        """Reject invalid items in either nested collection."""
        with pytest.raises(ValidationError) as error:
            xtce.DescriptionBase(**{field: [42]})  # type: ignore[arg-type]

        assert error.value.errors()[0]["loc"] == (field, 0)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_imports_empty_nested_sets(self, version: XtceVersion) -> None:
        """Normalize present but empty raw sets to empty collections."""
        module = VERSION_MODULES[version]
        raw = module.DescriptionType(
            alias_set=module.AliasSetType(alias=[]),
            ancillary_data_set=_make_raw_ancillary_set(version, []),
        )

        assert xtce.DescriptionBase.from_xsdata(raw, version) == xtce.DescriptionBase()

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_imports_absent_nested_sets(self, version: XtceVersion) -> None:
        """Normalize absent raw sets to empty collections."""
        raw = VERSION_MODULES[version].DescriptionType()

        assert xtce.DescriptionBase.from_xsdata(raw, version) == xtce.DescriptionBase()

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_exports_empty_nested_sets_as_absent(self, version: XtceVersion) -> None:
        """Omit empty alias and ancillary sets when exporting."""
        raw = xtce.DescriptionBase().to_xsdata(version)

        assert raw == VERSION_MODULES[version].DescriptionType()

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_round_trip(self, version: XtceVersion) -> None:
        """Preserve description text and nested collections through each version."""
        model = self._make_model()

        assert (
            xtce.DescriptionBase.from_xsdata(model.to_xsdata(version), version) == model
        )

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_round_trip_empty(self, version: XtceVersion) -> None:
        """Preserve an empty description through each version."""
        model = xtce.DescriptionBase()

        assert (
            xtce.DescriptionBase.from_xsdata(model.to_xsdata(version), version) == model
        )


class TestNameDescriptionBase(VersionedModelTestMixin[xtce.NameDescriptionBase]):
    """Test `xtce.NameDescriptionBase`."""

    def _make_model(self) -> xtce.NameDescriptionBase:
        """Build a named description."""
        return xtce.NameDescriptionBase(
            name="BatteryVoltage",
            short_description="Battery voltage",
            aliases=[xtce.Alias(namespace="Ground", alias="Battery")],
        )

    def _make_raw_model(self, version: XtceVersion) -> object:
        """Build the corresponding raw named description."""
        module = VERSION_MODULES[version]
        return module.NameDescriptionType(
            name="BatteryVoltage",
            short_description="Battery voltage",
            alias_set=module.AliasSetType(
                alias=[_make_raw_alias(version, "Ground", "Battery")]
            ),
        )

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import the name and inherited description from each version."""
        self._assert_from_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export the name and inherited description to each version."""
        self._assert_to_xsdata(version)

    def test_requires_name(self) -> None:
        """Require a name."""
        with pytest.raises(ValidationError) as error:
            xtce.NameDescriptionBase()  # type: ignore[reportCallIssue]

        assert error.value.errors()[0]["loc"] == ("name",)
        assert error.value.errors()[0]["type"] == "missing"

    @pytest.mark.parametrize("name", ("BatteryVoltage", "setSpeed", "unit-1", "_"))
    def test_accepts_valid_names(self, name: str) -> None:
        """Accept names matching the required-name pattern."""
        assert xtce.NameDescriptionBase(name=name).name == name

    @pytest.mark.parametrize(
        "name", ("", ".", "..", "/", "Battery Voltage", "Battery:Voltage", "[name]")
    )
    def test_rejects_invalid_names(self, name: str) -> None:
        """Reject empty names and names containing reserved characters."""
        with pytest.raises(ValidationError) as error:
            xtce.NameDescriptionBase(name=name)

        assert error.value.errors()[0]["loc"] == ("name",)
        assert error.value.errors()[0]["type"] == "string_pattern_mismatch"

    def test_json_schema_exposes_pattern_and_examples(self) -> None:
        """Expose the required-name pattern and examples in the schema."""
        name = xtce.NameDescriptionBase.model_json_schema()["properties"]["name"]

        assert name["pattern"] == r"^[^./:\[\] ]+$"
        assert name["examples"] == [
            "BatteryVoltage",
            "setSpeed",
            "uint8",
            "ConkSat-1",
            "Commanding",
        ]

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_round_trip(self, version: XtceVersion) -> None:
        """Preserve the name and inherited description through each version."""
        model = self._make_model()

        assert (
            xtce.NameDescriptionBase.from_xsdata(model.to_xsdata(version), version)
            == model
        )


class TestOptionalNameDescriptionBase(
    VersionedModelTestMixin[xtce.OptionalNameDescriptionBase]
):
    """Test `xtce.OptionalNameDescriptionBase`."""

    def _make_model(self) -> xtce.OptionalNameDescriptionBase:
        """Build a description with an optional name supplied."""
        return xtce.OptionalNameDescriptionBase(
            name="SpeedCommandVerifier",
            short_description="Verify speed",
            aliases=[xtce.Alias(namespace="Ground", alias="SpeedCheck")],
        )

    def _make_raw_model(self, version: XtceVersion) -> object:
        """Build the corresponding raw optional-name description."""
        module = VERSION_MODULES[version]
        return module.OptionalNameDescriptionType(
            name="SpeedCommandVerifier",
            short_description="Verify speed",
            alias_set=module.AliasSetType(
                alias=[_make_raw_alias(version, "Ground", "SpeedCheck")]
            ),
        )

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_from_xsdata(self, version: XtceVersion) -> None:
        """Import the optional name and inherited description from each version."""
        self._assert_from_xsdata(version)

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_to_xsdata(self, version: XtceVersion) -> None:
        """Export the optional name and inherited description to each version."""
        self._assert_to_xsdata(version)

    def test_defaults_name_to_none(self) -> None:
        """Default an omitted name to `None`."""
        assert xtce.OptionalNameDescriptionBase().name is None

    @pytest.mark.parametrize(
        "name", (None, "SpeedCommandVerifier", "LogMessageSet", "_")
    )
    def test_accepts_valid_names(self, name: str | None) -> None:
        """Accept `None` and names matching the optional-name pattern."""
        assert xtce.OptionalNameDescriptionBase(name=name).name == name

    @pytest.mark.parametrize(
        "name", ("", ".", "..", "/", "Speed Command", "Speed:Command", "[name]", "\t")
    )
    def test_rejects_invalid_names(self, name: str) -> None:
        """Reject empty names and names containing reserved characters."""
        with pytest.raises(ValidationError) as error:
            xtce.OptionalNameDescriptionBase(name=name)

        assert error.value.errors()[0]["loc"] == ("name",)
        assert error.value.errors()[0]["type"] == "string_pattern_mismatch"

    def test_json_schema_exposes_pattern_and_examples(self) -> None:
        """Expose the optional-name pattern and examples in the schema."""
        name = xtce.OptionalNameDescriptionBase.model_json_schema()["properties"][
            "name"
        ]

        assert name["anyOf"][0]["pattern"] == r"^[^.\[\]:/ \t]+$"
        assert name["examples"] == ["SpeedCommandVerifier", "LogMessageSet"]

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_imports_absent_name(self, version: XtceVersion) -> None:
        """Import an absent name from each version."""
        raw = VERSION_MODULES[version].OptionalNameDescriptionType()

        assert (
            xtce.OptionalNameDescriptionBase.from_xsdata(raw, version)
            == xtce.OptionalNameDescriptionBase()
        )

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    def test_exports_absent_name(self, version: XtceVersion) -> None:
        """Export an absent name to each version."""
        model = xtce.OptionalNameDescriptionBase()

        assert (
            model.to_xsdata(version)
            == VERSION_MODULES[version].OptionalNameDescriptionType()
        )

    @pytest.mark.parametrize("version", XtceTestVersions.ALL)
    @pytest.mark.parametrize("name", (None, "SpeedCommandVerifier"))
    def test_round_trip(self, version: XtceVersion, name: str | None) -> None:
        """Preserve both absent and populated names through each version."""
        model = xtce.OptionalNameDescriptionBase(
            name=name, short_description="Verify speed"
        )

        assert (
            xtce.OptionalNameDescriptionBase.from_xsdata(
                model.to_xsdata(version), version
            )
            == model
        )
