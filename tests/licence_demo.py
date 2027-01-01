import sys, os, tempfile
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent)); os.chdir(sys.path[0])
from pathlib import Path
tmp = Path(tempfile.mkdtemp())
import ui
saved = {}; ui.store.save_setting = lambda k, v: saved.__setitem__(k, v); ui.store.load_settings = lambda: dict(saved)
import recent; recent.STORE = tmp / "r.json"
from organizer import faces, people, trash, memory
faces.CACHE_DIR = tmp; faces.load_me_refs = lambda: []; people.load_names = lambda: []; trash.INDEX = tmp / "t.json"; memory.MEMORY_FILE = tmp / "m.json"; memory.MEMORY_DIR = tmp / "m"
import licence as L; L.FILE = tmp / "l.json"
from PySide6.QtWidgets import QApplication
app = QApplication([]); ui.apply_theme(app, "light")
import app as A
w = A.MainWindow(); w.show()
for _ in range(6): app.processEvents()
box = getattr(w, "welcome_box", None)
print(f"{os.environ.get('SORTIFY_DEMO', '-'):9} enabled={L.enabled()} plan={L.state().plan:8} faces allowed={L.allows('faces')} | banner={w.home.banner.isVisible()} '{w.home.plan_text.text()}' | welcome={box is not None and box.b_main.text()} | paid tiles={[k for k, t in w.home.tiles.items() if not t.paid.isHidden()]} | flags saved={[k for k in saved if k.startswith('welcomed')]} | file written={L.FILE.exists()}")
if box is not None:
    box.reject(); app.processEvents(); w.licence_changed(); app.processEvents(); print("          not opened twice in one run:", w.welcome_box is None)
w.close()
