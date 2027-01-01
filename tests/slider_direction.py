import sys, os
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent)); os.chdir(sys.path[0])
import lang, ui
ui.store.save_setting = lambda k, v: None; ui.store.load_settings = lambda: {}
from PySide6.QtWidgets import QApplication, QSlider
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
app = QApplication([]); app.setLayoutDirection(Qt.LayoutDirection.RightToLeft if lang.RTL else Qt.LayoutDirection.LeftToRight); ui.apply_theme(app, "light")
s = QSlider(Qt.Orientation.Horizontal); s.setRange(0, 100); s.setFixedSize(200, 24); s.show()
blue = QColor(ui.c["accent"])
def side(x):
    c = img.pixelColor(x, 12); return "blue" if abs(c.red() - blue.red()) + abs(c.green() - blue.green()) + abs(c.blue() - blue.blue()) < 60 else "grey"
for v in (25, 75):
    s.setValue(v); app.processEvents(); img = s.grab().toImage()
    small_end = 190 if lang.RTL else 10; big_end = 10 if lang.RTL else 190
    print(f"{lang.current} value {v}: small end is {side(small_end)}, big end is {side(big_end)}")
