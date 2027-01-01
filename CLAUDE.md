# Sortify

Read `DESIGN.md` before any change to the interface, and follow it.

The rule that is easiest to forget: **a change to one control is a change to
every control of that kind.** Before editing, search every file in `pages/` for
the same thing and change them together, through the shared control in `ui/`
(or `pages/steps_page.py` for steps, loading and results). Finish with the checklist at the
end of `DESIGN.md`, and report which pages changed and which were left out and why.

Every interface text goes in `T("…")` with its English in `lang_en.py`;
`python lang.py` must report nothing missing or unused.

**An analysis reads only what the answers ask for.** Opening every file (faces,
sharpness, scenery, video frames) is the wait the user pays for, so a question
that is off must cost nothing: the page's `needs()` says what the answers as they
are use, the analysis is given exactly that, and `to_result()` analyses again
when an answer is turned on that needs something not read yet. A new question
or a new measurement goes through `needs()`, and `tests/*_reads_what_is_asked.py`
counts what was opened.

**A change to a result works out only what changed.** What is worked out by looking at
every photo (outings, look-alikes, copies, counts) is kept for as long as the analysis
is on screen (`plan.Memo`, `clean.Memo`), and a drag, a merge, a name, a click or a move
applies the decision to it. Anything that compares every photo with every other runs off
the window's thread, in blocks, says how far it is and can be stopped.
`tests/*_reads_nothing.py`, `tests/*_without_reading.py` and
`tests/smart_outings_as_before.py` count what was read and compare the result with one
built from nothing.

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
