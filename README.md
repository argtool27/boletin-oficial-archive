# boletin-oficial-archive

An archive of Argentina's **Boletín Oficial** (official gazette), all four sections, every edition from
2 January 2023 to the present. Public records only.

- `data/text/YYYY/MM/YYYY-MM-DD_<section>.txt.gz`: full text of each day's section, page by page.
- `data/index/YYYY/MM/YYYY-MM-DD_<section>.json`: the notices listed on that day's section page.
- Releases `pdf-YYYY-MM`: the original whole-section PDFs, as published.
- `data/progress.json`: collection progress.
- `data/notices/`: an earlier per-notice sample, kept.

Collected hourly from the gazette's public website, two requests per day and section, a few seconds
apart. Files are only ever added: if an edition is later removed from the website, the copy here is kept.
