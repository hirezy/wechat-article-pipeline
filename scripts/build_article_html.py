#!/usr/bin/env python3
"""Build the deliverable article formats from final_draft.md.

Outputs (all written into --out):
  * formatted.html                WeChat-ready inline-style HTML, images as base64
                                  data URIs. ALSO the source for the .docx converter.
  * 公众号文章-成品.md              clean, portable Markdown article. Images use
                                  LOCAL relative paths under images/ (never URLs).
  * 公众号正文-纯文本版.txt          zero-markup plain text, paste anywhere.
  * images/                       local PNGs referenced by the Markdown version.

Why base64 in HTML: the html-to-doc converter silently ignores relative-path
<img src="images/x.png"> tags, so a docx built that way contains zero media.
Data URIs are the only verified way to get word/media/imageN.png into the result.
The Markdown version is the opposite: it must use relative local paths so the
file stays readable, editable and portable together with its images/ folder.

Usage:
  python3 build_article_html.py --draft stage1/final_draft.md --images article-images/png --out stage2
  python3 build_article_html.py --draft ... --images ... --out ... --formats html,md
  python3 build_article_html.py --draft ... --images ... --out ... --formats html,md,txt --md-name 文章.md

--formats is a comma-separated subset of html,md,txt (default: all three).
When the user asks for "only Word", still pass --formats html (HTML is the
docx conversion source) but do not present the HTML as a deliverable.

Hot traffic tags: every deliverable (HTML / Markdown / txt, and therefore the
Word docx converted from HTML) gets an identical "#标签 #标签" line at the very
bottom. Tags come from --tags, or from a "热点流量标签" line in the appendix,
or are derived from the title/h2 headings as a last resort.
"""
import argparse
import base64
import os
import re
import shutil
import sys

S_TITLE = "font-size:26px;font-weight:700;line-height:1.5;text-align:center;margin:0 0 10px 0;"
S_H2 = "font-size:19px;font-weight:700;line-height:1.7;margin:30px 0 14px 0;padding-left:11px;border-left:4px solid #2563eb;"
S_P = "font-size:17px;line-height:2.0;text-align:justify;margin:0 0 16px 0;color:#1f2430;"
S_CAP = "font-size:14px;line-height:1.7;text-align:center;color:#6b7280;margin:8px 0 22px 0;"
S_FIG = "margin:20px 0 8px 0;text-align:center;"
S_APP_H = "font-size:16px;font-weight:700;color:#475569;margin:26px 0 10px 0;"
S_APP_P = "font-size:15px;line-height:1.9;color:#334155;margin:0 0 10px 0;"
S_TAGS = ("margin:30px 0 6px 0;padding:14px 16px;background:#f3f6ff;"
          "border-left:4px solid #2563eb;font-size:14px;line-height:1.9;color:#2563eb;")

IMG_MARK = re.compile(r"^［配图(\d+)[：:](.+?)］$")
VALID_FORMATS = ("html", "md", "txt")
TAG_LINE = re.compile(r"^\s*(?:[-*]\s*)?(?:\*{0,2})(?:热点流量标签|流量标签|热点标签|标签)(?:\*{0,2})\s*[：:]\s*(.+?)\s*$")


def parse(text):
    blocks = []
    for line in text.splitlines():
        s = line.strip()
        if not s or s == "---":
            continue
        if s.startswith("# "):
            blocks.append(("h1", s[2:]))
        elif s.startswith("## "):
            blocks.append(("h2", s[3:]))
        elif (m := IMG_MARK.match(s)):
            blocks.append(("img", m.group(1), m.group(2)))
        else:
            blocks.append(("p", s))
    return blocks


def strip_md(t):
    return t.replace("**", "")


def normalize_tags(raw):
    """Accept '标签A、标签B #标签C' / comma or space separated; return ['#A','#B']."""
    if not raw:
        return []
    parts = re.split(r"[,，、;；\s]+", str(raw).replace("#", " "))
    tags = []
    for p in parts:
        p = p.strip().strip("*`\"'（）()【】")
        if not p or p in ("标签", "热点标签"):
            continue
        p = p.lstrip("#")[:16]
        if p and p not in tags:
            tags.append(p)
    return ["#" + t for t in tags[:10]]


