#!/usr/bin/env python3
"""Publish the finished article to a WeChat Official Account DRAFT box.

Flow (official API, verified 2026-12):
  1. AppID + AppSecret -> access_token (GET /cgi-bin/token, 2h validity, cached)
  2. Every inline image -> /cgi-bin/media/uploadimg -> mmbiz.qpic.cn URL
     (external URLs are filtered out by draft/add; base64 src is not accepted)
  3. Cover image -> /cgi-bin/material/add_material?type=image (PERMANENT media)
     -> thumb_media_id. Never use media/upload (temporary) -> error 40007.
  4. POST /cgi-bin/draft/add with ensure_ascii=False UTF-8 JSON.

Note: this only creates a DRAFT. It never mass-sends (freepublish), never
claims originality, and never ticks the AI-declaration checkbox. Those are
human decisions in the WeChat backend.

Usage:
  python3 publish_to_wechat.py --html stage2/formatted.html \
      --title "标题" --digest "摘要" [--cover stage2/images/01-xxx.png] \
      [--author "作者"] [--dry-run]

--dry-run validates inputs, resolves credentials and prints the payload
metadata without any network write. First run will prompt for credentials and
save them under <skill>/config/wechat.json (0600).
"""
import argparse
import base64
import json
import os
import re
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from wechat_config import ensure_config, mask  # noqa: E402

BASE = "https://api.weixin.qq.com/cgi-bin"
TOKEN_CACHE = os.path.join(tempfile.gettempdir(), "md2wechat_access_token.json")
UA = "Mozilla/5.0 (compatible; wechat-article-pipeline/1.3)"

ERR_HINTS = {
    40001: "AppSecret 无效或 access_token 过期：重新获取 token；必要时重置 AppSecret。",
    40013: "AppID 无效：检查是否复制完整（wx 开头，共 18 位）。",
    40125: "AppSecret 无效：到公众号后台重置后重新录入（wechat_config.py --init）。",
    40164: "IP 不在白名单：把当前出口 IP 加入公众号后台「基本配置 → IP 白名单」。"
           "多出口/代理时以报错里回显的 IP 为准。",
    40243: "AppSecret 已被冻结：到开发者平台解冻或重置。",
    48001: "接口未授权：该公众号类型不支持草稿接口（个人订阅号通常可用，未认证账号部分受限）。",
    40007: "media_id 无效：封面必须用永久素材接口 material/add_material 上传。",
    45003: "标题超长：draft/add 标题上限 32 字。",
    45004: "摘要超长：draft/add 摘要上限 120 字。",
    61004: "未配置 IP 白名单：同 40164 处理。",
}


def api_get(url, timeout=30):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def api_post(url, payload, timeout=60):
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=body, headers={
        "Content-Type": "application/json; charset=utf-8", "User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        # draft/get style responses can be text/plain without charset; decode UTF-8 ourselves.
        return json.loads(r.read().decode("utf-8", "replace"))


def check_err(data, action):
    if not isinstance(data, dict):
        raise RuntimeError(f"{action}: 接口返回非 JSON: {str(data)[:200]}")
    code = data.get("errcode", 0)
    if code and code != 0:
        hint = ERR_HINTS.get(code, "")
        raise RuntimeError(f"{action}失败 errcode={code} errmsg={data.get('errmsg','')}。{hint}")
    return data


def get_token(cfg, force=False):
    if not force and os.path.isfile(TOKEN_CACHE):
        try:
            c = json.load(open(TOKEN_CACHE, encoding="utf-8"))
            if c.get("appid") == cfg["appid"] and c.get("expire_at", 0) > time.time() + 60:
                return c["access_token"]
        except (OSError, ValueError, KeyError):
            pass
    url = (f"{BASE}/token?grant_type=client_credential"
           f"&appid={urllib.parse.quote(cfg['appid'])}"
           f"&secret={urllib.parse.quote(cfg['appsecret'])}")
    data = check_err(api_get(url), "获取 access_token")
    tok = data.get("access_token")
    if not tok:
        raise RuntimeError("获取 access_token 失败：响应中没有 access_token。")
    json.dump({"appid": cfg["appid"], "access_token": tok,
               "expire_at": time.time() + int(data.get("expires_in", 7200))},
              open(TOKEN_CACHE, "w", encoding="utf-8"))
    return tok


def decode_inline_images(html):
    """Return [(data_uri, raw_bytes, ext)] for base64 <img> src values."""
    out = []
    for m in re.finditer(r'<img[^>]+src="(data:image/([a-zA-Z0-9+]+);base64,([^"]+))"', html):
        fmt = m.group(2).lower().replace("jpeg", "jpg")
        try:
            raw = base64.b64decode(m.group(3))
        except Exception:
            continue
        out.append((m.group(1), raw, fmt))
    return out


def upload_body_image(token, raw, ext, name):
    url = f"{BASE}/media/uploadimg?access_token={urllib.parse.quote(token)}"
    boundary = "----md2wechat" + os.urandom(6).hex()
    filename = re.sub(r"[^A-Za-z0-9_.-]", "_", name) + "." + ext
    body = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="media"; filename="{filename}"\r\n'
        f"Content-Type: image/{ext}\r\n\r\n"
    ).encode("ascii") + raw + f"\r\n--{boundary}--\r\n".encode("ascii")
    req = urllib.request.Request(url, data=body, headers={
        "Content-Type": f"multipart/form-data; boundary={boundary}", "User-Agent": UA})
    with urllib.request.urlopen(req, timeout=90) as r:
        data = json.loads(r.read().decode("utf-8", "replace"))
    check_err(data, "上传正文图片")
    if not data.get("url"):
        raise RuntimeError("上传正文图片失败：响应没有 url。")
    return data["url"]


