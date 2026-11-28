# Projects and export

A project is a folder:

```
my_scene.gstudio/
  stage.json      # the scene description (diff-friendly JSON)
  assets/         # your own URDF / MJCF / meshes / USD, referenced as "assets/..."
```

`stage.json` stores, for each entity, a Genesis option **type key** (`morphs.URDF`, `materials.Rigid`, …) and **only the parameters you set**. Everything else stays Genesis's default, so upgrading Genesis picks up new defaults instead of freezing old ones:

```json
{
  "format_version": 1,
  "settings": {"sim": {"type": "options.SimOptions", "params": {"dt": 0.01}}},
  "entities": [
    {"id": "franka01", "name": "franka",
     "morph": {"type": "morphs.MJCF", "params": {"file": "xml/franka_emika_panda/panda.xml"}},
     "material": null, "surface": null}
  ]
}
```

A relative `file` is looked up in the project folder first, then in Genesis's bundled assets.

## Export to Python

**Export .py** writes a standalone script that rebuilds the scene with plain Genesis World:

```python
import genesis as gs


def build_scene(show_viewer=True):
    scene = gs.Scene(
        sim_options=gs.options.SimOptions(dt=0.01),
        show_viewer=show_viewer,
    )
    ground = scene.add_entity(gs.morphs.Plane(), name='ground')
    franka = scene.add_entity(gs.morphs.MJCF(file='xml/franka_emika_panda/panda.xml'), name='franka')
    scene.build()
    return scene
```

The test suite checks that the exported script builds the same entities at the same poses as the studio.

## `.gscene`

Genesis's own `scene.export()` format is a baked, self-contained archive for rigid scenes. It is good for bug reports, but it drops sensors and cameras, so the studio uses `stage.json` as its project format.
