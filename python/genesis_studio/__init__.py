"""Genesis Studio: the open-source studio and scene editor for Genesis World."""

__version__ = "0.1.0.dev0"


def attach(scene, **kwargs):
    """Open the studio on a built scene that your own script steps. See :mod:`genesis_studio.attach_mode`."""
    from genesis_studio.attach_mode import attach as _attach

    return _attach(scene, **kwargs)


def load_project(path, **scene_overrides):
    """Load a ``.gstudio`` project into an unbuilt ``gs.Scene``: ``scene, entities = load_project(path)``."""
    from genesis_studio.loader import load_project as _load

    return _load(path, **scene_overrides)


__all__ = ["__version__", "attach", "load_project"]
