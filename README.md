# Sortify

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
