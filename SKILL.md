---
name: obsidian-knowledge
description: "把知识点整理成结构清晰、排版美观的 Obsidian 笔记并写入 vault。采用 PARA × ACE 结构（Atlas 知识 / Efforts 投入 / Calendar 时间流 / Archives 归档）。当用户说「记到 obsidian」「把这个知识点记下来」「整理成笔记」「存进知识库」「归档这篇」「补充到某篇笔记」，或讨论完一个概念后想沉淀时使用。负责判断落点、查重、选模板、写 frontmatter、更新目录索引、校验排版。"
description_zh: "知识点写入 Obsidian，PARA × ACE 结构 + 排版规范与校验"
description_en: "Capture knowledge points into Obsidian with PARA × ACE structure, layout standards and linting"
version: 2.2.0
display_name: "Obsidian 知识点归档"
display_name_en: "Obsidian Knowledge Capture"
---

# Obsidian 知识点归档

把对话里、讲义里、代码里的知识点，写成一篇**能被未来的自己快速看懂**的笔记。

两件事同时保证：

- **结构**：PARA × ACE。ACE 决定进哪个空间，PARA 决定处于什么投入状态，完结后按生命周期归档。
- **美观**：原子化单概念、固定章节骨架、脚本 lint 兜底。

## 依赖

- 脚本：`scripts/note.py`（纯标准库，无需安装依赖）
- 结构：`references/structure.md`（PARA × ACE 目录树、路由决策树、生命周期、反模式）
- 规范：`references/note-spec.md`（版式规则 + 4 个模板 + 完整范例）
- 领域：`references/domain-profiles.md`（数字IC / 编程 / 数学 / 通用的目录与字段差异）
- 插件：`references/plugins.md`（Charts / Periodic Notes / Mind Map / PDF-Plus 的用法）
- 样式：`assets/obsidian-notes.css`（可选，由脚本安装）

下文用 `$SKILL` 指代本 skill 的绝对目录。所有脚本调用都用绝对路径。

---

## 结构速览

```
05-Inbox/      临时收集，每周清空
00-Atlas/      知识地图 —— 知识点笔记本体（按 学科/主题 两层）
10-Efforts/    投入 —— 01-Projects / 02-Areas / 03-Resources
20-Calendar/   时间流 —— Daily / Weekly
90-Archives/   已完结的项目、放弃的领域
```

**铁律：本体一份，多处引用。** 知识点正文只存在于 Atlas，Efforts 和 Calendar 里用 `[[ ]]` 指过去。同一概念写三份是这套结构最常见的崩坏方式。

详细规则、判断问句和反模式见 `references/structure.md`，**决定落点前先读它**。

---

## 工作流

### 第 1 步：定位 vault

```bash
python "$SKILL/scripts/note.py" vault
```

读 `%APPDATA%/obsidian/obsidian.json`（macOS 在 `~/Library/Application Support/`，Linux 在 `~/.config/`），列出所有 vault 并标明哪个当前生效。

#### 指定写入哪个 vault

优先级：`--vault` > 环境变量 `OBSIDIAN_VAULT` > 配置的默认 vault > 唯一存在的 vault。

```bash
note.py vault                              # 列出全部 + 当前生效的
note.py vault --set-default LIKE_IC_FPGA   # 固定默认，之后不用每次指定
note.py vault --clear-default              # 取消固定

note.py new "00-Atlas/..." --vault LIKE     # 临时指定（名字模糊匹配即可）
note.py --vault 1 new "00-Atlas/..."        # 写在子命令前面也认
note.py tree --vault "F:/path/to/vault"     # 绝对路径也行
```

三种写法等价：**序号**（`vault` 列表里的编号）、**文件夹名**（精确优先，找不到再模糊）、**路径**。

**多个 vault 且没有任何指定时直接报错并列出候选，不会猜**——写错库的代价太高。所以用户说"记到 XX 库"时，直接把 `--vault XX` 带上。

找不到 vault 时让用户设 `OBSIDIAN_VAULT=<路径>`，或确认 Obsidian 至少打开过一次。

### 第 2 步：判断落点

用 `references/structure.md` 的决策树。核心问句：

