# Sortify design rules

Based on the Apple `DESIGN.md` from https://github.com/VoltAgent/awesome-design-md
(`design-md/apple/DESIGN.md`), adapted to a Qt desktop app. The colours and the
style sheet live in `ui/theme.py`; change them there, never inline in a page.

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
| `side`, `raised` | `#f5f5f7` | `#161617` / `#2a2a2c` | quiet fills, hover |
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

## One thing, one look, on every page

The same kind of thing looks and behaves the same wherever it appears. A change
to one of them is a change to all of them.

- A request about a control on one page ("make the back button an outline
  button", "give the copy button an arrow") means every page that has that kind
  of control. Find them all before changing any:
  every file in `pages/` (`sort`, `clean`, `find`, `phone_import`, `backup`,
  `trash`, `people`, `settings`, `subscription`, `home`, `welcome`).
- Build a control once, in the `ui/` package (`ui/controls.py`, or
  `ui/photo_grid.py` for the picture grid), and use it as `ui.name`. Never
  style or lay out a one-off on a page. If a page needs something the shared
  control cannot do, extend the shared control.
- A page that works in steps inherits `StepsPage` (`pages/steps_page.py`). The
  title, the steps bar, the loading screen, the stop link and what happens on a
  failure are built there and nowhere else: a page only builds one widget per
  step and says which of its controls to lock while it works. To change how
  steps, loading or results behave, change `StepsPage`.
  `tests/step_pages_alike.py` fails when one of these pages is built differently
  from the others; extend it when a new shared part is added.
- One question, one place. A choice is asked once (copy or move lives on the
  button's arrow, not also as a settings question).
- When a page is left out on purpose, say which and why in the report. Silence
  means it was forgotten.

## Components

Each row is the only way to make that thing.

- **Main button** (`ui.kind(b, "primary")`, or `"go"` when it changes files):
  blue pill, white text. One per screen.
- **Button with two ways** (`ui.SplitButton`): the main button with an arrow at
  its side; the arrow's menu switches what the button does, and the button's
  words say which. Every button that can copy or move is one of these, and so
  is the cleaning result's button (the selected photos go, or the selected
  stay and the rest go). Where only one way is possible the arrow is hidden
  (`set_switchable(False)`). A page never adds a second button or a setting
  out of sight for the other way.
- **A result with sections** (a list at the side, photos beside it): the main
  button acts on the section in view only, its summary line counts that
  section only, and the page stays on the result afterwards.
- **Selecting** (`ui.selectable(view)`): one way on every panel, a grid of
  photos, a grid of faces or a tree. Click, Ctrl+click, Shift+click, Ctrl+A,
  and in a grid a box dragged over the items; Esc or a click on empty space
  clears; a tag in the corner counts what is selected and a click on it
  clears. No page sets a selection mode or builds a counter itself, and no
  panel of pictures is left able to select only one. `ui.PhotoGrid` calls it
  for itself. No tick boxes and no per-photo buttons.
- **A selection that is a decision** (`ui.selectable(view, sticky=True)`,
  `ui.PhotoGrid(sticky=True)`): where the page acts on what is selected and
  losing it would cost the user (the cleaning result, where the program
  selects its suggestion first; the faces to look for on the search page).
  There a click adds or takes one item, a dragged box adds, and a double
  click, the arrow keys and a click on empty space leave the selection alone;
  in a photo grid the menu is about the photo under the mouse.
- **Bottom row** (`ui.bottom_row`): the row under a step or a result. The main
  button comes first, what goes with it sits beside it, a line of text takes
  the room between, and the size sliders (or a far link such as an undo) are at
  the other side. Never lay this row out by hand.
- **A button inside a table or tree row**: `ui.cell_button`.
- **Same name** (`ui.ask_clash(parent, count)`): when a copy or a move would put a photo
  under a name another photo already has in that folder, the user is asked once, as in
  Explorer: replace, skip, or rename. The work itself is `apply.clashes` and
  `apply_plan(..., on_clash=)`. A page never renames or overwrites a clash on its own.
- **Menu** (`ui.menu(parent)`): every right-click menu and every button's menu. It reads
  in the direction of the language (words at the right and shortcuts at the left in
  Arabic, the other way round in English), also on a panel that is laid out left to
  right such as the picture grid. A page never builds a `QMenu` itself.
- **Back** : one outline button (`"outline"`) in the top bar, on every page but
  home. It steps back inside a page with steps, then to the page before. No
  back buttons at the bottom of pages.
- **Link** (`ui.kind(b, "quiet")`): blue text, no frame. Stop, undo, clear, the
  folder's name on a result…
- **Folder field** (`ui.browse(edit, slot)` + `edit._browse` beside the field):
  a bordered "Choose folder…" button with a folder on it, next to the field.
- **Search box** (`ui.search_field(edit, slot)`): pill with a magnifier; Enter searches.
- **Question** (`ui.Choice`): a segmented choice with one line under it saying
  what the answer does.
- **Switch** (`ui.Toggle`): for a setting that acts the moment it changes. Not a checkbox.
- **Card** (`ui.card`): white, hairline, radius 18, padding 20. No shadow.
- **Picture grid** (`ui.PhotoGrid` for photos, `ui.HintList` in icon mode for
  faces): columns share the panel's width; pictures load as they scroll into
  view; a box dragged past the edge scrolls; selected = blue 2px border on a
  pale blue fill; actions live in the right-click menu; an empty grid says
  what will appear; size from `ui.thumb_slider`.
  Photos that belong together (the copies of one picture) have a row of
  their own with a hairline under it (`end_row()`), never a grid of their own.
- **Progress**: a page's long job has a screen to itself (big line, bar, hint,
  Stop). A short job on a result page shows `ui.Ring` beside the field that
  started it, and only while it runs.
