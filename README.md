# Sortify

Turns a phone gallery dump (one huge folder with everything mixed together)
into an organized library.

```
<dest>/
  2024/
    1 - Events/2024-11-18 (212)/   every photo and video of a busy day (trip, party, outing)
    2 - One person/
    3 - Two people/
    4 - Group/                     three people or more
    5 - Videos/                   optional: videos can be filed by people like photos
    6 - Screenshots/
    9 - Other/                     sky, nature, objects, anything else
```

## How it decides

- **Year / day** come from the capture date inside the file (EXIF for photos,
  QuickTime header for videos). File time is only a fallback. Shots before
  04:00 count as the previous day, so a party that runs past midnight stays together.
- **Events**: a run of shots with no gap longer than 2 hours, with at least 15 shots over at least 20 minutes (all adjustable), gets its own folder. Morning and evening shots on one day are separate runs, and each must qualify alone.
- **Me / Others**: single-person photos are split by face. The owner is taken to be the face that appears alone most often; right-click a thumbnail and pick "this is me" to correct it. Face prints stay in `~/.sortify` on this machine.
- **Nature**: a picture-understanding model (SigLIP 2, Apache 2.0) decides whether a photo with nobody in it is scenery, a building or something else. Photos it is at least 60% sure are scenery (adjustable) go to `7 - Nature`. The model is downloaded once into `~/.sortify/models` (178 MB for sorting).
- **Search by words**: the same model matches typed words, Arabic or English, to photos. This needs the text half of the model as well (539 MB more). Everyday Egyptian words are swapped for standard Arabic first (`organizer/search.py`).
- **People**: faces are counted with OpenCV's YuNet detector. Small faces far
  behind the main subject are ignored.
- **Files that belong together move together**: the Live Photo clip
  (`IMG_1234.MOV`), the edited version (`IMG_E1234.HEIC`) and the edit sidecars
  (`IMG_1234.AAE`, `IMG_O1234.AAE`) follow their photo.

## Stock-take tab

Scans a folder and everything under it and proposes what could go:

- **Duplicates**: byte-identical files, and the same picture saved at another
  size or compression. All copies are shown side by side with resolution,
  size and sharpness; the best one is marked (highest resolution, then
  sharpest, then the camera original, then the larger file) and you can
  overrule it.
- **Blurry**: sharpness is measured along four directions in the sharpest
  parts of the frame, so hand shake is caught and a soft background is not.
- **Dark or blank**, **very short videos** (Live Photo clips that still have
  their photo are left alone) and **other** (empty, unreadable, tiny, stray
  sidecars, non-media files).

Ticked items are moved to `_sortify_review/<category>/` inside the scanned
folder, keeping their sub-folder. Nothing is deleted, and the move can be undone.

## People tab

Reads the faces in a folder (and its sub-folders), groups them into people and
shows one face per person. Pick one or more faces to see the photos they are
in: all of them together, any of them, or only them with nobody else. People
can be named (two groups given the same name are merged), and the results can
be copied to a folder. Face prints, face crops and names stay in `~/.sortify`.

## Safety

- *Analyze* never touches a file. You review the proposed folders and thumbnails first.
- Nothing is ever overwritten and photo contents are never modified.
- Every run writes a log in `<dest>/_sortify_log/`; *Undo* puts everything back.

## Run

```
py -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python app.py
```

Command line (dry run unless `--apply` is given):

```
.venv\Scripts\python -m organizer "D:\Photos\dump" --event-min 20
.venv\Scripts\python -m organizer "D:\Photos\dump" --apply
.venv\Scripts\python -m organizer "D:\Photos\dump" --undo
```

## Layout

- `organizer/scan.py` – dates and grouping of related files
- `organizer/faces.py` – people counting, with an on-disk cache in `~/.sortify`
- `organizer/plan.py` – which folder each item goes to
- `organizer/apply.py` – move / copy / undo
- `organizer/clean.py` – stock-take: sharpness, duplicates, short videos
- `organizer/people.py` – grouping faces into people, search
- `organizer/vision.py` – the picture-understanding model: download, photo and text numbers, cache
- `organizer/scene.py` – scenery / building / other, from the model
- `organizer/search.py` – search by typed words
- `app.py` – the window, its pages and the way between them
- `pages/` – one file per page; the pages that work in steps share `pages/steps_page.py`
- `ui/` – the shared interface kit: theme, saved settings, controls, the picture grid
- `tests/` – checks of the interface, run with `python tests/run.py`
