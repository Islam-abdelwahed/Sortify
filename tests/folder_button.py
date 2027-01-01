import sys, os, tempfile
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent)); os.chdir(sys.path[0])
from pathlib import Path
out = Path(sys.argv[1]); out.mkdir(exist_ok=True); tmp = Path(tempfile.mkdtemp())
import lang, ui
ui.store.save_setting = lambda k, v: None; ui.store.load_settings = lambda: {}
import recent; recent.STORE = tmp / "r.json"
from organizer import faces, people, trash, memory
faces.CACHE_DIR = tmp; faces.load_me_refs = lambda: []; people.load_names = lambda: []; trash.INDEX = tmp / "t.json"; memory.MEMORY_FILE = tmp / "m.json"; memory.MEMORY_DIR = tmp / "m"
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
app = QApplication([]); app.setLayoutDirection(Qt.LayoutDirection.RightToLeft if lang.RTL else Qt.LayoutDirection.LeftToRight); ui.apply_theme(app, "light")
import app as A
w = A.MainWindow(); w.resize(1180, 700); w.show(); app.processEvents()
w.open_fresh("sort"); app.processEvents()
from PySide6.QtWidgets import QFileDialog
called = []; QFileDialog.getExistingDirectory = staticmethod(lambda *a, **k: (called.append(1), "")[1])
fields = {"sort src": w.sort_page.src, "sort dst": w.sort_page.dst, "clean": w.clean_page.folder, "find": w.find_page.folder, "import": w.import_page.folder, "backup a": w.backup_page.source, "backup b": w.backup_page.backup}
for key in ("sort", "clean", "find", "import", "backup"):
    w.open(key); app.processEvents()
    if key == "import": w.import_page.go(1); app.processEvents()
    for name, e in fields.items():
        if not name.startswith(key) or not e.isVisible(): continue
        b = e._browse; tl = lambda v: v.mapTo(w, v.rect().topLeft()); rtl = e.layoutDirection() == Qt.LayoutDirection.RightToLeft
        after = tl(b).x() + b.width() <= tl(e).x() if rtl else tl(b).x() >= tl(e).x() + e.width()
        print(f"{lang.current} {name}: {b.text()!r} | shown: {b.isVisible()} | beside the field, after it: {after} | same row and height: {abs(tl(b).y() - tl(e).y()) <= 2 and abs(b.height() - e.height()) <= 2} | has an icon: {not b.icon().isNull()} | words not cut: {b.width() >= b.sizeHint().width()}")
        e.setText("")
w.open("sort"); app.processEvents(); w.sort_page.src._browse.click(); print("click opens the chooser:", bool(called))
w.sort_page.src.setEnabled(False); print("field switched off: button off too:", not w.sort_page.src._browse.isEnabled()); w.sort_page.src.setEnabled(True)
w.grab().save(str(out / f"{lang.current}_browse.png")); w.close(); print("closed")
