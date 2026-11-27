# Project checks

Run `./scripts/check` after a code change. It saves full output in
`.logs/check.log` and prints `ok` when tests and packaging pass.

## Workflow coverage

Run the GABS test with `FREESHAPE_TEST_GABS` set to an absolute binary path.
It launches the desktop app through GABS and uses MCP to inspect and edit the
bundled bracket. Keep its settings and document copies in the test directory.

Extend that path to cover these FreeShape workflows. Use a real document or an
exported file to verify each outcome.

- Part Studio. Create a constrained sketch, build and edit a solid, inspect
  model references, then rebuild and undo. Cover variable-driven features.
- Assemblies. Insert parts, apply a mate, and check the solved placement and
  bill of materials.
- Drawings. Add a view and a dimension, then check PDF or DXF export.
- Sheet metal. Build and bend a part, flatten it, and check bend lines or the
  flat pattern export. Include a stock layout.
- Document lifecycle. Save and reopen linked documents. Check configurations,
  derived parts, and version history.
- Exchange and extensions. Round-trip STEP and check a mesh export. Run a
  declared plugin feature and verify the generated geometry.
