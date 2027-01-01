import tempfile, os, sys, shutil
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent)); os.chdir(sys.path[0])
from pathlib import Path
import ui
tmp = Path(tempfile.mkdtemp()); SET = {}
ui.store.save_setting = lambda k, v: SET.__setitem__(k, v); ui.store.load_settings = lambda: dict(SET)
import recent; recent.STORE = tmp / "recent.json"
from organizer import faces, people, scan as S, trash
S.DATE_CACHE = tmp / "d.json"; trash.INDEX = tmp / "t.json"; faces.CACHE_DIR = tmp; faces.load_me_refs = lambda: []; people.load_names = lambda: []
from PySide6.QtWidgets import QApplication
app = QApplication([]); ui.apply_theme(app, "light")
import app as A
w = A.MainWindow(); app.processEvents()
first = {n: q.value() for n, q in w.sort_page.kept_answers.items()}
print("fresh start: nothing saved yet:", "sort_answers" not in SET, "| mode:", w.sort_page.q_mode.value())
for name in ("events", "selfies", "nature", "videos"):
    q = w.sort_page.kept_answers[name]; other = next(k for k in q.seg.buttons if k != q.value()); q.seg.buttons[other].click()
w.sort_page.event_gap.setValue(45); w.sort_page.event_min.setValue(9)
other_mode = next(k for k in w.sort_page.q_mode.seg.buttons if k != w.sort_page.q_mode.value()); w.sort_page.q_mode.seg.buttons[other_mode].click()
(tmp / "in").mkdir(); (tmp / "out").mkdir(); w.sort_page.src.setText(str(tmp / "in")); w.sort_page.dst.setText(str(tmp / "out")); w.sort_page.save_answers()
changed = {n: q.value() for n, q in w.sort_page.kept_answers.items()}; app.processEvents(); w.close()
print("saved keys:", sorted(SET["sort_answers"]), "| mode not kept:", "mode" not in SET["sort_answers"]["choices"])
w2 = A.MainWindow(); app.processEvents()
back = {n: q.value() for n, q in w2.sort_page.kept_answers.items()}
print("reopened: answers back:", back == changed, "| differ from defaults:", sorted(n for n in back if back[n] != first[n]), "| numbers:", w2.sort_page.event_gap.value(), w2.sort_page.event_min.value())
print("   the line under a question follows its answer:", w2.sort_page.q_videos.result.text() == "← " + w2.sort_page.q_videos.outcome[w2.sort_page.q_videos.value()])
print("   folders back:", w2.sort_page.src.text() == str(tmp / "in"), w2.sort_page.dst.text() == str(tmp / "out"), "| mode back at its default:", w2.sort_page.q_mode.value() != other_mode)
w2.close()
SET["sort_answers"]["choices"]["events"] = "no-such-answer"; SET["sort_answers"]["choices"]["gone"] = "x"; SET["sort_answers"]["numbers"]["event_gap"] = "bad"; SET["sort_answers"]["src"] = str(tmp / "deleted")
w3 = A.MainWindow(); app.processEvents(); print("damaged save: opens anyway:", w3.sort_page.q_events.value() in w3.sort_page.q_events.seg.buttons, "| missing folder not restored:", w3.sort_page.src.text() == ""); w3.close()
from pages.settings import UI_KEYS_KEPT; print("kept when the layout is reset:", "sort_answers" in UI_KEYS_KEPT)
shutil.rmtree(tmp, ignore_errors=True); print("closed")
