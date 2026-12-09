"""Inspect the structure of the gazette's daily section pages (manual run)."""
import re
import urllib.request

UA = "boletin-oficial-archive (+https://github.com/argtool27/boletin-oficial-archive)"


def get(url, data=None, headers=None):
    h = {"User-Agent": UA}
    h.update(headers or {})
    with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=h), timeout=60) as r:
        return r.read().decode("utf-8", "replace")


for sec in ["primera", "segunda", "tercera", "cuarta"]:
    t = get(f"https://www.boletinoficial.gob.ar/seccion/{sec}/20231106")
    links = re.findall(r'href="(/detalleAviso/[^"]+)"', t)
    print("==", sec, len(t), "links", len(links), len(set(links)), links[:3], links[-2:])
    print("hrefs", sorted(set(re.findall(r'href="(/[a-zA-Z]+/[^"?]{0,60})', t)))[:60])
    for m in re.findall(r'.{0,160}(?:ajax|\$\.post|\$\.get|fetch\(|url\s*:|verMas|ver_mas|cargarMas|paginado|sig_pag)[^\n]{0,300}', t)[:15]:
        print("JS::", re.sub(r"\s+", " ", m)[:450])
    for m in re.findall(r'<(?:button|a)[^>]*(?:mas|más|Ver|cargar)[^>]*>.{0,80}', t, re.I)[:8]:
        print("BTN::", re.sub(r"\s+", " ", m)[:300])
    if sec == "cuarta":
        i = t.find("avisosSeccionDiv")
        print("CUARTA RAW::", re.sub(r"\s+", " ", t[max(0, i - 200):i + 3000]))
js = re.findall(r'<script[^>]+src="([^"]+)"', get("https://www.boletinoficial.gob.ar/seccion/segunda/20231106"))
print("SCRIPTS", js)
for s in js:
    if "boletinoficial" in s or s.startswith("/"):
        u = s if s.startswith("http") else "https://www.boletinoficial.gob.ar" + s
        try:
            c = get(u)
            for m in re.findall(r'.{0,200}(?:seccion|Seccion)[^\n]{0,300}', c)[:12]:
                print("JSFILE", s[-40:], "::", re.sub(r"\s+", " ", m)[:500])
        except Exception as e:
            print("ERR", s, e)
