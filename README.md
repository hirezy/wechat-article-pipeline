# wechat-article-pipeline

![wechat-article-pipeline 项目图标](assets/icon.png)

> 把一份 `.md` 文档或一个文章链接，变成**事实准确、去 AI 味、图文并茂、带热点标签**的公众号爆款文章，一次产出 Word / HTML / Markdown，并可自动发布到微信公众号**草稿箱**。

这是一个 [WorkBuddy](https://www.workbuddy.cn/) 用户级 Skill（v1.4.0）。你不需要写代码、不需要装依赖——在对话里 @ 它、说一句话，它自己跑完整条流水线。

- **输入**：本地 `.md` 文件 **或** 任意公开文章链接（URL）
- **输出**：Word（`.docx`）+ 内联样式 HTML + 成品 Markdown（+ 可选纯文本 + 修订报告）
- **终点**：可选自动上传微信公众号草稿箱（**只建草稿，绝不群发**）

---

## 一、它是什么 / 能做什么

公众号图文创作里最容易翻车的两件事，这套流水线专门解决：

1. **事实不能改错** —— 功能约束、界面名、操作路径、数值、版本名原样保留，改写后逐项核对（通常 40–100 项），并用脚本实测改动率，不靠口头估算。
2. **图片必须真的进文档** —— 原文配图（含网页懒加载图）全部下载本地化，HTML 用 base64 内联、Word 里真正嵌进 `word/media`，三种成品零外链图片。

### 功能流程图

```mermaid
flowchart TD
    A["输入源"] -->|本地 md| B["stage0/source.md"]
    A -->|文章 URL| C["url_to_markdown.py 抓正文 / 过滤广告评论 / 保留配图"]
    C --> B

    B --> D["盘点图片与网页链接"]
    D --> E["prepare_images.py 下载 → 转真 PNG → 缩放到 1200px"]
    E --> F["写正文 重组动线 + 去 AI 味 + 事实核对"]
    F --> G["measure_rewrite_rate.py 实测改动率"]
    G --> H{"达标?"}
    H -->|否| F
    H -->|是| I["build_article_html.py 生成 HTML / 成品 md / txt / images"]
    I --> J["统一注入文末热点流量标签"]
    J --> K["convert_doc.py HTML → Word"]
    K --> L["verify_docx.py 验证图片嵌入与正文完整性"]
    L --> M["交付 Word / HTML / md / 报告"]
    M --> N{"发草稿箱?"}
    N -->|默认 发| O["publish_to_wechat.py 正文图转微信 URL / 封面转永久素材 / POST draft/add"]
    N -->|先别发| P["结束 只给文件"]
    O --> Q["草稿箱待人工确认 不群发"]
```

### 三种主交付物

| 格式       | 文件                | 图片形式                       | 用途                             |
| -------- | ----------------- | -------------------------- | ------------------------------ |
| Word     | `<主题>-公众号文章.docx` | base64 内联后嵌入 `word/media`  | 主交付，存档、送审、打印                   |
| HTML     | `formatted.html`  | base64 data URI 内联         | 全内联样式，可直接粘进公众号编辑器；也是 docx 的转换源 |
| Markdown | `公众号文章-成品.md`     | 本地相对路径 `images/NN-xxx.png` | 干净可再编辑，连 `images/` 目录一起拷走即可用   |

> 三种成品（及 docx）底部都自动带**同一组**热点标签；`热点流量标签：` 只作为源稿配置行出现，不会输出成带前缀的文字。

---

## 二、如何使用

### 安装

提供两种方式，**强烈推荐方式一（从 SkillHub 在线安装）**：由官方平台统一分发，拿到的版本更全、更完整，也不会漏文件。

#### 方式一（⭐ 推荐）｜从 SkillHub 在线安装

把下面这段提示词复制后发送给你的 AI，它会自动按 SkillHub 官方流程把这个 Skill 安装好：

```
请根据 https://skillhub.cn/install/skillhub.md，安装 @user_09b4363d/wechat-article-pipeline-hire666zy。
```

为什么优先选这种方式：

- **版本更全**：以 SkillHub 上发布的最新版为准，`scripts/`、`references/`、`evals/` 和全部文档一次装齐，不会像手动克隆那样漏文件或拿到旧版。
- **更完整、可持续更新**：后续作者迭代升级（新脚本、新格式、错误码修复），直接从 SkillHub 重装 / 升级即可，不用自己盯着仓库手动同步。
- **省心**：不需要 clone 仓库、记路径、管目录结构，AI 自动完成安装与校验。

#### 方式二｜本地手动安装（离线备选）

把本仓库放到 WorkBuddy 用户级 Skill 目录，重启对话即可识别：

```bash
~/.workbuddy/skills/wechat-article-pipeline/
├── SKILL.md                 # Skill 定义与完整工作流
├── README.md                # 本文件
├── scripts/                 # 7 个流水线脚本
├── references/              # 完整规范
├── evals/                   # 触发测试用例
└── config/                  # 运行时生成凭证（不会随仓库分发）
```

适合离线环境、或打算自己改源码的场景；缺点是版本需自行跟进，容易落后于 SkillHub 上的最新版。

运行时依赖：Python 3（脚本只用标准库）、macOS `sips`（图片转真 PNG 与缩放）、`workbuddy-docx` 插件里的 `convert_doc.py`（HTML→Word，路径含版本号，脚本动态查找）。公众号发布只需 Python 标准库。

### 方式 1｜本地 `.md` 文件（最常用）

```
把这份 md 写成公众号文章，三种格式都要 @/路径/你的文件.md
```

### 方式 2｜文章链接转成图文

```
把这个链接转成 Word / HTML / Markdown，图片本地化：https://example.com/article
```

链接是登录墙、付费墙或抓不到正文时会如实告知，请贴正文或换链接，**不会编造**。

### 方式 3｜只要某一种格式

```
把这份 md 写成公众号文章，只要 Word @/路径/你的文件.md
```

> 即使只要 Word，内部仍会生成 HTML（它是 docx 的转换源），但不作为成品交付。也可说「只出成品 md」「只出 HTML」「不要 txt」。

### 方式 4｜指定改动率与标签

```
改动率 ≥60%，但要准确；标签用 AI、Agent、效率工具 @/路径/你的文件.md
```

改动率由脚本按句实测，未达标会继续逐句改写；标签写入源稿附录后，四种产物统一注入。

### 方式 5｜发布到公众号草稿箱 / 明确不发

```
把这份 md 写成公众号文章并发到草稿箱 @/路径/你的文件.md
```

```
把这份 md 写成公众号文章，先别发，只要文件 @/路径/你的文件.md
```

默认成稿后会**自动发草稿箱**；说「先别发 / 只要文件 / 不发草稿箱」才跳过。

### 方式 6｜批量抓多篇文章

把链接一行一条写进 `links.txt`：

```bash
python3 scripts/url_to_markdown.py --urls-file links.txt \
  --out-dir <工作区>/output/<主题>/stage0
```

每篇生成一个 md 和 `sources-index.json`，再逐篇走后续流水线。

### 进阶｜手动跑脚本

```bash
# 0. 链接 → 源稿（本地 md 跳过）
python3 scripts/url_to_markdown.py --url "<文章链接>" \
  --out <工作区>/stage0/source.md \
  --manifest <工作区>/stage0/source-meta.json

# 1. 图片本地化
python3 scripts/prepare_images.py --md <源.md> --out <工作区>/article-images-<主题>/png

# 2. 实测改动率
python3 scripts/measure_rewrite_rate.py --old <源.md> --new <stage1/final_draft.md> --target 40

# 3. 多格式排版（默认 html,md,txt 全出）
python3 scripts/build_article_html.py --draft <stage1/final_draft.md> \
  --images <png目录> --out <stage2目录>
# 按需：--formats html  或  --tags "AI,Agent,效率工具"

# 4. HTML → Word（convert_doc.py 路径动态查找，不要写死）
CONVERT=$(ls -t /Users/*/.workbuddy/plugins/cache/workbuddy-builtin/workbuddy-docx/*/skills/html-to-doc/scripts/convert_doc.py 2>/dev/null | head -1)
python3 "$CONVERT" --html <stage2>/formatted.html \
  --output <stage3>/<主题>-公众号文章.docx --no-preflight --no-verify
python3 scripts/verify_docx.py --docx <stage3>/<主题>-公众号文章.docx --expected-images <图片数>

# 5. 发布草稿（先 dry-run 校验）
python3 scripts/publish_to_wechat.py --html <stage2>/formatted.html \
  --title "<标题>" --digest "<摘要>" --cover <stage2>/images/<封面>.png \
  --author "<署名>" --dry-run
# 去掉 --dry-run 真正发布
```

---

## 三、核心特色

1. **三种格式一次产出**：Word / HTML / 成品 Markdown 共用同一份源稿，改字只改源稿、重跑排版，不用手动同步三份文件。
2. **自动去 AI 味**：删定义式开场与编号清单、破等长并列和「启用后…禁用后…」对称句、长短句交错；补可核对的技术事实与判断依据，而非堆术语。
3. **智能热点流量标签**：按 `--tags` 参数 → 源稿附录配置 → 标题提取三级优先级取得标签，统一注入四种产物底部为纯 `#标签` 串（如 `#ComfyUI #AI绘画`），自检逐格式核对一致。
4. **实测改动率**：句子级 / 段落级改动率与字符相似度由脚本计算，可指定 40% / 60%+ 阈值，未达标自动继续改写。
5. **图片本地化零外链**：懒加载图（`data-src` / `data-original`）、协议相对 URL（`//`）都能抓；CDN 返回 JPEG 却叫 `.png` 会自动转真 PNG 并缩放到 1200px。
6. **Word 图片真正嵌入**：HTML 图片用 base64 data URI 内联，转换后 docx 的 `word/media` 有真实图片关系，并通过解包验证顺序与图注对应。
7. **公众号草稿箱自动发布**：正文图自动换微信 URL、封面走永久素材，凭证首次录入、之后静默复用，只建草稿不群发。
8. **多重自检**：成品 md 本地图片引用数、外链图片为 0、HTML base64 图数、纯文本残留标记、三格式标签一致性，任一不过返回非零退出码。

---

## 四、公众号凭证配置（AppID / AppSecret / 作者署名）

### 4.1 先获取凭证

1. 登录 [微信公众平台](https://mp.weixin.qq.com/) → 设置与开发 → **基本配置**。
2. 记下 **开发者 ID（AppID）**，形如 `wx` 开头 18 位。
3. 点「开发者密码（AppSecret）」的「重置」/「查看」，按提示用管理员微信扫码获取。

> **注意**：发布草稿只需要 **AppID + AppSecret**，用来换 `access_token`。公众号的 `openid` 是关注者标识，草稿接口用不到——如果有人让你找 openid，那是找错了。

### 4.2 配置（首次自动提示，之后免输入）

首次触发发布时，脚本会自动提示录入，AppSecret 用密码输入**不回显**：

```
=== 首次使用：录入微信公众号开发凭证 ===
AppID（wx 开头）:
AppSecret（输入不回显）:
作者署名（回车用 默认）:
默认封面图路径（可选，回车跳过；也可用 --cover 指定）:
```

配置保存在 `<skill根>/config/wechat.json`，权限 `0600`，并自动写入同目录 `.gitignore`（该文件**不会**随仓库分发）。作者署名用于文章署名，≤16 字；封面图可用 `--cover` 临时指定，缺省用这里的默认封面。

也可以主动管理：

```bash
python3 scripts/wechat_config.py --show     # 查看脱敏状态（AppID/Secret 只显示部分字符）
python3 scripts/wechat_config.py --init     # 强制重新录入
```

### 4.3 用环境变量临时覆盖（CI / 不想落盘时）

环境变量优先级高于配置文件：

```bash
export WECHAT_APPID='wx你的AppID'
export WECHAT_APPSECRET='你的AppSecret'
export WECHAT_AUTHOR='署名'
export WECHAT_COVER='/路径/封面.png'
```

> 安全提示：不要把 AppSecret 写进源稿、成品、仓库或对话记录；日志和 `--dry-run` 输出中 AppID/Secret 均为脱敏显示。

---

## 五、常见错误码处理

脚本会把微信返回的 `errcode` 翻译成中文处置提示。完整对照：

| 错误码               | 含义                     | 处理                                                                      |
| ----------------- | ---------------------- | ----------------------------------------------------------------------- |
| `40164` / `61004` | 出口 IP 不在白名单 / 未配置白名单   | 把当前公网出口 IP 加入公众号后台 IP 白名单（见 5.1）                                        |
| `40001`           | AppSecret 无效或 token 过期 | 重新获取 token；必要时在后台重置 AppSecret 并 `--init` 重录                             |
| `40013`           | AppID 无效               | 检查是否复制完整（`wx` 开头，共 18 位）                                                |
| `40125`           | AppSecret 无效           | 后台重置后 `python3 scripts/wechat_config.py --init` 重新录入                    |
| `40243`           | AppSecret 已被冻结         | 到微信开发者平台解冻或重置                                                           |
| `48001`           | 接口未授权                  | 该公众号类型不支持草稿接口；未认证账号部分受限                                                 |
| `40007`           | `media_id` 无效          | 封面必须用永久素材接口 `material/add_material` 上传（脚本已自动处理）；检查 `--cover` 是否给了有效本地文件 |
| `45003`           | 标题超长                   | 标题上限 32 字，脚本自动截断                                                        |
| `45004`           | 摘要超长                   | 摘要上限 120 字，脚本自动截断                                                       |

### 5.1 头号拦路虎：40164（出口 IP 不在白名单）

拿不到 `access_token` 就发不了草稿，多半是这个原因。**报错信息里会回显微信看到的那个 IP，以它为准**（代理 / 多出口环境下，别只信 `curl` 查到的 IP）。

**改 IP 白名单步骤：**

1. 从报错原文里复制 IP，例如：`invalid ip 111.55.209.108, not in whitelist`。
   - 若报错没给 IP，可先查本机出口：`curl -4 ifconfig.me` 或 `curl -4 ipinfo.io/ip`。
2. 登录 [微信公众平台](https://mp.weixin.qq.com/) → 设置与开发 → **基本配置**。
3. 找到 **IP 白名单** → 点「修改」，用管理员微信扫码确认。
4. 把 IP 填入白名单（一行一个），保存生效。
5. 回到流水线**重跑发布命令**即可；`access_token` 会重新获取，无需改代码。

> 家用宽带 IP 会变，掉线后重报 40164 就更新白名单；服务器或固定出口 IP 一次配置长期有效。

### 5.2 其他常见问题

| 现象           | 处理                                           |
| ------------ | -------------------------------------------- |
| 链接抓不到正文      | 登录墙 / 付费墙 / 反爬，贴正文或换链接，不要瞎编                  |
| 正文图片显示外链     | 不该发生——三种成品都零外链，出现即 bug，反馈                    |
| 成品 md 图片断链   | 交付时要把 `images/` 目录一起带上                       |
| docx 里没有图片   | HTML 图片必须用 base64 data URI，不能用相对路径（成品 md 相反） |
| 提示「不是 AppID」 | 要 AppID + AppSecret，不是 openid                |

---

## 六、许可与边界

- **License**：UNLICENSED（保留全部权利）。如需开源授权，请先修改 `SKILL.md` frontmatter 的 `license` 字段并添加 LICENSE 文件。
- **网络行为**：`prepare_images.py` 只下载用户源稿里的图片 URL；`url_to_markdown.py` 只抓取用户显式给出的文章链接及其页内配图，用于内容转换，不采集、不上传、不回传用户数据。发布脚本只调用微信官方 API。
- **凭证安全**：凭证仅存本机 `config/wechat.json`（0600），已加入 `.gitignore`，不进入任何发布包。
- **发布边界**：本 Skill 只创建草稿，**不群发**；原创声明、AI 创作勾选、群发时机均由人在公众号后台决定。

---

## ❤️ 用爱心支持

如果这个 Skill 帮你把改稿从「熬夜」变成「一句话」，或者让公众号图文排版不再折腾——欢迎请作者喝杯咖啡 ☕。你的每一份心意，都是继续维护、修复和迭代这个项目的动力。

<div align="center">

<table>
  <tr>
    <td align="center">
      <b>支付宝 · 扫一扫</b><br>
      <img src="assets/alipay-qr.jpg" width="220" alt="支付宝打赏码"><br>
      <sub>推荐使用支付宝</sub>
    </td>
    <td align="center">
      <b>微信支付 · 扫一扫</b><br>
      <img src="assets/wechat-pay-qr.jpg" width="220" alt="微信支付打赏码"><br>
      <sub>感谢每一份支持</sub>
    </td>
  </tr>
</table>

💖 金额随意，心意无价 · 谢谢你让这个项目继续发光 💖

</div>
