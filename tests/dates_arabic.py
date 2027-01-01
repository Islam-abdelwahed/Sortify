import sys, os, tempfile, shutil
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent)); os.chdir(sys.path[0])
from pathlib import Path
from PIL import Image
from organizer import scan as S
from organizer.scan import name_date, name_has_hour, name_sequence, MediaFile, read_date
tmp = Path(tempfile.mkdtemp()); out = open(tmp / "out.txt", "w", encoding="utf-8")
def say(*a): out.write(" ".join(str(x) for x in a) + "\n")
say("--- names")
for n in ("٢٠٢٤٠٥٠١_١٠٢٠٣٠", "IMG-٢٠٢٤٠٥٠١-WA٠٠٠١", "صورة ٢٠٢٣-٠٧-١٥", "۲۰۲۴-۰۵-۰۱ ۱۰.۲۰.۳۰", "IMG_٤٥٢١", "رحلة ١٩٩٨٠٣١٢", "٢٠٢٤٠٥٠١", "20240501_102030"):
    p = Path(n + ".jpg"); say(f"{n:28} -> {name_date(p)} | hour in name: {name_has_hour(p)} | counter: {name_sequence(p)}")
say("--- date inside the photo")
for label, text in (("usual digits", "2024:05:01 10:20:30"), ("Arabic digits", "٢٠٢٤:٠٥:٠١ ١٠:٢٠:٣٠"), ("Persian digits", "۲۰۲۴:۰۵:۰۱ ۱۰:۲۰:۳۰"), ("Arabic digits, dashes", "٢٠٢٤-٠٥-٠١ ١٠:٢٠:٣٠")):
    f = tmp / f"IMG_{abs(hash(label)) % 9999}.jpg"; im = Image.new("RGB", (64, 48), (90, 90, 90)); ex = im.getexif(); ex.get_ifd(0x8769)[0x9003] = text
    try: im.save(f, exif=ex)
    except Exception as e: say(f"{label:24} could not be written into a test file: {type(e).__name__}"); continue
    mf = MediaFile(f, "image"); read_date(mf); say(f"{label:24} -> {mf.taken} ({mf.date_source})")
out.close(); print((tmp / "out.txt").read_bytes().decode("utf-8").encode("ascii", "backslashreplace").decode()); shutil.rmtree(tmp, ignore_errors=True)