| 内容性质 | 落点 |
|---|---|
| 消化后的知识点（脱离项目也成立） | `00-Atlas/<学科>/<主题>/` ← **主要目标** |
| 有截止日期的任务记录 | `10-Efforts/01-Projects/<项目>/` |
| 长期领域的标准 / SOP / 清单 | `10-Efforts/02-Areas/<领域>/` |
| 外部材料摘录、课程原文 | `10-Efforts/03-Resources/<主题>/` |
| 今天做了什么、卡在哪 | `20-Calendar/Daily/YYYY-MM-DD.md` |
| 判断不了 | `05-Inbox/` |

默认按知识点处理（进 Atlas）。**用户说"记录一下今天学了什么"这类过程性内容时才进 Calendar。**

### 第 3 步：查重（不可跳过）

```bash
python "$SKILL/scripts/note.py" search "关键词" --content
```

| 结果 | 处理 |
|---|---|
| 已有同概念笔记 | **追加**章节，不新建：`note.py append` |
| 有相关但不同概念 | 新建，并在两篇里互相加双链 |
| 完全没有 | 新建 |

跳过这步的后果是同一概念散成三篇，双链断掉，vault 逐渐变成垃圾场。

### 第 4 步：组装正文

按 `references/note-spec.md` 的骨架写。**先读那个文件**，别凭记忆写。

判定模板：
- 单概念 → 模板 A（概念）
- 两个易混概念 → 模板 B（对比，3 列对照表）
- 操作步骤 / 工具用法 → 模板 C（流程）
- 错题、踩坑 → 模板 D（复盘）

正文先落到临时文件（避免 shell 转义把中文和换行搞坏）：

```bash
python "$SKILL/scripts/note.py" new "00-Atlas/数字IC/时序/建立时间与保持时间.md" \
  --tags "时序,STA" --domain "数字IC" \
  --summary "数据必须在时钟沿前稳定 tsu、沿后保持 th，降频只能修 setup" \
  --source "[[数字IC时序约束基础]]" \
  --body /path/to/body.md --index
```

`--index` 会顺带刷新所在目录的 `00-索引.md`。

**如果这条知识是为某个项目服务的**，再去项目笔记里加一行 `- 用到 [[这条笔记]]`，不要复制正文。

### 第 5 步：校验排版

```bash
python "$SKILL/scripts/note.py" lint "00-Atlas/数字IC/时序/建立时间与保持时间.md"
```

`error` 必须修完（会导致渲染失败），`warn` 尽量修，`info` 里的未创建双链是**待补清单**，不用管。

退出码 2 表示还有 error。修完重跑，直到 `[OK]`。

### 第 6 步：回报

一句话摘要：写在哪个路径、属于 Atlas 还是 Efforts、关联了哪几篇、有没有待补链接。
不要贴整篇笔记全文——用户能在 Obsidian 里看。

---

## 排版不可妥协项

详细规则在 `references/note-spec.md`，这里只列**最容易写错、错了最难看**的：

1. **一篇一个概念**，200–800 字。超了就拆。
2. **全文只有一个 H1**，且与文件名一致。
3. **callout / 表格 / 代码块前后必须各有一个空行**——少一个就渲染失败，这是最高频的翻车点。
4. **frontmatter 六个字段齐全**：`tags` `domain` `summary` `created` `updated` `status`。
5. **`summary` 写结论不写主题**：写"非阻塞在时钟沿统一更新"，不写"讲一下非阻塞"。
6. **代码块必须标语言**：`verilog` / `python` / `bash` / `tcl` / `text`。
7. **标题不加 emoji**，正文 emoji ≤ 3 个。
8. **每篇至少 2 个双链**：1 个回索引，1 个指相关概念。

## 禁止

- ❌ 把聊天原文整段倒进笔记——要重写成结构化内容
- ❌ 只写"是什么"不写"为什么"和"易错点"——那样笔记没有复用价值
- ❌ 造一堆 `[!note]` 当装饰——一篇通常 1–3 个 callout 就够
- ❌ 用表格排版（表格只用于对比，超过 5 列改用列表）
- ❌ 在正文里放 HTML 标签
- ❌ 覆盖已有笔记（脚本默认拒绝，除非显式 `--force`）
- ❌ 同一知识点在 Atlas / Efforts / Calendar 各写一份（本体只能有一份）
- ❌ 在 Atlas 里建 `第1周`、`第2周` 这种时间文件夹（时间维度归 Calendar）

---

## 首次使用：初始化

vault 还是空的（只有欢迎页）时，建目录骨架：

```bash
python "$SKILL/scripts/note.py" init
```

