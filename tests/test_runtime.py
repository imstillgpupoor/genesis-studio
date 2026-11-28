"""Runtime tests build real Genesis scenes on the CPU backend (first run compiles kernels; later runs are cached)."""

import numpy as np
import pytest

from genesis_studio.core import codegen
from genesis_studio.core.commands import CommandBus, command_from_json
from genesis_studio.core.stage import default_stage
from genesis_studio.gsapi.runtime import diff_stages

BOX = {"type": "morphs.Box", "params": {"size": [0.05, 0.05, 0.05], "pos": [0.5, 0.0, 0.025]}}


def link_pos(runtime, name):
    def get():
        e = runtime._entity(name)
        return e.get_pos().cpu().numpy().copy()

    return runtime.call(get)


@pytest.fixture
def bus(runtime):
    bus = CommandBus(default_stage())
    bus.execute(command_from_json("add_entity", {"morph": BOX, "name": "box"}))
    runtime.call(runtime._sync, bus.stage.clone())
    return bus


def test_diff_classifies_live_and_structural(gs_ready):
    bus = CommandBus(default_stage())
    bus.execute(command_from_json("add_entity", {"morph": BOX, "name": "box"}))
    a = bus.stage.clone()
    box_id = bus.stage.entities[-1].id
    bus.execute(command_from_json("set_transform", {"id": box_id, "pos": [0, 1, 0], "quat": [1, 0, 0, 0]}))
    d = diff_stages(a, bus.stage)
    assert not d.structural and d.live[0][1] == {"morph.pos", "morph.quat"}
    bus.execute(command_from_json("set_param", {"target": f"{box_id}/morph", "key": "size", "value": [0.1, 0.1, 0.1]}))
    assert diff_stages(a, bus.stage).structural


def test_live_transform_does_not_rebuild(runtime, bus):
    gen = runtime.generation
    box_id = bus.stage.entities[-1].id
    bus.execute(command_from_json("set_transform", {"id": box_id, "pos": [0.2, 0.3, 0.1], "quat": [1, 0, 0, 0]}))
    result = runtime.call(runtime._sync, bus.stage.clone())
    assert result["rebuilt"] is False
    assert runtime.generation == gen
    np.testing.assert_allclose(link_pos(runtime, "box"), [0.2, 0.3, 0.1], atol=1e-5)


def test_structural_edit_rebuilds_in_place(runtime, bus):
    gen = runtime.generation
    scene_obj = runtime.scene
    box_id = bus.stage.entities[-1].id
    bus.execute(command_from_json("set_param", {"target": f"{box_id}/morph", "key": "size", "value": [0.1, 0.1, 0.1]}))
    result = runtime.call(runtime._sync, bus.stage.clone())
    assert result["rebuilt"] is True
    assert runtime.generation == gen + 1
    assert runtime.scene is scene_obj  # InteractiveScene rebuilds the same object


def wait_for_steps(runtime, n, timeout=120.0):
    """Play until at least n steps ran. The first steps of a session may compile kernels, so don't use wall time."""
    import time

    deadline = time.monotonic() + timeout
    while runtime.step_count < n:
        assert time.monotonic() < deadline, f"only {runtime.step_count} steps in {timeout}s"
        time.sleep(0.02)


def test_play_then_stop_restores_initial_state(runtime, bus):
    box_id = bus.stage.entities[-1].id
    # Lift the box so it falls while playing.
    bus.execute(command_from_json("set_transform", {"id": box_id, "pos": [0.5, 0.0, 0.5], "quat": [1, 0, 0, 0]}))
    runtime.call(runtime._sync, bus.stage.clone())
    runtime.call(runtime._control, "play")
    wait_for_steps(runtime, 30)
    runtime.call(runtime._control, "pause")
    fallen = link_pos(runtime, "box")
    assert fallen[2] < 0.45, (fallen, runtime.step_count)
    runtime.call(runtime._control, "stop")
    np.testing.assert_allclose(link_pos(runtime, "box"), [0.5, 0.0, 0.5], atol=1e-5)
    assert runtime.mode == "edit" and runtime.step_count == 0


def test_live_edit_during_play_survives_stop(runtime, bus):
    box_id = bus.stage.entities[-1].id
    runtime.call(runtime._control, "play")
    bus.execute(command_from_json("set_transform", {"id": box_id, "pos": [-0.4, 0.2, 0.3], "quat": [1, 0, 0, 0]}))
    runtime.call(runtime._sync, bus.stage.clone())
    runtime.call(runtime._control, "stop")
    np.testing.assert_allclose(link_pos(runtime, "box"), [-0.4, 0.2, 0.3], atol=1e-5)


def test_structural_edit_while_playing_stops_and_rebuilds(runtime, bus):
    runtime.call(runtime._control, "play")
    bus.execute(command_from_json("add_entity", {"morph": BOX, "name": "box"}))
    result = runtime.call(runtime._sync, bus.stage.clone())
    assert result["rebuilt"] and runtime.mode == "edit"
    assert [e.name for e in runtime.scene.entities] == ["ground", "box", "box_1"]


def test_failed_build_recovers_previous_scene(runtime, bus):
    good_names = [e.name for e in runtime.scene.entities]
    bad = bus.stage.clone()
    from genesis_studio.core.stage import EntityNode, OptionRef

    bad.entities.append(EntityNode(name="broken", morph=OptionRef(type="morphs.Mesh", params={"file": "nope/missing.obj"})))
    with pytest.raises(Exception):
        runtime.call(runtime._sync, bad)
    assert [e.name for e in runtime.scene.entities] == good_names
    assert runtime.call(runtime._sync, bus.stage.clone())["rebuilt"] is False


