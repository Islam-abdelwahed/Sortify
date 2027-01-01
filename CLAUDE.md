# Sortify

Read `DESIGN.md` before any change to the interface, and follow it.

The rule that is easiest to forget: **a change to one control is a change to
every control of that kind.** Before editing, search all the pages (`app.py`,
`clean_tab.py`, `find_page.py`, `import_tab.py`, `backup_tab.py`,
`trash_page.py`, `memory_page.py`, `settings_tab.py`, `licence_page.py`,
`home_page.py`, `welcome.py`) for the same thing and change them together,
through the shared control in `ui_theme.py`. Finish with the checklist at the
end of `DESIGN.md`, and report which pages changed and which were left out and why.

Every interface text goes in `T("…")` with its English in `lang_en.py`;
`python lang.py` must report nothing missing or unused.

## Checks

`python tests/run.py` runs every check of the interface without a window (add `en`
for English, or part of a name to run some). Each one builds its own folder of
drawn pictures; none reads the user's photos. Run them after any change, and add a
check in `tests/` for what was changed.
