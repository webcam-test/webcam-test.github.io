# Google Indexing API: webcam-test.github.io

Submits the URLs in the live `sitemap.xml` to the Google Indexing API. Ported from `storagemath_project`.

**This repo is public.** The service account key is gitignored; never commit it.

Google supports this API only for job posting and livestream pages, so it may have no effect on these pages.

## Setup (one-time)

1. Add the key's `client_email` as an **Owner** of `https://webcam-test.github.io/` in Search Console
   (Settings, Users and permissions).
2. Put `eosl-date-6efdce21b8ca.json` in this folder, or set `GOOGLE_SA_KEY` to its path.
3. `pip install -r requirements.txt`

## Use

```bash
python google_indexing_api.py --populate                  # sync queue.json with the sitemap
python google_indexing_api.py --run --dry-run             # preview
python google_indexing_api.py --run                       # submit pending URLs (max 100)
python google_indexing_api.py --run --auto-recycle        # start again from the oldest once all are sent
python google_indexing_api.py --status
python google_indexing_api.py --resubmit-errors
```

Run `--populate` again after adding or removing pages. The quota is 200 requests a day per Google Cloud
project, shared with every site that uses the same key.
