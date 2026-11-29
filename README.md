# FreeShapeBridge

FreeShapeBridge exposes Part Studios, assemblies, and drawings to GABS. It can inspect features
and part volumes, create constrained rectangle sketches, and build a solid
from a sketch with one closed region. Set extrusion depth directly or drive it
with a named FreeShape variable. Edits use FreeShape's rebuild and undo.

## Install from sibling checkouts

Use the Python environment that runs FreeShape 2.6 or 2.7. From this repository:

```sh
python -m pip install -e ../FreeShape -e ../lib-gab-python -e .
```

In FreeShape, open **Document > Plugins > Manage plugins**. Install
`src/freeshape_bridge/plugin/freeshape_gabs.py`.

Add a FreeShape entry under `games` in your GABS configuration. Set
`target` to the Python executable from the environment where you installed
FreeShape and the bridge. Use an existing absolute directory for project files.

```json
"freeshape": {
  "id": "freeshape",
  "name": "FreeShape",
  "launchMode": "DirectPath",
  "target": "/path/to/venv/bin/python",
  "args": ["-I", "-m", "freeshape"],
  "env": {
    "FREESHAPE_GABS_AUTOSTART": "1",
    "FREESHAPE_BRIDGE_DIRECTORY": "/path/to/projects"
  }
}
```

Python's `-I` mode keeps the working directory and `PYTHONPATH` out of the
module search path. Install the packages into the selected environment.
Keep the bridge workspace separate from the app and plugin directories.

### Windows portable or installed FreeShape

