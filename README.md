# Sortify

<<<<<<< HEAD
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
- `organizer/search.py`, `search_tab.py` – search by typed words
- `app.py` and the `*_tab.py` files – the PyQt6 window, one file per page
=======
## Overview

Sortify is a modern Python-based GUI application designed to streamline file management tasks, particularly for organizing and filtering photos, documents, and PDFs. Built with PyQt6, it provides an intuitive interface to run various file processing scripts without blocking the UI. The app supports operations like deduplication, sorting by date or color, OCR-based moving, gender/paper filtering (using AI models), and more. It's ideal for users dealing with large media libraries or document archives.

Key highlights:
- **Non-blocking Execution**: Long-running tasks run in background threads with real-time progress logs.
- **Modular Design**: Core logic is separated into individual scripts for easy maintenance and extension.
- **Cross-Platform**: Runs on Windows, macOS, and Linux (with Python installed).

## Features

- **Gender Filter**: Classifies images into "men" and "women" folders using pre-trained AI models (requires TensorFlow).
- **Paper Filter**: Moves document-like images to a specified folder (requires TensorFlow).
- **Move by Color**: Filters and moves images based on dominant color ranges.
- **OCR Move**: Scans images for specific text (e.g., titles) and moves matching ones (requires Tesseract OCR).
- **Move by Date**: Organizes files into year-based subfolders using creation/modification timestamps.
- **Deduplication**: Removes duplicates, keeping the best quality version; options for split or temp folder handling.
- **PDF Duplicates**: Identifies and moves duplicate PDFs based on first-page content hashes.
- **Folder Compare**: Compares images across folders and moves duplicates.
- **Progress Dialog**: Shows logs and an indeterminate progress bar during operations.
- **Executable Build**: Package into a standalone app using PyInstaller for easy distribution.

## Installation

### Prerequisites
- Python 3.8+ (tested on 3.12).
- Install dependencies via `requirements.txt`:
  ```
  pip install -r requirements.txt
  ```
  Contents of `requirements.txt`:
  ```
  PyQt6
  Pillow
  imagehash
  tensorflow  # For AI-based filters
  numpy
  opencv-python
  PyPDF2
  pytesseract
  ```

- For OCR: Install [Tesseract OCR](https://github.com/tesseract-ocr/tesseract) and update the path in `scripts/ocr_move.py` if needed (default: `C:\\Program Files\\Tesseract-OCR\\tesseract.exe`).

### Setup
1. Clone or download the repository:
   ```
   git clone <repo-url>  # If hosted on Git
   cd sortify
   ```
2. Install dependencies as above.
3. Run the app:
   ```
   python main.py  # Or app.py if renamed
   ```

## Usage

1. Launch the app: A dashboard window appears.
2. Select a **Source Folder** (common for all tools).
3. Choose a **Tool** from the dropdown (e.g., "Move by Color").
4. Fill tool-specific fields (e.g., target folder, color delta).
5. Click **Run Selected Tool**.
   - A modal progress dialog shows with logs and a spinning bar.
   - Operations run in the background; close the dialog to cancel viewing (thread continues).
6. Check logs for details/errors.

Example: For deduplication, select "Deduplication", choose type (Split or Temp), set folders, and run.

## Building Standalone Executable

To create a double-clickable app (no Python needed):
1. Install PyInstaller: `pip install pyinstaller`.
2. Run:
   ```
   pyinstaller --onefile --windowed --name Sortify main.py
   ```
3. Find `Sortify.exe` (Windows) or equivalent in the `dist/` folder.
   - Add `--clean` for fresh builds.
   - For TensorFlow issues: Add `--hidden-import=tensorflow` or similar.

Note: The executable may be large (~200MB+) due to dependencies like TensorFlow.

## Project Structure

```
sortify/
├── main.py              # GUI entry point
├── requirements.txt     # Dependencies
├── scripts/             # Modular script files
│   ├── color_move.py
│   ├── date_move.py
│   ├── duplicate_split.py
│   ├── duplicate_temp.py
│   ├── folder_compare.py
│   ├── gender_filter.py
│   ├── ocr_move.py
│   ├── paper_filter.py
│   └── pdf_duplicates.py
└── dist/                # Built executables (after PyInstaller)
```

## Troubleshooting

- **Missing Dependencies**: Install via `pip` as per error messages (e.g., TensorFlow for AI tools).
- **Tesseract Path**: Update in `ocr_move.py` if OCR fails.
- **Crashes on Startup**: Ensure dynamic imports work; test non-AI tools first.
- **Large Files/Performance**: Tools like image hashing may be slow on huge folders—process in batches.

## Contributing

Contributions welcome! Fork the repo, make changes, and submit a pull request. Focus areas:
- Adding new tools/scripts.
- Improving AI accuracy (e.g., better models).
- Determinate progress bars (e.g., file counting).

## License

MIT License. See [LICENSE](LICENSE) for details (add a LICENSE file if needed).

---

Built with ❤️ by [Your Name/Islam]. For questions, open an issue on the repo.
>>>>>>> caa09ff865db347f0d6c86e17e21fd86542b4e6d
