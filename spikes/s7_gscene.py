"""S7: .gscene export/load round trip and what the archive contains."""
import os, sys, tempfile, zipfile, json
import genesis as gs

gs.init(backend=gs.cpu, logging_level="warning")
scene = gs.Scene(show_viewer=False)
scene.add_entity(gs.morphs.Plane())
scene.add_entity(gs.morphs.MJCF(file="xml/franka_emika_panda/panda.xml"), name="franka")
scene.add_entity(gs.morphs.Box(size=(0.04,) * 3, pos=(0.5, 0, 0.02)), name="cube")
path = os.path.join(tempfile.mkdtemp(), "demo.gscene")
scene.export(path)  # before build
print("size_kb", os.path.getsize(path) // 1024)
with zipfile.ZipFile(path) as z:
    names = z.namelist()
    print("entries", len(names), names[:12])
    if "manifest.json" in names:
        m = json.loads(z.read("manifest.json"))
        print("manifest keys", list(m)[:10])
loaded = gs.Scene.load(path)
print("loaded entities", [e.name for e in loaded.entities])
loaded.build()
loaded.step()
print("round trip ok")
# Does a sensor block export?
scene2 = gs.Scene(show_viewer=False)
scene2.add_entity(gs.morphs.Plane())
cam = scene2.add_camera(res=(64, 64))
try:
    scene2.export(path + "2")
    print("camera scene exported (camera dropped with warning)")
except Exception as e:
    print("camera scene export failed:", e)
