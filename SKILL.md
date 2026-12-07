---
name: wechat-article-pipeline
version: 1.4.0
display_name: "公众号爆款文章流水线（md / 文章链接 → Word / HTML / Markdown → 微信草稿箱）"
display_name_en: "Markdown or URL to WeChat viral article + Word/HTML/Markdown + draft publishing"
description: |
  把用户上传或引用的 .md 文档，或用户给的一篇文章链接（URL），改写成公众号爆款文章，一次性产出三种最终格式：Word（.docx）、内联样式 HTML、成品 Markdown（.md），每种成品底部都自动带热点流量标签。原文图片（含链接页里的懒加载图）全部下载本地化，所有交付物零外链图片。成稿后还能自动发布到微信公众号草稿箱：首次调用提示录入 AppID/AppSecret 并保存到本 Skill 的 config/wechat.json（权限 600），之后自动读取、无需重复输入；只建草稿、不群发。用户可按指令只要其中一种或几种格式。
  当用户说「写成爆款公众号文章」「爆款文案」「转成 world / Word 文档」「图片链接换成本地保存在文档中」「内容改动 40% / 60% 以上但要准确」「去 AI 味」「按上下文说明处理 @xxx.md」「把这篇文章链接转成 Word/HTML/Markdown」「这个链接转成文档」「按这个链接写成公众号文章」「发到公众号草稿箱」「上传到草稿箱」「自动发布公众号」「加热点标签」时，务必使用本 Skill，即使用户没有显式提到 Skill 名称。也适用于 Comfy Desktop / Mintlify 官方文档、产品说明书类资料的图文改写，以及「按规范处理这份 md」「三种格式都要」这类简写指令。文章链接可以是任意公开网页（新闻、博客、公众号、文档站），脚本会抓正文、过滤导航广告评论并保留配图。
  不用于：单纯问答、纯 Word 排版美化、PDF 处理、短视频口播或分镜脚本；也不用于自动群发（本 Skill 只进草稿箱，群发由人在公众号后台决定）。
description_zh: "把 .md 或文章链接改成事实准确的公众号爆款文章，图片本地化，产出带热点标签的 Word / HTML / 成品 Markdown，改动率脚本实测，并可自动发布到微信公众号草稿箱（凭证首次录入、之后自动读取）。"
description_en: "Turn a .md file or an article URL into an accurate WeChat viral article with localized images, tagged Word / HTML / Markdown outputs, measured rewrite rate, and optional auto-publish to the WeChat draft box with first-run credential setup and later reuse."
allowed-tools: Bash, Read, Write, Edit, Glob, Grep, ViewImage, WebFetch
argument-hint: <源 .md 路径 或 文章 URL> [可选：改动率阈值 / 格式选择：只要 Word、出 HTML、出成品 md、三种都要]
slug: wechat-article-pipeline-hire666zy
displayName: "公众号爆款文章流水线（md / 链接 → Word / HTML / Markdown → 草稿箱）"
summary: "把 .md 或文章链接改成带热点标签的公众号爆款文章，图片本地化，产出 Word / HTML / Markdown 三种格式，并可自动发布到微信公众号草稿箱。"
license: UNLICENSED
tags: [公众号, 内容创作, Word, Markdown, 去AI味, 热点标签, 草稿箱, 链接转文档]
---

# md / 文章链接 → 公众号爆款文章 → Word / HTML / Markdown

这个 Skill 固化的是一套已经跑过四篇的流水线。它的价值不在「写得花」，而在两件容易翻车的事：**功能事实一个都不能改错**，以及**图片必须真的嵌进 docx 而不是留个链接**。按下面的顺序做，不要凭印象跳步。

用户说「world」指的就是 Word，直接给 `.docx`，不用纠正拼写。

## 两种输入源，统一到同一条流水线

输入可以是**本地 `.md` 文件**，也可以是**用户给的一篇文章链接（URL）**。两者只在最前面一步不同，之后完全共用同一条流水线：

