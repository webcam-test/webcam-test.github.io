"""
Google Indexing API — daily batch submitter for webcam-test.github.io.

Fetches the live sitemap from webcam-test.github.io to discover all URLs and
maintains a queue.json file in this directory to track submission status.

Status lifecycle:
  pending   → submitted  (on API success)
  pending   → error      (on API failure)
  error     → resubmit   (via --resubmit-errors)
  resubmit  → submitted  (on next --run)

Google Indexing API quota: 200 requests / day per Cloud project (shared with other sites, so default 100).

Usage:
  python google_indexing_api.py --populate              # seed queue from live sitemap
  python google_indexing_api.py --run                   # submit up to 100 pending URLs
  python google_indexing_api.py --run --limit 50        # submit up to 50 URLs
  python google_indexing_api.py --run --dry-run         # preview without submitting
  python google_indexing_api.py --run --auto-recycle    # recycle oldest when exhausted
  python google_indexing_api.py --run --urls-file top.txt  # submit exactly these URLs
  python google_indexing_api.py --status                # show queue stats
  python google_indexing_api.py --resubmit-errors       # mark error rows for retry

Setup (one-time):
  1. Add the service account email as Owner in Google Search Console for webcam-test.github.io.
  2. Place eosl-date-6efdce21b8ca.json next to this script, or set GOOGLE_SA_KEY env var
     to the file path (the key is gitignored: this repo is public).
  3. python google_indexing_api.py --populate
  4. python google_indexing_api.py --run   

Dependencies:
  pip install -r requirements.txt
"""

import argparse
import functools
import json
import os
import ssl
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import certifi

from google.oauth2 import service_account
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

SCRIPT_DIR = Path(__file__).resolve().parent
QUEUE_FILE = SCRIPT_DIR / "queue.json"

KEY_FILE = os.environ.get(
    "GOOGLE_SA_KEY",
    str(SCRIPT_DIR / "eosl-date-6efdce21b8ca.json"),
)
SCOPES = ["https://www.googleapis.com/auth/indexing"]

BASE_URL = "https://webcam-test.github.io"
SITEMAP_URL = f"{BASE_URL}/sitemap.xml"

print = functools.partial(print, flush=True)

DAILY_LIMIT = 100  # shared project quota: 200/day across all sites using this key
SAVE_EVERY = 10  # write queue.json every N URLs so a killed run keeps its progress
REQUEST_DELAY = 1.0  # seconds between API calls

# ---------------------------------------------------------------------------
# Queue management
# ---------------------------------------------------------------------------

def load_queue():
    if QUEUE_FILE.exists():
        with open(QUEUE_FILE) as f:
            return json.load(f).get("urls", {})
    return {}


def save_queue(urls):
    with open(QUEUE_FILE, "w") as f:
        json.dump({"urls": urls}, f, indent=2, ensure_ascii=False)
        f.write("\n")


# ---------------------------------------------------------------------------
# Sitemap parsing
# ---------------------------------------------------------------------------

SITEMAP_NS = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}


def _fetch_xml(url):
    ctx = ssl.create_default_context(cafile=certifi.where())
    req = urllib.request.Request(url, headers={"User-Agent": "WebcamTest-Indexer/1.0"})
    with urllib.request.urlopen(req, timeout=30, context=ctx) as resp:
        return resp.read()


def get_all_urls_from_sitemap():
    """Return every <loc> URL in the live sitemap."""
    print(f"Fetching sitemap: {SITEMAP_URL}")
    root = ET.fromstring(_fetch_xml(SITEMAP_URL))
    return [el.text.strip() for el in root.findall("sm:url/sm:loc", SITEMAP_NS)]


# ---------------------------------------------------------------------------
# Queue population
# ---------------------------------------------------------------------------

def populate_queue(dry_run=False):
    urls = get_all_urls_from_sitemap()
    total = len(urls)
    if not urls:
        sys.exit("ERROR: the sitemap returned no URLs; queue left unchanged.")
    print(f"\nTotal URLs discovered: {total}")

    if dry_run:
        print(f"\nDRY RUN — first 10 URLs:")
        for url in urls[:10]:
            print(f"  {url}")
        if total > 10:
            print(f"  ... and {total - 10} more. Nothing written.")
        return

    queue = load_queue()
    now = datetime.now(timezone.utc).isoformat()
    stale = [u for u in queue if u not in set(urls)]
    for u in stale:
        del queue[u]  # page removed from the site: never resubmit it
    new_count = 0
    for url in urls:
        if url not in queue:
            queue[url] = {
                "status": "pending",
                "submitted_at": None,
                "notify_time": None,
                "error_message": None,
                "submit_count": 0,
                "created_at": now,
                "updated_at": now,
            }
            new_count += 1

    save_queue(queue)
    print(f"Inserted  : {new_count} new URLs")
    print(f"Skipped   : {total - new_count} already in queue")
    print(f"Removed   : {len(stale)} no longer in the sitemap")
    print(f"Queue size: {len(queue)} total")


