# Test rework standard

Follow this guide when creating or reworking tests under `tests/`. Use
[`test_models/test_alarm.py`](test_models/test_alarm.py) as a
concrete model-testing reference, not as a template to copy mechanically. Apply
model and XTCE conversion rules only when they are relevant to the subject.

## Organization and syntax

- Use pytest, plain `assert` statements, and the project's Python support range.
  Follow the formatting and import conventions in `pyproject.toml`, including the
  88-character line length.
- Name test modules `test_<subject>.py`, test classes `Test<Subject>`, and test
  functions and methods `test_<behavior>`. Use descriptive snake_case names such
  as `test_rejects_non_positive_counts` or `test_round_trip_empty`.
- Group tests for a model or cohesive public behavior in a class. Test functions
  are also appropriate for standalone functions or behaviors; do not introduce
  a class or inheritance solely for symmetry. Keep common inherited behavior in
  a representative base-behavior group rather than repeating identical tests in
  every subclass.
- Annotate test and helper parameters and return values, including `-> None` for
  tests. Use concrete types where practical. Intentional invalid inputs may need
  a narrowly scoped `# type: ignore[...]`; do not suppress unrelated diagnostics
  or weaken types just to satisfy the type checker.
- Arrange each test so setup, the operation, and assertions are easy to identify.
  Keep the relevant input and expected outcome visible. Test one behavior per
  case; multiple assertions are appropriate when they describe that outcome.
- Use `pytest.mark.parametrize` for equivalent cases, boundaries, and supported
  versions. Give complex or otherwise ambiguous cases meaningful `pytest.param`
  IDs. Avoid shared mutable parameter values if a test might mutate them; create
  fresh objects through a fixture or factory instead.
- Keep tests deterministic and isolated. Use pytest fixtures such as `tmp_path`,
  `caplog`, and `monkeypatch` when appropriate; do not depend on test order,
  external services, or persistent changes to the checkout.

## Docstrings and language

- Give each module, test class, test function, and named helper a concise
  triple-double-quoted docstring. Use English, complete sentences, and a final
  period. Prefer a single-line summary when it is sufficient.
- Describe the behavior or contract, not the mechanics of the test. For test and
  helper summaries, prefer imperative language: `"""Reject negative counts."""`
  rather than `"""Tests that negative counts should be rejected."""`.
- Use ``"""Tests for the `xtce_lib.xtce.alarm` module."""`` for a test module and
  ``"""Test `xtce.AlarmConditions`."""`` for a model test class. Use backticks
  around code identifiers where helpful; do not use Sphinx roles such as
  `:class:` in test docstrings.
- When a longer docstring is needed, follow the project's Google-style
  convention: summary first, a blank line, then the necessary explanation or
  sections. Comments should explain non-obvious intent, not restate the code.

## Coverage for each subject

Use the version-specific schemas in [`src/xtce_lib/xsd/`](../src/xtce_lib/xsd/)
and the xsdata-generated models as sources of truth for XTCE representation and
version differences. Choose cases from the subject's public contract and existing
regression tests, not from a fixed quota. For each model test class, consider and
include the following **when applicable**:

1. **Construction and defaults:** required fields, optional defaults, accepted
   explicit values, and meaningful combinations or alternatives.
2. **Validation:** missing required values, invalid types or enum values, and
   collection item errors. For constrained values, test the valid boundary and
   values just outside it, including zero and negative values where relevant.
   Assert the relevant `ValidationError` location and, when it distinguishes the
   expected failure, its error type. Avoid brittle full-message comparisons.
3. **Behavior:** operations and observable results, including important empty,
   optional, and non-default cases. Do not add tests merely to restate trivial
   accessors, constants, or third-party framework behavior.
4. **Versioned conversion:** independently test `from_xsdata` and `to_xsdata`
   for each supported version, using explicitly constructed expected model and
   raw objects. Also test meaningful round trips, including empty or optional
   cases when relevant. Round trips alone are insufficient: matching import and
   export defects can cancel out.
5. **Compatibility and data loss:** cover unsupported models, fields, values,
   and version-specific representations. Where downgrade policies apply, test
   `STRICT`, `WARN`, and `IGNORE`: verify the exception, relevant warning, or
   absence of warning respectively, and check the resulting raw data for
   non-strict exports. Include lossless/default and nested cases where relevant.

Use distinct, non-default values for related fields and list entries so swapped
or omitted mappings cannot pass unnoticed. Construct expected values independently
of the conversion under test; do not compute the expected raw object by calling
the production exporter or the expected model by calling the importer. Cover
meaningful alternatives and versions without generating unnecessary combinations.

Use `pytest.raises` around only the operation expected to fail. Check the specific
exception and, when useful, a stable message fragment or structured error details.
For log behavior, capture the relevant logger and assert the relevant records.
For other subjects, apply the same principles to their own public contracts
rather than manufacturing model-conversion tests.

## Helpers and shared test code

- Name module-local helper functions with a leading underscore, for example
  `_make_float_range` or `_make_raw_model`. Keep them small, typed, and
  deterministic. Use factories when tests need fresh mutable objects.
- Search for existing shared helpers before adding another. Reuse shared code
  only when it represents a genuinely common setup or assertion; do not hide
  important test inputs, expected values, or version-specific differences behind
  an opaque abstraction.
- Do not import helpers from another `test_*.py` module. If multiple test files
  need the same helper, put it in a clearly named shared test helper module near
  those files, or use `conftest.py` for shared pytest fixtures. Keep helper
  modules out of pytest's `test_*.py` discovery pattern.
- For versioned model tests in `test_models/`, reuse
  [`constants.py`](test_models/constants.py) and
  [`VersionedModelTestMixin`](test_models/_versioned_model_tests.py) when
  they fit. Provide independent `_make_model` and `_make_raw_model` methods and
  explicitly parameterize the supported versions. The mixin does not replace
  tests for boundaries, unusual mappings, downgrade behavior, or round trips.
- Use public, descriptive names for helpers deliberately shared between test
  files; keep implementation-only helpers private. Do not move one-off helpers
  into a shared module merely to reduce a few lines of duplication.

## Rework and verification

- Read the existing tests and implementation before changing them. Preserve
  meaningful existing coverage and regression cases; do not silently delete a
  test because it fails or change expectations to match a suspected bug.
- Prioritize correct, comprehensive coverage over passing tests. Assert the
  intended behavior even when an existing production bug makes a test fail; do
  not characterize the bug as the expected behavior or hide it with a skip or
  expected-failure marker. Finish the test set, report its failures and their
  suspected causes, and revisit production fixes separately.
- Run the smallest pytest selection covering the rework, for example
  `uv run pytest -q tests/test_models/test_alarm.py`. Run related tests
  and expand to the full suite when changes affect shared behavior.
- Run `uv run pyright src` for production changes; include the reworked test
  file in the Pyright invocation when checking its annotations. Report failures
  and distinguish unrelated existing failures from regressions; do not hide
  them with skips, broad exception handling, or success-shaped fallbacks.
