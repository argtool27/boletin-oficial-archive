"""Check which day a whole-section PDF covers, with and without first opening that day's page (manual run)."""
import base64
import http.cookiejar
import io
import json
import re
import urllib.parse
import urllib.request

import pypdf

UA = "boletin-oficial-archive (+https://github.com/argtool27/boletin-oficial-archive)"
B = "https://www.boletinoficial.gob.ar"


def first_text(b):
    r = pypdf.PdfReader(io.BytesIO(b))
    return len(r.pages), re.sub(r"\s+", " ", (r.pages[0].extract_text() or ""))[:300], re.sub(r"\s+", " ", (r.pages[1].extract_text() or ""))[:400]


for sec, day in [("segunda", "20231106"), ("primera", "20240315")]:
    for mode in ["plain", "session"]:
        cj = http.cookiejar.CookieJar()
        op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
        op.addheaders = [("User-Agent", UA)]
        if mode == "session":
            op.open(f"{B}/seccion/{sec}/{day}", timeout=60).read()
        data = urllib.parse.urlencode({"nombreSeccion": sec, "fechaPublicacion": day}).encode()
        rq = urllib.request.Request(f"{B}/pdf/download_section", data, {"Content-Type": "application/x-www-form-urlencoded; charset=UTF-8", "X-Requested-With": "XMLHttpRequest"})
        try:
            b = base64.b64decode(json.loads(op.open(rq, timeout=120).read())["pdfBase64"])
            print("RES", sec, day, mode, len(b), first_text(b))
        except Exception as e:
            print("ERR", sec, day, mode, e)
