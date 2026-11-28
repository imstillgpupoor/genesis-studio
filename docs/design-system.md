# Design system: Cyanotype

Genesis Studio's visual language is called **Cyanotype**, after the blueprint process. It treats the editor as an engineering drawing: linework instead of cards, square corners, a quiet ink-blue ground, warm paper-coloured type, and one accent colour that means *selected*. The light theme, **Vellum**, is the same drawing on paper.

## Why this and not a component library

We evaluated [Astryx](https://github.com/meta/astryx), Meta's open-source design system (MIT, React 19 and StyleX, 150+ components, themes as CSS custom properties). It is well built, but it targets roomy SaaS screens: 32 px controls, 8–16 px radii, and no dock, property grid or tree. A simulator workbench needs the opposite. It must be dense, numeric, and spatial, and nearly every surface (viewport, inspector, dock, transport) is custom. So we took Astryx's *approach*: themes are CSS custom-property overrides, light/dark pairs share one token set, and palettes are generated. We kept the components our own.

The tokens use the [W3C Design Tokens format](https://www.designtokens.org/) (stable since 2025.10) and are compiled by [Style Dictionary](https://styledictionary.com/) (Apache-2.0).

## Principles

1. **The viewport is the drawing; everything else is the margin.** The chrome is low-contrast linework, so the scene is the brightest, most saturated thing on screen.
2. **One accent, one meaning.** Sodium orange means *selected / active / primary*: the selected object's inked outline, the active tab's top rule, the margin tick on fields you set, the Play button. It is the 3D-tool convention for selection, and it's distinct from every status colour.
3. **Signals are a fixed vocabulary.** Cyan ink = *live* (applies without a rebuild). Green = *running*. Ochre = *paused / pending*. Red = *error*. Axis x / y / z = red / green / blue, everywhere: gizmo, vector fields, HUD.
4. **Numbers are set in mono, with tabular figures.** Values, the clock, type keys and the console use Atkinson Hyperlegible Mono, so `0`/`O` and `1`/`l`/`I` never collide and columns don't jitter while the simulation runs.
5. **Authored vs default is visible.** A field you set has a sodium tick in the margin and bright text. Defaults are faint. Reset (↺) appears only where there is something to reset.
6. **Rules, not boxes.** Hierarchy comes from hairlines, title strips (`01 MORPH ───── morphs.Box`) and spacing, not from nested rounded cards or shadows. Shadows appear only on floating dialogs.
7. **Calm motion.** 90–140 ms, a decisive ease-out, no bounce. Nothing animates while you are reading a number.

## Typography

| Role | Family | Size |
|---|---|---|
| UI text | **Atkinson Hyperlegible Next** (Braille Institute, 2025, OFL) | 12.5 px |
| Values, code, type keys, tabs, captions | **Atkinson Hyperlegible Mono** (OFL) | 11.5 / 10.5 px |
| Simulation clock | Mono, medium | 19 px |

Atkinson Hyperlegible was designed for low-vision readers. Its letterforms are deliberately distinct, which is exactly what a dense numeric inspector needs. It is rarely seen in tool UIs, so the studio doesn't look like every other dev tool. Captions and tab labels are uppercase mono with 0.09 em tracking, like the lettering on a drawing's title block. The fonts are bundled (`@fontsource`), so the studio works offline and over SSH tunnels.

## Colour

All colours are authored in OKLCH (perceptually uniform), and the build checks WCAG 2 contrast for every pair the UI uses. **The build fails if any pair drops below its threshold**: 7:1 for primary text, 4.5:1 for secondary, tertiary and signal text, and 3:1 for UI graphics. The first run caught the Vellum accent at 4.44:1 against white text, and the accent was deepened to pass.

| Token | Cyanotype | Vellum | Used for |
|---|---|---|---|
| `surface.canvas` | ink blue `oklch(0.165 0.025 252)` | vellum `oklch(0.962 0.012 85)` | viewport |
| `surface.panel` / `chrome` / `sunken` / `raised` | stepped ink | stepped paper | panels / bars / inputs and console / dialogs |
| `text.primary` | paper `oklch(0.935 0.018 85)` | ink `oklch(0.24 0.025 255)` | |
| `accent.base` | sodium `oklch(0.76 0.15 62)` | sodium `oklch(0.555 0.165 46)` | selection, active, primary |
| `signal.live` / `running` / `caution` / `danger` | cyan / green / ochre / red | darker for paper | state vocabulary |
| `axis.x/y/z` | | | gizmo, vector fields, HUD |
| `viewport.*` | drafting grid, porcelain robots, earth-tone bodies | blueprint grid, graphite robots | 3D scene |

In the viewport, robots (articulated entities) render in porcelain (graphite on Vellum). Single bodies cycle through five muted earth tones: clay, sage, steel, sand and plum. Colours a scene authored itself are kept. The selection is drawn like a redline: a faint sodium wash, a silhouette contour (an inverted hull pushed 3.5 mm out along the normals, so smooth shapes get an outline too), and inked creases (edges sharper than 28°). The shape stays legible instead of being flooded with colour.

## Space and size

A 2 px-based scale (`space.1`…`space.9` = 2, 4, 6, 8, 10, 12, 16, 20, 24 px). Controls are 24 px tall, tree rows 22 px, tabs 28 px, the toolbar 40 px and the status bar 24 px. Radii are 0, 2 or 4 px.

## Signature elements

- **Transport bay:** Play / Step / Stop recessed into the toolbar like an instrument panel, with the simulation clock (`T 00:03.430`) as its readout. The `T` takes the state colour.
- **Title-block status bar:** state lamp, backend, `dt`, entity and link counts, build time, selection, version, each in its own ruled cell.
- **Drafting viewport:** a 10 cm / 1 m grid that fades into the canvas, a 1-2-5 scale bar that follows zoom, a caption strip, and axis letters.
- **Registration-target mark:** the alignment symbol printed on every drawing sheet, with a sodium centre.
- **Icons:** a small custom set on a 16-unit grid with a 1.5 stroke, square caps and mitred joins (`web/src/design/Icon.tsx`).

## Using it

```
web/design/tokens/core.json              space, size, type, motion, line
web/design/tokens/theme.cyanotype.json   colours (dark, default)
web/design/tokens/theme.vellum.json      colours (light)
web/design/build-tokens.mjs              Style Dictionary build + contrast gate
  → web/src/design/tokens.css            --gs-* custom properties ([data-theme] switches)
  → web/src/design/tokens.ts             sRGB hex per theme for three.js
```

`npm run tokens` rebuilds them, and `npm run build` and `npm run dev` run it first. Don't hard-code colours. Use `--gs-*` variables in CSS and `themes[...]` in TypeScript.

### For extension panels

These aliases are stable API: `--text`, `--muted`, `--faint`, `--line`, `--line-strong`, `--panel`, `--sunken`, `--accent`, `--accent-wash`, `--live`, `--running`, `--warn`, `--danger`, `--mono`, `--ui`. So are the classes `gs-ext-pad`, `gs-kv`, `gs-table` and `gs-button`. A panel built with them follows the user's theme, and a [distribution](extending/distributions.md)'s accent colour, automatically.