```
本地 .md ──────────────────────────────┐
                                      ├─→ stage0/source.md（原文源稿）→ 步骤 1 起
文章 URL → [url_to_markdown.py 抓取] ─┘
```

- **本地 md**：文件本身就是 `source.md`，直接从步骤 1 开始。
- **文章链接**：先跑步骤 0.5 用 `url_to_markdown.py` 把网页抓成 `source.md`，再接步骤 1；抓取这一步产出的 md 就是后续「改动率」的比对基线（--old）。
- 判定：用户消息里是 `http://` / `https://` 开头的链接（或明确说「这篇文章链接 / 这个网址 / 这篇公众号」）→ 走链接分支；给了文件路径或 @ 了一个 `.md` → 走本地分支。两者都给时分别处理、各自出稿，不要混在一篇里。
- 链接抓取涉及第三方内容：**准确性同样按原文核对**，不改事实；若页面需登录、付费或抓不到正文，如实告知用户并请其贴正文或换链接，不要凭空编内容。

## 三种最终格式（默认全给，可按需选）

| 格式 | 文件 | 图片 | 用途 |
|---|---|---|---|
| Word | `<主题>-公众号文章.docx` | base64 内联后嵌入 `word/media` | 主交付，图文存档、送审、打印 |
| HTML | `formatted.html` | base64 data URI 内联 | 全内联样式，可直接粘进公众号编辑器；**同时也是 docx 的转换源** |
| Markdown | `公众号文章-成品.md` | 本地相对路径 `images/NN-xxx.png` | 干净可再编辑的成品稿，连同 `images/` 目录一起拷走即可用 |

三者共用同一份 `stage1/final_draft.md` 源稿，**图片一律本地化、零外链**。**三种成品（含由 HTML 转出的 docx）底部都自动带同一组热点流量标签**，见步骤 5.5。附带产出 `公众号正文-纯文本版.txt`（零标记可粘贴），它不计入三种主格式。

**格式按需**：用户当次指令优先。说「只要 Word」→ 仍要生成 HTML（它是 docx 转换源）但不作为成品交付，不生成成品 md；说「出 HTML / 出成品 md / 三种都要 / 不要 txt」→ 用步骤 5 的 `--formats` 精确控制。无论要哪几种，改动率实测、事实核对、验证都不能省。

**默认发布到草稿箱**：成稿验证通过后，按步骤 8 自动上传到微信公众号草稿箱（首次提示录入凭证并保存，之后静默读取）。用户明确说「不发/先别发/只要文件」时跳过这一步。只建草稿，绝不群发。

## 开始前

- 完整规范、用户偏好、历史任务索引在 `references/workflow-spec.md`，需要确认细节时读它。
- 常与 `humanizer-zh-pro` 一起用。若用户 @ 了这个 skill，**动手前先输出「改写前三平台 AI 率预估表」**，并注明是基于校准档案的特征预估、非送检实测；交付时附前后对照表。没有检测报告时质量分写「待复测」。
- 用户临时指令优先于本文件的默认约定。想改阈值、增减交付物或格式，按用户说的来，不必改本 Skill。
- 若用户同时 @ 了内容无关的旧稿，只当文风参照，不要把它的事实混进本篇，并在回复里说明。

## 工作流

### 0. 改写前预估

先给三平台预估表再动笔。官方说明书体的典型基线：知网 30–48% / 万方 45–72% / 维普 47–75%。改后典型区间：8–15% / 10–18% / 9–16%。

### 0.5 链接输入：抓网页生成源稿（仅文章 URL 分支）

本地 md 跳过本步。用户给的是文章链接时：

```bash
python3 scripts/url_to_markdown.py --url "<文章链接>" \
  --out <工作区>/output/<主题>-<YYYYMMDD>/stage0/source.md \
  --manifest <工作区>/output/<主题>-<YYYYMMDD>/stage0/source-meta.json
```

