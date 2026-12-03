"""Tests for the shared versioned model test helpers."""

import pytest
from _versioned_model_tests import VersionedModelTestMixin
from pydantic import Field

from xtce_lib import XtceVersion
from xtce_lib.xtce._base import XtceBaseModel


class _ExampleModel(XtceBaseModel):
    """Provide a constrained field for testing example validation."""

    value: int = Field(gt=0, examples=[1, 2])


class _ExampleModelChecks(VersionedModelTestMixin[_ExampleModel]):
    """Provide a model factory for the shared checks."""

    def _make_model(self) -> _ExampleModel:
        """Build a valid model."""
        return _ExampleModel(value=1)

    def _make_raw_model(self, version: XtceVersion) -> object:
        """Build an unused raw placeholder."""
        return object()


def test_field_examples_accepts_valid_examples() -> None:
    """Accept examples matching a field's type and constraints."""
    _ExampleModelChecks().test_field_examples()


@pytest.mark.parametrize("example", [0, "not an integer"])
def test_field_examples_reports_invalid_example(
    monkeypatch: pytest.MonkeyPatch, example: object
) -> None:
    """Report the model, field, and index for invalid examples."""
    monkeypatch.setattr(_ExampleModel.model_fields["value"], "examples", [1, example])

    with pytest.raises(
        AssertionError, match=r"Invalid example 1 for _ExampleModel.value"
    ):
        _ExampleModelChecks().test_field_examples()
