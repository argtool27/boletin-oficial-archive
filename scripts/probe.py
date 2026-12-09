"""Inspect how the gazette serves whole-section PDFs (manual run)."""
import json
import re
import urllib.parse
import urllib.request

UA = "boletin-oficial-archive (+https://github.com/argtool27/boletin-oficial-archive)"


def req(url, data=None, headers=None):
    h = {"User-Agent": UA}
    h.update(headers or {})
    with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=h), timeout=120) as r:
        return r.status, dict(r.headers), r.read()


s, h, b = req("https://www.boletinoficial.gob.ar/js/downloadPdf.js")
print("JS::", re.sub(r"\s+", " ", b.decode("utf-8", "replace"))[:4000])
for body in [{"nombreSeccion": "segunda", "fechaPublicacion": "20231106"}]:
    try:
        s, h, b = req("https://www.boletinoficial.gob.ar/pdf/download_section", urllib.parse.urlencode(body).encode(),
                      {"Content-Type": "application/x-www-form-urlencoded; charset=UTF-8", "X-Requested-With": "XMLHttpRequest"})
        print("POST", s, h.get("Content-Type"), len(b), b[:300])
        try:
            j = json.loads(b)
            print("KEYS", list(j.keys()), {k: (str(v)[:120]) for k, v in j.items()})
        except Exception as e:
            print("not json", e)
    except Exception as e:
        print("ERR", e)
