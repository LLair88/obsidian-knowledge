# obsidian-knowledge

一个面向 AI Agent 的 Obsidian 知识点归档 skill：把对话、讲义、代码里的知识点，写成**能被未来的自己快速看懂**的笔记。

结构上采用 **PARA × ACE**（Atlas 知识 / Efforts 投入 / Calendar 时间流 / Archives 归档），版式上强制固定章节骨架，并用 `scripts/note.py` 做索引维护与排版校验。

## 能力

- **落点判断**：知识点进 `00-Atlas`，项目进 `10-Efforts/01-Projects`，长期领域进 `02-Areas`，外部资料进 `03-Resources`，过程记录进 `20-Calendar`
- **查重**：写入前先搜既有笔记，同概念追加章节而不是新建
- **四种模板**：单概念（A）/ 易混对比（B）/ 操作流程（C）/ 错题复盘（D）
- **自动索引**：每个目录的 `00-索引.md` 由脚本维护自动区块，手写内容不被覆盖
- **排版校验**：`lint` 检查 frontmatter、H1 唯一性、callout 空行、代码块语言标注、双链数量
- **生命周期**：`archive` 把完结项目移入 `90-Archives/YYYY-MM/`，Atlas 只增不减
- **配套样式**：`css` 一键安装 `obsidian-notes` 片段（callout 卡片化、标题竖线、药丸行内代码）

## 目录结构

```
obsidian-knowledge/
├── SKILL.md                    # 技能入口：工作流、铁律、禁止项
├── assets/
│   └── obsidian-notes.css      # 可选排版片段
├── references/
│   ├── structure.md            # PARA × ACE 目录树、路由决策、反模式
│   ├── note-spec.md            # 版式规则 + 4 个模板 + 完整范例
│   ├── domain-profiles.md      # 数字IC / 编程 / 数学 / 通用领域差异
│   └── plugins.md              # Charts / Periodic Notes / Mind Map / PDF-Plus
└── scripts/
    └── note.py                 # 纯标准库 CLI，无需安装依赖
```

## 安装

把整个文件夹复制到 Agent 的 skills 目录即可，例如 WorkBuddy：

```text
~/.workbuddy-ai/skills/obsidian-knowledge/
```

要求 Python 3.10+（`note.py` 只依赖标准库）。

## 快速开始

```bash
S=~/.workbuddy-ai/skills/obsidian-knowledge/scripts/note.py

python "$S" vault                        # 列出 Obsidian vault，标注当前生效的
python "$S" --vault <路径> init           # 空 vault 建 ACE + PARA 骨架与索引页
python "$S" --vault <路径> css            # 安装 obsidian-notes 样式片段
python "$S" --vault <路径> new "00-Atlas/数字IC/时序/建立时间与保持时间.md" \
  --tags "时序,STA" --domain "数字IC" --summary "..." --body body.md --index
python "$S" --vault <路径> lint "00-Atlas/数字IC"   # 校验排版，error 必须清零
python "$S" --vault <路径> index "00-Atlas/数字IC"  # 重建目录索引
python "$S" --vault <路径> daily          # 创建/打开今天的日记
python "$S" --vault <路径> home           # 更新 Home.md 仪表盘
python "$S" --vault <路径> archive "10-Efforts/01-Projects/Verilog第1周"
```

所有子命令都支持 `--vault`，可写在子命令前后任意位置；vault 可用序号、文件夹名或绝对路径指定。

## 目录约定

```
05-Inbox/      临时收集，每周清空
00-Atlas/      知识点本体（按 学科/主题 两层，三层封顶）
10-Efforts/    01-Projects / 02-Areas / 03-Resources
20-Calendar/   Daily / Weekly
90-Archives/   已完结的项目、放弃的领域
```

铁律：**本体一份，多处引用**。同一概念只在 Atlas 写一次，Efforts 与 Calendar 里用 `[[ ]]` 指过去。
