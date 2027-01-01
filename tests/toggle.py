import sys, os
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent)); os.chdir(sys.path[0])
from pathlib import Path
out = Path(sys.argv[1]); out.mkdir(exist_ok=True)
import lang, ui
ui.store.save_setting = lambda k, v: None; ui.store.load_settings = lambda: {}
from PySide6.QtWidgets import QApplication, QWidget, QVBoxLayout
from PySide6.QtCore import Qt, QPoint
from PySide6.QtGui import QColor
from PySide6.QtTest import QTest
from lang import T
app = QApplication([]); app.setLayoutDirection(Qt.LayoutDirection.RightToLeft if lang.RTL else Qt.LayoutDirection.LeftToRight); ui.apply_theme(app, sys.argv[2])
box = QWidget(); lay = QVBoxLayout(box); lay.setContentsMargins(16, 12, 16, 12)
a = ui.Toggle(T("من غير حد تاني في الصورة")); b = ui.Toggle(T("وكل الفولدرات اللي تحته")); b.setChecked(True); d = ui.Toggle(T("وكل الفولدرات اللي تحته")); d.setChecked(True); d.setEnabled(False)
for x in (a, b, d): lay.addWidget(x)
box.show(); app.processEvents()
seen = []; a.toggled.connect(seen.append)
QTest.mouseClick(a, Qt.MouseButton.LeftButton, pos=QPoint(a.width() // 2, a.height() // 2)); print(lang.current, sys.argv[2], "| click on the words switches it on:", a.isChecked(), seen)
track_x = a.width() - 10 if lang.RTL else 10
QTest.mouseClick(a, Qt.MouseButton.LeftButton, pos=QPoint(track_x, a.height() // 2)); print("   click on the switch turns it off:", not a.isChecked())
QTest.keyClick(a, Qt.Key.Key_Space); print("   space switches it:", a.isChecked()); a.setChecked(False); app.processEvents()
img = box.grab().toImage(); blue = QColor(ui.c["accent"])
def is_blue(w):
    p = w.mapTo(box, QPoint((w.width() - 6) if lang.RTL else 6, w.height() // 2)); c = img.pixelColor(p)
    return abs(c.red() - blue.red()) + abs(c.green() - blue.green()) + abs(c.blue() - blue.blue()) < 40
print("   off is grey, on is blue:", not is_blue(a), is_blue(b), "| text not cut:", a.sizeHint().width() <= a.width())
box.grab().save(str(out / f"{lang.current}_{sys.argv[2]}.png"))
