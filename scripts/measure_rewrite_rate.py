#!/usr/bin/env python3
"""Measure sentence-level rewrite rate between a source .md and the new draft.

Usage:
  python3 measure_rewrite_rate.py --old source.md --new final_draft.md --target 40

Definition: split both texts on Chinese sentence-final punctuation, then take
the complement of (new sentences identical to any old sentence) / (new sentences).
Appendix content is excluded because it is newly added, not rewritten. Reporting
a script-measured number matters here: eyeballed percentages are unreliable and
the user explicitly requires a measured figure.
"""
import argparse
import difflib
import re
import sys


def clean(text):
    rows = []
    for line in text.splitlines():
        s = line.strip()
        if not s:
            continue
        s = re.sub(r"^>\s*", "", s)
        s = re.sub(r"^#{1,6}\s*", "", s)
        s = re.sub(r"!\[.*?\]\(.*?\)", "", s)
        s = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", s)
        s = re.sub(r"^\s*[-*+]\s+", "", s)
        s = re.sub(r"^\s*\d+\.\s+", "", s)
        s = re.sub(r"［配图\d+[：:].*?］", "", s)
        s = s.replace("**", "").replace("`", "").strip()
        if s:
            rows.append(s)
    return rows


def sentences(rows):
    out = []
    for row in rows:
        for part in re.split(r"(?<=[。！？；])", row):
            part = part.strip()
            if len(part) >= 2:
                out.append(part)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--old", required=True, help="original source markdown")
    ap.add_argument("--new", required=True, help="rewritten draft markdown")
    ap.add_argument("--target", type=float, default=40, help="required rewrite rate, percent")
    ap.add_argument("--appendix-marker", default="## 附录",
                    help="line prefix where the newly-added appendix starts")
    args = ap.parse_args()

    with open(args.old, encoding="utf-8") as f:
        old_text = f.read()
    with open(args.new, encoding="utf-8") as f:
        new_text = f.read()

    if args.appendix_marker in new_text:
        new_text = new_text.split(args.appendix_marker)[0]

    old_rows, new_rows = clean(old_text), clean(new_text)
    old_s, new_s = sentences(old_rows), sentences(new_rows)
    if not new_s:
        print("ERROR: no sentences found in the new draft", file=sys.stderr)
        return 2

    old_set = set(old_s)
    identical = [s for s in new_s if s in old_set]
    rate = (1 - len(identical) / len(new_s)) * 100
    same_p = [p for p in new_rows if p in set(old_rows)]
    p_rate = (1 - len(same_p) / len(new_rows)) * 100
    flat = lambda t: re.sub(r"\s+", "", t)
    sim = difflib.SequenceMatcher(None, flat("".join(old_rows)), flat("".join(new_rows))).ratio() * 100

    print("=== 改动率（正文口径，附录不计入）===")
    print(f"原文 {len(old_s)} 句 / 改后 {len(new_s)} 句 / 完全相同 {len(identical)} 句")
    print(f"句子级重写比例: {rate:.1f}%   → 要求 ≥{args.target:g}%: {'达标' if rate >= args.target else '未达标'}")
    print(f"段落级重写比例: {p_rate:.1f}%  (相同段落 {len(same_p)}/{len(new_rows)})")
    print(f"全文字符相似度: {sim:.1f}%")
    if identical:
        print("\n仍需改写的雷同句:")
        for s in identical:
            print("  -", s)
    else:
        print("\n零句雷同。")
    return 0 if rate >= args.target else 1


if __name__ == "__main__":
    sys.exit(main())