脚本只依赖 Python 标准库（urllib + html.parser）；会提取标题、正文、文内链接与配图（含 `data-src` / `data-original` 懒加载图和 `//` 协议相对 URL），自动丢掉导航、页脚、评论、广告区块和脚本；遇到 MITM 代理证书不受信任会自动回退并在 stderr 提示。多个链接可写进一个文本文件用 `--urls-file links.txt --out-dir <stage0目录>` 批量抓，每篇一个 md 并生成 `sources-index.json`。

**抓完必须检查**：打开 `source.md` 和 `source-meta.json`，确认标题对、正文不是空壳、图片数合理（脚本会打印 `BODY / IMAGES / LINKS`）。脚本对抓不到正文会返回非零退出码并说明原因——这时如实告知用户，请其贴正文或换链接，**绝不编造**。抓取的 `source.md` 即步骤 4 改动率的 `--old` 基线；`--title` 可覆盖标题，`--no-images` / `--no-links` 可在用户只要纯文字时裁掉图片或链接。

### 1. 盘点链接

在 `stage0/source.md`（本地 md 分支即原文件）里数清图片链接 `![](https://...)` 与网页链接，两者处理不同：图片全部下载本地化，网页链接以纯文字「延伸阅读」留在文末。若原文根本没有图片链接，如实告知用户，改为自制本地示意图并标明「非产品截图」——不要假装做了链接替换。文章链接分支里，正文内的链接已被 `url_to_markdown.py` 保留为 Markdown 链接，按同一规则处理。

### 2. 下载并标准化图片

```bash
python3 scripts/prepare_images.py --md <源.md> --out <工作区>/article-images-<主题>/png
```

脚本会提取图片 URL、下载、用 `sips` 统一转真 PNG 并缩到最长边 1200px，并写出 `manifest.json` 记录 URL 与本地文件的对应关系。CDN 开了 `auto=format` 时**常返回 JPEG 数据却挂着 .png 扩展名**，不转换会在嵌入时出类型问题。Mintlify 导出的 md 还会把 URL 里的 `&` 转义成 `\&`，直接请求会返回 400，脚本已自动还原。逐张用 `ViewImage` 抽查一两张，确认是有效产品截图而非错误页。

### 3. 写正文

结构按读者操作动线重组，不要照搬原文的等长说明书章节：

- 标题 = 场景 + 具体产品名 + 悬念/利益点，≤64 字符；另给 2 个备选标题带推荐指数。不用「速看」「马上删」这类紧迫诱导词。
- 开头三行用具体痛点场景作钩子，第二段立刻给答案。
- 每 300 字留一个记忆点：具体界面名、反直觉细节、第一人称判断。
- 结尾给具体动作 + 评论区提问，不写金句、不喊口号。

去 AI 味靠删定义式开场与编号清单、破等长并列和「启用后…禁用后…」对称句、长短句交错，不靠堆术语。专业化靠补可核对的技术事实与判断依据。避免「此外／综上／值得注意的是」「赋能／闭环／高效」。

**准确性优先级最高**：所有功能约束、界面名、操作路径、数值、版本名、标签原样保留；不编造速度、体积、耗时、成绩。写完列一份关键事实清单逐项核对（通常 40–100 项），做到零缺失。

正文写进 `output/<主题>-<YYYYMMDD>/stage1/final_draft.md`，配图位置用 `［配图N：说明］` 单独占一行，文末附「发布配置」附录（3 个候选标题、**热点流量标签**、摘要 ≤120 字、推送时间、封面图选择、配图方案、互动话术、延伸阅读、合规自检），并标注「不进入正文」。

**热点流量标签必写**：在发布配置附录里加一行 `热点流量标签：AI、Agent、效率工具`（4–6 个，每个 ≤16 字，紧扣文章主题，不用空泛词）。三种成品底部的标签由这一行统一注入，不要分别去改 html / md / txt。

### 4. 实测改动率

```bash
python3 scripts/measure_rewrite_rate.py --old <源.md> --new <final_draft.md> --target 40
```

口径是按 `[。！？；]` 切句后，取「新稿中与原文完全相同句子占比」的补数；附录是新增内容，不计入以免虚高。脚本同时给段落级比例与字符相似度。**必须报脚本实测数值，不能口头估算**；未达标就继续逐句改写，直到零句雷同或达标。