# ---------------------------------------------------------------------------
# Google Indexing API helpers
# ---------------------------------------------------------------------------

def get_indexing_service():
    if not os.path.exists(KEY_FILE):
        print(f"ERROR: Credentials file not found: {KEY_FILE}")
        print("Set GOOGLE_SA_KEY env var to the service account JSON key path,")
        print(f"or place eosl-date-6efdce21b8ca.json at: {SCRIPT_DIR}")
        sys.exit(1)
    creds = service_account.Credentials.from_service_account_file(KEY_FILE, scopes=SCOPES)
    return build("indexing", "v3", credentials=creds, cache_discovery=False)


def _submit_url(service, url):
    body = {"url": url, "type": "URL_UPDATED"}
    return service.urlNotifications().publish(body=body).execute()


# ---------------------------------------------------------------------------
# Daily run
# ---------------------------------------------------------------------------

def _recycle_oldest_submitted(queue, limit):
    submitted = sorted(
        [(url, e) for url, e in queue.items() if e["status"] == "submitted"],
        key=lambda x: x[1].get("submitted_at") or "",
    )
    now = datetime.now(timezone.utc).isoformat()
    for url, entry in submitted[:limit]:
        entry["status"] = "resubmit"
        entry["updated_at"] = now
    return len(submitted[:limit])


def run_daily(limit=DAILY_LIMIT, dry_run=False, auto_recycle=False, urls_file=None):
    print(f"Google Indexing API — webcam-test.github.io")
    print(f"Run time     : {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}")
    print(f"Mode         : {'DRY RUN' if dry_run else 'LIVE'}")
    print(f"Limit        : {limit} URLs")
    print(f"Auto-recycle : {'yes' if auto_recycle else 'no'}\n")

    queue = load_queue()
    if not queue:
        print("Queue is empty. Run --populate first.")
        return

    only_urls = None
    if urls_file:
        only_urls = [u.strip() for u in Path(urls_file).read_text().splitlines() if u.strip()]
        only_urls = list(dict.fromkeys(only_urls))
        now0 = datetime.now(timezone.utc).isoformat()
        for u in only_urls:
            if u not in queue:
                queue[u] = {
                    "status": "pending", "submitted_at": None, "notify_time": None,
                    "error_message": None, "submit_count": 0,
                    "created_at": now0, "updated_at": now0,
                }
        print(f"URLs file    : {urls_file} ({len(only_urls)} URLs, submitted in file order)\n")

    def get_eligible(q):
        if only_urls is not None:
            return [(u, q[u]) for u in only_urls][:limit]
        return sorted(
            [(url, e) for url, e in q.items() if e["status"] in ("pending", "resubmit")],
            key=lambda x: (0 if x[1]["status"] == "pending" else 1, x[1]["created_at"]),
        )[:limit]

    eligible = get_eligible(queue)

    if not eligible:
        if auto_recycle:
            print("Queue exhausted — no pending/resubmit URLs remaining.")
            recycled = _recycle_oldest_submitted(queue, limit)
            if recycled == 0:
                print("No submitted URLs to recycle. Run --populate first.")
                return
            print(f"Auto-recycled {recycled} oldest submitted URL(s) → resubmit. Proceeding...\n")
            save_queue(queue)
            eligible = get_eligible(queue)
        else:
            print("Nothing to submit — no pending/resubmit URLs.")
            print("Tip: run with --auto-recycle to automatically restart from oldest submitted.")
            return

    print(f"Submitting {len(eligible)} URL(s)...\n")

    if dry_run:
        for i, (url, entry) in enumerate(eligible, 1):
            print(f"  [{i:>4}/{len(eligible)}] [{entry['status']:>8}] {url}")
        print("\nDry run — no requests sent.")
        return

    service = get_indexing_service()
    print("Authenticated with service account.\n")

    ok = error = 0
    now = datetime.now(timezone.utc).isoformat()

    for i, (url, entry) in enumerate(eligible, 1):
        print(f"[{i:>4}/{len(eligible)}] {url}")
        try:
            response = _submit_url(service, url)
            notify_time = (
                response.get("urlNotificationMetadata", {})
                .get("latestUpdate", {})
                .get("notifyTime", "")
            )
            print(f"           OK — notifyTime: {notify_time or 'N/A'}")
            entry.update({
                "status": "submitted",
                "submitted_at": now,
                "notify_time": notify_time or None,
                "error_message": None,
                "submit_count": entry["submit_count"] + 1,
                "updated_at": now,
            })
            ok += 1
        except HttpError as exc:
            msg = f"HTTP {exc.status_code}: {exc.reason}"
            print(f"           ERROR — {msg}")
            entry.update({
                "status": "error",
                "error_message": msg,
                "submit_count": entry["submit_count"] + 1,
                "updated_at": now,
            })
            error += 1
        except Exception as exc:
            msg = str(exc)
            print(f"           ERROR — {msg}")
            entry.update({
                "status": "error",
                "error_message": msg,
                "submit_count": entry["submit_count"] + 1,
                "updated_at": now,
            })
            error += 1

        if i % SAVE_EVERY == 0:
            save_queue(queue)

        if i < len(eligible):
            time.sleep(REQUEST_DELAY)

    save_queue(queue)
    print(f"\nDone. Submitted: {ok} OK, {error} errors.")


