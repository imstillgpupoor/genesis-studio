# __TITLE__

A [Genesis Studio](https://github.com/) extension.

```bash
pip install -e ".[dev]"     # registers the extension with Genesis Studio
gs-studio                   # the "__TITLE__" panel appears next to the inspector
pytest                      # runs the extension against a headless studio
```

- `src/__PACKAGE__/__init__.py`: the extension. `activate()` registers ops, commands, panels and toolbar actions.
- `src/__PACKAGE__/panel.js`: the web panel, a plain ES module exporting `mount(element, studio)`.

The SDK reference is `genesis_studio.sdk`. Use only names exported there; they are the stable API.
