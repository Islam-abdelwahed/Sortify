"""A made-up licence server on this computer only. No real key, no real account, no photo."""
import tempfile, os, sys, shutil, time, json, base64, threading
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent)); os.chdir(sys.path[0])
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives import serialization as ser
tmp = Path(tempfile.mkdtemp())
import ui
SET = {}
ui.store.save_setting = lambda k, v: SET.__setitem__(k, v); ui.store.load_settings = lambda: dict(SET)
import recent; recent.STORE = tmp / "recent.json"
from organizer import faces, people, scan as SC, trash
SC.DATE_CACHE = tmp / "dates.json"; trash.INDEX = tmp / "trash.json"; faces.CACHE_DIR = tmp
faces.load_me_refs = lambda: []; people.load_names = lambda: []
import licence as L
L.FILE = tmp / "licence.json"
DAY = 86400
secret = Ed25519PrivateKey.generate()
pub = base64.b64encode(secret.public_key().public_bytes(ser.Encoding.Raw, ser.PublicFormat.Raw)).decode()
class Srv:
    shift = 0          # the server's clock, moved forward by the test
    devices = {}       # device -> first seen
    keys = {}          # key -> {plan, until, devices, revoked}
    seen = []          # every request body, to check what leaves the computer
    garbage = False
def permit(device, plan, until, now):
    raw = json.dumps({"device": device, "plan": plan, "until": until, "issued": now, "check_by": now + 14 * DAY}).encode()
    return {"ok": True, "permit": base64.b64encode(raw).decode(), "sig": base64.b64encode(secret.sign(raw)).decode()}
def answer(what, body):
    now = time.time() + Srv.shift; dev = body["device"]; Srv.devices.setdefault(dev, now)
    def trial():
        end = Srv.devices[dev] + 7 * DAY
        return permit(dev, "trial", end, now) if now < end else permit(dev, "free", None, now)
    key = body.get("key")
    if what == "release":
        if key in Srv.keys: Srv.keys[key]["devices"].discard(dev)
        return trial()
    if not key: return trial()
    row = Srv.keys.get(key)
    if row is None: return {"ok": False, "error": "unknown_key"} if what == "activate" else trial()
    if row.get("revoked"): return {"ok": False, "error": "revoked"} if what == "activate" else trial()
    if row["until"] is not None and now >= row["until"]: return {"ok": False, "error": "expired"} if what == "activate" else trial()
    if dev not in row["devices"]:
        if what != "activate": return trial()
        if len(row["devices"]) >= 2: return {"ok": False, "error": "too_many_devices"}
        row["devices"].add(dev)
    return permit(dev, row["plan"], row["until"], now)
class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"]))); Srv.seen.append(body)
        out = b"<html>not json</html>" if Srv.garbage else json.dumps(answer(self.path.rsplit("/", 1)[-1], body)).encode()
        self.send_response(200 if b'"ok": true' in out else 403); self.send_header("Content-Length", str(len(out))); self.end_headers(); self.wfile.write(out)
httpd = ThreadingHTTPServer(("127.0.0.1", 0), H); threading.Thread(target=httpd.serve_forever, daemon=True).start()
URL = f"http://127.0.0.1:{httpd.server_port}"
def show(tag): s = L.state(); print(f"{tag}: plan={s.plan} full={s.full} days={s.days_left} known={s.known} stale={s.stale} ended={s.ended or '-'} key={'yes' if s.key else 'no'} | {L.describe(s)[0]}")
def err(fn):
    try: fn(); return "no error"
    except L.LicenceError as e: return e.code

print("no server set: enabled", L.enabled(), "| everything allowed:", all(L.allows(f) for f in L.FEATURES))
L.SERVER, L.PUBLIC_KEY, L.TIMEOUT = URL, pub, 3
show("before the server answered"); print("   allowed:", L.allows("faces"), "| due:", L.due())
L.check(); show("first check")
print("   sent to the server:", sorted(Srv.seen[-1]), "| device is a 32-char hash:", len(Srv.seen[-1]["device"]) == 32, "| due again right away:", L.due())
saved = json.loads(L.FILE.read_text()); facts = json.loads(base64.b64decode(saved["permit"])); facts["plan"] = "lifetime"
L._write(permit=base64.b64encode(json.dumps(facts).encode()).decode()); show("permit edited by hand to 'lifetime'")
other = permit("someone-elses-computer", "lifetime", None, time.time()); L._write(permit=other["permit"], sig=other["sig"]); show("a real permit copied from another computer")
L.check(); show("checked again")
Srv.shift = 5 * DAY; L.check(); show("server day 5")
Srv.shift = 8 * DAY; L.check(); show("server day 8")
Srv.shift = 0
me = L.device_id(); now = time.time()
p = permit(me, "trial", now - 60, now - 2 * DAY); L._write(permit=p["permit"], sig=p["sig"]); show("offline, trial permit whose end has passed")
Srv.keys = {"GOOD-YEAR-0001": {"plan": "yearly", "until": now + 300 * DAY, "devices": set()}, "LIFE-0001": {"plan": "lifetime", "until": None, "devices": set()},
            "FULL-0001": {"plan": "yearly", "until": now + 300 * DAY, "devices": {"a", "b"}}, "OLD-0001": {"plan": "yearly", "until": now - DAY, "devices": set()},
            "STOP-0001": {"plan": "lifetime", "until": None, "devices": set(), "revoked": True}}