def upload_cover(token, path):
    url = f"{BASE}/material/add_material?access_token={urllib.parse.quote(token)}&type=image"
    boundary = "----md2wechat" + os.urandom(6).hex()
    fn = os.path.basename(path) or "cover.png"
    ext = fn.rsplit(".", 1)[-1].lower() if "." in fn else "png"
    with open(path, "rb") as f:
        raw = f.read()
    body = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="media"; filename="{fn}"\r\n'
        f"Content-Type: image/{ext}\r\n\r\n"
    ).encode("ascii") + raw + f"\r\n--{boundary}--\r\n".encode("ascii")
    req = urllib.request.Request(url, data=body, headers={
        "Content-Type": f"multipart/form-data; boundary={boundary}", "User-Agent": UA})
    with urllib.request.urlopen(req, timeout=120) as r:
        data = json.loads(r.read().decode("utf-8", "replace"))
    check_err(data, "上传封面永久素材")
    if not data.get("media_id"):
        raise RuntimeError("上传封面失败：响应没有 media_id。")
    return data["media_id"]


def clip(s, limit):
    s = (s or "").strip()
    return s if len(s) <= limit else s[:limit - 1] + "…"


def guess_title(html):
    m = re.search(r'<p[^>]*>(.*?)</p>', html, re.S)
    if m:
        t = re.sub(r"<[^>]+>", "", m.group(1)).strip()
        if t:
            return t
    return "未命名文章"


def build_article(html, title, digest, author, cover_media_id, need_comment):
    return {
        "article_type": "news",
        "title": clip(title, 32),
        "author": clip(author, 16),
        "digest": clip(digest, 120),
        "content": html,
        "thumb_media_id": cover_media_id,
        "need_open_comment": int(need_comment),
        "only_fans_can_comment": 0,
    }


