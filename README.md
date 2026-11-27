# FreeShapeBridge

FreeShapeBridge exposes the active Part Studio to GABS. It can inspect the
document and set the depth of a blind or symmetric extrusion. Edits use FreeShape's
normal rebuild and undo. A rebuild error appears in the returned document
state, and Undo removes the edit.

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
and `depth_mm` to `feature/set_extrusion_depth`. Save from FreeShape when
you want the edit on disk.

Add tools in `src/freeshape_bridge/tools.py`. Dispatch all document access
through the Qt main thread. Run `./scripts/check` with uv and the sibling
checkouts to test and build the plugin.

Set `FREESHAPE_TEST_GABS` to the absolute path of a GABS binary before
running `./scripts/check` to include the managed launch and MCP test.