### 5. 多格式排版（三种成品格式）

```bash
# 默认三种全出
python3 scripts/build_article_html.py --draft <final_draft.md> --images <png目录> --out <stage2目录>
# 按用户指令选格式，例如只要 Word：HTML 仍需生成（转换源），其余不产
python3 scripts/build_article_html.py --draft <final_draft.md> --images <png目录> --out <stage2目录> --formats html
```

`--formats` 是 `html,md,txt` 的子集，默认 `html,md,txt`。一次产出：

- **HTML**：全内联样式（正文 17px、行高 2.0、两端对齐、标题加粗；不用 JavaScript、外链字体、`position` 定位），图片为 `data:image/png;base64,...` 内联——这是 Word 能否带图的关键，见踩坑。
- **成品 md**：对源稿做行级变换——`［配图N：说明］` 换成 `![图 N｜说明](images/NN-xxx.png)` 加斜体图注，附录标题去掉「（不进入正文）」内部标注，其余标题/加粗/列表/链接原样保留；图片复制进 `<out>/images/`，**只引用本地相对路径、绝不留图片外链**。
- **纯文本 txt**：零 markdown 符号、无装饰符号，可直接粘任何编辑器。

脚本末尾会做一致性自检：成品 md 的本地图片引用数 = 配图标记数、外链图片为 0、引用文件均存在、HTML base64 图数对齐、纯文本无残留标记；**三种成品的文末热点标签一致**；不通过会返回非零退出码。

### 5.5 热点流量标签（自动、四种产物统一）

标签来源按优先级：`--tags` 参数 > 源稿发布配置附录里的「热点流量标签」行 > 正文 h1/h2 自动提取（兜底，质量较差，应尽量避免）。写稿时就在附录里给好标签，排版脚本会自动注入：

```bash
# 推荐：源稿附录里写好「热点流量标签：AI、Agent、效率工具」，无需额外参数
python3 scripts/build_article_html.py --draft ... --images ... --out ...
# 或临时覆盖
python3 scripts/build_article_html.py --draft ... --images ... --out ... --tags "AI,Agent,效率工具"
```

四种成品底部统一为一行纯标签串（形如 `#ComfyUI #Comfy桌面版 #AI绘画`，标签间空格分隔），**不加「热点标签：」前缀、不加粗**。HTML 渲染为浅蓝底，md/txt 为纯文本行，Word 随 HTML 转换自动带上。注意 `热点流量标签：` 只出现在源稿附录配置行（作为输入标记），不会输出到成品。自检会逐格式核对标签一致，任何一格 MISS 都要回查源稿。

### 6. 转 Word 并验证

转换脚本来自 `workbuddy-docx` 插件，路径含版本号，**不要写死**：先动态查找再调用。

```bash
CONVERT=$(ls -t /Users/*/.workbuddy/plugins/cache/workbuddy-builtin/workbuddy-docx/*/skills/html-to-doc/scripts/convert_doc.py 2>/dev/null | head -1)
python3 "$CONVERT" --html <stage2>/formatted.html --output <stage3>/<主题>-公众号文章.docx --no-preflight --no-verify
python3 scripts/verify_docx.py --docx <stage3>/<主题>-公众号文章.docx --expected-images <原文图片数>
```

验证脚本会检查 `word/media/` 图片数、`<w:drawing>` / `<a:blip>` 数量、外链图片关系是否为 0、图片顺序与图注是否逐段对应、正文开头结尾是否完整。任何一项不通过都要定位原因后修复。

`--facts` 是**字面串匹配**：清单要按正文里实际使用的表述来写。界面英文标签若正文写成中文（如 `Update` →「更新标签页」），照搬英文会误报缺失；这种误报改清单即可，不要为了凑命中率去改正文。

**改字只改源稿**：所有成品都由 `stage1/final_draft.md` 生成。任何措辞调整只改源稿，然后重跑步骤 5 的排版脚本、再重转 docx。不要分别去改 txt / html / md —— 那正是前几轮反复返工的原因。