def main():
    ap = argparse.ArgumentParser(description="把成品文章发布到微信公众号草稿箱")
    ap.add_argument("--html", required=True, help="内联样式成品 HTML（含 base64 图片）")
    ap.add_argument("--title", default="", help="标题（≤32 字，缺省从 HTML 首行提取）")
    ap.add_argument("--digest", default="", help="摘要（≤120 字）")
    ap.add_argument("--author", default="", help="作者署名（≤16 字）")
    ap.add_argument("--cover", default="", help="封面图本地路径（缺省用配置里的 default_cover）")
    ap.add_argument("--need-comment", type=int, choices=[0, 1], default=None)
    ap.add_argument("--config", default=None)
    ap.add_argument("--dry-run", action="store_true", help="只校验与预览，不写网络")
    ap.add_argument("--no-upload-images", action="store_true",
                    help="跳过正文图片上传（仅限正文无图时用）")
    args = ap.parse_args()

    if not os.path.isfile(args.html):
        print(f"ERROR: HTML 不存在: {args.html}", file=sys.stderr)
        return 2
    html = open(args.html, encoding="utf-8").read()
    # 不要用原始 HTML 体积判断微信正文是否超限：base64 内联图会让 HTML 轻松超过
    # 1MB，但上传后每张图只占一个简短的 mmbiz URL。真正的上限按图片替换后的
    # 正文字符数判断（见下方 estimated / len(out_html)），前置体积检查会误伤多图文章。

    cfg, cfg_path, is_new = ensure_config(args.config)
    if not cfg:
        return 2
    if is_new:
        print(f"凭证已保存到 {cfg_path}（权限 600），以后会自动读取。")

    title = args.title or guess_title(html)
    digest = args.digest or clip(re.sub(r"<[^>]+>", "", html)[:110], 120)
    author = args.author or cfg.get("author", "")
    cover = args.cover or cfg.get("default_cover", "")
    need_comment = args.need_comment if args.need_comment is not None else int(cfg.get("need_open_comment", 0))

    imgs = decode_inline_images(html)
    print(f"[1/5] 正文图片: {len(imgs)} 张 base64 内联图")
    if len(re.findall(r'<img[^>]+src="https?://', html)):
        print("WARNING: 正文含外链图片，微信会过滤；建议改用本地图重新排版。")

    # The 20k-char content limit applies AFTER base64 images are replaced by
    # short mmbiz URLs. Estimate that post-upload size so dry-run is honest.
    estimated = html
    for data_uri, _, _ in imgs:
        estimated = estimated.replace(data_uri, "https://mmbiz.qpic.cn/mmbiz_png/placeholder/0", 1)

    if args.dry_run:
        print("=== DRY RUN：以下操作不会真正执行 ===")
        print(f"  凭证: {cfg_path}（AppID={mask(cfg['appid'])}）")
        print(f"  标题: {clip(title, 32)}（{len(clip(title, 32))}/32 字）")
        print(f"  摘要: {clip(digest, 120)}（{len(clip(digest, 120))}/120 字）")
        print(f"  作者: {clip(author, 16)}")
        print(f"  封面: {cover or '(未指定 —— 真正发布前须提供，否则报 40007)'}")
        print(f"  正文字符数（图片换 URL 后预估）: {len(estimated)}（上限 20000）"
              f" / 原始 HTML {len(html)}")
        print(f"  正文图片: 需上传 {len(imgs)} 张到 mmbiz.qpic.cn")
        print(f"  评论: {'开启' if need_comment else '关闭'}")
        print("  接口: POST /cgi-bin/draft/add（仅草稿，不群发）")
        if len(estimated) > 20000:
            print("WARNING: 预估正文超过 2 万字符上限，草稿接口可能截断或失败。")
        return 0

    token = get_token(cfg)
    print("[2/5] access_token 已获取（缓存 2 小时）")

    out_html = html
    for i, (data_uri, raw, ext) in enumerate(imgs, 1):
        url = upload_body_image(token, raw, ext, f"img{i}")
        out_html = out_html.replace(data_uri, url, 1)
        print(f"  正文图 {i}/{len(imgs)} 已上传")
    if len(out_html) > 20000:
        print(f"ERROR: 正文 {len(out_html)} 字符超过 2 万上限，微信会截断或拒收。"
              f"请精简正文或减少配图后重排。", file=sys.stderr)
        return 2

    if not cover or not os.path.isfile(cover):
        print(f"ERROR: 封面图不存在或未指定: {cover or '(空)'}", file=sys.stderr)
        return 2
    cover_id = upload_cover(token, cover)
    print(f"[3/5] 封面永久素材已上传: {cover_id[:12]}...")

    article = build_article(out_html, title, digest, author, cover_id, need_comment)
    print(f"[4/5] 组装文章: 标题 {len(article['title'])}/32 字，摘要 {len(article['digest'])}/120 字")
    result = check_err(api_post(f"{BASE}/draft/add?access_token={urllib.parse.quote(token)}",
                                {"articles": [article]}), "创建草稿")
    print(f"[5/5] 已发布到草稿箱，media_id={result.get('media_id','')}")
    print("提醒：草稿不会自动群发；原创声明、AI 创作勾选、群发时机请到公众号后台自行决定。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
