# -*- coding: utf-8 -*-
"""
Pack the 40 compressed per-country PDFs (products/bundle/compressed/*.pdf,
made by compress_pdf_for_bundle.py) into N zip files sized to fit inside
Etsy's digital-download listing caps (5 files / 20MB each / 100MB total).

Greedily bin-packs by descending file size into a fixed number of zips so
each stays under --max-zip-mb, then reports totals for a final sanity check
before upload.
"""
import argparse
import os
import zipfile

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
SRC_DIR = os.path.join(SCRIPT_DIR, "..", "products", "bundle", "compressed")
OUT_DIR = os.path.join(SCRIPT_DIR, "..", "products", "bundle", "zips")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--num-zips", type=int, default=5)
    ap.add_argument("--max-zip-mb", type=float, default=19.0)
    args = ap.parse_args()

    files = [
        (f, os.path.getsize(os.path.join(SRC_DIR, f)))
        for f in sorted(os.listdir(SRC_DIR))
        if f.endswith(".pdf")
    ]
    files.sort(key=lambda x: -x[1])  # largest first, for greedy bin-packing

    bins = [[] for _ in range(args.num_zips)]
    bin_sizes = [0] * args.num_zips
    for fname, size in files:
        # place into the currently-smallest bin
        idx = bin_sizes.index(min(bin_sizes))
        bins[idx].append(fname)
        bin_sizes[idx] += size

    max_zip_bytes = args.max_zip_mb * 1e6
    for i, b in enumerate(bins):
        if bin_sizes[i] > max_zip_bytes:
            print("WARNING: bin %d is %.1fMB, over the %.1fMB target" % (i + 1, bin_sizes[i] / 1e6, args.max_zip_mb))

    os.makedirs(OUT_DIR, exist_ok=True)
    total_zip_bytes = 0
    for i, b in enumerate(bins, start=1):
        out_path = os.path.join(OUT_DIR, "taste-of-the-world-part-%d-of-%d.zip" % (i, args.num_zips))
        with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
            for fname in b:
                zf.write(os.path.join(SRC_DIR, fname), arcname=fname)
        zip_size = os.path.getsize(out_path)
        total_zip_bytes += zip_size
        print("%s: %d countries, %.1fMB" % (os.path.basename(out_path), len(b), zip_size / 1e6))
        for fname in sorted(b):
            print("   - " + fname)

    print("\nTOTAL across %d zips: %.1fMB (Etsy cap: 100MB / 5 files / 20MB each)" % (args.num_zips, total_zip_bytes / 1e6))


if __name__ == "__main__":
    main()
