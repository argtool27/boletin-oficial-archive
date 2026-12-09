"""Archive every notice of Argentina's Boletín Oficial (sections 1-4) from 2 January 2023 onwards.

Each run (time-boxed by BO_MINUTES) first re-checks the last few days, then works backwards through the
days not yet complete. For every notice the full text is saved; nothing already saved is ever deleted or
overwritten. Uses the gazette's public pages, one request per second, identifying itself honestly.

Layout: data/notices/YYYY/MM/YYYY-MM-DD_<section>.jsonl  (one JSON object per notice)
        data/progress.json                               (days completed per section)
"""
import datetime as dt
import html
import json
import os
import pathlib
import re
import sys
import time
import urllib.parse
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
BASE = "https://www.boletinoficial.gob.ar"
UA = "boletin-oficial-archive (+https://github.com/argtool27/boletin-oficial-archive)"
START = dt.date(2023, 1, 2)
SECTIONS = {1: "primera", 2: "segunda", 3: "tercera", 4: "cuarta"}
DEADLINE = time.time() + 60 * float(os.environ.get("BO_MINUTES", "50"))
RECHECK_DAYS = 3


class OutOfTime(Exception):
    pass


def http(url, data=None, headers=None):
    if time.time() > DEADLINE:
        raise OutOfTime()
    h = {"User-Agent": UA}
    h.update(headers or {})
    last = None
    for i in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=h), timeout=60) as r:
                body = r.read()
            time.sleep(2.0)
            return body
        except urllib.error.HTTPError as e:
            last = e
            if e.code == 404:
                raise
            time.sleep(90 if e.code == 429 else 5 * (i + 1))
        except Exception as e:
            last = e
            time.sleep(5 * (i + 1))
    raise RuntimeError(f"{url}: {last}")


