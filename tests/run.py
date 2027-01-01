"""Run the checks of the interface, each in its own process and without a window.

    python tests/run.py            all of them, in Arabic
    python tests/run.py en sort    the ones whose name has "sort", in English
    python tests/run.py --save DIR also write what each check printed to DIR, to compare two runs

Every check builds its own folder of drawn pictures in a temporary place and points the
program's saved files there, so nothing of the user's is read or changed. A check passes
when it ends without an error; what it prints is for reading when one does not.
"""
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKIP = {"run", "waitplan"}
WANTS_FOLDER = {"clean_result", "copy_move_button", "find_copy_move", "find_steps", "folder_button",
                "navigation", "toggle", "welcome"}


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # a failing check may print Arabic
    args = sys.argv[1:]
    save = None
    if "--save" in args:
        at = args.index("--save")
        save = Path(args[at + 1])
        save.mkdir(parents=True, exist_ok=True)
        del args[at:at + 2]
    language = args.pop(0) if args and args[0] in ("ar", "en") else "ar"
    names = sorted(p.stem for p in HERE.glob("*.py") if p.stem not in SKIP)
    if args:
        names = [n for n in names if any(a in n for a in args)]
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", PYTHONIOENCODING="utf-8", SORTIFY_LANG=language,
               QT_QPA_FONTDIR=r"C:\Windows\Fonts")
    failed = []
    for name in names:
        started = time.time()
        with tempfile.TemporaryDirectory() as shots:
            extra = [shots] + (["check"] if name == "toggle" else []) if name in WANTS_FOLDER else []
            try:
                done = subprocess.run([sys.executable, "-u", str(HERE / f"{name}.py"), *extra], env=env,
                                      capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=400)
                ok, output = done.returncode == 0, done.stdout + done.stderr
                if ok and "Traceback (most recent call last)" in output:
                    ok = False  # an error inside the window's own code is printed, and the check goes on
            except subprocess.TimeoutExpired as late:
                ok, output = False, f"{late.stdout or ''}\nstopped: took more than 400 seconds"
        print(f"{'ok    ' if ok else 'FAILED'} {name}  ({time.time() - started:.0f}s)", flush=True)
        if save is not None:
            (save / f"{name}.txt").write_text(str(output), "utf-8")
        if not ok:
            failed.append(name)
            print("\n".join("    " + line for line in str(output).splitlines()[-15:]), flush=True)
    print(f"\n{len(names) - len(failed)} of {len(names)} passed" + (f"; failed: {', '.join(failed)}" if failed else ""))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
