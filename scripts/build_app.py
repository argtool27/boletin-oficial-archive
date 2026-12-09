"""Build the search app's data files from the archive (standard library only).

Usage: python3 scripts/build_app.py <repo_dir> <out_dir>

Writes:
  docs.json             one entry per edition (day and section) and per listed notice
  p/notices.json        searchable text of the listed notices (always loaded)
  p/YYYY-MM.json        searchable passages of each month's editions (loaded on demand)
  manifest.json         build time, counts, months available with sizes
"""
import datetime as dt
import gzip
import json
import pathlib
import re
import sys

SEC_LABEL = {"primera": "1st section: laws, decrees, resolutions", "segunda": "2nd section: companies",
             "tercera": "3rd section: public contracts", "cuarta": "4th section: internet domains"}
GH = "https://github.com/argtool27/boletin-oficial-archive"
PASSAGE = 1400


def split(text):
    paras = [re.sub(r"[ \t]+", " ", p).strip() for p in re.split(r"\n\s*\n|\n(?=[A-ZÁÉÍÓÚÑ][A-ZÁÉÍÓÚÑ .,]{12,}\n)", text) if p.strip()]
    out, cur = [], ""
    for p in paras:
        while len(p) > PASSAGE * 2:
            cut = p.rfind(". ", PASSAGE, PASSAGE * 2)
            cut = cut + 1 if cut > 0 else PASSAGE * 2
            if cur:
                out.append(cur)
                cur = ""
            out.append(p[:cut].strip())
            p = p[cut:].strip()
        if len(cur) + len(p) + 1 <= PASSAGE:
            cur = f"{cur}\n{p}" if cur else p
        else:
            if cur:
                out.append(cur)
            cur = p
    if cur:
        out.append(cur)
    return out


def fmt(d):
    return f"{d.day} {d.strftime('%b %Y')}"


def main():
    repo, out = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
    (out / "p").mkdir(parents=True, exist_ok=True)
    docs, months, notice_passages = [], {}, []
    for f in sorted((repo / "data" / "text").glob("*/*/*.txt.gz"), reverse=True):
        day_s, sec = f.name[:-7].split("_", 1)
        day = dt.date.fromisoformat(day_s)
        with gzip.open(f, "rt", encoding="utf-8") as fh:
            raw = fh.read()
        did = f"E{day:%Y%m%d}{sec[0]}"
        pages = re.split(r"=== page (\d+) ===\n", raw)
        ps = []
        for k in range(1, len(pages) - 1, 2):
            n, body = pages[k], pages[k + 1]
            for chunk in split(body):
                ps.append(f"[p. {n}] {chunk}")
        docs.append({"id": did, "src": SEC_LABEL.get(sec, sec), "org": "", "kind": "Full edition", "date": day_s,
                     "title": f"Boletín Oficial, {SEC_LABEL.get(sec, sec).split(':')[0]}, {fmt(day)}",
                     "url": f"https://www.boletinoficial.gob.ar/seccion/{sec}/{day:%Y%m%d}",
                     "archive": f"{GH}/releases/download/pdf-{day:%Y-%m}/{day_s}_{sec}.pdf",
                     "lead": re.sub(r"\s+", " ", raw[:2000])[200:420], "passages": len(ps), "total_passages": len(ps)})
        months.setdefault(f"{day:%Y-%m}", []).extend({"d": did, "i": i, "t": t} for i, t in enumerate(ps))
    n = 0
    for f in sorted((repo / "data" / "index").glob("*/*/*.json"), reverse=True):
        j = json.loads(f.read_text(encoding="utf-8"))
        sec = j["section"]
        for it in j.get("notices", []):
            n += 1
            did = f"N{n}"
            text = " — ".join(x for x in [it.get("category", ""), it.get("title", ""), it.get("summary", "")] if x)
            docs.append({"id": did, "src": SEC_LABEL.get(sec, sec), "org": it.get("category", "")[:60], "kind": "Notice", "date": j["date"],
                         "title": (it.get("title") or "Notice")[:200], "url": it.get("url") or f"https://www.boletinoficial.gob.ar/seccion/{sec}/{j['date'].replace('-', '')}",
                         "archive": f"{GH}/releases/download/pdf-{j['date'][:7]}/{j['date']}_{sec}.pdf", "lead": (it.get("summary") or "")[:220],
                         "passages": 1, "total_passages": 1})
            notice_passages.append({"d": did, "i": 0, "t": text})
    with open(out / "p" / "notices.json", "w", encoding="utf-8") as fh:
        fh.write("[\n" + ",\n".join(json.dumps(p, ensure_ascii=False, separators=(",", ":")) for p in notice_passages) + "\n]\n")
    mlist = []
    for m in sorted(months, reverse=True):
        p = out / "p" / f"{m}.json"
        with open(p, "w", encoding="utf-8") as fh:
            fh.write("[\n" + ",\n".join(json.dumps(x, ensure_ascii=False, separators=(",", ":")) for x in months[m]) + "\n]\n")
        mlist.append({"month": m, "file": f"p/{m}.json", "bytes": p.stat().st_size, "passages": len(months[m])})
    docs.sort(key=lambda d: (d["date"], d["kind"] == "Full edition"), reverse=True)
    (out / "docs.json").write_text(json.dumps(docs, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    prog = {}
    pf = repo / "data" / "progress.json"
    if pf.exists():
        prog = json.loads(pf.read_text())
    man = {"built_at": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
           "documents": len(docs), "always": ["p/notices.json"], "editions": sum(1 for d in docs if d["kind"] == "Full edition"), "notices": n,
           "months": mlist, "collection": {"complete": prog.get("complete"), "total": prog.get("total"), "last_run": prog.get("last_run")},
           "oldest": min((d["date"] for d in docs), default=""), "newest": max((d["date"] for d in docs), default="")}
    (out / "manifest.json").write_text(json.dumps(man, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in man.items() if k != "months"}, indent=1), len(mlist), "months")


if __name__ == "__main__":
    main()