### 7. 交付

按此顺序交付：Word（第一位）、HTML 版、成品 Markdown 版、纯文本版（可选）、修订报告、独立 PNG 图片。成品 md 若要单独给到用户，必须把 `images/` 目录一起带上，否则图片引用会断链。

修订报告须含：交付物表（标明三种格式及本次按需选了哪几种）、改动率（数值 + 口径 + 是否达标；原创无基线时如实说明不适用）、爆款化处理对照、关键事实核对清单、图片与 docx 验证结果、热点标签、草稿箱发布结果、三平台预估前后对照表、质量分「待复测」说明。最后写工作区日志 `.workbuddy/memory/YYYY-MM-DD.md`。

### 8. 自动发布到微信公众号草稿箱

成稿验证通过后执行；用户说「先别发 / 只要文件 / 不发草稿箱」则跳过。

**凭证逻辑（首次 vs 二次）**：脚本自动判断，不用手工分支——
- 配置文件在 `<skill根>/config/wechat.json`。首次运行若读不到，脚本会**在对话/终端提示录入 AppID、AppSecret（密码输入不回显）、作者署名、默认封面图路径**，保存为 0600 权限并写 `.gitignore`；
- 二次运行静默读取该文件，无需任何输入；文件丢失或凭据不完整会自动重新提示；
- 也可用环境变量 `WECHAT_APPID` / `WECHAT_APPSECRET` 临时覆盖；`python3 scripts/wechat_config.py --show` 查看脱敏状态，`--init` 强制重录。

**术语澄清**：用户常说的「开发者 id / openid」在草稿接口里用不到——发布需要的是 **AppID + AppSecret**（换 access_token）。openid 是关注者标识。按用户意图收集 AppID/AppSecret 即可，不要卡在 openid 上反复追问。

**发布命令**：

```bash
# 先用 --dry-run 校验（不写网络，检查标题/摘要长度、图片数、正文长度）
python3 scripts/publish_to_wechat.py --html <stage2>/formatted.html \
  --title "<候选标题1>" --digest "<摘要>" --cover <stage2>/images/<封面图>.png \
  --author "<署名>" --dry-run
# 确认无误后去掉 --dry-run 真正发布
python3 scripts/publish_to_wechat.py --html <stage2>/formatted.html \
  --title "<候选标题1>" --digest "<摘要>" --cover <stage2>/images/<封面图>.png --author "<署名>"
```

**发布铁律**：
1. 脚本会先把正文里的 base64 图逐张传 `media/uploadimg` 换成 `mmbiz.qpic.cn` 链接（外链/base64 会被微信过滤），正文必须 <2 万字符；
2. 封面走 `material/add_material?type=image` 永久素材拿 `thumb_media_id`（临时 id 报 40007）；封面优先用 `--cover`，其次配置里的 `default_cover`，再退到第一张配图；
3. 中文 JSON 用 `ensure_ascii=False` + UTF-8；标题 ≤32 字、作者 ≤16 字、摘要 ≤120 字，脚本自动截断；
4. **只进草稿箱，绝不群发**。原创声明、AI 创作勾选、群发时机都由人在公众号后台决定，Skill 不替用户做；
5. 首次发布前提醒用户把本机公网 IP 加入公众号「基本配置 → IP 白名单」（报 40164 时以报错回显的 IP 为准）。脚本对常见错误码给出中文处置提示。

## 八个最容易踩的坑