def test_exported_script_rebuilds_same_scene(runtime, bus):
    code = codegen.export_script(bus.stage)
    ns: dict = {}
    exec(compile(code, "exported.py", "exec"), ns)

    def build_and_compare():
        scene = ns["build_scene"](show_viewer=False)
        try:
            return [(e.name, e.get_pos().cpu().numpy().round(5).tolist()) for e in scene.entities]
        finally:
            scene.destroy()

    exported = runtime.call(build_and_compare)
    studio = runtime.call(lambda: [(e.name, e.get_pos().cpu().numpy().round(5).tolist()) for e in runtime.scene.entities])
    assert exported == studio


def test_geometry_header_maps_links_to_nodes(runtime, bus):
    header, blob = runtime.geometry_message
    box_id = bus.stage.entities[-1].id
    box_links = [lk for lk in header["links"] if lk["nodeId"] == box_id]
    assert len(box_links) == 1 and box_links[0]["isBase"]
    assert len(blob) == header["bytes"] and header["url"] == f"/geometry/{header['generation']}.bin"


def test_geometry_is_quantized_deduped_and_accurate(runtime):
    import numpy as np

    from genesis_studio.core.stage import EntityNode, OptionRef
    from genesis_studio.gsapi import geometry

    stage = default_stage()
    stage.entities.append(EntityNode(name="franka", morph=OptionRef(type="morphs.MJCF", params={
        "file": "xml/franka_emika_panda/panda.xml"})))
    for i in range(3):  # three identical cubes share one mesh
        stage.entities.append(EntityNode(name=f"c{i}", morph=OptionRef(type="morphs.Box", params={
            "size": [0.05, 0.05, 0.05], "pos": [0.5, 0.1 * i, 0.03]})))
    runtime.call(runtime._sync, stage)
    header, blob = runtime.geometry_message
    cube_meshes = {lk["meshes"][0]["mesh"] for lk in header["links"] if lk["entity"].startswith("c")}
    assert len(cube_meshes) == 1

    def max_error():
        err = 0.0
        for e in runtime.scene.entities:
            if e.name == "ground":
                continue  # a 1 km plane quantizes coarsely, and it's flat
            for link in e.links:
                info = next(lk for lk in header["links"] if lk["idx"] == link.idx)
                for vg, m in zip(link.vgeoms, info["meshes"]):
                    local = geometry.quat_rotate(np.asarray(vg.init_quat), np.asarray(vg.init_vverts, dtype=np.float64))
                    local = local + np.asarray(vg.init_pos)
                    err = max(err, float(np.abs(geometry.decode_positions(header, blob, m["mesh"]) - local).max()))
        return err

    assert runtime.call(max_error) < 1e-4  # well under a tenth of a millimetre


def test_rebuild_from_ground_only_scene_sizes_contacts(runtime):
    """Regression: a ground-only build auto-sizes max_contacts to 0; rebuilds must re-derive it."""
    bus = CommandBus(default_stage())
    runtime.call(runtime._sync, bus.stage.clone())
    bus.execute(command_from_json("add_entity", {"morph": {**BOX, "params": {**BOX["params"], "pos": [0.5, 0, 0.2]}},
                                                 "name": "box"}))
    runtime.call(runtime._sync, bus.stage.clone())

    def fall():
        for _ in range(80):
            runtime.scene.step()
        return float(runtime._entity("box").get_pos()[2])

    assert runtime.call(fall) < 0.05  # landed on the ground without a contact-buffer error


def test_example_project_builds(runtime):
    from pathlib import Path

    from genesis_studio.core import project

    stage = project.load(Path(__file__).parent.parent / "examples" / "franka_cubes.gstudio")
    runtime.call(runtime._sync, stage)
    assert [e.name for e in runtime.scene.entities] == ["ground", "franka", "cube_red", "cube_blue"]
    header, _ = runtime.geometry_message
    red = next(lk for lk in header["links"] if lk["entity"] == "cube_red")
    assert red["meshes"][0]["color"] == pytest.approx([0.85, 0.25, 0.25])


def test_usd_stage_maps_entities_to_node(runtime):
    from pathlib import Path

    from genesis_studio.core import codegen, project
    from genesis_studio.core.stage import set_project_dir

    ex = Path(__file__).parent.parent / "examples" / "usd_crates.gstudio"
    set_project_dir(ex)
    try:
        stage = project.load(ex)
        runtime.call(runtime._sync, stage)
        crates = stage.entities[1]
        assert len(runtime.entity_names[crates.id]) == 2
        assert runtime.entity_names[stage.entities[2].id] == ["box"]
        header, _ = runtime.geometry_message
        assert {lk["nodeId"] for lk in header["links"] if lk["morph"] == "morphs.USD"} == {crates.id}
        states = runtime.call(runtime._entity_state, crates.id)
        assert len(states) == 2 and all(len(s["pos"]) == 3 for s in states)
        code = codegen.export_script(stage)
        assert "scene.add_stage(gs.morphs.USD(file='/" in code  # project-relative file exported as absolute
        # Changing anything on a USD node rebuilds; a plain entity next to it can still be moved live.
        moved = stage.clone()
        moved.entities[2].morph.params["pos"] = [0.0, -0.3, 0.2]
        assert runtime.call(runtime._sync, moved)["rebuilt"] is False
    finally:
        set_project_dir(None)