Download the `freeshape-gabs-plugin` artifact from a successful
[Windows bridge run](https://github.com/pardeike/FreeShapeBridge/actions/workflows/windows.yml).
Extract the plugin ZIP into a dedicated directory. Keep `freeshape_gabs.py`
next to `freeshape_gabs_vendor`. Point the GABS target at `FreeShape.exe`,
omit the Python arguments, and set `FREESHAPE_PLUGINS` in the GABS
environment to that directory. This selects the plugin directory for
that FreeShape session. It replaces the normal plugin search directory.
Use a separate bridge workspace for documents and exports.

Windows CI tests the bridge through a Python venv and inside the portable
executable. Pushes and pull requests use FreeShape 2.7.0 and GABS 1.1.3.
Scheduled and manually dispatched runs test the latest stable releases,
including FreeShape versions outside the bridge's supported install range.
The bundled Python library uses a fixed commit so each run builds and tests
the same library.
The save dialog needs an interactive Windows desktop.

Use `games_start` and then `games_tool_names` with `gameId: "freeshape"`
to discover the bridge. To start it manually in a FreeShape process launched by
GABS, choose **Document > Plugins > Start GABS bridge**, then connect through
GABS. Use **Stop GABS bridge** to close the endpoint.

Call `document/inspect` to get the document and feature IDs. Pass those IDs
and `depth_mm` to `feature/set_extrusion_depth` to edit a fixed depth. For a
variable-driven extrusion, create a variable with `feature/add_variable`,
then pass an expression such as `#depth` to `feature/add_extrusion`. Change
the variable with `feature/set_variable` to rebuild the dependent geometry.
`document/undo` undoes the latest edit in the active Part Studio, including
edits made in the desktop UI.

## Document tabs

FreeShape's plugin host API v2 enables `document/list`, `document/activate`,
and `document/new`. Use the session handle from `document/list` to activate a
tab. A saved document ID can be shared by two copies of a file. A session
handle identifies one open tab and expires when that tab closes. Feature
tools still take the active document's saved ID.

Use `document/new` to create a Part Studio or assembly. Save its first file
with `document/save_new` or `assembly/save_new`. These tools return the disk
revision for subsequent saves and reject an existing filename. Save linked
Part Studios before saving an assembly.

The bridge uses the host lifecycle in FreeShape 2.7. This stops the
listener and disconnects its clients when FreeShape reloads plugins or
closes. FreeShape 2.6 uses the legacy startup path.

## Circles and cuts

Use `sketch/add_circle` with a centre and diameter. Use
`feature/extrude_into_part` to add or remove a sketch region on one part.
The operation rejects a miss or a change that removes the target part.
Use `feature/add_through_hole` to drill a single solid at the points or
circle centres of an active sketch.

## Polygon sketches

Use `sketch/add_polygon` for one closed side profile on Top, Front, or Right.
Vertex and edge indices start at zero. Edge `i` runs from vertex `i` to the
next vertex. Fix selected vertices and add length, angle, parallel, or equal
constraints. Angles are measured between the directed edges in degrees.
Use `sketch/set_angle` with the returned constraint ID. FreeShape solves the
sketch and checks the downstream rebuild before committing the edit.

## Solid edges

Use `geometry/list_edges` to select edges on a single solid. It returns
coordinates, lengths, and corner type where FreeShape can determine it.
Pass edge IDs from the latest listing for that Part Studio to
`feature/add_fillet` or `feature/add_chamfer`. List the edges again after a
geometry change. After creation, the features use FreeShape's native
geometric matching when the model rebuilds.

## Configurations and derived parts

Use `document/open_studio` to open or switch to a saved Part Studio in the
bridge directory. `configuration/set_table` replaces the named rows and
checks each configuration for rebuild errors. Rows can override variable
expressions or suppress features. `configuration/activate` switches rows
as an undoable edit.

`feature/derive_part` links one part from a named configuration of another
Part Studio. The link stays on that configuration when the source tab
switches rows. Save both studios to keep the link and its geometry fallback
on disk.

## Version history

Use `history/create` to name the current Part Studio version and
`history/list` to find a version ID. `history/restore` checks that the
version rebuilds before applying it as an undoable edit. If the current
model differs from the latest version, the bridge records it before
restoring.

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

## Assemblies

Use `assembly/open` to open a saved assembly in the bridge directory. Keep
the linked Part Studio files in the same directory. `assembly/inspect`
returns instance IDs, poses, mates, remaining degrees of freedom, and
the bill of materials.

Use the latest assembly revision for each edit. `assembly/insert_part`
inserts a linked Part Studio part. `assembly/fasten_origins` aligns
an unmated instance to a fixed base using their local origins and axes.
`assembly/turn_revolute_isolated` turns one hinge by a relative angle. It
moves the free side as a rigid group so other hinge angles stay fixed. The
selected hinge must separate the assembly into two groups without another
mate path between them. Isolated turns require a solved assembly without
relations, patterns, or subassemblies. Use `assembly/turn_revolute` to let
the solver move other joints when the mechanism needs coupled motion.
`assembly/slide_isolated` applies the same group motion to a slider. Pass
a signed distance in millimetres along the mate's axis. The command moves
the CAD assembly and leaves physical travel limits to the caller.
`assembly/undo` uses FreeShape's assembly undo history. For an existing
assembly, pass the current assembly revision and the values from
`assembly/backing_file` to `assembly/save`. Save the linked Part Studios first.

## Drawings

Use `drawing/create` with a saved Part Studio filename and a part ID.
`drawing/add_base_view` places a Front, Top, or Right view on the sheet.
`drawing/dimension_span` adds a dimension between the extreme vertices of
a base view in the chosen direction. Use the latest drawing revision for
each operation.

`drawing/export_dxf` writes a new DXF with exact view geometry and editable
dimensions. It refuses missing model geometry and lost dimension endpoints.
Save the linked Part Studio before using `drawing/save_new` to write a
new `.fdwg`. Use `drawing/open` to open the saved drawing.

## Sheet metal

Use `sheet/add_base` with a sketch that has one closed region. Specify
thickness, bend radius, and K-factor. `sheet/list_edges` returns IDs and
coordinates for straight panel edges. Pass a current edge ID to
`sheet/add_flange` with a flange length and angle.

`sheet/export_flat` writes the cut outline and bend lines to a new DXF.
`sheet/nest` places copies of one connected flat pattern on rectangular
stock using FreeShape's bounding-box nesting. Specify the stock size,
spacing, and margin. The DXF includes stock outlines, cuts, and bends.

## Plugin features

`plugin/list_features` describes features that FreeShape has already loaded.
Use `plugin/add_feature` with a feature type and a parameter object. Supply
declared scalar values, numeric expressions, or current part IDs in a part
selection field. Other selection types are listed for discovery and require
the FreeShape UI. Boolean features create new geometry by default. Pass
`op` explicitly to add, remove, or intersect.

FreeShape runs plugin code during rebuilds. Install plugins you trust in
FreeShape before exposing the session through GABS.

## Python project export

`document/export_script` writes a new Python file for the active document
and the project documents linked to it among the open tabs. Open the
linked Part Studios before exporting an assembly or drawing. Use a new
output directory if you run the generated script to write document files.
FreeShape 2.6.0 can omit relative source paths when scripts save linked files.
The bridge can open those assemblies and Part Studio drawings when exactly
one saved Part Studio in the bridge directory has the referenced ID.
The [upstream fix](https://github.com/richiewillmott/FreeShape/pull/63) adds
relative paths when FreeShape writes those files.

## Development

Add tools in `src/freeshape_bridge/tools.py`. Dispatch all document access
through the Qt main thread. Run `./scripts/check` with uv and the sibling
checkouts to test and build the plugin.

Set `FREESHAPE_TEST_GABS` to the absolute path of a GABS binary before
running `./scripts/check` to include the managed launch and MCP test.
