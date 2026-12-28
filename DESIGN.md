# Sortify design rules

Based on the Apple `DESIGN.md` from https://github.com/VoltAgent/awesome-design-md
(`design-md/apple/DESIGN.md`), adapted to a Qt desktop app. The colours and the
style sheet live in `ui_theme.py`; change them there, never inline in a page.

## Principles

- **Photos first, the interface recedes.** No decoration, no gradients, no shadows.
- **One accent.** Action Blue is the only "click me" colour: links, the one main
  button of a page, focus rings, selection. No green "go" buttons.
- **One main button per screen.** Everything else is a text link, an icon inside
  its field, a context-menu entry, a keyboard shortcut or a double-click.
  A control that cannot be used right now is hidden, not shown greyed out
  (the main button is the exception, so the layout stays still).

## Colours

| Token | Light | Dark | Use |
|---|---|---|---|
| `bg`, `surface` | `#ffffff` | `#1d1d1f` | page canvas, cards, fields |
| `side`, `raised` | `#f5f5f7` | `#161617` / `#2a2a2c` | sidebar, quiet fills, hover |
| `pearl` | `#fafafc` | `#323234` | secondary button fill |
| `border` | `#e0e0e0` | `#3a3a3c` | 1px hairlines |
| `text` | `#1d1d1f` | `#f5f5f7` | all headings and body |
| `muted` | `#6e6e73` | `#a1a1a6` | secondary copy |
| `accent` | `#0066cc` | `#2997ff` | the single action colour |
| `focus` | `#0071e3` | `#2997ff` | focus ring, selected item border |
| `bad` | `#d70015` | `#ff6961` | errors only |

## Type

Segoe UI (the system face on Windows). Weights 400 and 600 only; never 500 or 700.
Page title 20pt/600, card title 10.5pt/600, body 10pt/400.

## Shapes

Four radii and nothing in between: 8 (list items, menu rows), 11 (fields,
secondary buttons, menus), 18 (cards, photo panels), pill (the main button and
the search box).

## Components

- **Main button** (`ui.kind(b, "primary")`): blue pill, white text. One per screen.
- **Secondary button** (plain `QPushButton`): pearl fill, hairline, radius 11. Rare.
- **Link** (`ui.kind(b, "quiet")`): blue text, no frame. Back, stop, undo, clear…
- **Folder field** (`ui.browse(edit, slot)`): the folder icon sits inside the field.
- **Search box** (`ui.search_field(edit, slot)`): pill with a magnifier; Enter searches.
- **Card** (`ui.card`): white, hairline, radius 18, padding 20. No shadow.
- **Photo panel** (`ui.PhotoGrid`): selected photo = blue 2px border on a pale blue
  fill; actions live in the right-click menu; an empty panel says what will appear.
- **Segmented choice**: grey track, the chosen segment is white with a blue border.

## Don't

- Don't add a button for an action that already has a menu entry or a shortcut.
- Don't introduce a second accent colour or coloured status buttons.
- Don't add shadows or gradients.
- Don't leave a "stop" control visible while nothing is running.