1. **转换引擎忽略相对路径 `<img src="images/x.png">`**，docx 里不会出现 `word/media`。只有 base64 data URI 内联才会生成图片关系。实测相对路径版 11KB / 0 图，base64 版正常带图。注意这条只针对 **HTML→docx**；成品 md 恰恰相反，必须用本地相对路径。
2. **CDN 返回 JPEG 却叫 .png**，以及图片过大导致 docx 膨胀——先转真 PNG、再 `sips -Z 1200`。
3. **10 张以上图片时** base64 HTML 可达 3–4MB、docx 3–5MB，属正常，不要误判为失败。
4. **成品 md 别只给一个文件**：`images/` 目录必须一起交付，否则 `![...](images/...)` 全部断链。也不要为省事把 md 图片做成 base64——几 MB 的内联串会让 md 完全不可编辑。
5. **正文里的尖括号文本会被当成 HTML 标签吞掉**：`<drive>\Comfy-Desktop\`、泛型、比较符号这类字面串若不经转义，转换后 docx 只剩后半截，`--facts` 会报缺失。`build_article_html.py` 的 `inline()` 已改为「先转义 `&`、`<`、`>`，再插入 `<strong>` / `<span>`」，URL 正则终止符也补上了 `&`。**facts 缺项要先分清误报还是真丢失**：清单写法与正文不符就改清单；内容真的少了，改脚本或源稿，不要为凑命中率删正文。
6. **凭据不是 openid**：草稿接口只要 AppID + AppSecret，openid 是用户标识，别让用户去找错东西；也别把凭证写进源稿或成品（保存位置固定在 `config/wechat.json`、权限 600）。
7. **微信正文图片不能用 base64 或外链**：必须先传 `media/uploadimg` 换 `mmbiz.qpic.cn` URL；封面必须永久素材（`material/add_material`）拿 `thumb_media_id`，用临时素材会报 40007。2 万字符上限按**替换图片后的正文**算，不是原始带 base64 的 HTML。
8. **IP 白名单是头号拦路虎**（40164 / 61004）：本机出口 IP（代理/多出口下以报错回显的为准）必须加进公众号后台白名单，否则连 token 都拿不到。发布只到草稿箱，不要碰群发接口。
9. **文章链接抓取**：懒加载图常在 `data-src` / `data-original` 而非 `src`，`//` 开头是协议相对 URL，`url_to_markdown.py` 已处理；`BODY` 字数过少说明抓到的是空壳/登录墙，别硬写，请用户贴正文。MITM 代理会报 `CERTIFICATE_VERIFY_FAILED`，脚本自动回退并提示，属预期行为。抓第三方文章**照原文核对事实**，不因改写改变原意；需登录、付费墙、反爬的页面抓不到就如实说。

## 资源

| 路径 | 用途 |
|---|---|
| `references/workflow-spec.md` | 完整规范：任务定义、用户偏好、技术路径、踩坑表、四篇历史任务索引 |
| `scripts/url_to_markdown.py` | **文章 URL → 源稿 md**：抓正文、过滤导航广告评论、保留懒加载配图与文内链接；输出 `source.md` + `source-meta.json`；支持 `--urls-file` 批量、`--title` / `--no-images` / `--no-links`。仅标准库 |
| `scripts/prepare_images.py` | 提取图片 URL → 下载 → 转真 PNG → 缩放 |
| `scripts/measure_rewrite_rate.py` | 句子级 / 段落级改动率与字符相似度 |
| `scripts/build_article_html.py` | 由 final_draft.md 一次生成 HTML（base64 内联图）、成品 md（本地相对路径图）、纯文本 txt、`images/`，并给四种产物统一注入文末热点标签；`--formats` / `--tags` 按需 |
| `scripts/verify_docx.py` | 解包验证 docx 图片嵌入、顺序、外链与正文完整性 |
| `scripts/wechat_config.py` | 公众号凭证首次录入 / 二次自动读取 / 脱敏查看（`--show` / `--init`），保存到 `config/wechat.json`（0600） |
| `scripts/publish_to_wechat.py` | 上传正文图换 URL、上传封面永久素材、发布到草稿箱；支持 `--dry-run` |
| `config/wechat.json` | 用户凭证（运行时生成，权限 600，已 gitignore；分发包内**不含**此文件） |
| `evals/evals.json` | 典型触发提示词，供后续迭代测试 |
| `功能介绍.md` | 面向使用者：能力全貌、适用场景、交付物、安全边界 |
| `快速上手.md` | 面向新手：3 分钟一页式入门，最少指令直接用起来 |
| `使用说明.md` | 面向使用者：详尽说明与可复制调用示例、FAQ |
