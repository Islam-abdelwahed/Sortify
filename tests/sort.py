import tempfile, os, sys, shutil
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent)); os.chdir(sys.path[0])
from pathlib import Path
import ui_theme as ui
ui.save_setting = lambda *a, **k: None; ui.load_settings = lambda: {}
from organizer import faces, people
faces.load_me_refs = lambda: []; people.load_names = lambda: []
from PySide6.QtWidgets import QApplication, QMessageBox
from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap, QColor, QPainter
app = QApplication([]); ui.apply_theme(app, "light")
import app as A
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent)); import waitplan; waitplan.install(A, app)
ui.show_failure = lambda parent, tb, doing="": print("FAILURE:", tb[-1200:], flush=True)
import faulthandler; faulthandler.dump_traceback_later(170, exit=True)
w = A.MainWindow(); w.resize(1280, 800); w.show(); app.processEvents()
d = Path(tempfile.mkdtemp())
for i in range(14):
    pm = QPixmap(320, 240); pm.fill(QColor(30 + 12 * i, 200 - 10 * i, 90)); p = QPainter(pm); p.fillRect(40 + 5 * i, 40, 80, 80, QColor(250, 250, 0)); p.end(); pm.save(str(d / f"IMG_{1000 + i}.jpg"))
def wait():
    w.sort.task.wait(160000)
    for _ in range(20): app.processEvents()
w.open("sort"); w.sort.src.setText(str(d)); w.sort.to_settings(); app.processEvents()
print("questions:", len(w.sort.choices), "| smart default:", w.sort.q_smart.value(), "| decide default:", w.sort.q_decide.value())
w.sort.b_analyze.click(); wait(); n0 = len(w.sort.items); print("manual plan:", n0, "items, events:", len(w.sort.events))
w.sort.q_smart.seg.buttons["on"].click(); app.processEvents(); print("smart on -> items:", len(w.sort.items), "events:", len(w.sort.events), "| folders:", sorted({it.folder for it in w.sort.items}))
w.sort.q_decide.seg.buttons["auto"].click(); app.processEvents(); print("auto: questions locked:", not w.sort.q_events.isEnabled(), "|", w.sort.q_events.result.text()[:30])
w.sort.assets = None; w.sort.go(1); w.sort.b_analyze.click(); wait()
print("auto plan:", len(w.sort.items), "items | note:", w.sort.auto_note[:160])
print("chosen:", {k: q.value() for k, q in w.sort.auto_choices.items()})
print("status shows note:", w.sort.status.text() == w.sort.auto_note, "| question shows its outcome:", w.sort.q_videos.result.text()[:34])
w.sort.q_decide.seg.buttons["me"].click(); app.processEvents(); print("back to manual: unlocked:", w.sort.q_people.isEnabled(), "| items:", len(w.sort.items))
w.close(); shutil.rmtree(d, ignore_errors=True); print("closed")
