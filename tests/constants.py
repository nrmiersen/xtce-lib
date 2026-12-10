"""Shared test version data."""

from xtce_lib import XtceVersion
from xtce_lib.generated import xtce_1_1, xtce_1_2, xtce_1_3

VERSION_MODULES = {
    XtceVersion.V1_1: xtce_1_1,
    XtceVersion.V1_2: xtce_1_2,
    XtceVersion.V1_3: xtce_1_3,
}


class XtceTestVersions:
    """Enumeration of all testable XTCE versions."""

    # Single versions
    V1_1 = (XtceVersion.V1_1,)
    V1_2 = (XtceVersion.V1_2,)
    V1_3 = (XtceVersion.V1_3,)

    # The change from 1.1 to 1.2 was substantial, while 1.2 to 1.3 was incremental.
    # Assuming 1.4 will be another incremental update, this will make it easier to add
    # 1.4 test support in the future
    POST_V1_1 = (XtceVersion.V1_2, XtceVersion.V1_3)

    # If I ever add support for XTCE 1.0, it would be added here because it is fairly
    # similar to 1.1
    PRE_V1_2 = (XtceVersion.V1_1,)

    ALL = (XtceVersion.V1_1, XtceVersion.V1_2, XtceVersion.V1_3)
