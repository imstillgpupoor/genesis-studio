# Attach to a script

Keep the script you already have. Add one line after `scene.build()`:

```python
import genesis as gs
import genesis_studio

gs.init()
scene = gs.Scene()
...
scene.build()

studio = genesis_studio.attach(scene)      # prints the URL and opens a browser tab
for _ in range(100_000):
    policy_step()
    scene.step()                           # Studio's requests are applied here
studio.close()
```

## How it works

Genesis lets code register a callback that runs at the start of every `scene.step()`. `gs.InteractiveScene` is built on the same hook. Studio registers one, and everything it does to Genesis happens inside that callback, on your script's thread:

- Edits you make in the browser are queued and applied at the next `scene.step()`.
- **Pause** makes the callback veto steps. Your loop keeps running, but the simulation doesn't advance. **Step** lets exactly one step through.
- **Reset** calls `scene.reset()`.
- Pose frames for the viewport are published from the callback.

Your script still owns the scene's construction, so edits that would rebuild it (changing a mesh, adding an entity) are refused with an explanation. To edit those, **Save** a snapshot as a `.gstudio` project and open it with `gs-studio`.

`attach()` options: `port` (`0` picks a free one), `host`, `open_browser`, `project` (where Save writes), and `paused=True` to hold the script's first step until you press Play or Step. `studio.close()` unhooks everything, and the scene keeps working as plain Genesis.

Your loop sets the pace. If it should run in real time, sleep to match simulated time, re-anchoring after pauses; `examples/tiago_dual_demo.py` has a small `RealTimeClock` that does this.

## Use a studio scene from your own code

`genesis_studio.load_project(path)` builds an unbuilt `gs.Scene` from a `.gstudio` project, exactly as the studio does, and returns it with a `{name: entity}` map. The scene is plain Genesis, so you choose `n_envs`, the backend and the viewer:

```python
scene, entities = genesis_studio.load_project("examples/tiago_dual.gstudio", show_viewer=False)
scene.build(n_envs=1024)
robot = entities["tiago"]
```
