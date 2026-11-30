# FreeShapeBridge

**Give your AI agent the controls to FreeShape.** Describe a part in chat and
watch it take shape in your FreeShape window. Ask for a thicker base or a
different hole size, then open the model and edit the dimensions yourself.

[GABS](https://github.com/pardeike/GABS) connects your agent to FreeShape.
GABS starts the app and gives your agent the tools to work in it. FreeShapeBridge
is the plugin that makes those tools available. Your agent can build editable
parts, work with assemblies and drawings, and export STEP or STL files.

## Get connected

1. [Install GABS and connect it to your agent](https://github.com/pardeike/GABS/blob/main/docs/AI_CLIENT_SETUP.md).
   Use GABS 1.1.3 or later on Windows.
2. Install FreeShapeBridge. Use the Windows steps below if you run
   `FreeShape.exe`. If you run FreeShape from Python, follow the
   [Python setup](docs/guide.md#install-with-python).
3. Ask your agent to start FreeShape through GABS and make the part below.

Use [FreeShape 2.7](https://github.com/richiewillmott/FreeShape/releases/tag/v2.7.0)
for the walkthrough. FreeShape 2.6 also works with an existing Part Studio.

### Set up FreeShape.exe on Windows

1. Open a successful [Windows build](https://github.com/pardeike/FreeShapeBridge/actions/workflows/windows.yml)
   and download **freeshape-gabs-plugin** from **Artifacts**. Extract the
   plugin ZIP inside it. Keep `freeshape_gabs.py` and `freeshape_gabs_vendor`
   together. The bundle includes its Python packages.
2. Create a folder for your models and exports. In your GABS `config.json`,
   add the `freeshape` entry under `games`. Replace the three example paths
   with the executable, the extracted plugin folder, and your model folder.
   If you already use GABS, keep your other entries.

```json
{
  "version": "1.0",
  "games": {
    "freeshape": {
      "id": "freeshape",
      "name": "FreeShape",
      "launchMode": "DirectPath",
      "target": "C:/Apps/FreeShape/FreeShape.exe",
      "env": {
        "FREESHAPE_PLUGINS": "C:/CAD/FreeShapeBridge",
        "FREESHAPE_GABS_AUTOSTART": "1",
        "FREESHAPE_BRIDGE_DIRECTORY": "C:/CAD/Models"
      }
    }
  }
}
```

`FREESHAPE_PLUGINS` selects the plugin folder for this GABS-launched session.
FreeShape loads plugins from that folder in place of its usual plugin folder.

## Make your first part

Paste this into your agent:

> Start FreeShape through GABS. In a new Part Studio, make a 40 × 20 mm
> rectangle on the Top plane and extrude it 10 mm. Check that you have one
> solid with a volume of 8,000 mm³. Save the editable model as
> `first-part.fshape` and export `first-part.stl`.

You should see the block in FreeShape and both files in your model folder.
Then ask your agent to change the thickness to 12 mm. Watch the same feature
update in the model tree.

If your agent can see GABS but cannot find FreeShape, ask it to run
`games_list` and check that the configured ID is `freeshape`.

[Setup and tool reference](docs/guide.md) · [MIT license](LICENSE)
