#!/usr/bin/env python3
"""WeChat Official Account credential store for wechat-article-pipeline.

Design goals:
  * First run: prompt for AppID / AppSecret (+ optional author, default cover).
  * Later runs: silently read the saved config so publishing is one command.
  * Missing / invalid config: re-prompt instead of failing obscurely.
  * Secrets never printed in full; file written with 0600 permissions.

Important terminology note:
  Publishing a draft needs AppID + AppSecret (exchanged for access_token).
  An "openid" identifies an end user and is NOT used by draft/add. If the user
  says "openid", accept the intent and collect AppID/AppSecret; do not block.

Config location (default): <skill-root>/config/wechat.json
Override with --config or env WECHAT_CONFIG_PATH. Env vars WECHAT_APPID /
WECHAT_APPSECRET / WECHAT_AUTHOR / WECHAT_COVER take precedence over the file.
"""
import argparse
import getpass
import json
import os
import stat
import sys

DEFAULT_CONFIG = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                              "config", "wechat.json")
FIELDS = ("appid", "appsecret", "author", "default_cover", "need_open_comment")
SENSITIVE = {"appid", "appsecret"}


def mask(v):
    if not v:
        return "(空)"
    s = str(v)
    return s[:4] + "*" * max(0, min(6, len(s) - 4)) + s[-4:] if len(s) > 8 else "*" * len(s)


def config_path(explicit=None):
    return explicit or os.environ.get("WECHAT_CONFIG_PATH") or DEFAULT_CONFIG


def load_config(path=None):
    """Return a dict or None. Env values override persisted ones."""
    p = config_path(path)
    data = {}
    if os.path.isfile(p):
        try:
            with open(p, encoding="utf-8") as f:
                loaded = json.load(f)
            if isinstance(loaded, dict):
                data.update(loaded)
        except (OSError, ValueError) as e:
            print(f"WARNING: 配置文件读取失败（{e}），将重新录入。", file=sys.stderr)
            data = {}
    env_map = {"appid": "WECHAT_APPID", "appsecret": "WECHAT_APPSECRET",
               "author": "WECHAT_AUTHOR", "default_cover": "WECHAT_COVER"}
    for k, ev in env_map.items():
        if os.environ.get(ev):
            data[k] = os.environ[ev]
    if not data.get("appid") or not data.get("appsecret"):
        return None
    return data


def save_config(data, path=None):
    p = config_path(path)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.chmod(p, stat.S_IRUSR | stat.S_IWUSR)  # 0600
    try:
        with open(os.path.join(os.path.dirname(p), ".gitignore"), "w", encoding="utf-8") as f:
            f.write("wechat.json\n")
    except OSError:
        pass
    return p


def prompt_config(existing=None, non_interactive=False):
    """Ask for credentials. Returns dict or None if unavailable."""
    existing = existing or {}
    if non_interactive:
        print("ERROR: 未找到微信凭证，且当前为非交互环境。", file=sys.stderr)
        print("请在对话中提供 AppID / AppSecret，或设置环境变量 WECHAT_APPID / WECHAT_APPSECRET。",
              file=sys.stderr)
        return None
    print("\n=== 首次使用：录入微信公众号开发凭证 ===")
    print("说明：发布草稿用的是 AppID + AppSecret（在公众号后台「设置与开发 → 基本配置」获取）。")
    print("      公众号的 openid 是关注者标识，草稿接口用不到；这里不需要它。")
    print(f"配置文件：{config_path()}\n")
    appid = input("AppID（wx 开头）: ").strip()
    appsecret = getpass.getpass("AppSecret（输入不回显）: ").strip()
    if not appid or not appsecret:
        print("ERROR: AppID / AppSecret 不能为空。", file=sys.stderr)
        return None
    author = input(f"作者署名（回车用 {existing.get('author') or '默认'}）: ").strip() or existing.get("author", "")
    cover = input("默认封面图路径（可选，回车跳过；也可用 --cover 指定）: ").strip()
    data = {"appid": appid, "appsecret": appsecret, "author": author,
            "default_cover": cover, "need_open_comment": 0}
    return data


def ensure_config(explicit=None, non_interactive=False):
    """Load-or-prompt. Returns (config, path, is_new)."""
    cfg = load_config(explicit)
    if cfg:
        return cfg, config_path(explicit), False
    cfg = prompt_config(load_config(explicit) or {}, non_interactive)
    if not cfg:
        return None, config_path(explicit), False
    p = save_config(cfg, explicit)
    return cfg, p, True


def main():
    ap = argparse.ArgumentParser(description="查看或初始化公众号凭证（首次自动提示录入）")
    ap.add_argument("--config", default=None)
    ap.add_argument("--init", action="store_true", help="强制重新录入")
    ap.add_argument("--show", action="store_true", help="显示当前配置（脱敏）")
    ap.add_argument("--non-interactive", action="store_true")
    args = ap.parse_args()

    if args.init:
        # Force re-prompt even when a valid config already exists.
        cfg = prompt_config(load_config(args.config) or {}, args.non_interactive)
        if not cfg:
            return 2
        p = save_config(cfg, args.config)
        print(f"凭证已保存到 {p}（权限 600）")
    else:
        cfg = load_config(args.config)
        if not cfg:
            print("STATUS: 未找到有效凭证（首次调用会自动提示录入）")
            return 1
        p = config_path(args.config)

    if args.show or not args.init:
        print(f"配置文件: {p}")
        for k in FIELDS:
            if k in cfg:
                v = mask(cfg[k]) if k in SENSITIVE else cfg[k]
                print(f"  {k}: {v}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
