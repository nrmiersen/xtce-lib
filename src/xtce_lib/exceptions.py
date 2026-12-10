"""Xtce-lib exceptions."""

from __future__ import annotations

from enum import StrEnum
from typing import TYPE_CHECKING

from xtce_lib.common.xtce_version import XtceVersion

if TYPE_CHECKING:
    from xtce_lib.common.validation import (
        ValidationReport,
        XtceSchemaError,
        XtceSemanticError,
    )


class DowngradePolicy(StrEnum):
    """Defines how the library handles data loss when exporting to older XTCE
    versions.
    """

    STRICT = "strict"
    """Raise an exception if any data loss would occur when exporting to an older XTCE
    version.
    """

    WARN = "warn"
    """Log a warning if any data loss would occur when exporting to an older XTCE
    version.
    """

    IGNORE = "ignore"
    """Ignore any data loss when exporting to an older XTCE version."""


class XtceDowngradeError(ValueError):
    """Exception raised when the library is configured to STRICT downgrade policy and an
    export to an older XTCE version would result in data loss.
    """

    pass


class XtceUnsupportedError(ValueError):
    """Exception raised when the library encounters an XTCE element that is not
    supported in the current version.
    """

    def __init__(self, version: XtceVersion, element_name: str) -> None:
        """Initialize the exception with the unsupported element and version."""
        super().__init__(
            f"XTCE {version.value.module_name} does not support the '{element_name}' "
            "element."
        )


class XtceValidationError(ValueError):
    """Raised when validation prevents an XTCE file from being written."""

    def __init__(
        self, report: ValidationReport[XtceSchemaError | XtceSemanticError]
    ) -> None:
        self.report = report
        super().__init__(report.summary())
