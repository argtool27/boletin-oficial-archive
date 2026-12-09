"""Archive every edition of Argentina's Boletín Oficial (sections 1-4) from 2 January 2023 onwards.

For each day and section the gazette's own whole-section PDF is downloaded (the same file the website's
"Descargar sección" button gives), its text is extracted page by page, and the list of notices shown on
the section page is saved. Originals (PDFs) are kept as release files, one release per month. Each run is
time-boxed (BO_MINUTES); it re-checks the last few days, then works backwards through days not yet done.
Nothing already saved is deleted or overwritten. Two requests per day and section, a few seconds apart.

Layout: data/text/YYYY/MM/YYYY-MM-DD_<section>.txt.gz   full text, "=== page N ===" markers
        data/index/YYYY/MM/YYYY-MM-DD_<section>.json     notices listed on the section page (title, link)
        data/progress.json                               days done per section
        releases "pdf-YYYY-MM"                           original PDFs
"""
import base64
import datetime as dt
import gzip
import html
import http.cookiejar
import io
import json
import os
import pathlib
import re
import subprocess
import sys
import time
import urllib.parse
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
BASE = "https://www.boletinoficial.gob.ar"
UA = "boletin-oficial-archive (+https://github.com/argtool27/boletin-oficial-archive)"
START = dt.date(2023, 1, 2)
SECTIONS = ["primera", "segunda", "tercera", "cuarta"]
DEADLINE = time.time() + 60 * float(os.environ.get("BO_MINUTES", "48"))
PAUSE = float(os.environ.get("BO_PAUSE", "30"))
RECHECK_DAYS = 3
TMP = ROOT / "tmp_pdf"


class Stop(Exception):
    pass


def opener():
    cj = http.cookiejar.CookieJar()
    op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
    op.addheaders = [("User-Agent", UA)]
    return op


def fetch(op, url, data=None, headers=None):
    if time.time() > DEADLINE:
        raise Stop("time budget used")
    waits = 0
    for i in range(5):
        try:
            rq = urllib.request.Request(url, data=data, headers=headers or {})
            with op.open(rq, timeout=180) as r:
                b = r.read()
            time.sleep(PAUSE)
            return b
        except urllib.error.HTTPError as e:
            if e.code == 429:
                waits += 1
                if waits > 2 or time.time() + 900 > DEADLINE:
                    raise Stop("site asked us to slow down repeatedly")
                time.sleep(900)  # the site asked for a pause: wait fifteen minutes
                continue
            if e.code in (404, 500):
                time.sleep(PAUSE)
                raise  # no edition that day (holiday) or no such section
            time.sleep(10 * (i + 1))
        except Exception:
            if i >= 2:
                raise
            time.sleep(10 * (i + 1))
    raise RuntimeError(f"{url}: gave up")


