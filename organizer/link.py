"""Let the phone tell the computer which photos are in an album.

iOS does not expose albums over the cable, so the phone's own photo picker is
used instead: the computer serves one small page, the user opens it on the
phone, picks the photos of an album, and the page sends back their NAMES and
dates (never the pictures). The cable import then copies exactly those files.

So that this works on any router, the program creates its own Wi-Fi network
(a Wi-Fi Direct access point named Sortify-XXXX) and the phone joins it by
scanning a QR code. If the Wi-Fi card cannot do that, the page is served on
the network the computer is already on.
"""
from __future__ import annotations

import lang
from lang import T

import asyncio
import io
import json
import secrets
import socket
from pathlib import Path
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

MAX_BODY = 4_000_000


def local_addresses() -> set[str]:
    try:
        return {a for a in socket.gethostbyname_ex(socket.gethostname())[2] if not a.startswith("127.")}
    except OSError:
        return set()


def lan_address() -> str | None:
    """The address other devices on the usual network reach this computer at."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))  # no packet is sent; this only picks the route
        return s.getsockname()[0]
    except OSError:
        return None
    finally:
        s.close()


def qr_png(text: str, scale: int = 8) -> bytes:
    import segno

    out = io.BytesIO()
    segno.make(text, error="m").save(out, kind="png", scale=scale, border=2)
    return out.getvalue()


def wifi_qr_text(ssid: str, password: str) -> str:
    def esc(s: str) -> str:
        return "".join("\\" + ch if ch in '\\;,:"' else ch for ch in s)

    return f"WIFI:T:WPA;S:{esc(ssid)};P:{esc(password)};;"


# ------------------------------------------------------------- network

LOG = Path.home() / ".sortify" / "link.log"


def note(text: str) -> None:
    """One line in the connection diary (no passwords, no file names): what makes a failed pairing explainable."""
    try:
        LOG.parent.mkdir(parents=True, exist_ok=True)
        if LOG.exists() and LOG.stat().st_size > 200_000:
            LOG.unlink()
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')}  {text}\n")
    except OSError:
        pass


class OwnNetwork:
    """A Wi-Fi network made by this program. It exists until stop()."""

    def __init__(self):
        self.ssid = "Sortify-" + secrets.token_hex(2).upper()
        self.password = "".join(secrets.choice("abcdefghjkmnpqrstuvwxyz23456789") for _ in range(10))
        self.address: str | None = None  # this computer's address on the new network
        self.error = ""
        self.clients = 0
        self._ready = threading.Event()
        self._loop: asyncio.AbstractEventLoop | None = None
        self._stop: asyncio.Event | None = None
        self._thread: threading.Thread | None = None

    def start(self, wait: float = 12.0) -> bool:
        """True once the network is up and this computer has an address on it."""
        before = local_addresses()
        self._thread = threading.Thread(target=lambda: asyncio.run(self._run(before)), daemon=True)
        self._thread.start()
        self._ready.wait(wait)
        return self.address is not None

    async def _run(self, before: set[str]):
        try:
            import winrt.windows.devices.wifidirect as wd
            import winrt.windows.security.credentials as cred

            self._loop = asyncio.get_running_loop()
            self._stop = asyncio.Event()
            publisher = wd.WiFiDirectAdvertisementPublisher()
            adv = publisher.advertisement
            adv.is_autonomous_group_owner_enabled = True
            adv.listen_state_discoverability = wd.WiFiDirectAdvertisementListenStateDiscoverability.NORMAL
            legacy = adv.legacy_settings
            legacy.is_enabled = True
            legacy.ssid = self.ssid
            secret = cred.PasswordCredential()
            secret.password = self.password
            legacy.passphrase = secret
            devices = []  # kept alive: dropping a device disconnects the phone

            async def accept(request):
                try:
                    device = await wd.WiFiDirectDevice.from_id_async(request.device_information.id)
                    devices.append(device)
                    # asking for the endpoints is part of bringing the link up, not just a read
                    pairs = device.get_connection_endpoint_pairs()
                    self.clients += 1
                    note(f"{self.ssid}: phone joined, "
                         + ", ".join(f"{p.local_host_name.display_name} <-> {p.remote_host_name.display_name}" for p in pairs))
                    device.add_connection_status_changed(
                        lambda d, _a: note(f"{self.ssid}: phone link is now {d.connection_status.name}"))
                except Exception as err:  # the phone gave up or the radio hiccuped; it can retry
                    note(f"{self.ssid}: a join failed, {type(err).__name__}: {err}")

            listener = wd.WiFiDirectConnectionListener()
            listener.add_connection_requested(
                lambda _s, args: asyncio.run_coroutine_threadsafe(accept(args.get_connection_request()), self._loop))
            publisher.add_status_changed(
                lambda _s, a: note(f"{self.ssid}: network status {a.status.name}, error {a.error.name}"))
            publisher.start()
            deadline = time.time() + 10
            while time.time() < deadline and self.address is None:
                await asyncio.sleep(0.4)
                if int(publisher.status) == 3:  # aborted
                    break
                new = local_addresses() - before
                if new:
                    self.address = sorted(new)[0]
            if self.address is None:
                self.error = T("كارت الواي فاي ما قدرش يعمل شبكة.")
                publisher.stop()
                self._ready.set()
                return
            note(f"{self.ssid}: up, this computer is {self.address}")
            self._ready.set()
            await self._stop.wait()
            note(f"{self.ssid}: closed by the program")
            publisher.stop()
            for d in devices:
                try:
                    d.close()
                except Exception:
                    pass
        except Exception as err:  # no Wi-Fi card, unsupported driver, not Windows...
            self.error = f"{type(err).__name__}: {err}"
            note(f"network failed, {self.error}")
            self._ready.set()

    def stop(self):
        if self._loop and self._stop and self._thread and self._thread.is_alive():
            self._loop.call_soon_threadsafe(self._stop.set)
            self._thread.join(5)


# -------------------------------------------------------------- server


def page() -> str:
    """The phone's page in the language of the interface."""
    if lang.current != "en":
        return PAGE
    from lang_en import PHONE_PAGE

    out = PAGE.replace('lang="ar" dir="rtl"', 'lang="en" dir="ltr"')
    for arabic in sorted(PHONE_PAGE, key=len, reverse=True):  # the longest first: one text ends another
        out = out.replace(arabic, PHONE_PAGE[arabic])
    return out

