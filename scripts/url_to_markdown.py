#!/usr/bin/env python3
"""Fetch a web article by URL and turn it into a clean Markdown source draft.

This is the INPUT ADAPTER for the wechat-article-pipeline pipeline. It gives the
existing pipeline a second entry point next to a local .md file:

    URL --[this script]--> source.md --[prepare_images.py]--> local PNGs
        --[human rewrite]--> final_draft.md --[build_article_html.py]--> HTML/md/txt
        --[convert_doc.py]--> docx

Design goals:
  * No third-party dependency: stdlib html.parser + urllib (requests if present).
  * Real articles, not just static HTML: strips nav/header/footer/comments/ads,
    follows lazy-loaded images (data-src/data-original/srcset), resolves
    protocol-relative (//host/x.png) and relative URLs against the page URL.
  * Keeps the source faithful: headings, paragraphs, in-text links, lists,
    quotes and code are preserved so the rewrite step has real facts to keep.
  * Honest about failure: if no article body can be located it reports that
    clearly instead of dumping the whole page chrome into the draft.

Usage:
  python3 url_to_markdown.py --url "https://example.com/post" --out source.md
  python3 url_to_markdown.py --url "https://mp.weixin.qq.com/s/xxxx" --out source.md --manifest meta.json
  python3 url_to_markdown.py --urls-file links.txt --out-dir stage0
  python3 url_to_markdown.py --url "https://x.com/a" --out source.md --title "覆盖标题" --no-images

Exit codes: 0 ok, 2 usage/IO error, 3 no article body found, 4 HTTP fetch failed.
"""
import argparse
import datetime as _dt
import html as _html
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser

UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")

# Tags whose text is never article content.
SKIP_TAGS = {"script", "style", "noscript", "svg", "iframe", "form", "button",
             "nav", "header", "footer", "aside", "template"}
# Whitespace-only inline tags that still carry layout meaning.
BLOCK_TAGS = {"p", "div", "section", "article", "main", "ul", "ol", "li",
              "blockquote", "pre", "h1", "h2", "h3", "h4", "h5", "h6",
              "table", "tr", "br", "hr", "figure", "figcaption"}

POS_HINT = re.compile(r"content|article|post|entry|detail|rich|text|main|body|markdown|js_content", re.I)
NEG_HINT = re.compile(r"comment|sidebar|footer|header|nav|related|recommend|similar|advert|banner|share|toolbar|breadcrumb|copyright|disclaimer", re.I)
TRACK_RX = re.compile(r"(1x1|pixel|tracking|placeholder|blank\.gif|loading|default_avatar|spacer)", re.I)


class Node:
    __slots__ = ("tag", "attrs", "children", "parent")

    def __init__(self, tag, attrs=None, parent=None):
        self.tag = tag
        self.attrs = dict(attrs or [])
        self.children = []
        self.parent = parent

    def attr(self, *names):
        for n in names:
            if n in self.attrs:
                return self.attrs[n]
        return ""


