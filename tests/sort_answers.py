import tempfile, os, sys, shutil
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent)); os.chdir(sys.path[0])
from pathlib import Path
import ui_theme as ui
tmp = Path(tempfile.mkdtemp()); SET = {}
ui.save_setting = lambda k, v: SET.__setitem__(k, v); ui.load_settings = lambda: dict(SET)
import recent; recent.STORE = tmp / "recent.json"
from organizer import faces, people, scan as S, trash
S.DATE_CACHE = tmp / "d.json"; trash.INDEX = tmp / "t.json"; faces.CACHE_DIR = tmp; faces.load_me_refs = lambda: []; people.load_names = lambda: []
from PySide6.QtWidgets import QApplication
app = QApplication([]); ui.apply_theme(app, "light")
import app as A
w = A.MainWindow(); app.processEvents()
first = {n: q.value() for n, q in w.kept_answers.items()}
print("fresh start: nothing saved yet:", "sort_answers" not in SET, "| mode:", w.q_mode.value())
for name in ("events", "selfies", "nature", "videos"):
    q = w.kept_answers[name]; other = next(k for k in q.seg.buttons if k != q.value()); q.seg.buttons[other].click()
w.event_gap.setValue(45); w.event_min.setValue(9)
other_mode = next(k for k in w.q_mode.seg.buttons if k != w.q_mode.value()); w.q_mode.seg.buttons[other_mode].click()
(tmp / "in").mkdir(); (tmp / "out").mkdir(); w.src.setText(str(tmp / "in")); w.dst.setText(str(tmp / "out")); w.save_answers()
changed = {n: q.value() for n, q in w.kept_answers.items()}; app.processEvents(); w.close()
print("saved keys:", sorted(SET["sort_answers"]), "| mode not kept:", "mode" not in SET["sort_answers"]["choices"])
w2 = A.MainWindow(); app.processEvents()
back = {n: q.value() for n, q in w2.kept_answers.items()}
print("reopened: answers back:", back == changed, "| differ from defaults:", sorted(n for n in back if back[n] != first[n]), "| numbers:", w2.event_gap.value(), w2.event_min.value())
print("   the line under a question follows its answer:", w2.q_videos.result.text() == "← " + w2.q_videos.outcome[w2.q_videos.value()])
print("   folders back:", w2.src.text() == str(tmp / "in"), w2.dst.text() == str(tmp / "out"), "| mode back at its default:", w2.q_mode.value() != other_mode)
w2.close()
SET["sort_answers"]["choices"]["events"] = "no-such-answer"; SET["sort_answers"]["choices"]["gone"] = "x"; SET["sort_answers"]["numbers"]["event_gap"] = "bad"; SET["sort_answers"]["src"] = str(tmp / "deleted")
w3 = A.MainWindow(); app.processEvents(); print("damaged save: opens anyway:", w3.q_events.value() in w3.q_events.seg.buttons, "| missing folder not restored:", w3.src.text() == ""); w3.close()
from settings_tab import UI_KEYS_KEPT; print("kept when the layout is reset:", "sort_answers" in UI_KEYS_KEPT)
shutil.rmtree(tmp, ignore_errors=True); print("closed")