- **Icons**: an icon alone is not enough for an action people must find. Give it words.

## Pages

Every task page is built the same way:

1. **Steps** (`ui.Steps`): the folder, then the questions if there are any, then
   the result. The first step shows no panels: the folder, one main button, one
   line of help.
2. **Working**: its own screen. The steps bar is hidden while it runs and comes
   back if it stops or fails, on the step it started from, with the reason.
3. **Result**: it gets the whole page. The title and the steps bar are hidden;
   the status line sits above the photos, not on a row of its own.

And they move the same way:

- Opened from a home tile, a page starts from its first step. Coming back to it
  from settings, the bin or people finds it as it was left.
- Going home from a result that would be lost asks first. A page in the middle
  of a job is left to run and is not reset.
- A step's hint is cleared when the step is left.

## Words

- Every text is Arabic in the code inside `T("…")`, with its English in
  `lang_en.py`. `python lang.py` must report 0 missing and 0 unused.
- Every layout is checked in both directions (`SORTIFY_LANG=ar` and `en`).
- A button says what it will do ("Move to the output folder"), not a bare
  "Apply" or "OK".

## Before calling a UI change done

1. Searched every page for the same kind of thing, and changed them all.
2. Used or extended the shared control in `ui/`, or `StepsPage` for anything
   about steps, loading and results.
3. Checked Arabic and English.
4. Removed what the change made redundant (an old button, a duplicate question,
   an unused translation).
5. `python tests/run.py` passes, and `python lang.py` reports nothing missing
   or unused.
6. The report lists the pages changed and the pages left out, with the reason.

## Don't

- Don't add a button for an action that already has a menu entry or a shortcut.
- Don't introduce a second accent colour or coloured status buttons.
- Don't add shadows or gradients.
- Don't leave a "stop" control visible while nothing is running.
- Don't change a control on one page and leave its twins on the others.
- Don't ask the same question in two places.
- Don't put a back button at the bottom of a page.