PAGE = """<!doctype html><html lang="ar" dir="rtl"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Sortify</title>
<style>
body{font-family:-apple-system,system-ui,sans-serif;margin:0;padding:22px;background:#f2f4f8;color:#1b2030}
h1{font-size:22px;margin:0 0 4px}p{color:#636c80;line-height:1.6;margin:6px 0}
.card{background:#fff;border:1px solid #d6dbe6;border-radius:14px;padding:16px;margin:14px 0}
.n{display:inline-block;width:26px;height:26px;line-height:26px;text-align:center;border-radius:13px;background:#2f6fed;color:#fff;font-weight:700;margin-left:8px}
input[type=text]{width:100%;box-sizing:border-box;font-size:18px;padding:12px;border:1px solid #d6dbe6;border-radius:10px;margin-top:10px}
input[type=text].bad{border:2px solid #d92d2d}
input[type=file]{display:none}
.btn{display:block;text-align:center;padding:15px;border-radius:12px;font-size:18px;font-weight:600;margin-top:12px;border:0;width:100%;box-sizing:border-box}
.pick{background:#eceff5;color:#1b2030;border:1px solid #d6dbe6}.send{background:#1c9960;color:#fff}.send[disabled]{background:#c9cfdb}
.err{color:#d92d2d;font-weight:600}.ok{color:#1c9960;font-weight:600}
li{margin:6px 0}
</style>
<h1>Sortify</h1>
<p>اختار صور ألبوم من الاستوديو، والكمبيوتر هينسخها بالكابل. الصفحة بتبعت أسماء الصور بس، مش الصور نفسها.</p>
<div class="card"><b><span class="n">1</span>اسم الألبوم</b>
<input id="album" type="text" placeholder="مثلًا: رحلة دهب" autocomplete="off"></div>
<div class="card"><b><span class="n">2</span>صور الألبوم</b>
<p>دوس الزرار، افتح الألبوم من «Albums»، وعلّم على صوره (اسحب صباعك عشان تعلّم كتير مرة واحدة)، وبعدين Add.</p>
<p>بعد ما تدوس Add التليفون بيجهّز الصور قبل ما يرجع للصفحة. لو الألبوم كبير أو فيه فيديوهات استنى شوية، هو مش مهنّج.</p>
<label class="btn pick">اختار الصور<input id="files" type="file" accept="image/*,image/heic,image/heif,.heic,.heif,video/*,video/quicktime,.mov" multiple></label>
<p id="count"></p></div>
<button id="send" class="btn send" disabled>ابعت للكمبيوتر</button>
<p id="msg"></p>
<div class="card"><b>اللي اتبعت</b><ul id="sent"><li id="none">لسه مفيش.</li></ul>
<p>عايز ألبوم تاني؟ اكتب اسمه واختار صوره وابعت. لما تخلص ارجع للكمبيوتر ودوس «ابدأ النسخ».</p></div>
<script>
const $=id=>document.getElementById(id);let picked=[],t0=0,seconds=0;
$('files').addEventListener('click',()=>{t0=Date.now();$('count').textContent='بيجهّز الصور… ممكن ياخد شوية لو كتير.'});
$('files').addEventListener('change',()=>{
  seconds=(Date.now()-t0)/1000;
  picked=[...$('files').files].map(f=>({name:f.name,type:f.type,size:f.size,modified:new Date(f.lastModified).toISOString()}));
  $('count').textContent=picked.length?('اتعلّم على '+picked.length+' صورة/فيديو.'):'مفيش حاجة اتعلّم عليها.';
  $('send').disabled=!picked.length;$('msg').textContent='';
});
$('album').addEventListener('input',()=>$('album').classList.remove('bad'));
$('send').addEventListener('click',async()=>{
  const album=$('album').value.trim();
  if(!album){$('album').classList.add('bad');$('msg').className='err';$('msg').textContent='اكتب اسم الألبوم الأول.';$('album').focus();return}
  $('send').disabled=true;$('msg').className='';$('msg').textContent='بيبعت…';
  try{
    const r=await fetch(location.pathname.replace(/\\/$/,'')+'/album',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({album,files:picked,seconds})});
    if(!r.ok)throw new Error(r.status);
    $('none')&&$('none').remove();const li=document.createElement('li');li.textContent=album+' — '+picked.length+' صورة/فيديو';$('sent').appendChild(li);
    $('msg').className='ok';$('msg').textContent='اتبعت للكمبيوتر ✓';
    picked=[];$('files').value='';$('album').value='';$('count').textContent='';
  }catch(e){$('msg').className='err';$('msg').textContent='ما اتبعتش. اتأكد إن التليفون لسه على شبكة Sortify وجرّب تاني.';$('send').disabled=false}
});
</script></html>"""


