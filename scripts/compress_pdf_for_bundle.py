# -*- coding: utf-8 -*-
"""
Recompress a country's sellable export PDF (products/<c>/exports/*.pdf) into a
smaller "bundle" copy under products/bundle/compressed/<slug>.pdf, so 40 of
them can fit Etsy's digital-download caps (5 files / 20MB each / 100MB total
per listing).

Directly downsamples + re-encodes each embedded photo (ICCBased/RGB) and each
embedded decorative grayscale layer (DeviceGray, found nested in Form
XObjects Chrome bakes for the card-texture/vignette treatment) via
page.replace_image() -- the safe PyMuPDF API. Manual xref dict surgery was
tried first and silently corrupted images (renders as black); replace_image
avoids that.

Skips any image that already has fitz-open the pdf's own /SMask (real alpha
transparency) so we don't touch those.
"""
import argparse
import io
import json
import os
import sys

import fitz
from PIL import Image

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PRODUCTS = os.path.join(SCRIPT_DIR, "..", "products")
ROADMAP = os.path.join(PRODUCTS, "_series-roadmap.json")
OUT_DIR = os.path.join(PRODUCTS, "bundle", "compressed")
TMP_JPG = os.path.join(SCRIPT_DIR, "..", ".tmp_compress_frame.jpg")

MAXDIM = 1050
QUALITY = 50
MIN_BYTES = 8000  # skip small icons/badges, not worth the risk/effort


def compress_pdf(src_path, out_path):
    doc = fitz.open(src_path)
    anchor_page = doc[0]
    xref_count = doc.xref_length()
    n_rgb = n_gray = 0
    before = after = 0

    for xref in range(1, xref_count):
        typ = doc.xref_get_key(xref, "Subtype")
        if not typ or typ[1] != "/Image":
            continue
        raw_len = len(doc.xref_stream_raw(xref) or b"")
        if raw_len < MIN_BYTES:
            continue
        smask = doc.xref_get_key(xref, "SMask")
        if smask and smask[0] != "null":
            continue  # has real alpha transparency, leave it alone

        cs = doc.xref_get_key(xref, "ColorSpace")
        cs_val = cs[1] if cs else ""
        is_icc = "ICCBased" in cs_val
        is_gray = cs_val == "/DeviceGray"
        if not (is_icc or is_gray):
            continue

        base = doc.extract_image(xref)
        mode = "RGB" if is_icc else "L"
        im = Image.open(io.BytesIO(base["image"])).convert(mode)
        w, h = im.size
        if max(w, h) > MAXDIM:
            ratio = MAXDIM / max(w, h)
            im = im.resize((max(1, int(w * ratio)), max(1, int(h * ratio))), Image.LANCZOS)
        im.save(TMP_JPG, format="JPEG", quality=QUALITY, optimize=True)

        before += raw_len
        after += os.path.getsize(TMP_JPG)
        anchor_page.replace_image(xref, filename=TMP_JPG)
        if is_icc:
            n_rgb += 1
        else:
            n_gray += 1

    doc.save(out_path, garbage=4, deflate=True, clean=True)
    doc.close()
    if os.path.exists(TMP_JPG):
        os.remove(TMP_JPG)
    return n_rgb, n_gray, before, after


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", help="comma-separated cuisine ids to limit to (for testing)")
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()

    with open(ROADMAP, encoding="utf-8") as f:
        roadmap = json.load(f)

    only = set(args.only.split(",")) if args.only else None
    os.makedirs(OUT_DIR, exist_ok=True)

    results = []
    for c in roadmap["cuisines"]:
        if c["status"] != "done":
            continue
        if only and c["id"] not in only:
            continue
        exports_dir = os.path.join(PRODUCTS, c["id"] + "-meal-planner", "exports")
        if not os.path.isdir(exports_dir):
            print("SKIP (no exports dir): %s" % c["id"])
            continue
        pdfs = [f for f in os.listdir(exports_dir) if f.endswith(".pdf")]
        if not pdfs:
            print("SKIP (no export pdf): %s" % c["id"])
            continue
        src_path = os.path.join(exports_dir, pdfs[0])
        out_path = os.path.join(OUT_DIR, pdfs[0])
        if os.path.exists(out_path) and not args.force:
            print("SKIP (exists): %s" % c["id"])
            continue
        orig_size = os.path.getsize(src_path)
        n_rgb, n_gray, before, after = compress_pdf(src_path, out_path)
        new_size = os.path.getsize(out_path)
        print("%-20s %8d -> %8d bytes (rgb=%d gray=%d)" % (c["id"], orig_size, new_size, n_rgb, n_gray))
        results.append((c["id"], orig_size, new_size))

    total_orig = sum(r[1] for r in results)
    total_new = sum(r[2] for r in results)
    print("\nTOTAL: %d countries, %.1fMB -> %.1fMB" % (len(results), total_orig / 1e6, total_new / 1e6))


if __name__ == "__main__":
    main()
