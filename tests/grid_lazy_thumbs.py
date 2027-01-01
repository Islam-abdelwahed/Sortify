"""Drawn pictures only: a grid of 3000 photos loads the pictures on screen, and more as it scrolls."""
import tempfile, os, sys, shutil, time
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent)); os.chdir(sys.path[0])
from pathlib import Path
import ui_theme as ui
ui.save_setting = lambda k, v: None; ui.load_settings = lambda: {}
tmp = Path(tempfile.mkdtemp())
from organizer import faces
faces.CACHE_DIR = tmp; faces.THUMB_DIR = tmp / "thumbs"
import thumbs; thumbs.install()
from PySide6.QtWidgets import QApplication, QListWidgetItem
from PySide6.QtCore import Qt, QSize
from PIL import Image
app = QApplication([]); ui.apply_theme(app, "light")
N = 3000
d = tmp / "p"; d.mkdir()
for i in range(N): Image.new("RGB", (320, 240), (i % 255, (i * 7) % 255, 90)).save(d / f"IMG_{i:05}.jpg", quality=60)
(d / "broken.jpg").write_bytes(b"not a picture")
g = ui.PhotoGrid(); g.resize(900, 600); g.setIconSize(QSize(150, 150)); g.setGridSize(QSize(176, 194)); g.show()
ph = ui.glyph_icon(ui.ICON_PHOTO, 48)
t = time.perf_counter()
bad = QListWidgetItem(ph, "broken"); bad.setData(Qt.ItemDataRole.UserRole, str(d / "broken.jpg")); g.add_photo(bad, d / "broken.jpg")
for i in range(N):
    it = QListWidgetItem(ph, f"IMG_{i:05}"); it.setData(Qt.ItemDataRole.UserRole, str(d / f"IMG_{i:05}.jpg")); g.add_photo(it, d / f"IMG_{i:05}.jpg")
print(f"{N} photos added in {time.perf_counter() - t:.2f}s, no picture read yet: thumbs on disk = {len(list((tmp / 'thumbs').glob('*.jpg'))) if (tmp / 'thumbs').exists() else 0}")
def wait(sec=6.0):
    t = time.time(); last = -1; still = 0
    while time.time() - t < sec:
        app.processEvents(); time.sleep(0.02)
        n = len(g._shown)
        still = still + 1 if n == last else 0; last = n
        if still > 25 and n: break
def loaded_rows(): return sorted(g.row(item) for item, _ in g._shown.values())
wait(); rows = loaded_rows(); per_screen = len(g._on_screen(ahead=0))
print(f"first screen: {len(rows)} pictures loaded (on screen: {per_screen}) | rows {rows[0]}..{rows[-1]} | thumbs made on disk: {len(list((tmp / 'thumbs').glob('*.jpg')))}")
print("   the unreadable file: kept its placeholder, not asked again:", str(d / "broken.jpg") in g._failed)
g.verticalScrollBar().setValue(g.verticalScrollBar().maximum() // 2); wait(); rows = loaded_rows()
mid = [r for r in rows if r > 200]; print(f"scrolled to the middle: {len(mid)} more loaded, rows {mid[0]}..{mid[-1]} | total held: {len(rows)}")
g.verticalScrollBar().setValue(g.verticalScrollBar().maximum()); wait(); rows = loaded_rows(); print(f"scrolled to the end: last row loaded: {rows[-1]} of {N} | total held: {len(rows)}")
# scroll through everything: memory stays bounded
bar = g.verticalScrollBar(); step = max(1, bar.maximum() // 60); peak = 0
for v in range(0, bar.maximum() + 1, step):
    bar.setValue(v)
    for _ in range(12): app.processEvents(); time.sleep(0.01)
    peak = max(peak, len(g._shown))
print(f"scrolled through all of it: most pictures held at once: {peak} (limit {ui.KEEP_PICTURES}) | thumbs on disk now: {len(list((tmp / 'thumbs').glob('*.jpg')))}")
bar.setValue(0); wait(); on = g._on_screen(ahead=0); print("back at the top: everything on screen has its picture again:", all(g._lazy_path(i) is None or i is bad for i in on))
t = time.perf_counter(); bar.setValue(bar.maximum() // 3); wait(3); print(f"a screen whose thumbs are already on disk shows in about {time.perf_counter() - t:.1f}s (includes the wait for quiet)")
g.item(5).setSelected(True); print("selection and paths still work:", g.paths()[0].name)
g.clear(); app.processEvents(); print("cleared: nothing waiting:", not g._lazy and not g._shown)
g.close(); shutil.rmtree(tmp, ignore_errors=True); print("closed")