class Server:
    """Serves the page at /<token> and hands each album it receives to on_album(title, files).
    The random token keeps other devices on the network from posting to it."""

    def __init__(self, on_album, on_visit=lambda: None):
        self.token = secrets.token_urlsafe(6)
        self.on_album, self.on_visit = on_album, on_visit
        self.last_seconds = 0.0  # how long the phone took to hand over the last selection
        self.visits = 0  # times the page was served
        self.knocks = 0  # requests of any kind, even to a wrong address: proof the phone can reach us
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def _reply(self, code: int, body: bytes = b"", kind: str = "text/plain"):
                self.send_response(code)
                self.send_header("Content-Type", kind)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                outer.knocks += 1
                note(f"request from {self.client_address[0]}: {'page' if self.path.rstrip('/') == '/' + outer.token else 'wrong address'}")
                if self.path.rstrip("/") != "/" + outer.token:
                    return self._reply(404)
                outer.visits += 1
                outer.on_visit()
                self._reply(200, page().encode("utf-8"), "text/html; charset=utf-8")

            def do_POST(self):
                outer.knocks += 1
                note(f"album posted from {self.client_address[0]}")
                if self.path != f"/{outer.token}/album":
                    return self._reply(404)
                size = int(self.headers.get("Content-Length") or 0)
                if not 0 < size <= MAX_BODY:
                    return self._reply(413)
                try:
                    data = json.loads(self.rfile.read(size))
                    title = str(data["album"]).strip()[:120]
                    files = [{"name": str(f["name"])[:200], "modified": str(f.get("modified", ""))[:40]}
                             for f in data["files"] if isinstance(f, dict) and f.get("name")]
                except (ValueError, KeyError, TypeError):
                    return self._reply(400)
                if not title or not files:
                    return self._reply(400)
                try:
                    outer.last_seconds = float(data.get("seconds") or 0)
                except (TypeError, ValueError):
                    outer.last_seconds = 0.0
                outer.on_album(title, files)
                self._reply(204)

        self.httpd = ThreadingHTTPServer(("0.0.0.0", 0), Handler)
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def url(self, address: str) -> str:
        return f"http://{address}:{self.port}/{self.token}"

    def stop(self):
        self.httpd.shutdown()
        self.httpd.server_close()
