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

`attach()` options: `port` (`0` picks a free one), `host`, `open_browser`, `project` (where Save writes). `studio.close()` unhooks everything, and the scene keeps working as plain Genesis.