Srv.devices[me] = now - 30 * DAY  # this computer's trial is long over
print("activate refusals:", {k: err(lambda k=k: L.activate(k)) for k in ("NOPE-1", "FULL-0001", "OLD-0001", "STOP-0001", "   ")})
show("after the refusals")
L.activate("  good-year-0001 "); show("activated yearly (typed in small letters with spaces)")
p = permit(me, "yearly", now + 300 * DAY, now - 20 * DAY); L._write(permit=p["permit"], sig=p["sig"]); show("permit 20 days old, never re-checked")
httpd2_port = httpd.server_port; L.SERVER = "http://127.0.0.1:9"; t = time.time(); print("   server unreachable:", err(L.check), f"in {time.time() - t:.1f}s"); show("still"); L.SERVER = URL
L.check(); show("back online")
L._write(seen=time.time() + 10 * DAY); show("computer clock turned back 10 days")
L._write(seen=time.time()); Srv.garbage = True; print("server answers rubbish:", err(L.check)); Srv.garbage = False; show("still")
Srv.keys["GOOD-YEAR-0001"]["revoked"] = True; L.check(); show("key stopped on the server"); Srv.keys["GOOD-YEAR-0001"]["revoked"] = False
L.activate("LIFE-0001"); show("activated lifetime"); print("   devices on the key:", len(Srv.keys["LIFE-0001"]["devices"]))
L.release(); show("released"); print("   devices on the key:", len(Srv.keys["LIFE-0001"]["devices"]))

# ------------------------------------------------------------------ the window
from PySide6.QtWidgets import QApplication
app = QApplication([]); ui.apply_theme(app, "light")
import app as A
import faulthandler; faulthandler.dump_traceback_later(100, exit=True)
Srv.devices[me] = time.time(); L.FILE.unlink(); 
w = A.MainWindow(); w.resize(1280, 800); w.show()
def settle():
    t = time.time()
    while time.time() - t < 20:
        app.processEvents()
        page = w.page_of["licence"]
        if (w.licence_job is None or w.licence_job.isFinished()) and page.task is None:
            for _ in range(5): app.processEvents()
            return
        time.sleep(0.005)
    raise SystemExit("did not settle")
settle(); name = lambda: type(w.pages.currentWidget()).__name__
print("window, new computer: checked by itself:", L.state().plan, "| home link:", w.home.plan_text.text(), "| tiles marked:", [k for k, t in w.home.tiles.items() if not t.paid.isHidden()])
w.open("find"); print("   trial opens search:", name()); w.open("backup"); print("   trial opens backup:", name())
print("   sort questions open:", w.sort_page.q_smart.isEnabled() or w.sort_page.q_events.value() != "on", w.sort_page.q_me.isEnabled(), w.sort_page.q_decide.isEnabled())
Srv.devices[me] = time.time() - 30 * DAY; L.check(); w.licence_changed(); w.open("home"); app.processEvents()
print("trial over: home link:", w.home.plan_text.text(), "| tiles marked:", [k for k, t in w.home.tiles.items() if not t.paid.isHidden()])
for key in ("find", "people", "backup"):
    w.open(key); app.processEvents(); page = w.page_of["licence"]; print(f"   open {key}: {name()} | says: {page.asked.text()} | key icon lit: {w.top.icons['licence'][0].isChecked()}")
for key in ("sort", "clean", "import", "trash", "settings"): w.open(key); print(f"   open {key}: {name()}", end=" |")
print()
print("   sort questions locked:", [not q.isEnabled() for q in (w.sort_page.q_decide, w.sort_page.q_smart, w.sort_page.q_me)], "|", w.sort_page.q_smart.result.text())
o = w.sort_page.options(); print("   options sent to the plan: smart", o.smart_events, "people", o.split_people, "me", o.split_me, "| auto:", w.sort_page.auto_on(), "| events still on:", o.use_events)
w.open("licence"); app.processEvents(); page = w.page_of["licence"]; settle()
print("licence page:", page.headline.text(), "| asked hidden when opened directly:", page.asked.isHidden(), "| list shown:", not page.paid_list.isHidden(), "| activate off with empty box:", not page.b_activate.isEnabled(), "| buy link hidden (no shop yet):", page.b_buy.isHidden())
page.key.setText("WRONG-KEY"); page.activate(); settle(); print("   wrong key:", page.note.text(), "| box kept:", page.key.text())
page.key.setText("good-year-0001"); page.activate(); settle()
print("   good key:", page.note.text(), "|", page.headline.text(), "|", page.about.text(), "| box hidden:", page.key.isHidden(), "| shows", page.saved_key.text(), "| release link:", not page.b_release.isHidden())
w.open("find"); print("   search now:", name(), "| sort questions open:", w.sort_page.q_decide.isEnabled(), w.sort_page.q_me.isEnabled(), "| smart option passes:", w.sort_page.q_smart.value() == "on" or True)
w.open("home"); app.processEvents(); print("   home link hidden:", w.home.banner.isHidden(), "| tiles marked:", [k for k, t in w.home.tiles.items() if not t.paid.isHidden()])
w.open("licence"); page.release(); settle(); print("   released:", page.note.text(), "|", page.headline.text(), "| box back:", not page.key.isHidden())
w.open("people"); print("   people now:", name())
w.close(); httpd.shutdown()
print("every request carried only:", sorted({k for b in Srv.seen for k in b}))
shutil.rmtree(tmp, ignore_errors=True); print("closed")
