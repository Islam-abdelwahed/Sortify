# Sortify

Read `DESIGN.md` before any change to the interface, and follow it.

The rule that is easiest to forget: **a change to one control is a change to
every control of that kind.** Before editing, search every file in `pages/` for
the same thing and change them together, through the shared control in `ui/`
(or `pages/steps_page.py` for steps, loading and results). Finish with the checklist at the
end of `DESIGN.md`, and report which pages changed and which were left out and why.

Every interface text goes in `T("…")` with its English in `lang_en.py`;
`python lang.py` must report nothing missing or unused.

## Where things are

- `app.py` – the window, its pages and the way between them.
- `pages/` – one file per page. The pages that work in steps inherit
  `pages/steps_page.py`.
- `ui/` – the shared kit, used as `import ui`: `theme`, `store` (saved settings),
  `controls`, `photo_grid`, `task`.
- `organizer/` – the logic, with no interface code in it.
- `lang.py`, `lang_en.py`, `licence.py`, `recent.py`, `thumbs.py`, `app_log.py` –
  services the pages share.

## Checks

`python tests/run.py` runs every check of the interface without a window (add `en`
for English, or part of a name to run some). Each one builds its own folder of
drawn pictures; none reads the user's photos. Run them after any change, and add a
check in `tests/` for what was changed.