def clean(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def list_day(sec, day):
    """All notices of one section on one day, through the gazette's own search (paginated)."""
    d = day.strftime("%d/%m/%Y")
    page, ult_sec, ult_rub, seen, order = 1, "", "", {}, []
    for _ in range(200):
        params = {"busqueda_rubro": False, "hayMasResultadosBusqueda": True, "ejecutandoLlamadaAsincronicaBusqueda": False,
                  "ultimaSeccion": ult_sec, "filtroPorRubrosSeccion": False, "filtroPorRubroBusqueda": False,
                  "filtroPorSeccionBusqueda": False, "busquedaOriginal": page == 1, "ordenamientoSegunda": False,
                  "seccionesOriginales": [sec], "ultimoItemExterno": None, "ultimoItemInterno": None, "texto": "",
                  "rubros": [], "nroNorma": "", "anioNorma": "", "denominacion": "", "tipoContratacion": "",
                  "anioContratacion": "", "nroContratacion": "", "fechaDesde": d, "fechaHasta": d,
                  "todasLasPalabras": True, "comienzaDenominacion": True, "seccion": [sec],
                  "tipoBusqueda": "Avanzada", "numeroPagina": page, "ultimoRubro": ult_rub}
        body = urllib.parse.urlencode({"params": json.dumps(params), "array_volver": "[]"}).encode()
        j = json.loads(http(f"{BASE}/busquedaAvanzada/realizarBusqueda", body,
                            {"Content-Type": "application/x-www-form-urlencoded; charset=UTF-8", "X-Requested-With": "XMLHttpRequest"}))
        c = j.get("content") or {}
        h = c.get("html") or ""
        rubro = ""
        new = 0
        for m in re.finditer(r'<h5[^>]*>(.*?)</h5>|<a href="(/detalleAviso/([a-z]+)/([A-Za-z0-9]+)/(\d{8}))[^"]*"[^>]*>\s*<div class="linea-aviso">(.*?)</div>\s*</a>', h, re.S):
            if m.group(1) is not None:
                rubro = clean(m.group(1))
                continue
            path = m.group(2)
            if path in seen:
                continue
            block = m.group(6)
            items = [clean(x) for x in re.findall(r'<p[^>]*>(.*?)</p>', block, re.S)]
            seen[path] = {"path": path, "id": m.group(4), "category": rubro, "title": items[0] if items else clean(block),
                          "summary": " ".join(items[1:])[:600]}
            order.append(path)
            new += 1
        nxt = c.get("sig_pag")
        if not new or not nxt or str(nxt) == str(page) or not c.get("hayMasResultadosBusqueda", True):
            break
        page, ult_sec, ult_rub = nxt, c.get("ult_seccion", ""), c.get("ult_rubro", "")
    return [seen[p] for p in order]


def notice_text(raw):
    t = raw.decode("utf-8", "replace")
    m = re.search(r'<div id="cuerpoDetalleAviso"[^>]*>(.*?)<div id="(?:pdf|separador|botonera)', t, re.S) or re.search(r'<div id="cuerpoDetalleAviso"[^>]*>(.*)', t, re.S)
    body = m.group(1) if m else t
    body = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", body)
    body = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</tr>", "\n", body)
    txt = html.unescape(re.sub(r"<[^>]+>", " ", body))
    txt = re.sub(r"[ \t]+", " ", txt)
    return re.sub(r"\n\s*\n+", "\n\n", txt).strip()[:300000]


def fourth_section(day):
    """Section 4 (internet domain registrations) is listed on the section page itself."""
    t = http(f"{BASE}/seccion/cuarta/{day:%Y%m%d}").decode("utf-8", "replace")
    out, rubro = [], ""
    for m in re.finditer(r'<h5[^>]*>(.*?)</h5>|<a class="text-black" href="//([^"]+)"[^>]*>[^<]*</a>\s*<p[^>]*><small>(.*?)</small>', t, re.S):
        if m.group(1) is not None:
            rubro = clean(m.group(1))
            continue
        out.append({"id": m.group(2), "category": rubro, "title": m.group(2), "summary": clean(m.group(3)),
                    "url": f"{BASE}/seccion/cuarta/{day:%Y%m%d}", "text": f"{rubro}: {m.group(2)} — {clean(m.group(3))}"})
    return out


def day_file(day, sec):
    return DATA / "notices" / f"{day:%Y}" / f"{day:%m}" / f"{day.isoformat()}_{SECTIONS[sec]}.jsonl"


def collect_day(day, sec):
    f = day_file(day, sec)
    have = {}
    if f.exists():
        for line in f.read_text(encoding="utf-8").splitlines():
            if line.strip():
                r = json.loads(line)
                have[r["id"]] = r
    now = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    if sec == 4:
        items = fourth_section(day)
        new = [dict(it, section=SECTIONS[sec], date=day.isoformat(), first_seen=now) for it in items if it["id"] not in have]
    else:
        new = []
        for it in list_day(sec, day):
            if it["id"] in have:
                continue
            try:
                raw = http(BASE + it["path"])
                text = notice_text(raw)
            except urllib.error.HTTPError:
                text = ""
            new.append({"id": it["id"], "section": SECTIONS[sec], "date": day.isoformat(), "category": it["category"],
                        "title": it["title"], "summary": it["summary"], "url": BASE + it["path"], "text": text, "first_seen": now})
    if new:
        f.parent.mkdir(parents=True, exist_ok=True)
        with open(f, "a", encoding="utf-8") as fh:
            for r in new:
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    return len(have) + len(new), len(new)


def main():
    prog_f = DATA / "progress.json"
    prog = json.loads(prog_f.read_text()) if prog_f.exists() else {"done": {}}
    done = prog["done"]
    today = dt.date.today()
    days = [today - dt.timedelta(days=i) for i in range((today - START).days + 1)]
    recent = days[:RECHECK_DAYS + 1]
    todo = [(d, s) for d in recent for s in SECTIONS] + [(d, s) for d in days[RECHECK_DAYS + 1:] for s in SECTIONS if f"{d}_{s}" not in done]
    added, days_done, errors = 0, 0, []
    try:
        for d, s in todo:
            if d.weekday() >= 5 and s != 4 and d not in recent:
                done[f"{d}_{s}"] = 0  # no weekend editions except extraordinary ones, which the recent re-check catches
                continue
            try:
                total, new = collect_day(d, s)
            except OutOfTime:
                raise
            except Exception as e:
                errors.append(f"{d} {SECTIONS[s]}: {str(e)[:160]}")
                continue
            added += new
            if d not in recent:
                done[f"{d}_{s}"] = total
                days_done += 1
    except OutOfTime:
        pass
    complete = sum(1 for d in days[RECHECK_DAYS + 1:] for s in SECTIONS if f"{d}_{s}" in done)
    prog.update({"last_run": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "added_last_run": added,
                 "day_sections_complete": complete, "day_sections_total": len(days[RECHECK_DAYS + 1:]) * len(SECTIONS),
                 "errors_last_run": errors[:30]})
    DATA.mkdir(exist_ok=True)
    prog_f.write_text(json.dumps(prog, indent=0, sort_keys=True), encoding="utf-8")
    print(f"added {added} notices, {days_done} day-sections completed, {complete}/{prog['day_sections_total']} overall, {len(errors)} errors")


if __name__ == "__main__":
    main()
    sys.exit(0)