class TreeBuilder(HTMLParser):
    """Build a small element tree, dropping non-content tags entirely."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = Node("root")
        self.cur = self.root
        self.meta = {}
        self.skip_depth = 0

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in ("meta", "link"):
            key = a.get("property") or a.get("name") or ""
            val = a.get("content") or ""
            if key and val:
                self.meta.setdefault(key.lower(), val.strip())
            return
        if tag in SKIP_TAGS:
            self.skip_depth += 1
            return
        if self.skip_depth:
            return
        node = Node(tag, a, self.cur)
        self.cur.children.append(node)
        # Void elements never get a matching end tag.
        if tag not in ("br", "hr", "img", "input", "source", "meta", "link", "wbr", "col"):
            self.cur = node

    def handle_startendtag(self, tag, attrs):
        if tag in ("meta", "link"):
            self.handle_starttag(tag, attrs)
            return
        if tag in SKIP_TAGS or self.skip_depth:
            return
        self.cur.children.append(Node(tag, attrs, self.cur))

    def handle_endtag(self, tag):
        if tag in SKIP_TAGS:
            if self.skip_depth:
                self.skip_depth -= 1
            return
        if self.skip_depth:
            return
        n = self.cur
        while n is not self.root and n.tag != tag:
            n = n.parent
        if n is not self.root:
            self.cur = n.parent

    def handle_data(self, data):
        if self.skip_depth:
            return
        if data.strip():
            self.cur.children.append(data)


def text_of(node, limit=None):
    parts = []

    def walk(n):
        if isinstance(n, str):
            parts.append(n)
            return
        for c in n.children:
            walk(c)

    walk(node)
    text = re.sub(r"\s+", " ", "".join(parts)).strip()
    return text[:limit] if limit else text


def score_node(node):
    """Heuristic score for how likely a node is the article body."""
    hint = (node.attr("id", "class") or "")
    score = {"article": 10, "main": 8, "section": 3, "div": 0, "body": 0}.get(node.tag, 0)
    if POS_HINT.search(hint):
        score += 6
    if NEG_HINT.search(hint):
        score -= 12
    # Reward density of real paragraphs and text length.
    stack, pcount, textlen, imgs = list(node.children), 0, 0, 0
    while stack:
        c = stack.pop()
        if isinstance(c, str):
            textlen += len(c.strip())
        else:
            if c.tag == "p":
                pcount += 1
            if c.tag == "img":
                imgs += 1
            stack.extend(c.children)
    if textlen < 80:
        score -= 10
    score += min(pcount, 40) * 0.7
    score += min(textlen, 6000) / 300.0
    score += min(imgs, 20) * 0.2
    return score


def find_body(tree):
    best, best_score = None, -1e9
    stack = [tree.root]
    while stack:
        n = stack.pop()
        if not isinstance(n, Node):
            continue
        if n.tag in ("p", "img", "li", "h1", "h2", "h3", "br", "hr"):
            continue
        s = score_node(n)
        if s > best_score:
            best, best_score = n, s
        stack.extend(c for c in n.children if isinstance(c, Node))
    return best, best_score


def clean_text(s):
    s = s.replace("\u00a0", " ").replace("\u3000", " ").replace("\u200b", "")
    return re.sub(r"[ \t\r\n]+", " ", s).strip()


def image_url(node, base):
    cand = (node.attr("data-src", "data-original", "data-lazy-src", "data-url") or
            node.attr("src") or "")
    if not cand:
        ss = node.attr("srcset", "data-srcset") or ""
        parts = [p.strip().split()[0] for p in ss.split(",") if p.strip()]
        cand = parts[-1] if parts else ""
    cand = _html.unescape(cand.strip())
    if not cand or cand.startswith("data:") or TRACK_RX.search(cand):
        return ""
    if cand.startswith("//"):
        cand = "https:" + cand
    return urllib.parse.urljoin(base, cand)


def fmt_url(url, base):
    url = _html.unescape((url or "").strip())
    if not url or url.startswith("javascript:") or url.startswith("#"):
        return ""
    if url.startswith("//"):
        url = "https:" + url
    return urllib.parse.urljoin(base, url)


def render(node, base, keep_links=True, keep_images=True, depth=0):
    """Serialize a node tree into Markdown lines."""
    out = []

    def emit(s):
        if s:
            out.append(s)

    if isinstance(node, str):
        return [clean_text(node)]

    tag = node.tag
    # Drop ad / comment / related / share blocks even when nested inside the
    # article container (common on WeChat and blog templates).
    if tag not in ("root", "body", "article", "main") and NEG_HINT.search(node.attr("id", "class") or ""):
        return []
    inner = []
    for c in node.children:
        if isinstance(c, Node) and c.tag == "br":
            inner.append("\n")
        else:
            inner.extend(render(c, base, keep_links, keep_images, depth + 1))
    text = "".join(inner).strip()
    text = re.sub(r"[ ]*\n[ ]*", "\n", text)
    text = re.sub(r"[ \t]{2,}", " ", text)

    if tag in SKIP_TAGS or tag in ("figure",):
        return inner if tag == "figure" else []
    if tag == "img":
        if not keep_images:
            return []
        url = image_url(node, base)
        if not url:
            return []
        alt = clean_text(node.attr("alt", "title"))
        return [f"![{alt}]({url})", ""]
    if re.fullmatch(r"h[1-6]", tag):
        lvl = min(int(tag[1]) + 1, 6)  # page h1 becomes article h2 under the title
        return ["", "#" * lvl + " " + text.replace("\n", " "), ""]
    if tag == "p":
        return [text.replace("\n", "  \n"), ""]
    if tag == "li":
        parent = node.parent
        ordered = parent is not None and parent.tag == "ol"
        prefix = "1. " if ordered else "- "
        lines = text.split("\n")
        return [prefix + lines[0].strip()] + ["  " + ln.strip() for ln in lines[1:] if ln.strip()]
    if tag in ("ul", "ol"):
        return inner + [""]
    if tag == "blockquote":
        return ["> " + ln for ln in text.split("\n") if ln.strip()] + [""]
    if tag == "pre":
        code = text.strip("\n")
        return ["", "```", code, "```", ""]
    if tag == "code":
        return ["`" + text.replace("`", "'") + "`"]
    if tag in ("strong", "b"):
        return ["**" + text + "**"] if text else []
    if tag in ("em", "i"):
        return ["*" + text + "*"] if text else []
    if tag == "a":
        href = fmt_url(node.attr("href"), base)
        if keep_links and href and text and not text.startswith("!"):
            return [f"[{text}]({href})"]
        return [text]
    if tag in ("div", "section", "article", "main", "body", "root", "td", "th"):
        return inner + [""]
    if tag == "tr":
        cells = [c for c in inner if c.strip()]
        return ["| " + " | ".join(x.strip() for x in cells) + " |"]
    if tag == "table":
        return inner + [""]
    if tag in BLOCK_TAGS:
        return inner + ([""] if tag != "br" else [])
    return inner


def assemble_md(title, blocks):
    # Page templates often repeat the title as the body's first <h1>. Drop that
    # duplicate heading so the source draft does not open with the title twice.
    core = re.sub(r"[\s:：|｜\-—_（）()]", "", title).lower()
    cleaned = []
    seen_content = False
    for b in blocks:
        h = re.match(r"^#{2,6}\s+(.+)$", b.strip())
        if h and not seen_content and core:
            hc = re.sub(r"[\s:：|｜\-—_（）()]", "", h.group(1)).lower()
            if hc and (hc in core or core in hc):
                continue
        if b.strip():
            seen_content = True
        cleaned.append(b)
    blocks = cleaned
    lines = [f"# {title}", ""]
    raw = "\n".join(blocks)
    raw = re.sub(r"\n{3,}", "\n\n", raw)
    for ln in raw.split("\n"):
        lines.append(ln.rstrip())
    md = "\n".join(lines)
    md = re.sub(r"\n{3,}", "\n\n", md).strip() + "\n"
    return md


def fetch(url, timeout, insecure=False):
    import ssl
    headers = {"User-Agent": UA, "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
               "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"}
    p = urllib.parse.urlsplit(url)
    if p.scheme in ("http", "https"):
        headers["Referer"] = f"{p.scheme}://{p.netloc}/"
    req = urllib.request.Request(url, headers=headers)
    ctx = None
    if insecure:
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as r:
            raw = r.read()
            ctype = r.headers.get("Content-Type", "")
            final = r.geturl()
    except urllib.error.URLError as e:
        # Corporate / sandbox MITM proxies present a cert that is not in the
        # system trust store. Retry once with verification relaxed, and tell
        # the user via stderr so it is never silent.
        if not insecure and "CERTIFICATE_VERIFY_FAILED" in str(e):
            print("NOTE: TLS certificate not trusted (proxy?). Retrying with verification relaxed.", file=sys.stderr)
            return fetch(url, timeout, insecure=True)
        raise
    m = re.search(r"charset=([\w-]+)", ctype, re.I)
    enc = m.group(1) if m else None
    if enc:
        try:
            return raw.decode(enc, errors="replace"), final
        except LookupError:
            pass
    text = raw.decode("utf-8", errors="replace")
    if "\ufffd" in text[:5000]:
        for fallback in ("gb18030", "gbk", "big5"):
            try:
                return raw.decode(fallback), final
            except UnicodeDecodeError:
                continue
    return text, final


def convert(url, timeout, title_override=None, keep_links=True, keep_images=True, min_chars=120):
    page, final_url = fetch(url, timeout)
    builder = TreeBuilder()
    builder.feed(page)
    meta = builder.meta
    title = clean_text(title_override or meta.get("og:title") or meta.get("twitter:title") or "")
    if not title:
        for n in _walk_nodes(builder.root):
            if n.tag == "h1":
                title = clean_text(text_of(n, 120))
                if title:
                    break
    if not title:
        m = re.search(r"<title[^>]*>(.*?)</title>", page, re.I | re.S)
        title = clean_text(_html.unescape(m.group(1))) if m else "网页文章"
    title = re.sub(r"\s*[|｜–—-]\s*[^-|｜]{2,20}$", "", title).strip()[:80] or "网页文章"

    body, score = find_body(builder)
    if body is None:
        raise ValueError("NO_BODY")
    blocks = render(body, final_url, keep_links, keep_images)
    md = assemble_md(title, blocks)
    body_text = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", md)
    body_text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", body_text)
    chars = len(re.sub(r"[#\s*_`>|]", "", body_text))
    if chars < min_chars:
        raise ValueError(f"TOO_SHORT:{chars}")

    images = re.findall(r"!\[[^\]]*\]\(([^)]+)\)", md)
    links = re.findall(r"(?<!!)\[[^\]]+\]\(([^)]+)\)", md)
    info = {
        "source_url": url,
        "final_url": final_url,
        "title": title,
        "author": clean_text(meta.get("author") or meta.get("article:author") or ""),
        "published": clean_text(meta.get("article:published_time") or meta.get("date") or ""),
        "description": clean_text(meta.get("og:description") or meta.get("description") or "")[:300],
        "fetched_at": _dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "body_chars": chars,
        "image_count": len(images),
        "link_count": len(links),
        "body_score": round(score, 2),
        "images": images,
    }
    return md, info


def _walk_nodes(root):
    stack = [root]
    while stack:
        n = stack.pop()
        if isinstance(n, Node):
            yield n
            stack.extend(c for c in n.children if isinstance(c, Node))


def main():
    ap = argparse.ArgumentParser(description="Fetch a web article URL -> clean Markdown source draft")
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--url", help="single article URL")
    src.add_argument("--urls-file", help="text file with one URL per line")
    ap.add_argument("--out", help="output .md path (single URL)")
    ap.add_argument("--out-dir", help="output directory (urls-file mode)")
    ap.add_argument("--manifest", help="write metadata JSON (single URL)")
    ap.add_argument("--title", help="override article title")
    ap.add_argument("--timeout", type=int, default=30)
    ap.add_argument("--min-chars", type=int, default=120)
    ap.add_argument("--no-links", action="store_true", help="strip in-text links")
    ap.add_argument("--no-images", action="store_true", help="strip images")
    args = ap.parse_args()

    if args.url:
        if not args.out:
            ap.error("--url requires --out")
        try:
            md, info = convert(args.url, args.timeout, args.title,
                               not args.no_links, not args.no_images, args.min_chars)
        except ValueError as e:
            code = str(e).split(":")[0]
            print(f"FETCH/CONVERT FAILED [{code}] for {args.url}: {e}", file=sys.stderr)
            print("Try --min-chars 60, or check that the URL points to an article (not a login/paywall).", file=sys.stderr)
            return 3 if code in ("NO_BODY", "TOO_SHORT") else 4
        except Exception as e:
            print(f"FETCH FAILED: {e}", file=sys.stderr)
            return 4
        os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(md)
        mf = args.manifest or os.path.join(os.path.dirname(os.path.abspath(args.out)), "source-meta.json")
        with open(mf, "w", encoding="utf-8") as f:
            json.dump(info, f, ensure_ascii=False, indent=2)
        print(f"TITLE: {info['title']}")
        print(f"BODY: {info['body_chars']} chars  IMAGES: {info['image_count']}  LINKS: {info['link_count']}")
        print(f"MD:    {args.out}")
        print(f"META:  {mf}")
        return 0

    if not args.out_dir:
        ap.error("--urls-file requires --out-dir")
    os.makedirs(args.out_dir, exist_ok=True)
    with open(args.urls_file, encoding="utf-8") as f:
        urls = [ln.strip() for ln in f if ln.strip() and not ln.lstrip().startswith("#")]
    results, failed = [], []
    for i, url in enumerate(urls, 1):
        try:
            md, info = convert(url, args.timeout, None,
                               not args.no_links, not args.no_images, args.min_chars)
            name = re.sub(r"[^A-Za-z0-9\u4e00-\u9fff_-]", "_", info["title"])[:40] or f"article{i}"
            out = os.path.join(args.out_dir, f"{i:02d}-{name}.md")
            with open(out, "w", encoding="utf-8") as f:
                f.write(md)
            results.append({"url": url, "file": out, **info})
            print(f"[{i:02d}] OK  {info['body_chars']} chars / {info['image_count']} imgs  {info['title'][:40]}")
        except Exception as e:
            failed.append({"url": url, "error": str(e)})
            print(f"[{i:02d}] FAIL {url}  {e}")
    idx = os.path.join(args.out_dir, "sources-index.json")
    with open(idx, "w", encoding="utf-8") as f:
        json.dump({"ok": results, "failed": failed}, f, ensure_ascii=False, indent=2)
    print(f"\n{len(results)}/{len(urls)} fetched. Index: {idx}")
    return 0 if results else 1


if __name__ == "__main__":
    sys.exit(main())
