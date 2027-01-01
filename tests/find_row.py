import sys, os, tempfile
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent)); os.chdir(sys.path[0])
from pathlib import Path
tmp = Path(tempfile.mkdtemp())
import lang, ui
ui.store.save_setting = lambda k, v: None; ui.store.load_settings = lambda: {}
import recent; recent.STORE = tmp / "r.json"
from organizer import faces, people, trash, memory
faces.CACHE_DIR = tmp; faces.load_me_refs = lambda: []; people.load_names = lambda: []; trash.INDEX = tmp / "t.json"; memory.MEMORY_FILE = tmp / "m.json"; memory.MEMORY_DIR = tmp / "m"
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt
app = QApplication([]); app.setLayoutDirection(Qt.LayoutDirection.RightToLeft if lang.RTL else Qt.LayoutDirection.LeftToRight); ui.apply_theme(app, "light")
import app as A
w = A.MainWindow(); w.resize(1180, 700); w.show(); w.open("find"); f = w.find_page; f.go(1); app.processEvents()
f.chk_only.setVisible(True); app.processEvents()
top = lambda x: x.mapTo(f, x.rect().center()).y()
print(lang.current, "| same row as the number box:", abs(top(f.chk_only) - top(f.min_photos)) < 10, "| above the faces list:", top(f.chk_only) < f.faces_list.mapTo(f, f.faces_list.rect().topLeft()).y(),
      "| fits in the panel:", f.chk_only.geometry().right() <= f.chk_only.parentWidget().width() and f.chk_only.geometry().left() >= 0, "| does not cover the words:", not f.chk_only.geometry().intersects(f.min_photos.geometry()))
w.close()
