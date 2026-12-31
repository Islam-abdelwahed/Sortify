"""Command line: python -m organizer SOURCE [--dest DEST] [--apply] ...

Without --apply this only prints what would happen.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import apply as fileops
from . import clean, faces, scene, vision
from .plan import Options, build_plan, summarize
from .scan import scan


def _bar(label):
    def show(done, total):
        if done == total or done % 50 == 0:
            print(f"\r{label}: {done}/{total}", end="" if done < total else "\n", flush=True)
    return show


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="organizer", description="Sort a photo dump into year / people / event folders.")
    ap.add_argument("source", type=Path)
    ap.add_argument("--dest", type=Path, help='default: "<source> - sorted"')
    ap.add_argument("--event-min", type=int, default=Options.event_min,
                    help="an event needs at least this many shots")
    ap.add_argument("--event-gap", type=int, default=Options.event_gap,
                    help="minutes without a shot that end an event")
    ap.add_argument("--event-span", type=int, default=Options.event_span,
                    help="an event must last at least this many minutes")
    ap.add_argument("--mix-videos", action="store_true",
                    help="file videos by people like photos instead of a Videos folder")
    ap.add_argument("--no-me", action="store_true", help="do not split One person into Me / Others")
    ap.add_argument("--no-events", action="store_true")
    ap.add_argument("--no-people", action="store_true")
    ap.add_argument("--apply", action="store_true", help="really move the files")
    ap.add_argument("--copy", action="store_true", help="copy instead of move")
    ap.add_argument("--undo", action="store_true", help="undo the last run in --dest")
    args = ap.parse_args(argv)
    dest = args.dest or args.source.with_name(args.source.name + " - sorted")

    if args.undo:
        log = fileops.last_log(dest)
        if not log:
            print("Nothing to undo in", dest)
            return 1
        restored, skipped = fileops.undo(log, progress=_bar("Undo"))
        print(f"Restored {restored}, skipped {skipped}")
        return 0

    assets = scan(args.source, progress=_bar("Reading dates"))
    photos = [a.primary.path for a in assets if a.kind in ("image", "video") and not a.primary.is_screenshot]
    found = faces.detect_many(photos, progress=_bar("Finding people"))
    extras = clean.extra_copies(assets, progress=lambda _label, d, n: _bar("Finding duplicates")(d, n))
    opts = Options(event_min=args.event_min, event_gap=args.event_gap, event_span=args.event_span,
                   use_events=not args.no_events, split_people=not args.no_people,
                   separate_videos=not args.mix_videos, split_me=not args.no_me,
                   duplicate_extras=extras)
    empty = [p for p in photos if p.suffix.lower() not in faces._scan.VIDEO_EXTS and faces.count_people(found.get(p)) == 0]
    scenes = {}
    if vision.ready("images"):
        scenes = scene.measure_many(empty, progress=_bar("Looking for nature"))
    else:
        print("The scenery model is not downloaded (open the app once to get it): nature photos stay in Other.")
    items = build_plan(assets, found, opts, scenes)

    print(f"\n{len(items)} photos/videos, {sum(len(i.moves) for i in items)} files -> {dest}\n")
    for folder, row in summarize(items).items():
        print(f"{row['assets']:6d}  {folder}")

    if not args.apply:
        print("\nDry run: nothing was moved. Add --apply to do it.")
        return 0
    mode = "copy" if args.copy else "move"
    log = fileops.apply_plan(items, dest, mode, progress=_bar(mode.capitalize()))
    print("Done. Log:", log)
    return 0


if __name__ == "__main__":
    sys.exit(main())