建 `05-Inbox` `00-Atlas` `10-Efforts/{01-Projects,02-Areas,03-Resources}` `20-Calendar/{Daily,Weekly}` `90-Archives`，并在能放笔记的目录各配一个 `00-索引.md`。

vault 已有自己的结构时**不要跑 init**，跟随既有约定，只按 `structure.md` 的决策树决定新笔记落点。

## 首次使用：装样式片段

```bash
python "$SKILL/scripts/note.py" css
```

把 `assets/obsidian-notes.css` 复制到 `.obsidian/snippets/`，并写进 `appearance.json` 的 `enabledCssSnippets`（合并，不覆盖其他设置）。
效果：callout 卡片化、标题带强调色竖线、表格无竖线分隔、行内代码药丸形、双链悬停下划线。明暗主题都适配。

不想装样式也能用——Markdown 本身已经规范，只是视觉朴素一些。
停用：`note.py css --disable`

---

## 插件协同

vault 装了 11 个插件，其中 4 个直接影响怎么写笔记。详细用法见 `references/plugins.md`。

| 插件 | 用在哪 | 硬规则 |
|---|---|---|
| **Charts** | 多方案数值对比 | ```chart 块必须有 `type:` 和 `series:`，否则不渲染（lint 会查） |
| **Mind Map** | 按标题生成脑图 | H2 控制在 3–8 个，不用 H4 以下，标题 ≤15 字 |
| **Periodic Notes** | 日记 | 用 `note.py daily` 写，它会读插件配置，保证同一个文件 |
| **PDF-Plus** | 批注摘录 | 引用用 `[[文件.pdf#page=142]]`，原文进 `[!quote]` |

```bash
note.py daily                                   # 创建/打开今天
note.py daily --text "- 读完 [[xxx]]" --section "## 学到"
note.py home                                    # 更新 Home.md 仪表盘
```

**日记只记过程，不写知识点正文**——学到的东西进 Atlas，日记里留个 `[[ ]]` 就行。
**新增笔记后重跑 `note.py home`**，否则首页的"最近更新"是旧的。

---

## 索引页

每个目录下的 `00-索引.md` 由脚本维护自动区块：

```
<!-- AUTO-INDEX:START -->
⬆ 上级：[[00-Atlas/00-索引|00-Atlas]]

- [[建立时间与保持时间]] — 一句话摘要　`时序` `STA`
- 📁 [[Verilog/00-索引|Verilog]]　12 篇
<!-- AUTO-INDEX:END -->
```

区块外的手写内容不会被覆盖，上级导航自动生成。重建某个目录的索引：

```bash
python "$SKILL/scripts/note.py" index "00-Atlas/数字IC/Verilog"
```

---

## 归档（PARA 生命周期）

项目做完、领域放弃、资料过期，整体移进 `90-Archives`，自动加月份前缀并刷新两边索引：

```bash
python "$SKILL/scripts/note.py" archive "10-Efforts/01-Projects/Verilog第1周"
# → 90-Archives/2026-11/Verilog第1周/
```

**Atlas 里的知识点不归档**，用 `status: 已过时` 标记即可。知识只增不减，Efforts 保持精简。

---

## 其它命令

```bash
note.py vault                     # 列出 vault，设/清默认
note.py tree --depth 2            # 看目录结构与各目录笔记数
note.py append "路径.md" --heading "## 补充：xx" --body add.md
note.py lint "00-Atlas/数字IC"     # 整目录递归检查
note.py lint "."                  # 全库检查（跳过 .obsidian、模板、欢迎页）
```

所有命令都支持 `--vault`，可以写在子命令前后任意位置。

---

## 每周维护（建议）

1. 清空 `05-Inbox`：每条要么归位到 Atlas/Efforts，要么删掉
2. 检查 `01-Projects`：完结的 `archive` 掉
3. 跑一次 `note.py lint "00-Atlas"`，修掉 error
4. 跑一次 `note.py home`，刷新首页的最近更新
5. 看一眼 Atlas 的索引页，把 `status: 草稿` 的补完或删掉

---

## 给用户的交付说明

写完笔记后，告诉用户：
- 文件路径（相对 vault）+ 为什么放这里（Atlas / Project / Area / Resource 哪一类）
- 是否需要重启 Obsidian 让 CSS 生效（一般热加载，若没生效去 设置 → 外观 → CSS 片段 确认开关）
- 有没有 lint 残留的 warn
