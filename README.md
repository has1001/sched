# sched

Personal schedule viewer. Built by GitHub Actions every 30 minutes and published as a password-protected page.

- `CAST_LIST` (Actions secret): one entry per line — `name,shop,area,url` (only `url` is required)
- `CAST_LIST_URL` (Actions secret, optional): Google Sheets link; used instead of `CAST_LIST` when set
- `PAGE_PASSWORD` (Actions secret): password for the page

Local run: put the list in `casts.csv`, then `python scraper/build.py` → `site/index.html`.
