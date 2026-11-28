"""S6: which camera renderers work on this machine, and how fast is a headless camera render?"""

import json
import time

import genesis as gs


def try_renderer(name, renderer):
    out = {"renderer": name}
    try:
        kwargs = {"show_viewer": False}
        if renderer is not None:
            kwargs["renderer"] = renderer
        scene = gs.Scene(**kwargs)
        scene.add_entity(gs.morphs.Plane())
        scene.add_entity(gs.morphs.MJCF(file="xml/franka_emika_panda/panda.xml"))
        cam = scene.add_camera(res=(640, 480), pos=(2.0, 1.0, 1.5), lookat=(0, 0, 0.5), fov=40)
        scene.build()
        cam.render(rgb=True, depth=True, segmentation=True)
        t0 = time.perf_counter()
        n = 20
        for _ in range(n):
            scene.step()
            rgb, depth, seg, _ = cam.render(rgb=True, depth=True, segmentation=True)
        out["ms_per_frame_rgb_depth_seg"] = round((time.perf_counter() - t0) / n * 1e3, 2)
        out["rgb_shape"] = list(rgb.shape)
        out["ok"] = True
    except Exception as e:  # noqa: BLE001
        out["ok"] = False
        out["error"] = f"{type(e).__name__}: {str(e).splitlines()[0][:200]}"
    return out


def main():
    gs.init(backend=gs.gpu, logging_level="warning")
    results = [try_renderer("Rasterizer (pyrender)", None)]
    for name in ("RayTracer", "BatchRenderer", "Nyx"):
        cls = getattr(gs.renderers, name, None)
        if cls is None:
            results.append({"renderer": name, "ok": False, "error": "not exposed in gs.renderers"})
            continue
        try:
            results.append(try_renderer(name, cls()))
        except Exception as e:  # noqa: BLE001
            results.append({"renderer": name, "ok": False, "error": f"{type(e).__name__}: {str(e)[:200]}"})
    print("available gs.renderers:", [n for n in dir(gs.renderers) if not n.startswith("_")])
    for r in results:
        print("RESULT " + json.dumps(r))


if __name__ == "__main__":
    main()
