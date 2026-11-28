import json

import pytest

from genesis_studio.core import codegen, project, registry
from genesis_studio.core.commands import CommandBus, CommandError, command_from_json
from genesis_studio.core.stage import EntityNode, OptionRef, Stage, default_stage, instantiate

FRANKA = {"type": "morphs.MJCF", "params": {"file": "xml/franka_emika_panda/panda.xml"}}


def test_registry_resolves_public_type_keys(gs_ready):
    keys = registry.keys()
    for k in ("morphs.URDF", "morphs.MJCF", "morphs.Box", "materials.Rigid", "materials.MPM.Sand", "options.SimOptions"):
        assert k in keys
    import genesis as gs

    assert registry.resolve("materials.MPM.Sand") is gs.materials.MPM.Sand
    assert registry.type_key(gs.morphs.URDF) == "morphs.URDF"


def test_describe_has_schema_and_numpydoc_field_docs(gs_ready):
    d = registry.describe("materials.Rigid")
    assert d["schema"]["properties"]["friction"]["anyOf"][0]["maximum"] == 5.0
    assert "friction" in d["fields"]["friction"]["doc"].lower() or d["fields"]["friction"]["doc"]
    assert d["fields"]["rho"]["doc"].startswith("The density")
    json.dumps(d)  # must be wire-serializable


def test_parse_numpydoc_params():
    doc = """Summary.

    Parameters
    ----------
    a : int
        First line.
        Second line.
    b : float, optional
        Bee.

    Returns
    -------
    x : int
        Not a parameter.
    """
    out = registry.parse_numpydoc_params(doc)
    assert out == {"a": {"type": "int", "doc": "First line. Second line."}, "b": {"type": "float, optional", "doc": "Bee."}}


def test_add_undo_redo_and_unique_names(gs_ready):
    bus = CommandBus(default_stage())
    bus.execute(command_from_json("add_entity", {"morph": FRANKA, "name": "robot"}))
    bus.execute(command_from_json("add_entity", {"morph": FRANKA, "name": "robot"}))
    assert [e.name for e in bus.stage.entities] == ["ground", "robot", "robot_1"]
    bus.undo()
    assert [e.name for e in bus.stage.entities] == ["ground", "robot"]
    bus.redo()
    assert [e.name for e in bus.stage.entities] == ["ground", "robot", "robot_1"]
    assert bus.history()["undoLabel"] == "Add robot_1"


def test_invalid_param_is_rejected_and_stage_unchanged(gs_ready):
    bus = CommandBus(default_stage())
    bus.execute(command_from_json("add_entity", {"morph": {"type": "morphs.Box", "params": {"size": [0.1, 0.1, 0.1]}}}))
    box = bus.stage.entities[-1]
    before = bus.stage.clone()
    with pytest.raises(CommandError):
        bus.execute(command_from_json("set_param", {
            "target": f"{box.id}/material", "key": "friction", "value": 100.0, "optionType": "materials.Rigid"}))
    assert bus.stage == before
    assert not bus.history()["canRedo"]


def test_euler_and_quat_are_exclusive_and_transform_undo(gs_ready):
    bus = CommandBus(default_stage())
    params = {"size": [0.1, 0.1, 0.1], "euler": [0, 0, 90]}
    bus.execute(command_from_json("add_entity", {"morph": {"type": "morphs.Box", "params": params}}))
    box = bus.stage.entities[-1]
    bus.execute(command_from_json("set_transform", {"id": box.id, "pos": [1, 2, 3], "quat": [1, 0, 0, 0]}))
    assert box.morph.params == {"size": [0.1, 0.1, 0.1], "pos": [1.0, 2.0, 3.0], "quat": [1.0, 0.0, 0.0, 0.0]}
    instantiate(box.morph)  # valid: euler was dropped
    bus.undo()
    assert bus.stage.entities[-1].morph.params == params


def test_to_python_lines(gs_ready):
    bus = CommandBus(default_stage())
    e = bus.execute(command_from_json("add_entity", {"morph": FRANKA, "name": "franka"}))
    assert e.python == "franka = scene.add_entity(gs.morphs.MJCF(file='xml/franka_emika_panda/panda.xml'), name='franka')"
    fid = bus.stage.entities[-1].id
    e = bus.execute(command_from_json("set_param", {
        "target": f"{fid}/material", "key": "friction", "value": 0.7, "optionType": "materials.Rigid"}))
    assert e.python == "franka.set_friction(0.7)"
    e = bus.execute(command_from_json("set_param", {"target": "settings/sim", "key": "dt", "value": 0.005}))
    assert e.python == "# scene.sim.dt = 0.005  (rebuilds the scene)"


def test_project_roundtrip(tmp_path, gs_ready):
    stage = default_stage()
    stage.entities.append(EntityNode(name="box", morph=OptionRef(type="morphs.Box", params={"pos": [0.5, 0, 0.1]})))
    stage.setting("sim").params["dt"] = 0.005
    path = project.save(stage, tmp_path / "demo.gstudio")
    assert path.name == "stage.json"
    assert project.load(tmp_path / "demo.gstudio") == stage


def test_export_script_contents(gs_ready):
    stage = default_stage()
    stage.entities.append(EntityNode(name="cube 1", morph=OptionRef(type="morphs.Box", params={"size": [0.05] * 3})))
    stage.setting("sim").params["dt"] = 0.005
    code = codegen.export_script(stage, title="demo")
    assert "sim_options=gs.options.SimOptions(dt=0.005)," in code
    assert "cube_1 = scene.add_entity(gs.morphs.Box(size=(0.05, 0.05, 0.05)), name='cube 1')" in code
    compile(code, "demo.py", "exec")


def test_empty_stage_json_is_versioned():
    assert Stage().to_json()["format_version"] == 1


def test_example_projects_load_and_validate(gs_ready):
    from pathlib import Path

    from genesis_studio.core.commands import validate
    from genesis_studio.core.stage import set_project_dir

    examples = sorted(Path(__file__).parent.parent.joinpath("examples").glob("*.gstudio"))
    assert len(examples) >= 2
    try:
        for ex in examples:
            set_project_dir(ex)
            stage = project.load(ex)
            validate(stage, [e.id for e in stage.entities])
    finally:
        set_project_dir(None)