def extract_tags(text, appendix_text, B):
    """Priority: explicit --tags > appendix '热点流量标签' line > title/h2 fallback."""
    for ln in appendix_text.splitlines():
        m = TAG_LINE.match(ln)
        if m:
            tags = normalize_tags(m.group(1))
            if tags:
                return tags, "附录发布配置"
    for b in B:
        if b[0] in ("h1", "h2"):
            m = TAG_LINE.match(b[1])
            if m:
                tags = normalize_tags(m.group(1))
                if tags:
                    return tags, "正文标题行"
    # Fallback: pull meaningful keywords out of the title and h2 headings.
    heads = [b[1] for b in B if b[0] in ("h1", "h2")]
    candidates = []
    for h in heads:
        h = re.sub(r"^[一二三四五六七八九十]+、", "", strip_md(h))
        h = re.sub(r"[（(].*?[）)]", "", h)
        for seg in re.split(r"[：:，,、\s｜|]", h):
            seg = seg.strip()
            if 2 <= len(seg) <= 12 and not re.search(r"[\d.%$]", seg):
                if seg not in candidates:
                    candidates.append(seg)
    return normalize_tags("、".join(candidates[:5])), "标题自动提取"


def inline(t):
    # Escape first, then inject our own tags. Without this, literal angle-bracket
    # text in the draft (e.g. Windows paths like <drive>\Comfy-Desktop\) is parsed
    # as an HTML tag and silently disappears from the generated docx.
    t = t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    t = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", t)
    t = re.sub(r'(?<!["=])(https?://[^\s<&]+)', r'<span style="color:#2563eb;">\1</span>', t)
    return t


def tag_line_text(tags):
    # Plain hashtag line only — no "热点标签：" prefix. e.g. "#A #B #C"
    return " ".join(tags)


def build_plain_text(B, A, tags):
    plain = []
    for b in B:
        if b[0] in ("h1", "h2"):
            if TAG_LINE.match(b[1]):
                continue
            plain.append(strip_md(b[1]).lstrip("#").strip())
        elif b[0] == "img":
            plain.append("图 " + b[1] + "，" + strip_md(b[2]))
        else:
            if TAG_LINE.match(b[1]):
                continue
            plain.append(strip_md(b[1]).lstrip("#").strip())
    if A:
        plain += ["", "附录 发布配置"]
        for b in A:
            if b[0] == "h2" and "附录" in b[1]:
                continue
            if TAG_LINE.match(b[1]):
                continue
            t = strip_md(b[1])
            t = re.sub(r"^\d+\.\s*★+\s*",
                       lambda m: "候选" + "一二三四五六七八九十"[int(m.group(0).split(".")[0]) - 1]
                                 + "（推荐指数 " + str(m.group(0).count("★")) + " 星） ", t)
            t = t.replace("★", "").strip()
            t = re.sub(r"^-\s+", "", t)
            if t:
                plain.append(t)
    plain.append(tag_line_text(tags))
    return "\n\n".join(plain) + "\n"


def build_html(B, A, imgs, enc, tags):
    out = []
    in_app = False
    used = set()
    for b in B + A:
        if b[0] == "h1":
            out.append(f'<p style="{S_TITLE}">{inline(b[1])}</p>')
        elif b[0] == "h2":
            if "附录" in b[1]:
                in_app = True
            if TAG_LINE.match(b[1]):
                continue
            out.append(f'<p style="{S_APP_H if in_app else S_H2}">{inline(b[1])}</p>')
        elif b[0] == "img":
            idx = int(b[1]) - 1
            if 0 <= idx < len(imgs):
                n = imgs[idx]
                used.add(n)
                out.append(f'<div style="{S_FIG}"><img src="{enc[n]}" style="width:100%;max-width:620px;height:auto;" /></div>')
                out.append(f'<p style="{S_CAP}">图 {b[1]}｜{inline(b[2])}</p>')
            else:
                print(f"WARNING: 配图{b[1]} 没有对应图片文件（共 {len(imgs)} 张）")
        else:
            if TAG_LINE.match(b[1]):
                continue
            out.append(f'<p style="{S_APP_P if in_app else S_P}">{inline(b[1])}</p>')

    out.append(f'<p style="{S_TAGS}">{inline(tag_line_text(tags))}</p>')

    return ('<!DOCTYPE html><html><head><meta charset="utf-8"></head>'
            '<body style="font-family:\'PingFang SC\',\'Microsoft YaHei\',sans-serif;'
            'max-width:720px;margin:0 auto;padding:24px 20px;background:#ffffff;">'
            + "".join(out) + "</body></html>"), used


