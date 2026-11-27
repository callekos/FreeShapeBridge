# FreeShapeBridge

FreeShapeBridge exposes the active Part Studio to GABS. It can inspect features
and part volumes, create constrained rectangle sketches, and build a solid
from a sketch with one closed region. Set extrusion depth directly or drive it
with a named FreeShape variable. Edits use FreeShape's rebuild and undo.

## Install from sibling checkouts

Use the Python environment that runs FreeShape 2.6. From this repository:

```sh
python -m pip install -e ../FreeShape -e ../lib-gab-python -e .
```

In FreeShape, open **Document > Plugins > Manage plugins**. Install
`src/freeshape_bridge/plugin/freeshape_gabs.py`.

Launch FreeShape with the GABS environment in that Python environment.
Configure GABS to manage the FreeShape process and enable its GABP bridge.
Set `FREESHAPE_GABS_AUTOSTART=1` in the GABS launch environment to start
the installed plugin automatically. For manual startup, choose **Document >
Plugins > Start GABS bridge**, then connect through GABS. Use **Stop GABS
bridge** to close the endpoint.

Call `document/inspect` to get the document and feature IDs. Pass those IDs
and `depth_mm` to `feature/set_extrusion_depth` to edit a fixed depth. For a
variable-driven extrusion, create a variable with `feature/add_variable`,
then pass an expression such as `#depth` to `feature/add_extrusion`. Change
the variable with `feature/set_variable` to rebuild the dependent geometry.
`document/undo` undoes the latest edit in the active Part Studio, including
edits made in the desktop UI.

## Save and exchange files

Set `FREESHAPE_BRIDGE_DIRECTORY` to an existing absolute directory in the
GABS launch environment. File tools use filenames in that directory.

- Save a Part Studio to its existing backing file with `document/save`.
  Pass the filename and disk revision from `document/backing_file`. If the
  file changed, check it before trying again. Use FreeShape's Save As for
  a new document.
- Export a part by ID with `exchange/export_part`. Choose a new `.step`,
  `.stp`, or `.stl` filename. Export publication requires a filesystem
  that supports hard links.
- Import a STEP file with `exchange/import_step`. It adds an import feature
  to the active Part Studio, which can be undone.

## Development

Add tools in `src/freeshape_bridge/tools.py`. Dispatch all document access
through the Qt main thread. Run `./scripts/check` with uv and the sibling
checkouts to test and build the plugin.

Set `FREESHAPE_TEST_GABS` to the absolute path of a GABS binary before
running `./scripts/check` to include the managed launch and MCP test.
