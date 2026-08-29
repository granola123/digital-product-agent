# -*- coding: utf-8 -*-
"""
Export a standalone sellable PDF for each country's preview.html into
products/<country>-meal-planner/exports/taste-of-<slug>-meal-planner.pdf,
via agent-browser (`agent-browser open <file>` -> `agent-browser pdf <out>`).

These are the per-country individual-listing deliverables (as opposed to
scripts/build_book.py's single 40-country bundle). Idempotent: skips a
country whose export PDF already exists unless --force is passed.
"""
import argparse
import html
import json
import os
import re
import subprocess
import sys
from urllib.request import pathname2url

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(SCRIPT_DIR, "..", "products")
ROADMAP = os.path.join(ROOT, "_series-roadmap.json")


def slugify(name):
    name = html.unescape(name)
    name = name.replace("&", " and ")
    name = re.sub(r"[^\w\s-]", " ", name)
    name = re.sub(r"[\s_-]+", "-", name).strip("-")
    return name.lower()


def country_title(preview_path):
    with open(preview_path, encoding="utf-8") as f:
        text = f.read()
    m = re.search(r"<title>(.*?)\s+[—-]\s+Digital Meal Planner Preview</title>", text, re.S)
    if not m:
        raise ValueError("could not find <title> in " + preview_path)
    title = m.group(1).strip()
    return title.replace("Taste of ", "", 1).strip()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true", help="regenerate even if the export PDF already exists")
    ap.add_argument("--only", help="comma-separated cuisine ids to limit to (for testing)")
    args = ap.parse_args()

    with open(ROADMAP, encoding="utf-8") as f:
        roadmap = json.load(f)

    only = set(args.only.split(",")) if args.only else None
    jobs = []
    for c in roadmap["cuisines"]:
        if c["status"] != "done":
            continue
        if only and c["id"] not in only:
            continue
        folder = os.path.join(ROOT, c["id"] + "-meal-planner")
        preview = os.path.join(folder, "preview.html")
        if not os.path.exists(preview):
            print("SKIP (no preview.html): %s" % c["id"])
            continue
        title = country_title(preview)
        slug = slugify(title)
        out_dir = os.path.join(folder, "exports")
        out_file = os.path.join(out_dir, "taste-of-%s-meal-planner.pdf" % slug)
        jobs.append((c["id"], preview, out_dir, out_file))

    done, skipped, failed = 0, 0, []
    for cid, preview, out_dir, out_file in jobs:
        if os.path.exists(out_file) and not args.force:
            print("SKIP (exists): %s -> %s" % (cid, out_file))
            skipped += 1
            continue
        os.makedirs(out_dir, exist_ok=True)
        abs_preview = os.path.abspath(preview)
        abs_out = os.path.abspath(out_file)
        file_url = "file:" + pathname2url(abs_preview)
        print("EXPORT: %s -> %s" % (cid, abs_out))
        try:
            subprocess.run(["agent-browser", "open", file_url], check=True, shell=(os.name == "nt"))
            subprocess.run(["agent-browser", "pdf", abs_out], check=True, shell=(os.name == "nt"))
        except subprocess.CalledProcessError as e:
            print("FAILED: %s (%s)" % (cid, e))
            failed.append(cid)
            continue
        if not os.path.exists(abs_out) or os.path.getsize(abs_out) == 0:
            print("FAILED: %s (no output file produced)" % cid)
            failed.append(cid)
            continue
        done += 1

    print("\nDone: %d, Skipped: %d, Failed: %d" % (done, skipped, len(failed)))
    if failed:
        print("Failed ids: %s" % ", ".join(failed))
        sys.exit(1)


if __name__ == "__main__":
    main()