# ---------------------------------------------------------------------------
# Status report
# ---------------------------------------------------------------------------

def show_status():
    queue = load_queue()
    if not queue:
        print("Queue is empty. Run --populate first.")
        return

    counts = Counter(e["status"] for e in queue.values())
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    submitted_today = sum(
        1 for e in queue.values()
        if e["status"] == "submitted" and (e.get("submitted_at") or "").startswith(today)
    )

    recent = sorted(
        [e for e in queue.values() if e["status"] == "submitted" and e.get("submitted_at")],
        key=lambda e: e["submitted_at"],
        reverse=True,
    )[:5]

    print(f"\nQueue file : {QUEUE_FILE}")
    print(f"Total URLs : {len(queue)}")
    print()
    print(f"{'Status':<12} {'Count':>7}")
    print("-" * 22)
    for status in ("pending", "submitted", "resubmit", "error"):
        print(f"{status:<12} {counts.get(status, 0):>7}")
    print()
    print(f"Submitted today ({today}) : {submitted_today}")
    if recent:
        print("\nMost recent submissions:")
        for e in recent:
            print(f"  {e['submitted_at']}")


# ---------------------------------------------------------------------------
# Resubmit errors
# ---------------------------------------------------------------------------

def resubmit_errors():
    queue = load_queue()
    now = datetime.now(timezone.utc).isoformat()
    count = 0
    for entry in queue.values():
        if entry["status"] == "error":
            entry["status"] = "resubmit"
            entry["updated_at"] = now
            count += 1
    if count:
        save_queue(queue)
    print(f"Marked {count} error row(s) as 'resubmit'.")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(
        description="Google Indexing API — daily submitter for webcam-test.github.io.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # First-time setup:
  python google_indexing_api.py --populate

  # Daily run (submit up to 100 URLs):
  python google_indexing_api.py --run --auto-recycle

  # Preview today's batch:
  python google_indexing_api.py --run --dry-run

  # Check progress:
  python google_indexing_api.py --status

  # Retry failed URLs:
  python google_indexing_api.py --resubmit-errors
  python google_indexing_api.py --run
        """,
    )
    parser.add_argument("--populate", action="store_true",
                        help="Seed queue from live sitemap.")
    parser.add_argument("--run", action="store_true",
                        help="Submit pending/resubmit URLs (up to --limit per run).")
    parser.add_argument("--limit", type=int, default=DAILY_LIMIT, metavar="N",
                        help=f"Max URLs per run (default: {DAILY_LIMIT}).")
    parser.add_argument("--dry-run", action="store_true",
                        help="Print what would be submitted without making API calls.")
    parser.add_argument("--auto-recycle", action="store_true",
                        help="When queue exhausted, reset oldest submitted → resubmit and continue.")
    parser.add_argument("--urls-file", metavar="FILE",
                        help="With --run: submit exactly the URLs listed in FILE (one per line, in order) "
                             "instead of the queue order. Missing URLs are added to the queue.")
    parser.add_argument("--status", action="store_true",
                        help="Show queue statistics.")
    parser.add_argument("--resubmit-errors", action="store_true",
                        help="Mark all error rows as resubmit for retry on next --run.")
    args = parser.parse_args()

    if not any([args.populate, args.run, args.status, args.resubmit_errors]):
        parser.print_help()
        return

    if args.populate:
        populate_queue(dry_run=args.dry_run)
    if args.run:
        run_daily(limit=args.limit, dry_run=args.dry_run, auto_recycle=args.auto_recycle,
                  urls_file=args.urls_file)
    if args.status:
        show_status()
    if args.resubmit_errors:
        resubmit_errors()


if __name__ == "__main__":
    main()
