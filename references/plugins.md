# 插件协同

vault 里装了 11 个社区插件。这里只记**影响笔记内容**的那些——纯 UI 增强（editing-toolbar、easy-typing、recent-files）不影响写法，略过。

| 插件 | 能力 | skill 怎么用 |
|---|---|---|
| **Charts** | 用 ```chart 代码块渲染 Chart.js 图表 | 对比数据用真图表，不用表格堆数字 |
| **Periodic Notes** | 日记/周记，按模板创建 | `note.py daily` 直接写进它配置的目录，两边不打架 |
| **Homepage** | 启动时打开指定笔记 | `note.py home` 生成 `Home.md` 仪表盘 |
| **Mind Map** | 把笔记标题渲染成脑图 | 标题结构就是脑图骨架，H2 控制在 8 个以内 |
| **PDF-Plus** | PDF 批注，生成高亮+评论 | 引用格式 `[[文件.pdf#page=3]]`，摘录用 `[!quote]` |
| **Tag Wrangler** | 批量改名/合并标签 | 标签命名要有前缀，别让它反复收拾 |
| **Calendar** | 日历面板，配合 Periodic Notes | 跟随 `20-Calendar`，不用单独配 |
| **Iconize** | 给文件夹/笔记加图标 | 纯视觉，skill 不碰它的配置 |

`Homepage` 的配置由脚本写入 `{"homepages": {"/": "Home"}}`；若启动没生效，去设置里手动选一次 `Home`。
`Iconize` 的图标请自己在右键菜单里设，脚本不改它——图标名格式各版本不一致，改了容易坏。

---

## Charts

对比类数据用真图表，一眼看出趋势，比表格里堆数字强。

````markdown
```chart
type: bar
labels: [LUT, FF, DSP, BRAM]
series:
  - title: 方案 A
    data: [1200, 800, 4, 2]
  - title: 方案 B
    data: [980, 1100, 0, 2]
width: 80%
beginAtZero: true
```
````

支持 `bar` / `line` / `pie` / `doughnut` / `radar` / `polarArea`。

**硬要求**（lint 会查）：
- 必须有 `type:` 和 `series:`（或 `data:`），少一个就不渲染
- 代码块前后各留一个空行

什么时候用：
- ✅ 两个方案的面积/功耗/延迟对比、随规模变化的趋势、占比
- ❌ 只有两个数字的对比（写"3 个 LUT 对 5 个 LUT"更直接）、精确的规格参数（用表格）

---

## Periodic Notes

`note.py daily` 读插件的配置（`.obsidian/plugins/periodic-notes/data.json` 里的 `daily.folder` 和 `daily.format`），保证 skill 和插件写的是**同一个文件**。

```bash
note.py daily                                   # 创建/打开今天
note.py daily --text "- 读完 [[xxx]]" --section "## 学到"
note.py daily --date 2026-11-05                 # 补记昨天
```

模板在 `20-Calendar/_模板/Daily.md`，用 `{{date}}` `{{title}}` `{{time}}` 占位。模板目录不参与 lint。

**日记只记过程，不写知识点正文**。学到的东西进 Atlas，日记里留一个 `[[ ]]` 就行。

---

## Homepage

`note.py home` 生成/更新 `Home.md`：

- 三个入口表格（Atlas / Efforts / Calendar）
- 知识地图：各学科篇数
- 在做的事：项目与资料，带篇数
- 最近更新：按修改时间取 6 篇

自动区块由脚本维护，区块外可以手写。**新增笔记后重跑一次 `note.py home`**，或每周维护时跑。

---

## Mind Map

插件把 H1 当中心、H2 当一级分支、H3 当二级分支。所以：

- **H2 控制在 3–8 个**。超过 8 个，脑图会散成一团（lint 会 warn）
- **不要用 H4 以下**，脑图超过三层就看不清了
- **标题要短**，≤ 15 字。`## 为什么降频修不了 hold` 比 `## 关于为什么降频无法修复保持时间违例的说明` 好
- 标题层级不能跳（H2 直接到 H4），否则脑图会丢分支

`note-spec.md` 里的固定骨架天然满足这些条件——按骨架写就行。

---

## PDF-Plus

PDF 批注会生成带 `==高亮==` 和评论的笔记。把批注摘进 Atlas 时：

```markdown
> [!quote] 原文
> 建立时间不足会导致亚稳态传播到下游寄存器。

> [!note] 我的理解
> 关键是"传播"——亚稳态不是单点故障，会沿组合逻辑扩散。

出处：[[数字设计.pdf#page=142]]
```

**引用 PDF 用页码锚点**：`[[文件名.pdf#page=142]]`。lint 已支持非 md 附件，不会误报成死链。

---

## Tag Wrangler

标签一旦开始漂移，改起来很痛。从一开始就守住：

- 层级用斜杠：`#Verilog/时序`、`#EDA/综合`
- 同一主题内大小写一致：全用 `#Verilog` 或全用 `#verilog`，不要混
- 一个主题一个主标签，别同时打 `#时序` 和 `#时序分析`
- 泛标签（`#学习`、`#重要`）不要用——它们不区分任何东西

改名时用 Tag Wrangler 批量改，不要手工一个个改。
