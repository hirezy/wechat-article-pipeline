#!/usr/bin/env python3
"""Verify a produced .docx: embedded images, ordering, captions, external links, body.

Usage:
  python3 verify_docx.py --docx out.docx --expected-images 10
  python3 verify_docx.py --docx out.docx --expected-images 10 --facts facts.txt

Exit code 0 means every check passed; 1 means at least one failed.
"""
import argparse
import sys
import zipfile
import xml.etree.ElementTree as ET

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--docx", required=True)
    ap.add_argument("--expected-images", type=int, required=True)
    ap.add_argument("--facts", help="optional file, one required fact per line")
    args = ap.parse_args()

    checks = []

    def record(name, ok, detail):
        checks.append((name, bool(ok), detail))

    try:
        z = zipfile.ZipFile(args.docx)
        xml = z.read("word/document.xml").decode("utf-8")
        rels_xml = z.read("word/_rels/document.xml.rels").decode("utf-8")
    except Exception as e:
        print(f"ERROR: cannot open docx: {e}", file=sys.stderr)
        return 2

    rels_root = ET.fromstring(rels_xml)
    media_map, external = {}, []
    for rel in rels_root:
        rid, target = rel.get("Id"), rel.get("Target")
        mode = rel.get("TargetMode")
        if not target:
            continue
        if target.startswith("media/"):
            media_map[rid] = target
        if target.startswith("http") or mode == "External":
            external.append(target)

    media = [n for n in z.namelist() if n.startswith("word/media/")
             and n.lower().endswith((".png", ".jpg", ".jpeg", ".gif", ".webp"))]
    drawings = xml.count("<w:drawing")
    blips = xml.count("<a:blip")

    record("word/media 图片数", len(media) == args.expected_images,
           f"{len(media)} 张 / 预期 {args.expected_images} 张")
    record("drawing 数", drawings == args.expected_images,
           f"{drawings} / 预期 {args.expected_images}")
    record("blip 数", blips == args.expected_images,
           f"{blips} / 预期 {args.expected_images}")
    record("外链图片关系", len(external) == 0,
           f"{len(external)} 个" + (f": {external[:3]}" if external else ""))

    root = ET.fromstring(xml)
    paras = list(root.iter(W + "p"))
    full = "".join(t.text or "" for t in root.iter(W + "t"))
    seq = []
    for i, para in enumerate(paras):
        for blip in para.iter(A + "blip"):
            cap = ""
            for nxt in paras[i + 1:i + 3]:
                c = "".join(t.text or "" for t in nxt.iter(W + "t"))
                if c.startswith("图 "):
                    cap = c[:60]
                    break
            seq.append((media_map.get(blip.get(R + "embed"), "?"), cap))

    record("图片引用均有 media 关系", all(f != "?" for f, _ in seq),
           f"{sum(1 for f, _ in seq if f != '?')}/{len(seq)}")
    record("每张图都有图注", all(c for _, c in seq),
           f"{sum(1 for _, c in seq if c)}/{len(seq)}")
    record("正文非空", len(full) > 500, f"{len(full)} 字符")

    if args.facts:
        with open(args.facts, encoding="utf-8") as f:
            facts = [ln.strip() for ln in f if ln.strip() and not ln.startswith("#")]
        missing = [k for k in facts if k not in full]
        record("关键事实清单", not missing,
               f"{len(facts) - len(missing)}/{len(facts)} 命中" + (f"  缺失: {missing}" if missing else ""))

    print("=== docx 验证 ===")
    for name, ok, detail in checks:
        print(f"  {'PASS' if ok else 'FAIL'}  {name}: {detail}")
    print("\n=== 图片顺序与图注 ===")
    for i, (f, c) in enumerate(seq, 1):
        print(f"  {i:2d}  {f}  {c}")
    print(f"\n开头: {full[:80]}")
    print(f"结尾: {full[-80:]}")
    failed = [n for n, ok, _ in checks if not ok]
    print(f"\n{'ALL CHECKS PASSED' if not failed else 'FAILED: ' + ', '.join(failed)}")
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