def clean(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def listing(page, sec, day):
    out, rubro = [], ""
    if sec == "cuarta":
        for m in re.finditer(r'<h5[^>]*>(.*?)</h5>|<a class="text-black" href="//([^"]+)"[^>]*>[^<]*</a>\s*<p[^>]*><small>(.*?)</small>', page, re.S):
            if m.group(1) is not None:
                rubro = clean(m.group(1))
            else:
                out.append({"category": rubro, "title": m.group(2), "summary": clean(m.group(3))})
        return out
    for m in re.finditer(r'<h5[^>]*>(.*?)</h5>|<a href="(/detalleAviso/[a-z]+/([A-Za-z0-9]+)/\d{8})[^"]*"[^>]*>\s*<div class="linea-aviso">(.*?)</div>\s*</a>', page, re.S):
        if m.group(1) is not None:
            rubro = clean(m.group(1))
            continue
        ps = [clean(x) for x in re.findall(r"<p[^>]*>(.*?)</p>", m.group(4), re.S)]
        out.append({"id": m.group(3), "category": rubro, "title": ps[0] if ps else clean(m.group(4)),
                    "summary": " ".join(ps[1:])[:400], "url": BASE + m.group(2)})
    return out


def release_upload(path, day):
    tag = f"pdf-{day:%Y-%m}"
    env = dict(os.environ)
    if not env.get("GH_TOKEN"):
        return False
    r = subprocess.run(["gh", "release", "view", tag], capture_output=True, env=env)
    if r.returncode != 0:
        subprocess.run(["gh", "release", "create", tag, "--title", f"Boletín Oficial PDFs {day:%Y-%m}",
                        "--notes", "Original whole-section PDFs of the Boletín Oficial for this month, as downloaded from boletinoficial.gob.ar."],
                       capture_output=True, env=env)
    r = subprocess.run(["gh", "release", "upload", tag, str(path)], capture_output=True, env=env)
    ok = r.returncode == 0 or b"already exists" in r.stderr
    try:
        sys.path.insert(0, str(pathlib.Path(__file__).parent))
        import b2
        b2.upload(str(path), f"boletin-oficial-archive/{tag}/{pathlib.Path(path).name}")
    except Exception as e:
        print("B2 copy skipped:", str(e)[:160])
    return ok


def do_day(day, sec):
    import pypdf
    ymd = f"{day:%Y%m%d}"
    txt_f = DATA / "text" / f"{day:%Y}" / f"{day:%m}" / f"{day.isoformat()}_{sec}.txt.gz"
    idx_f = DATA / "index" / f"{day:%Y}" / f"{day:%m}" / f"{day.isoformat()}_{sec}.json"
    op = opener()
    page = fetch(op, f"{BASE}/seccion/{sec}/{ymd}").decode("utf-8", "replace")
    items = listing(page, sec, day)
    if not idx_f.exists() or len(items) > len(json.loads(idx_f.read_text(encoding="utf-8")).get("notices", [])):
        idx_f.parent.mkdir(parents=True, exist_ok=True)
        idx_f.write_text(json.dumps({"date": day.isoformat(), "section": sec, "notices": items,
                                     "listed_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}, ensure_ascii=False), encoding="utf-8")
    if txt_f.exists():
        return "had", len(items)
    raw = fetch(op, f"{BASE}/pdf/download_section", urllib.parse.urlencode({"nombreSeccion": sec, "fechaPublicacion": ymd}).encode(),
                {"Content-Type": "application/x-www-form-urlencoded; charset=UTF-8", "X-Requested-With": "XMLHttpRequest"})
    try:
        b64 = json.loads(raw).get("pdfBase64")
    except ValueError:
        b64 = None
    if not b64:
        return "no edition", len(items)
    pdf = base64.b64decode(b64)
    reader = pypdf.PdfReader(io.BytesIO(pdf))
    head = re.sub(r"\s+", " ", " ".join((reader.pages[i].extract_text() or "") for i in range(min(2, len(reader.pages)))))
    if not re.search(rf"\b{day.day} de [a-záéíóú]+ de {day.year}\b", head, re.I):
        return "date mismatch", len(items)  # the site gave another day's edition; try again later
    parts = []
    for n, pg in enumerate(reader.pages, 1):
        try:
            parts.append(f"=== page {n} ===\n" + (pg.extract_text() or ""))
        except Exception:
            parts.append(f"=== page {n} ===\n")
    txt_f.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(txt_f, "wt", encoding="utf-8") as fh:
        fh.write("\n".join(parts))
    TMP.mkdir(exist_ok=True)
    pdf_f = TMP / f"{day.isoformat()}_{sec}.pdf"
    pdf_f.write_bytes(pdf)
    ok = release_upload(pdf_f, day)
    pdf_f.unlink()
    return ("saved" if ok else "saved (PDF not uploaded)"), len(items)


def main():
    prog_f = DATA / "progress.json"
    prog = json.loads(prog_f.read_text()) if prog_f.exists() else {}
    done = prog.setdefault("done_pdf", {})
    today = dt.date.today()
    days = [today - dt.timedelta(days=i) for i in range((today - START).days + 1)]
    recent = days[:RECHECK_DAYS + 1]
    todo = [(d, s) for d in recent for s in SECTIONS] + [(d, s) for d in days[RECHECK_DAYS + 1:] for s in SECTIONS if f"{d}_{s}" not in done]
    log, saved = [], 0
    try:
        for d, s in todo:
            if d.weekday() >= 5 and d not in recent:
                done[f"{d}_{s}"] = "weekend"
                continue
            try:
                res, n = do_day(d, s)
            except Stop:
                raise
            except urllib.error.HTTPError as e:
                log.append(f"{d} {s}: HTTP {e.code}")
                if e.code in (404, 500) and d not in recent:
                    done[f"{d}_{s}"] = f"no edition (HTTP {e.code})"
                continue
            except Exception as e:
                log.append(f"{d} {s}: {str(e)[:160]}")
                continue
            if res in ("saved", "saved (PDF not uploaded)", "had", "no edition") and d not in recent:
                done[f"{d}_{s}"] = res
            if res.startswith("saved"):
                saved += 1
            if res == "date mismatch":
                log.append(f"{d} {s}: date mismatch")
    except Stop as e:
        log.append(f"stopped: {e}")
    complete = sum(1 for d in days[RECHECK_DAYS + 1:] for s in SECTIONS if f"{d}_{s}" in done)
    total = len(days[RECHECK_DAYS + 1:]) * len(SECTIONS)
    prog.update({"last_run": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "saved_last_run": saved,
                 "complete": complete, "total": total, "log_last_run": log[:40]})
    prog_f.write_text(json.dumps(prog, indent=0, sort_keys=True), encoding="utf-8")
    print(f"saved {saved} day-sections; {complete}/{total} complete; {len(log)} notes")


if __name__ == "__main__":
    main()
    sys.exit(0)
