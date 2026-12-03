"""Tests for the `xtce_lib.xtce._base` module."""

import logging

import pytest

from xtce_lib import DowngradePolicy, XtceDowngradeError, XtceVersion, xtce
from xtce_lib.generated import xtce_1_1
from xtce_lib.xtce._base import XtceBaseModel


class TestRestrictedValue:
    """Test restricted-value downgrade handling."""

    @pytest.mark.parametrize("policy", tuple(DowngradePolicy))
    def test_allowed_value_is_preserved(
        self, policy: DowngradePolicy, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Preserve an allowed value without logging or using the fallback."""
        with caplog.at_level(logging.WARNING, logger="xtce_lib.xtce._base"):
            result = XtceBaseModel()._enforce_restricted_value(
                "value", 1, {0, 1}, XtceVersion.V1_1, policy, fallback=0
            )
        assert result == 1
        assert not caplog.records

    @pytest.mark.parametrize("policy", tuple(DowngradePolicy))
    def test_rejects_invalid_value_without_fallback(
        self, policy: DowngradePolicy, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Reject an invalid value with an error under every policy."""
        with caplog.at_level(logging.WARNING, logger="xtce_lib.xtce._base"):
            with pytest.raises(ValueError, match="value") as error:
                XtceBaseModel()._enforce_restricted_value(
                    "value", 2, {0, 1}, XtceVersion.V1_1, policy
                )
        assert type(error.value) is ValueError
        assert len(caplog.records) == 1
        assert caplog.records[0].levelno == logging.ERROR

    @pytest.mark.parametrize("policy", tuple(DowngradePolicy))
    def test_invalid_value_with_fallback_obeys_policy(
        self, policy: DowngradePolicy, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Use a supplied fallback only when the policy permits data loss."""
        model = XtceBaseModel()
        with caplog.at_level(logging.WARNING, logger="xtce_lib.xtce._base"):
            if policy is DowngradePolicy.STRICT:
                with pytest.raises(XtceDowngradeError, match="fallback '0'"):
                    model._enforce_restricted_value(
                        "value", 2, {0, 1}, XtceVersion.V1_1, policy, fallback=0
                    )
            else:
                result = model._enforce_restricted_value(
                    "value", 2, {0, 1}, XtceVersion.V1_1, policy, fallback=0
                )
                assert result == 0
        if policy is DowngradePolicy.IGNORE:
            assert not caplog.records
        else:
            assert len(caplog.records) == 1
            assert "fallback '0'" in caplog.records[0].message
            assert caplog.records[0].levelno == (
                logging.ERROR if policy is DowngradePolicy.STRICT else logging.WARNING
            )


class TestSignificanceRestrictedValue:
    """Test restricted-value handling during significance export."""

    @pytest.mark.parametrize("policy", tuple(DowngradePolicy))
    @pytest.mark.parametrize(
        ("level", "expected"),
        [
            (
                xtce.ConsequenceLevel.NORMAL,
                xtce_1_1.SignificanceTypeConsequenceLevel.NONE,
            ),
            (
                xtce.ConsequenceLevel.CRITICAL,
                xtce_1_1.SignificanceTypeConsequenceLevel.CRITICAL,
            ),
        ],
    )
    def test_supported_levels_are_preserved(
        self,
        level: xtce.ConsequenceLevel,
        expected: xtce_1_1.SignificanceTypeConsequenceLevel,
        policy: DowngradePolicy,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Export supported levels without downgrade warnings."""
        with caplog.at_level(logging.WARNING, logger="xtce_lib.xtce._base"):
            raw = xtce.Significance(consequence_level=level).to_xsdata(
                XtceVersion.V1_1, policy
            )
        assert raw.consequence_level == expected
        assert not caplog.records

    @pytest.mark.parametrize("policy", tuple(DowngradePolicy))
    @pytest.mark.parametrize(
        "level",
        [
            xtce.ConsequenceLevel.VITAL,
            xtce.ConsequenceLevel.FORBIDDEN,
            xtce.ConsequenceLevel.USER1,
            xtce.ConsequenceLevel.USER2,
        ],
    )
    def test_unsupported_levels_obey_policy(
        self,
        level: xtce.ConsequenceLevel,
        policy: DowngradePolicy,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Preserve the existing none fallback for unsupported levels."""
        model = xtce.Significance(consequence_level=level)
        with caplog.at_level(logging.WARNING, logger="xtce_lib.xtce._base"):
            if policy is DowngradePolicy.STRICT:
                with pytest.raises(XtceDowngradeError, match="consequence_level"):
                    model.to_xsdata(XtceVersion.V1_1, policy)
            else:
                raw = model.to_xsdata(XtceVersion.V1_1, policy)
                assert (
                    raw.consequence_level
                    == xtce_1_1.SignificanceTypeConsequenceLevel.NONE
                )
        if policy is DowngradePolicy.IGNORE:
            assert not caplog.records
        else:
            assert len(caplog.records) == 1
            assert "consequence_level" in caplog.records[0].message
            assert caplog.records[0].levelno == (
                logging.ERROR if policy is DowngradePolicy.STRICT else logging.WARNING
            )
