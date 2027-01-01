import sys, os, tempfile, shutil
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent)); os.chdir(sys.path[0])
from pathlib import Path
from PIL import Image
from organizer.scan import MediaFile, read_date, _parse_exif_date
tmp = Path(tempfile.mkdtemp())
def photo(text, n):
    """A drawn photo whose date field holds *text* as UTF-8 bytes, the way such a phone writes it."""
    raw = text.encode("utf-8"); f = tmp / f"IMG_{n}.jpg"; im = Image.new("RGB", (64, 48), (90, 90, 90)); ex = im.getexif(); ex.get_ifd(0x8769)[0x9003] = "X" * len(raw); im.save(f, exif=ex)
    data = f.read_bytes(); assert data.count(b"X" * len(raw)) == 1; f.write_bytes(data.replace(b"X" * len(raw), raw)); return f
cases = [("usual digits", "2024:05:01 10:20:30"), ("Arabic digits", "٢٠٢٤:٠٥:٠١ ١٠:٢٠:٣٠"), ("Persian digits", "۲۰۲۴:۰۵:۰۱ ۱۰:۲۰:۳۰"), ("Arabic digits with dashes", "٢٠٢٤-٠٥-٠١ ١٠:٢٠:٣٠"),
         ("usual digits with dashes", "2024-05-01 10:20:30"), ("Arabic, an impossible month", "٢٠٢٤:١٣:٠١ ١٠:٢٠:٣٠"), ("not a date", "hello there, no date"), ("zeros", "0000:00:00 00:00:00")]
for n, (label, text) in enumerate(cases):
    mf = MediaFile(photo(text, n), "image"); read_date(mf); print(f"{label:30} -> {mf.taken if mf.date_source == 'exif' else None} ({mf.date_source})")
print("given as bytes:", _parse_exif_date("٢٠٢٤:٠٥:٠١ ١٠:٢٠:٣٠".encode("utf-8")), "| with a trailing zero byte and sub-seconds:", _parse_exif_date("2024:05:01 10:20:30.55\x00"))
shutil.rmtree(tmp, ignore_errors=True)
