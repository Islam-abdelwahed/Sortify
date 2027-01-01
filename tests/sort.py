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
    w.task.wait(160000)
    for _ in range(20): app.processEvents()
w.open("sort"); w.src.setText(str(d)); w.to_settings(); app.processEvents()
print("questions:", len(w.choices), "| smart default:", w.q_smart.value(), "| decide default:", w.q_decide.value())
w.b_analyze.click(); wait(); n0 = len(w.items); print("manual plan:", n0, "items, events:", len(w.events))
w.q_smart.seg.buttons["on"].click(); app.processEvents(); print("smart on -> items:", len(w.items), "events:", len(w.events), "| folders:", sorted({it.folder for it in w.items}))
w.q_decide.seg.buttons["auto"].click(); app.processEvents(); print("auto: questions locked:", not w.q_events.isEnabled(), "|", w.q_events.result.text()[:30])
w.assets = None; w.go(1); w.b_analyze.click(); wait()
print("auto plan:", len(w.items), "items | note:", w.auto_note[:160])
print("chosen:", {k: q.value() for k, q in w.auto_choices.items()})
print("status shows note:", w.status.text() == w.auto_note, "| question shows its outcome:", w.q_videos.result.text()[:34])
w.q_decide.seg.buttons["me"].click(); app.processEvents(); print("back to manual: unlocked:", w.q_people.isEnabled(), "| items:", len(w.items))
w.close(); shutil.rmtree(d, ignore_errors=True); print("closed")