def build_markdown(md_text, imgs, tags, body_text):
    """Line-level transform of the source draft: swap image placeholders for
    local relative-path images, drop the internal '(不进入正文)' appendix label.
    Everything else (headings, bold, lists, links) stays faithful to the draft,
    so editing the draft once and re-running keeps every format in sync."""
    out = []
    unresolved = []
    marker = "## 附录"
    cut = md_text.find(marker)
    article_part = md_text[:cut] if cut >= 0 else md_text
    appendix_part = md_text[cut:] if cut >= 0 else ""
    for ln in article_part.splitlines():
        m = IMG_MARK.match(ln.strip())
        if m:
            n, cap = int(m.group(1)), m.group(2)
            if 1 <= n <= len(imgs):
                out.append(f"![图 {n}｜{cap}](images/{imgs[n - 1]})")
                out.append("")
                out.append(f"*图 {n}｜{cap}*")
            else:
                unresolved.append(n)
                out.append(ln)
            continue
        if TAG_LINE.match(ln):
            continue
        out.append(ln)
    # Appendix follows, minus the internal annotation and the tag line (which
    # is re-added once, uniformly, at the very bottom).
    for ln in appendix_part.splitlines():
        if TAG_LINE.match(ln):
            continue
        if ln.startswith("## 附录") and "不进入正文" in ln:
            ln = re.sub(r"[（(]不进入正文[）)]", "", ln)
        out.append(ln)
    out.append("")
    out.append(tag_line_text(tags))
    return "\n".join(out).rstrip() + "\n", unresolved


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--draft", required=True)
    ap.add_argument("--images", required=True, help="directory of local PNGs, named 01-... 02-...")
    ap.add_argument("--out", required=True)
    ap.add_argument("--html-name", default="formatted.html")
    ap.add_argument("--txt-name", default="公众号正文-纯文本版.txt")
    ap.add_argument("--md-name", default="公众号文章-成品.md")
    ap.add_argument("--appendix-marker", default="## 附录")
    ap.add_argument("--tags", default="",
                    help="hot traffic tags, e.g. 'AI,公众号,效率工具'; overrides appendix tags")
    ap.add_argument("--formats", default="html,md,txt",
                    help="comma-separated subset of html,md,txt (default: all three)")
    ap.add_argument("--no-copy-images", action="store_true",
                    help="do not copy PNGs into <out>/images (breaks the Markdown version)")
    args = ap.parse_args()

    formats = [f.strip().lower() for f in args.formats.split(",") if f.strip()]
    bad = [f for f in formats if f not in VALID_FORMATS]
    if bad or not formats:
        print(f"ERROR: --formats 只能是 {','.join(VALID_FORMATS)} 的子集，收到: {args.formats}", file=sys.stderr)
        return 2

    with open(args.draft, encoding="utf-8") as f:
        md = f.read()

    marker_pos = md.find(args.appendix_marker)
    if marker_pos >= 0:
        body, appendix = md[:marker_pos], md[marker_pos:]
    else:
        body, appendix = md, ""
        print("NOTE: no appendix found; generating body only.")

    if not os.path.isdir(args.images):
        print(f"ERROR: image directory not found: {args.images}", file=sys.stderr)
        return 2
    imgs = sorted(f for f in os.listdir(args.images) if f.lower().endswith(".png"))
    enc = {}
    for n in imgs:
        with open(os.path.join(args.images, n), "rb") as f:
            enc[n] = "data:image/png;base64," + base64.b64encode(f.read()).decode()

    os.makedirs(args.out, exist_ok=True)
    B, A = parse(body), parse(appendix)
    n_marks = sum(1 for b in B if b[0] == "img")
    if args.tags.strip():
        tags, tags_src = normalize_tags(args.tags), "--tags 参数"
    else:
        tags, tags_src = extract_tags(md, appendix, B)
    if not tags:
        tags, tags_src = ["#公众号"], "兜底默认"
    written = []

    if "txt" in formats:
        txt = build_plain_text(B, A, tags)
        p = os.path.join(args.out, args.txt_name)
        with open(p, "w", encoding="utf-8") as f:
            f.write(txt)
        written.append(("txt", p, os.path.getsize(p)))

    if "html" in formats:
        html, used = build_html(B, A, imgs, enc, tags)
        p = os.path.join(args.out, args.html_name)
        with open(p, "w", encoding="utf-8") as f:
            f.write(html)
        written.append(("html", p, os.path.getsize(p)))

    if "md" in formats:
        article_md, unresolved = build_markdown(md, imgs, tags, body)
        p = os.path.join(args.out, args.md_name)
        with open(p, "w", encoding="utf-8") as f:
            f.write(article_md)
        written.append(("md", p, os.path.getsize(p)))
        img_out = os.path.join(args.out, "images")
        if not args.no_copy_images:
            os.makedirs(img_out, exist_ok=True)
            for n in imgs:
                src = os.path.join(args.images, n)
                dst = os.path.join(img_out, n)
                # --out 常是图片目录的父级，此时 src 与 dst 相同；跳过以免
                # 在部分 Python 版本上抛 SameFileError。
                if os.path.abspath(src) != os.path.abspath(dst):
                    shutil.copy2(src, dst)

    print("=== 产出文件 ===")
    for kind, p, size in written:
        print(f"  [{kind:4s}] {os.path.basename(p)}  ({size} bytes)")

    print("\n=== 一致性自检 ===")
    ok = True
    print(f"  热点流量标签（{tags_src}）: {' '.join(tags)}")
    tag_checks = []
    if "html" in formats:
        h = open(os.path.join(args.out, args.html_name), encoding="utf-8").read()
        tail = h.rsplit("</body>", 1)[0]
        tag_checks.append(("html", tag_line_text(tags) in tail))
    if "md" in formats:
        m = open(os.path.join(args.out, args.md_name), encoding="utf-8").read()
        tag_checks.append(("md", tag_line_text(tags) in m.rsplit("## 附录", 1)[-1]))
    if "txt" in formats:
        t = open(os.path.join(args.out, args.txt_name), encoding="utf-8").read()
        tag_checks.append(("txt", t.rstrip().endswith(tag_line_text(tags))))
    for kind, hit in tag_checks:
        print(f"  {kind} 文末标签: {'OK' if hit else 'MISS'}")
        ok &= hit
    if "md" in formats:
        p = os.path.join(args.out, args.md_name)
        text = open(p, encoding="utf-8").read()
        refs = re.findall(r"!\[[^\]]*\]\(images/([^)]+)\)", text)
        external = re.findall(r"!\[[^\]]*\]\((https?://[^)]+)\)", text)
        placeholders = re.findall(r"［配图\d+[：:]", text)
        exists = all(os.path.isfile(os.path.join(args.out, "images", r)) for r in refs)
        print(f"  成品 md 本地图片引用: {len(refs)} / 配图标记 {n_marks}")
        print(f"  外链图片: {len(external)}   残留占位符: {len(placeholders)}   引用文件均存在: {exists}")
        print(f"  images/ 目录文件数: {len([f for f in os.listdir(os.path.join(args.out,'images')) if f.endswith('.png')]) if os.path.isdir(os.path.join(args.out,'images')) else 0}")
        ok &= (len(refs) == n_marks and not external and not placeholders and exists)
        if unresolved:
            print(f"  WARNING: 配图编号无对应图片: {unresolved}")
            ok = False
    if "html" in formats:
        p = os.path.join(args.out, args.html_name)
        html = open(p, encoding="utf-8").read()
        n_b64 = html.count("data:image/png;base64")
        print(f"  HTML base64 内联图: {n_b64} / 配图标记 {n_marks}   图注: {len(re.findall(r'图 [0-9]+｜', html))}")
        print(f"  script / link / @font-face / position: {'<script' in html} / {'<link' in html} / {'@font-face' in html} / {'position:' in html}")
        print(f"  17px / 行高2.0 / 加粗: {'font-size:17px' in html} / {'line-height:2.0' in html} / {html.count('<strong>')}")
        ok &= (n_b64 == n_marks)
    if "txt" in formats:
        p = os.path.join(args.out, args.txt_name)
        txt = open(p, encoding="utf-8").read()
        # Strip the intentional hashtag line before checking for markdown residue:
        # a bottom line of '#A #B' is a WeChat hashtag, not a markdown heading.
        scanned = re.sub(r"^#\S+(?:\s+#\S+)*$", "", txt, flags=re.M)
        leftover = re.findall(r"\*\*|^#{1,6}\s|［配图|★|^---", scanned, re.M)
        print(f"  纯文本残留 markdown: {leftover[:5] or '无'}")
        ok &= not leftover

    print(f"\n{'SELF-CHECK PASSED' if ok else 'SELF-CHECK FAILED'}")
    print("提示: docx 由 --html 产出的 HTML 经 html-to-doc 转换，Word / HTML / Markdown 为三种最终格式。")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
