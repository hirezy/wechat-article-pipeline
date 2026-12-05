#!/usr/bin/env python3
"""Extract image URLs from a Markdown source, download them, and normalize to real PNG.

Usage:
  python3 prepare_images.py --md /path/source.md --out /path/article-images/png
  python3 prepare_images.py --urls urls.txt --out /path/article-images/png

Why normalization matters: Mintlify/mintcdn URLs with `auto=format` often return
JPEG bytes under a .png filename. Embedding those directly produces docx files
with broken image relationships. `sips -s format png` fixes the type, and
`-Z 1200` keeps the docx from ballooning.
"""
import argparse
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import urllib.parse
import urllib.request

PNG_SIG = b"\x89PNG\r\n\x1a\n"


def extract_urls(md_text):
    # Mintlify exports escape `&` as `\&` inside URLs; requesting the raw string
    # returns HTTP 400. Example URLs inside inline code / fenced blocks are not
    # real links and must be ignored.
    text = re.sub(r"```[\s\S]*?```", "", md_text)
    text = re.sub(r"`[^`]*`", "", text)
    urls = []
    for m in re.finditer(r"!\[[^\]]*\]\(\s*(https?://[^)\s]+)", text):
        urls.append(m.group(1))
    for m in re.finditer(r'<img[^>]+src=["\'](https?://[^"\']+)', text):
        urls.append(m.group(1))
    seen, out = set(), []
    for u in urls:
        u = u.rstrip("),").replace("\\&", "&").replace("\\_", "_")
        if "..." in u or u in seen:
            continue
        seen.add(u)
        out.append(u)
    return out


def png_size(path):
    with open(path, "rb") as f:
        head = f.read(24)
    if len(head) < 24 or head[:8] != PNG_SIG:
        return None
    return struct.unpack(">II", head[16:24])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--md", help="source markdown containing image links")
    ap.add_argument("--urls", help="plain-text file, one image URL per line")
    ap.add_argument("--out", required=True, help="output directory for real PNGs")
    ap.add_argument("--max-size", type=int, default=1200, help="longest edge, default 1200")
    args = ap.parse_args()

    if bool(args.md) == bool(args.urls):
        ap.error("provide exactly one of --md or --urls")

    if args.md:
        with open(args.md, encoding="utf-8") as f:
            urls = extract_urls(f.read())
    else:
        with open(args.urls, encoding="utf-8") as f:
            urls = [ln.strip() for ln in f if ln.strip() and ln.strip().startswith("http")]

    if not urls:
        print("NO_IMAGE_URLS: source contains no image links. Tell the user honestly;")
        print("either create local schematic images labelled 'not a product screenshot',")
        print("or deliver without images. Do NOT claim link replacement happened.")
        return 0

    if not shutil.which("sips"):
        print("ERROR: sips not found (macOS required for built-in conversion)", file=sys.stderr)
        return 2

    os.makedirs(args.out, exist_ok=True)
    manifest = []
    with tempfile.TemporaryDirectory() as tmp:
        for i, url in enumerate(urls, 1):
            base = os.path.basename(urllib.parse.urlsplit(url).path) or f"image{i}.png"
            if not base.lower().endswith((".png", ".jpg", ".jpeg", ".webp", ".gif")):
                base += ".png"
            base = re.sub(r"[^A-Za-z0-9._-]", "_", base)
            base = re.sub(r"\.(jpe?g|webp|gif)$", ".png", base, flags=re.I)
            out_name = f"{i:02d}-{base}"
            out_path = os.path.join(args.out, out_name)
            raw_path = os.path.join(tmp, f"raw{i}")
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
                data = urllib.request.urlopen(req, timeout=60).read()
                with open(raw_path, "wb") as f:
                    f.write(data)
                r = subprocess.run(["sips", "-s", "format", "png", raw_path, "--out", out_path],
                                   capture_output=True, text=True)
                if r.returncode != 0:
                    print(f"{i:02d} FAILED sips convert: {r.stderr.strip()[:120]}")
                    continue
                subprocess.run(["sips", "-Z", str(args.max_size), out_path, "--out", out_path],
                               capture_output=True, text=True)
                size = png_size(out_path)
                if not size:
                    print(f"{i:02d} FAILED not a real PNG: {out_name}")
                    continue
                print(f"{i:02d}  {out_name}  {size[0]}x{size[1]}  {os.path.getsize(out_path)} bytes")
                manifest.append({"index": i, "url": url, "file": out_name,
                                 "width": size[0], "height": size[1]})
            except Exception as e:
                print(f"{i:02d} FAILED {e}")

    with open(os.path.join(args.out, "manifest.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)

    print(f"\n{len(manifest)}/{len(urls)} images ready in {args.out}")
    print("Next: spot-check 1-2 images with ViewImage to confirm they are real screenshots.")
    return 0 if len(manifest) == len(urls) else 1


if __name__ == "__main__":
    sys.exit(main())
