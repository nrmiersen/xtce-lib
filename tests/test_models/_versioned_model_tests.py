"""Reusable checks for models that convert to versioned xsdata types."""

from abc import abstractmethod
from typing import Generic, TypeVar

from pydantic import TypeAdapter, ValidationError

from xtce_lib import XtceVersion
from xtce_lib.xtce._base import XtceBaseModel

ModelT = TypeVar("ModelT", bound=XtceBaseModel)


class VersionedModelTestMixin(Generic[ModelT]):
    """Shared checks for versioned model test classes."""

    @abstractmethod
    def _make_model(self) -> ModelT: ...

    @abstractmethod
    def _make_raw_model(self, version: XtceVersion) -> object: ...

    def _assert_to_xsdata(self, version: XtceVersion) -> None:
        assert self._make_model().to_xsdata(version) == self._make_raw_model(version)

    def _assert_from_xsdata(self, version: XtceVersion) -> None:
        model = self._make_model()
        raw = self._make_raw_model(version)

        assert type(model).from_xsdata(raw, version) == model

    def test_field_examples(self) -> None:
        """Validate documented examples against each field's type and constraints."""
        model_type = type(self._make_model())
        for name, field in model_type.model_fields.items():
            if not field.examples:
                continue
            adapter = TypeAdapter(field.rebuild_annotation())
            for index, example in enumerate(field.examples):
                try:
                    adapter.validate_python(example)
                except ValidationError as exc:
                    raise AssertionError(
                        f"Invalid example {index} for {model_type.__name__}.{name}: "
                        f"{example!r}"
                    ) from exc
