# boletin-oficial-archive

An archive of Argentina's **Boletín Oficial** (official gazette), all four sections, from 2 January 2023
to the present. Public records only.

- `data/notices/YYYY/MM/YYYY-MM-DD_<section>.jsonl`: one line per notice with its title, category,
  summary, link and full text.
- `data/progress.json`: collection progress.

Collected hourly from the gazette's public website at one request per second. Notices are only ever
added: if a notice is later removed from the website, the copy here is kept.
