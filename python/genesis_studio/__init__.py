"""Genesis Studio: the open-source studio and scene editor for Genesis World."""

__version__ = "0.1.0.dev0"


def attach(scene, **kwargs):
    """Open the studio on a built scene that your own script steps. See :mod:`genesis_studio.attach_mode`."""
    from genesis_studio.attach_mode import attach as _attach

    return _attach(scene, **kwargs)


__all__ = ["__version__", "attach"]
