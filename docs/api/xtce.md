# Unified XTCE Model

The unified model is a superset of the contents of XTCE versions 1.1, 1.2 and 1.3. Start with `SpaceSystem` and its metadata, then browse the model reference by domain using the navigation.

```python
from xtce_lib import xtce
```

Model badges show which XTCE versions the model can be converted to directly. Green indicates direct conversion is available, red indicates that it raises `XtceUnsupportedError`. Field badges show which versions serialize that field. A red field badge means a non-default value cannot be represented in that version and may raise `XtceDowngradeError` under the strict policy. See [XTCE version compatibility](../xtce-version-compatibility.md) for export options and errors.

## Model Reference

- [Parameters](xtce/parameters.md): telemetry parameters and their properties.
- [Commands and Arguments](xtce/commands.md) and [Command Verification](xtce/verification.md): command definitions and verification.
- [Containers](xtce/containers.md): telemetry and command container entries.
- [Data Types](xtce/data-types.md) and [Data Encodings](xtce/encodings.md): value types and their binary representations.
- [Calibration](xtce/calibration.md) and [Alarms](xtce/alarms.md): conversions and alarm definitions.
- [Conditions and Ranges](xtce/conditions.md): matching, comparisons and valid values.
- [Algorithms and Triggers](xtce/algorithms.md): calculations and execution triggers.
- [Streams and Messages](xtce/streams.md): streams, framing and messages.
- [References and Time](xtce/references.md): references and time associations.
- [Common Utilities](xtce/common.md): shared utilities.
- [Enumerations](xtce/enums.md): values used throughout the model.

## Space System and Metadata

::: xtce_lib.xtce
    options:
      show_root_heading: false
      show_root_toc_entry: false
      members_order: source
      members:
        - SpaceSystem
        - Header
        - TelemetryMetadata
        - CommandMetadata
        - Service
        - MessageRef
        - Alias
        - AncillaryData

<!-- TODO figure out how to order class attributes (name should be first, then short description, etc.) -->