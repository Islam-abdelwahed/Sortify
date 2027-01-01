import sys, os, tempfile
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent)); os.chdir(sys.path[0])
from pathlib import Path
tmp = Path(tempfile.mkdtemp())
import ui
ui.store.save_setting = lambda k, v: None; ui.store.load_settings = lambda: {}
import recent; recent.STORE = tmp / "r.json"
from organizer import faces, people, trash, memory
faces.CACHE_DIR = tmp; faces.load_me_refs = lambda: []; people.load_names = lambda: []; trash.INDEX = tmp / "t.json"; memory.MEMORY_FILE = tmp / "m.json"; memory.MEMORY_DIR = tmp / "m"
from PySide6.QtWidgets import QApplication
app = QApplication([]); ui.apply_theme(app, "light")
import app as A
w = A.MainWindow(); w.show(); app.processEvents()
for key, page in (("sort", w.sort_page), ("clean", w.clean_page)):
    w.open_fresh(key); page.go(1); app.processEvents(); shown = page.status.text()
    w.top.b_back.click(); app.processEvents(); print(f"{key}: hint on step 2: {bool(shown)} | after back, on step {page.step}: gone: {page.status.text() == ''}")
    page.go(1); w.top.b_home.click(); w.open_fresh(key); app.processEvents(); print(f"   left for home and opened again: gone: {page.status.text() == ''}")
    page.status.setText("a real message"); page.go(0); print("   a message that is not a hint is kept:", page.status.text() == "a real message"); page.status.setText("")
w.close(); print("closed")
