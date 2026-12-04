"""Model type aliases intended for internal use."""

import datetime
from typing import Annotated, TypeAlias

from pydantic import StringConstraints
from typing_extensions import TypeAliasType

XtceHexString = Annotated[str, StringConstraints(pattern=r"^0[xX][0-9a-fA-F]+$")]
XtceHexOrInt = int | XtceHexString

XtceValue: TypeAlias = (
    int | float | str | bool | bytes | datetime.timedelta | datetime.datetime
)
XtceInitialValue = TypeAliasType(
    "XtceInitialValue",
    "int | float | str | bool | bytes | datetime.timedelta | datetime.datetime | list[XtceInitialValue] | dict[str, XtceInitialValue]",
)
