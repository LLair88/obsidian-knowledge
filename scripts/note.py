#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
note.py — Obsidian 知识点笔记工具（PARA × ACE 结构）

结构：ACE 三入口 + PARA 分层
  00-Atlas/      知识地图：知识点笔记本体
  10-Efforts/    投入：01-Projects · 02-Areas · 03-Resources
  20-Calendar/   时间流：Daily · Weekly
  90-Archives/   已完结
  05-Inbox/      临时收集

设计目标：把「美观」变成可校验的规则，而不是每次靠感觉。
  - 自动定位 vault（读 obsidian.json）
  - 搜索既有笔记，避免重复造笔记
  - 按统一 frontmatter 写入笔记 / 追加章节
  - lint：确定性检查排版问题（callout 空行、代码块闭合、标题层级、单 H1 …）
  - index：重建文件夹的 00-索引.md 自动区块（幂等）
  - archive：按 PARA 生命周期归档
  - css：安装并启用排版片段（无需插件）

用法：
  python note.py vault
  python note.py tree
  python note.py search "时序" [--content]
  python note.py new "00-Atlas/数字IC/Verilog/xxx.md" --tags Verilog,时序 --domain 数字IC \
        --summary "一句话" --source "[[某讲义]]" --body body.md --index
  python note.py append "00-Atlas/数字IC/Verilog/xxx.md" --heading "## 补充" --body add.md
  python note.py lint "00-Atlas/数字IC"
  python note.py index "00-Atlas/数字IC/Verilog"
  python note.py archive "10-Efforts/01-Projects/Verilog第1周"
  python note.py css [--disable]
  python note.py init
"""

from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import re
import shutil
import sys
from pathlib import Path

# ---------------------------------------------------------------- 基础工具

if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

INDEX_NAME = "00-索引.md"
AUTO_START = "<!-- AUTO-INDEX:START -->"
AUTO_END = "<!-- AUTO-INDEX:END -->"
CSS_NAME = "obsidian-notes"

INVALID_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def die(msg: str, code: int = 1) -> None:
    print(f"[x] {msg}", file=sys.stderr)
    sys.exit(code)


def ok(msg: str) -> None:
    print(f"[+] {msg}")


def warn(msg: str) -> None:
    print(f"[!] {msg}")


def info(msg: str) -> None:
    print(f"    {msg}")


# ---------------------------------------------------------------- vault 定位

def _obsidian_json() -> Path | None:
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    p = base / "obsidian" / "obsidian.json"
    return p if p.is_file() else None


def list_vaults() -> list[dict]:
    """返回 [{id, path, open, ts}]，按 open / ts 降序。"""
    cfg = _obsidian_json()
    if not cfg:
        return []
    try:
        data = json.loads(cfg.read_text(encoding="utf-8"))
    except Exception:
        return []
    out = []
    for vid, v in (data.get("vaults") or {}).items():
        if isinstance(v, dict) and v.get("path"):
            out.append({"id": vid, "path": Path(v["path"]),
                        "open": bool(v.get("open")), "ts": v.get("ts", 0)})
    out.sort(key=lambda x: (x["open"], x["ts"]), reverse=True)
    return out


# ---------------------------------------------------------------- 配置（默认 vault）

def _config_path() -> Path:
    return Path.home() / ".workbuddy-ai" / "obsidian-knowledge.json"


def load_config() -> dict:
    p = _config_path()
    if not p.is_file():
        return {}
    try:
        data = json.loads(p.read_text(encoding="utf-8") or "{}")
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def save_config(data: dict) -> None:
    p = _config_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _vault_list_text(vaults: list[dict]) -> str:
    lines = []
    for i, v in enumerate(vaults, 1):
        tag = "  （当前打开）" if v.get("open") else ""
        lines.append(f"  {i}. {v['path']}{tag}")
    return "\n".join(lines)


def _match_vaults(sel: str, vaults: list[dict]) -> list[dict]:
    """支持三种指定方式：列表序号 / 文件夹名 / 路径（精确优先，其次模糊）。"""
    s = sel.strip().strip('"').strip("'")

    if s.isdigit():
        i = int(s)
        return [vaults[i - 1]] if 1 <= i <= len(vaults) else []

    p = Path(s).expanduser()
    if p.is_absolute():
        for v in vaults:
            if str(v["path"]).lower() == str(p).lower():
                return [v]
        # 未在 Obsidian 注册但目录存在，也允许直接用
        return [{"id": None, "path": p, "open": False, "ts": 0}] if p.is_dir() else []

    low = s.lower().replace("\\", "/")
    exact = [v for v in vaults
             if v["path"].name.lower() == low
             or str(v["path"]).lower().replace("\\", "/") == low]
    if exact:
        return exact
    return [v for v in vaults
            if low in v["path"].name.lower()
            or low in str(v["path"]).lower().replace("\\", "/")]


def resolve_vault(selector: str | None = None) -> Path:
    """优先级：--vault > OBSIDIAN_VAULT > 配置的默认 vault > 唯一 vault。

    多个 vault 且没有任何明确指定时直接报错，不猜——写错库的代价太高。
    """
    vaults = list_vaults()

    if selector:
        cands = _match_vaults(selector, vaults)
        if len(cands) == 1:
            p = cands[0]["path"]
            if not p.is_dir():
                die(f"vault 目录不存在：{p}")
            return p
        if not cands:
            die(f"没有匹配 {selector!r} 的 vault。\n" + _vault_list_text(vaults))
        die(f"{selector!r} 匹配到多个 vault，请写得更具体：\n" + _vault_list_text(cands))

    env = os.environ.get("OBSIDIAN_VAULT")
    if env:
        p = Path(env).expanduser()
        if not p.is_dir():
            die(f"OBSIDIAN_VAULT 指向的目录不存在：{p}")
        return p

    cfg = load_config().get("default_vault")
    if cfg:
        p = Path(cfg).expanduser()
        if p.is_dir():
            return p
        warn(f"配置的默认 vault 不存在，已忽略：{p}")

    if not vaults:
        die("找不到 Obsidian vault。\n"
            "  用 --vault <路径> 指定，或设置 OBSIDIAN_VAULT=<路径>，\n"
            "  或确认 Obsidian 至少打开过一次该 vault。")

    if len(vaults) == 1:
        return vaults[0]["path"]

    die("检测到多个 vault，请明确指定：\n" + _vault_list_text(vaults)
        + "\n  临时指定：--vault <序号|名字|路径>\n"
        "  固定下来：note.py vault --set-default <序号|名字|路径>")


# ---------------------------------------------------------------- 命名与 frontmatter

def safe_name(name: str) -> str:
    s = INVALID_CHARS.sub("-", name).strip()
    s = re.sub(r"\s+", " ", s)
    s = s.rstrip(". ")
    return s or "未命名"


def safe_relpath(rel: str) -> Path:
    parts = [safe_name(p) for p in Path(rel.replace("\\", "/")).parts if p not in ("", ".", "..")]
    if not parts:
        die("路径为空")
    if not parts[-1].lower().endswith(".md"):
        parts[-1] += ".md"
    return Path(*parts)


def yaml_scalar(v: str) -> str:
    """需要时用双引号包裹（JSON 风格字符串是合法 YAML）。"""
    s = str(v)
    if s == "":
        return '""'
    need = (s[0] in "-?:,[]{}#&*!|>'\"%@`" or s != s.strip()
            or ": " in s or " #" in s or s.endswith(":")
            or s.lower() in {"true", "false", "null", "yes", "no", "~"})
    return json.dumps(s, ensure_ascii=False) if need else s


def build_frontmatter(tags: list[str], domain: str = "", summary: str = "",
                      source: str = "", status: str = "待复习",
                      aliases: list[str] | None = None,
                      created: str | None = None) -> str:
    today = _dt.date.today().isoformat()
    lines = ["---"]
    if aliases:
        lines.append("aliases:")
        lines += [f"  - {yaml_scalar(a)}" for a in aliases]
    lines.append("tags:")
    lines += [f"  - {yaml_scalar(t)}" for t in (tags or ["待分类"])]
    if domain:
        lines.append(f"domain: {yaml_scalar(domain)}")
    if summary:
        lines.append(f"summary: {yaml_scalar(summary)}")
    lines.append(f"created: {created or today}")
    lines.append(f"updated: {today}")
    lines.append(f"status: {yaml_scalar(status)}")
    if source:
        lines.append(f"source: {yaml_scalar(source)}")
    lines.append("---")
    return "\n".join(lines) + "\n"


def split_frontmatter(text: str) -> tuple[dict, str, int]:
    """返回 (fm_dict, body, fm_line_count)。fm_line_count 为 body 之前的行数。"""
    if not text.startswith("---"):
        return {}, text, 0
    lines = text.splitlines(keepends=True)
    if lines[0].strip() != "---":
        return {}, text, 0
    end = None
    for i in range(1, len(lines)):
        if lines[i].strip() in ("---", "..."):
            end = i
            break
    if end is None:
        return {}, text, 0

    raw = "".join(lines[1:end])
    fm: dict = {}
    key = None
    for line in raw.splitlines():
        if not line.strip():
            continue
        m = re.match(r"^([A-Za-z0-9_\-\u4e00-\u9fff]+)\s*:\s*(.*)$", line)
        if m and not line.startswith((" ", "\t", "-")):
            key, val = m.group(1), m.group(2).strip()
            if val == "":
                fm[key] = []
            elif val.startswith("[") and val.endswith("]"):
                inner = val[1:-1].strip()
                fm[key] = [x.strip().strip("'\"") for x in inner.split(",") if x.strip()]
            else:
                fm[key] = val.strip("'\"")
        elif line.lstrip().startswith("-") and key:
            item = line.lstrip()[1:].strip().strip("'\"")
            if not isinstance(fm.get(key), list):
                fm[key] = []
            fm[key].append(item)
    body = "".join(lines[end + 1:])
    return fm, body, end + 1


def fm_summary(fm: dict) -> str:
    v = fm.get("summary") or ""
    if isinstance(v, list):
        v = v[0] if v else ""
    return str(v)


# ---------------------------------------------------------------- 命令：vault / tree

def cmd_vault(args) -> None:
    vaults = list_vaults()
    default = load_config().get("default_vault")

    if getattr(args, "set_default", None):
        cands = _match_vaults(args.set_default, vaults)
        if len(cands) != 1:
            die("无法确定要设为默认的 vault：\n" + _vault_list_text(cands or vaults))
        p = cands[0]["path"]
        if not p.is_dir():
            die(f"目录不存在：{p}")
        cfg = load_config()
        cfg["default_vault"] = str(p)
        save_config(cfg)
        ok(f"默认 vault 已设为：{p}")
        return

    if getattr(args, "clear_default", False):
        cfg = load_config()
        cfg.pop("default_vault", None)
        save_config(cfg)
        ok("已清除默认 vault（回到自动选择）")
        return

    if not vaults:
        die("未发现任何 vault（obsidian.json 不存在或为空）")

    print("检测到的 vault：\n")
    for i, v in enumerate(vaults, 1):
        marks = []
        if v.get("open"):
            marks.append("当前打开")
        if default and str(v["path"]).lower() == str(default).lower():
            marks.append("默认")
        suffix = f"  [{', '.join(marks)}]" if marks else ""
        print(f"  {i}. {v['path']}{suffix}")

    if args.vault:
        eff = resolve_vault(args.vault)
    elif os.environ.get("OBSIDIAN_VAULT"):
        eff = Path(os.environ["OBSIDIAN_VAULT"]).expanduser()
    elif default and Path(default).is_dir():
        eff = Path(default)
    elif len(vaults) == 1:
        eff = vaults[0]["path"]
    else:
        eff = None

    print()
    if eff:
        print(f"当前生效：{eff}")
    else:
        print("当前生效：未确定（多个 vault，请用 --vault 指定，或 vault --set-default 固定）")


def cmd_tree(args) -> None:
    vault = resolve_vault(args.vault)
    print(f"vault: {vault}\n")
    skip = {".obsidian", ".git", ".trash", ".smart-env"}
    for root, dirs, files in os.walk(vault):
        dirs[:] = sorted(d for d in dirs if d not in skip and not d.startswith("."))
        rel = Path(root).relative_to(vault)
        depth = 0 if str(rel) == "." else len(rel.parts)
        if depth > args.depth:
            dirs[:] = []
            continue
        md = sorted(f for f in files if f.endswith(".md"))
        if depth == 0:
            print(f"{vault.name}/")
        else:
            print(f"{'  ' * (depth - 1)}  {rel.name}/  ({len(md)} 篇)")
        if depth == 0 and md:
            for f in md:
                print(f"  {f}")


# ---------------------------------------------------------------- 命令：search

def cmd_search(args) -> None:
    vault = resolve_vault(args.vault)
    q = args.query.strip().lower()
    if not q:
        die("查询为空")

    results = []
    for p in vault.rglob("*.md"):
        if any(part.startswith(".") for part in p.relative_to(vault).parts):
            continue
        rel = p.relative_to(vault).as_posix()
        stem = p.stem
        try:
            text = p.read_text(encoding="utf-8", errors="replace")
        except Exception:
            text = ""
        fm, body, _ = split_frontmatter(text)

        score = 0
        if q == stem.lower():
            score += 100
        elif q in stem.lower():
            score += 60
        tags = fm.get("tags") if isinstance(fm.get("tags"), list) else []
        if any(q in str(t).lower() for t in tags):
            score += 25
        if q in str(fm.get("summary", "")).lower():
            score += 15
        if args.content and q in body.lower():
            score += 10
        if score:
            snippet = ""
            low = body.lower()
            if q in low:
                i = low.index(q)
                snippet = body[max(0, i - 30): i + 50].replace("\n", " ").strip()
            results.append((score, rel, fm_summary(fm), snippet))

    results.sort(reverse=True)
    if not results:
        print("（无匹配）")
        return
    for score, rel, summary, snippet in results[: args.limit]:
        print(f"[{score:>3}] {rel}")
        if summary:
            print(f"      {summary}")
        if snippet:
            print(f"      …{snippet}…")


# ---------------------------------------------------------------- 命令：new / append

def cmd_new(args) -> None:
    vault = resolve_vault(args.vault)
    rel = safe_relpath(args.path)
    target = vault / rel
    tags = [t.strip() for t in (args.tags or "").split(",") if t.strip()]
    source = args.source or ""

    if target.exists() and not args.force:
        die(f"笔记已存在：{rel.as_posix()}\n"
            f"    改用 append 追加章节，或加 --force 覆盖（会先备份）。")

    body = read_body(args.body)
    if not body.strip():
        die("正文为空：请用 --body <文件> 或通过 stdin 传入内容")

    title = args.title or rel.stem
    header = f"# {title}\n\n"
    if body.lstrip().startswith("# "):
        header = ""  # 正文自带 H1，不重复

    fm = build_frontmatter(tags=tags, domain=args.domain, summary=args.summary,
                           source=source, status=args.status,
                           aliases=[a.strip() for a in (args.aliases or "").split(",") if a.strip()])

    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        backup = target.with_suffix(f".bak-{_dt.datetime.now():%Y%m%d%H%M%S}.md")
        target.rename(backup)
        warn(f"已备份旧文件：{backup.name}")

    text = fm + "\n" + header + body.rstrip() + "\n"
    target.write_text(text, encoding="utf-8")
    ok(f"已写入：{rel.as_posix()}")

    if args.index:
        update_index(vault, target.parent, rel.stem)


def read_body(arg: str | None) -> str:
    if not arg or arg == "-":
        if sys.stdin.isatty():
            return ""
        return sys.stdin.read()
    p = Path(arg)
    if not p.is_file():
        die(f"正文文件不存在：{p}")
    return p.read_text(encoding="utf-8", errors="replace")


def cmd_append(args) -> None:
    vault = resolve_vault(args.vault)
    rel = safe_relpath(args.path)
    target = vault / rel
    if not target.exists():
        die(f"笔记不存在：{rel.as_posix()}（先用 new 创建）")

    add = read_body(args.body).strip()
    if not add:
        die("追加内容为空")

    text = target.read_text(encoding="utf-8")
    fm, body, _ = split_frontmatter(text)

    heading = args.heading or ""
    block = (heading + "\n\n" if heading else "") + add

    if heading and re.search(r"^" + re.escape(heading) + r"\s*$", body, re.M):
        die(f"章节已存在：{heading}（避免重复追加，请改用新的标题或手工合并）")

    new_text = text.rstrip() + "\n\n" + block.rstrip() + "\n"
    new_text = re.sub(r"(?m)^updated:.*$", f"updated: {_dt.date.today().isoformat()}", new_text, count=1)
    target.write_text(new_text, encoding="utf-8")
    ok(f"已追加到：{rel.as_posix()}")


# ---------------------------------------------------------------- 索引页

def index_block(folder: Path, vault: Path) -> str:
    rows = []
    for p in sorted(folder.glob("*.md")):
        if p.name == INDEX_NAME:
            continue
        fm, _, _ = split_frontmatter(p.read_text(encoding="utf-8", errors="replace"))
        summary = fm_summary(fm)
        tags = fm.get("tags") if isinstance(fm.get("tags"), list) else []
        tag_str = " ".join(f"`{t}`" for t in tags[:3])
        entry = f"- [[{p.stem}]]"
        if summary:
            entry += f" — {summary}"
        if tag_str:
            entry += f"　{tag_str}"
        rows.append(entry)

    subdirs = sorted(d for d in folder.iterdir()
                     if d.is_dir() and not d.name.startswith(".")) if folder.is_dir() else []
    lines = [AUTO_START, f"<!-- 由 note.py 自动维护，手写内容请放在区块外 -->", ""]

    # 返回上级：上级目录也有索引页时才加，避免死链
    parent = folder.parent
    if folder != vault and parent != vault and (parent / INDEX_NAME).exists():
        prel = parent.relative_to(vault).as_posix()
        lines += [f"⬆ 上级：[[{prel}/{Path(INDEX_NAME).stem}|{parent.name}]]", ""]

    if rows:
        lines += rows
    else:
        lines.append("_（本目录暂无笔记）_")
    if subdirs:
        lines.append("")
        stem = Path(INDEX_NAME).stem
        for d in subdirs:
            n = len([x for x in d.rglob("*.md") if x.name != INDEX_NAME])
            lines.append(f"- 📁 [[{d.name}/{stem}|{d.name}]]　{n} 篇")
    lines += ["", AUTO_END]
    return "\n".join(lines)


def sync_auto_header(text: str, folder_name: str) -> str:
    """目录改名后同步索引页标题。只改自动生成的痕迹，不动用户手写内容。"""
    m = re.search(r"^# (.+)$", text, re.M)
    if not m:
        return text
    old = m.group(1).strip()
    if old == folder_name:
        return text
    auto_summary = f"summary: {old} 目录索引"
    if auto_summary not in text:
        return text  # 标题被用户改过，尊重
    text = re.sub(r"^# .+$", f"# {folder_name}", text, count=1, flags=re.M)
    text = text.replace(f"{old} 目录索引", f"{folder_name} 目录索引")
    text = text.replace(f"{old} 下的知识点汇总", f"{folder_name} 下的知识点汇总")
    return text


def update_index(vault: Path, folder: Path, focus_stem: str | None = None) -> None:
    idx = folder / INDEX_NAME
    block = index_block(folder, vault)

    if idx.exists():
        text = sync_auto_header(idx.read_text(encoding="utf-8"), folder.name)
        if AUTO_START in text and AUTO_END in text:
            pre = text.split(AUTO_START)[0]
            post = text.split(AUTO_END, 1)[1]
            text = pre.rstrip() + "\n\n" + block + "\n" + post.lstrip("\n")
            text = re.sub(r"(?m)^updated:.*$", f"updated: {_dt.date.today().isoformat()}", text, count=1)
            idx.write_text(text.rstrip() + "\n", encoding="utf-8")
            ok(f"索引已更新：{idx.relative_to(vault).as_posix()}")
            return
        # 已存在但没有区块 → 追加区块，不破坏手写内容
        idx.write_text(text.rstrip() + "\n\n" + block + "\n", encoding="utf-8")
        ok(f"索引已追加区块：{idx.relative_to(vault).as_posix()}")
        return

    title = folder.name
    fm = build_frontmatter(tags=["索引"], domain="", summary=f"{title} 目录索引")
    content = (fm + "\n" + f"# {title}\n\n"
               + "> [!abstract] 这一页是什么\n"
               + f"> {title} 下的知识点汇总。按主题浏览，或回到上级索引。\n\n"
               + block + "\n")
    idx.write_text(content, encoding="utf-8")
    ok(f"已创建索引：{idx.relative_to(vault).as_posix()}")


def cmd_index(args) -> None:
    vault = resolve_vault(args.vault)
    folder = vault / safe_relpath(args.folder).parent if args.folder.endswith(".md") else vault / Path(args.folder.replace("\\", "/"))
    if not folder.is_dir():
        die(f"目录不存在：{folder}")
    update_index(vault, folder)


# ---------------------------------------------------------------- lint

WIKILINK = re.compile(r"\[\[([^\[\]\|#]+)(?:#[^\[\]\|]*)?(?:\|[^\[\]]*)?\]\]")
HTML_TAG = re.compile(r"</?[a-zA-Z][^>]*>")


def lint_text(text: str, vault: Path | None = None, stem: str = "",
              is_index: bool = False, is_journal: bool = False) -> list[tuple[str, int, str]]:
    issues: list[tuple[str, int, str]] = []

    if not text.startswith("---"):
        issues.append(("error", 1, "缺少 frontmatter（Properties）"))
        fm, body, offset = {}, text, 0
    else:
        fm, body, offset = split_frontmatter(text)
        if not fm:
            issues.append(("error", 1, "frontmatter 未正确闭合（需要单独一行 --- 收尾）"))

    if fm:
        tags = fm.get("tags")
        if not tags:
            issues.append(("error", 2, "frontmatter 缺少 tags"))
        if not fm.get("created"):
            issues.append(("warn", 2, "frontmatter 缺少 created"))
        if not fm.get("domain") and not is_index and not is_journal:
            issues.append(("warn", 2, "frontmatter 缺少 domain"))
        if not fm_summary(fm) and not is_journal:
            issues.append(("warn", 2, "frontmatter 缺少 summary（索引页会缺摘要）"))

    lines = body.splitlines()
    # 行号映射：body 第 0 行对应全文第 offset+1 行
    def L(i: int) -> int:
        return offset + i + 1

    in_fence = False
    fence_start = 0
    fence_lang = ""
    h1 = []
    h2 = []
    prev_heading_level = 0
    for i, line in enumerate(lines):
        stripped = line.strip()

        # 代码块
        if stripped.startswith("```") or stripped.startswith("~~~"):
            if not in_fence:
                in_fence = True
                fence_start = i
                fence_lang = stripped[3:].strip().lower()
                fence_body = []
                if not fence_lang:
                    issues.append(("warn", L(i), "代码块缺少语言标记（如 ```verilog）"))
                if i > 0 and lines[i - 1].strip():
                    issues.append(("error", L(i), "代码块前需要空行，否则不会渲染"))
            else:
                in_fence = False
                if i + 1 < len(lines) and lines[i + 1].strip():
                    issues.append(("error", L(i), "代码块后需要空行，否则后续内容会被并入代码块"))
                if fence_lang == "chart":
                    body = "\n".join(fence_body)
                    if "type:" not in body:
                        issues.append(("error", L(fence_start), "chart 块缺少 type:（不会渲染）"))
                    if "series:" not in body and "data:" not in body:
                        issues.append(("error", L(fence_start), "chart 块缺少 series/data（不会渲染）"))
            continue
        if in_fence:
            fence_body.append(line)
            continue

        # 标题
        m = re.match(r"^(#{1,6})\s+(\S.*)$", line)
        if m:
            level = len(m.group(1))
            if level == 1:
                h1.append(i)
            elif level == 2:
                h2.append(i)
            if level > 1 and prev_heading_level == 0:
                issues.append(("warn", L(i), "正文第一层标题不是 H1"))
            if prev_heading_level and level > prev_heading_level + 1:
                issues.append(("warn", L(i), f"标题层级跳跃：H{prev_heading_level} → H{level}"))
            if i + 1 < len(lines) and not lines[i + 1].strip() and not is_journal:
                nxt = next((x for x in lines[i + 1:] if x.strip()), "")
                if nxt.startswith("#"):
                    issues.append(("warn", L(i), f"空标题：{m.group(2)[:20]}"))
            prev_heading_level = level
            continue

        # callout
        if re.match(r"^\s*>\s*\[!", line):
            if i > 0 and lines[i - 1].strip() and not lines[i - 1].lstrip().startswith(">"):
                issues.append(("error", L(i), "callout 前需要空行，否则不会被识别"))
            if re.match(r"^\s*>\s*\[!\w+\]\s*$", line):
                issues.append(("warn", L(i), "callout 没有标题文本"))

        # 表格
        if re.match(r"^\s*\|.*\|\s*$", line):
            if i > 0 and lines[i - 1].strip() and not re.match(r"^\s*\|", lines[i - 1]):
                issues.append(("error", L(i), "表格前需要空行，否则不会渲染"))

        # 行尾空格 / Tab
        if line != line.rstrip():
            issues.append(("warn", L(i), "行尾多余空格"))
        if "\t" in line:
            issues.append(("warn", L(i), "包含 Tab（建议用空格缩进）"))

        # HTML
        if HTML_TAG.search(line) and "<!--" not in line:
            issues.append(("warn", L(i), "包含 HTML 标签（Obsidian 笔记建议用纯 Markdown）"))

    if in_fence:
        issues.append(("error", L(fence_start), "代码块未闭合"))

    if len(h1) == 0:
        issues.append(("error", offset + 1, "缺少 H1 标题"))
    elif len(h1) > 1:
        for i in h1[1:]:
            issues.append(("error", L(i), "多个 H1（一篇笔记只应有一个 H1）"))
    elif stem and not is_index:
        t = re.match(r"^#\s+(.+)$", lines[h1[0]]).group(1).strip()
        if t != stem:
            issues.append(("warn", L(h1[0]), f"H1 与文件名不一致：{t} ≠ {stem}"))

    # Mind Map 友好度：H2 是脑图的一级分支，太多就散成一团
    if len(h2) > 8:
        issues.append(("warn", L(h2[8]),
                       f"H2 有 {len(h2)} 个，Mind Map 会散开，建议合并到 8 个以内或拆成多篇"))

    # 连续空行
    blank = 0
    for i, line in enumerate(lines):
        blank = blank + 1 if not line.strip() else 0
        if blank == 3:
            issues.append(("warn", L(i), "连续 3 行以上空行"))

    # 双链是否可解析（含 PDF / 图片 / canvas 等非 md 附件）
    if vault is not None:
        existing = set()
        for p in vault.rglob("*"):
            if p.is_file():
                existing.add(p.stem)
                existing.add(p.name)
        for i, line in enumerate(lines):
            for target in WIKILINK.findall(line):
                # 表格里的 [[笔记\|别名]] 会带转义反斜杠，去掉再查
                t = target.strip().rstrip("\\").split("/")[-1].replace(".md", "")
                if t and t not in existing:
                    issues.append(("info", L(i), f"双链指向不存在的笔记：[[{target.strip()}]]"))

    # 结尾换行
    if not text.endswith("\n"):
        issues.append(("warn", len(text.splitlines()), "文件末尾缺少换行"))
    if text.endswith("\n\n"):
        issues.append(("warn", len(text.splitlines()), "文件末尾有多余空行"))

    return issues


# Obsidian 新建 vault 时自带的占位页，不是用户内容，检查时跳过
IGNORE_AT_ROOT = {"欢迎.md", "Welcome.md"}
# 模板目录不参与检查
SKIP_DIRS = {"_模板", "templates", "Templates"}


def _md_files(root: Path, vault: Path) -> list[Path]:
    """收集 root 下所有 md，跳过隐藏目录（.obsidian / .trash 等）与模板目录。"""
    out = []
    for p in sorted(root.rglob("*.md")):
        parts = p.relative_to(vault).parts
        if any(part.startswith(".") for part in parts):
            continue
        if any(part in SKIP_DIRS for part in parts):
            continue
        if p.parent == vault and p.name in IGNORE_AT_ROOT:
            continue
        out.append(p)
    return out


def cmd_lint(args) -> None:
    vault = resolve_vault(args.vault)
    targets = []
    for p in args.paths:
        if p.strip() in (".", "./", ""):
            targets += _md_files(vault, vault)
            continue
        d = vault / Path(p.replace("\\", "/"))
        if d.is_dir():
            targets += _md_files(d, vault)
            continue
        cand = vault / safe_relpath(p)
        if cand.is_file():
            targets.append(cand)
        else:
            die(f"找不到：{p}")
    if not targets:
        die("没有可检查的文件")

    total = {"error": 0, "warn": 0, "info": 0}
    for p in targets:
        text = p.read_text(encoding="utf-8", errors="replace")
        issues = lint_text(text, vault, p.stem,
                           is_index=(p.name == INDEX_NAME or p.name == HOME_NAME),
                           is_journal=("20-Calendar" in p.parts))
        rel = p.relative_to(vault).as_posix()
        if not issues:
            print(f"[OK] {rel}")
            continue
        print(f"\n{rel}")
        for level, line, msg in issues:
            total[level] += 1
            mark = {"error": "ERR ", "warn": "WARN", "info": "INFO"}[level]
            print(f"  {mark} L{line:<4} {msg}")

    print(f"\n合计：{total['error']} error / {total['warn']} warn / {total['info']} info")
    if total["error"]:
        sys.exit(2)


# ---------------------------------------------------------------- css

def cmd_css(args) -> None:
    vault = resolve_vault(args.vault)
    snip_dir = vault / ".obsidian" / "snippets"
    src = Path(__file__).resolve().parent.parent / "assets" / "obsidian-notes.css"
    dst = snip_dir / f"{CSS_NAME}.css"
    appearance = vault / ".obsidian" / "appearance.json"

    data = {}
    if appearance.is_file():
        try:
            data = json.loads(appearance.read_text(encoding="utf-8") or "{}")
        except Exception:
            warn("appearance.json 解析失败，将重建（原文件备份为 appearance.json.bak）")
            shutil.copy2(appearance, appearance.with_suffix(".json.bak"))
            data = {}

    enabled = [x for x in data.get("enabledCssSnippets", []) if isinstance(x, str)]

    if args.disable:
        if CSS_NAME in enabled:
            enabled.remove(CSS_NAME)
        data["enabledCssSnippets"] = enabled
        appearance.parent.mkdir(parents=True, exist_ok=True)
        appearance.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        ok(f"已停用片段 {CSS_NAME}")
        return

    if not src.is_file():
        die(f"片段文件缺失：{src}")
    snip_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)
    if CSS_NAME not in enabled:
        enabled.append(CSS_NAME)
    data["enabledCssSnippets"] = enabled
    appearance.parent.mkdir(parents=True, exist_ok=True)
    appearance.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    ok(f"已安装片段：{dst.relative_to(vault).as_posix()}")
    ok("已在 appearance.json 中启用")
    info("Obsidian 会自动热加载；若没生效，设置 → 外观 → CSS 片段 里确认开关已打开")


# ---------------------------------------------------------------- init

SKELETON = [
    ("05-Inbox", "临时收集，每周清空归位"),
    ("00-Atlas", "知识地图：知识点笔记本体，按主题分层"),
    ("10-Efforts/01-Projects", "有截止日期、有明确产出，完结后归档"),
    ("10-Efforts/02-Areas", "长期维持、无终点（学习本身、健康、职业）"),
    ("10-Efforts/03-Resources", "外部资料：课程、书、链接、别人的笔记"),
    ("20-Calendar/Daily", "每日记录"),
    ("20-Calendar/Weekly", "周复盘"),
    ("90-Archives", "已完结的项目、放弃的领域"),
]

# 需要生成索引页的目录（能直接放笔记的）
INDEX_FOLDERS = [
    "05-Inbox",
    "00-Atlas",
    "10-Efforts",
    "10-Efforts/01-Projects",
    "10-Efforts/02-Areas",
    "10-Efforts/03-Resources",
    "90-Archives",
]


def cmd_init(args) -> None:
    vault = resolve_vault(args.vault)
    if not vault.is_dir():
        die(f"vault 路径不存在：{vault}")
    created = 0
    for rel, desc in SKELETON:
        d = vault / rel
        if not d.exists():
            d.mkdir(parents=True)
            created += 1
    for rel in INDEX_FOLDERS:
        d = vault / rel
        if d.is_dir():
            update_index(vault, d)
    ok(f"vault 结构就绪：{vault}（新建 {created} 个目录）")
    info("ACE 三入口：00-Atlas 知识 / 10-Efforts 投入 / 20-Calendar 时间流")
    info("PARA 在 Efforts 内分层：01-Projects · 02-Areas · 03-Resources，完结进 90-Archives")


# ---------------------------------------------------------------- archive

def cmd_archive(args) -> None:
    """PARA 生命周期：把完结的项目/领域整体移入 90-Archives。"""
    vault = resolve_vault(args.vault)
    src = vault / Path(args.path.replace("\\", "/"))
    if not src.exists():
        die(f"找不到：{args.path}")
    if "90-Archives" in src.parts:
        die("已经在归档区里了")

    month = args.month or _dt.date.today().strftime("%Y-%m")
    dest_dir = vault / "90-Archives" / month
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / src.name
    if dest.exists():
        die(f"归档目标已存在：{dest.relative_to(vault).as_posix()}")

    parent = src.parent
    shutil.move(str(src), str(dest))
    ok(f"已归档：{src.relative_to(vault).as_posix()} → {dest.relative_to(vault).as_posix()}")

    if parent != vault and parent.is_dir():
        update_index(vault, parent)
    update_index(vault, dest_dir)
    update_index(vault, vault / "90-Archives")


# ---------------------------------------------------------------- daily（配合 periodic-notes）

_MOMENT_TOKENS = [
    ("YYYY", "%Y"), ("MMMM", "%B"), ("MMM", "%b"), ("MM", "%m"),
    ("DD", "%d"), ("dddd", "%A"), ("ddd", "%a"),
    ("HH", "%H"), ("hh", "%I"), ("mm", "%M"), ("ss", "%S"),
    ("gggg", "%G"), ("GGGG", "%G"), ("ww", "%V"), ("WW", "%V"), ("YY", "%y"),
]

DAILY_TEMPLATE = """---
tags:
  - 日志
created: {date}
updated: {date}
status: 草稿
---

# {date}

> [!abstract] 今天的主线
> （一句话说清今天推进了什么）

## 学到

## 卡住

## 明天
"""


def moment_to_strftime(fmt: str) -> str:
    """把 moment 的日期格式（periodic-notes 用的）转成 strftime。"""
    lits: list[str] = []

    def keep(m):
        lits.append(m.group(1))
        return f"\x00{len(lits) - 1}\x00"

    fmt = re.sub(r"\[([^\]]*)\]", keep, fmt)  # [W] 这类是字面量
    for a, b in _MOMENT_TOKENS:
        fmt = fmt.replace(a, b)
    for i, s in enumerate(lits):
        fmt = fmt.replace(f"\x00{i}\x00", s)
    return fmt


def periodic_daily_config(vault: Path) -> tuple[str, str, str]:
    """读 periodic-notes 的 daily 设置，保证 skill 和插件写同一个文件。"""
    cfg = vault / ".obsidian" / "plugins" / "periodic-notes" / "data.json"
    folder, fmt, tpl = "20-Calendar/Daily", "YYYY-MM-DD", ""
    if cfg.is_file():
        try:
            d = json.loads(cfg.read_text(encoding="utf-8") or "{}").get("daily") or {}
            folder = d.get("folder") or folder
            fmt = d.get("format") or fmt
            tpl = d.get("template") or ""
        except Exception:
            pass
    return folder, fmt, tpl


def insert_under(text: str, heading: str, block: str) -> str:
    """把 block 插入到指定标题下（该标题下一节之前）。标题不存在就追加新节。"""
    lines = text.splitlines()
    idx = next((i for i, ln in enumerate(lines) if ln.strip() == heading.strip()), None)
    if idx is None:
        return text.rstrip() + "\n\n" + heading.strip() + "\n\n" + block.strip() + "\n"

    level = len(heading) - len(heading.lstrip("#"))
    end = len(lines)
    for j in range(idx + 1, len(lines)):
        if re.match(r"^#{1,%d}\s" % level, lines[j].strip()):
            end = j
            break

    body = "\n".join(lines[idx + 1:end]).strip()
    section = heading.strip() + "\n\n" + (body + "\n\n" if body else "") + block.strip()
    out = lines[:idx] + section.splitlines() + [""] + lines[end:]
    return "\n".join(out).rstrip() + "\n"


def cmd_daily(args) -> None:
    vault = resolve_vault(args.vault)
    folder_rel, fmt, tpl = periodic_daily_config(vault)
    day = args.date or _dt.date.today().isoformat()
    try:
        dt = _dt.date.fromisoformat(day)
    except ValueError:
        die(f"日期格式应为 YYYY-MM-DD：{day}")

    name = dt.strftime(moment_to_strftime(fmt))
    rel = Path(folder_rel) / f"{name}.md"
    target = vault / rel

    if target.exists():
        ok(f"日记已存在：{rel.as_posix()}")
    else:
        target.parent.mkdir(parents=True, exist_ok=True)
        tpl_path = vault / tpl if tpl else None
        if tpl_path and tpl_path.is_file():
            content = tpl_path.read_text(encoding="utf-8")
            content = (content.replace("{{date}}", day)
                              .replace("{{title}}", name)
                              .replace("{{time}}", _dt.datetime.now().strftime("%H:%M")))
        else:
            content = DAILY_TEMPLATE.format(date=day)
        target.write_text(content, encoding="utf-8")
        ok(f"已创建：{rel.as_posix()}")

    add = read_body(args.body).strip() if args.body else (args.text or "").strip()
    if add:
        text = target.read_text(encoding="utf-8")
        if args.section:
            text = insert_under(text, args.section, add)
        else:
            text = text.rstrip() + "\n\n" + add + "\n"
        text = re.sub(r"(?m)^updated:.*$", f"updated: {_dt.date.today().isoformat()}", text, count=1)
        target.write_text(text, encoding="utf-8")
        ok("已追加内容" + (f"到 {args.section}" if args.section else ""))


# ---------------------------------------------------------------- home（配合 homepage）

HOME_NAME = "Home.md"


def _count_notes(folder: Path) -> int:
    return len([x for x in folder.rglob("*.md") if x.name != INDEX_NAME])


def home_block(vault: Path) -> str:
    stem = Path(INDEX_NAME).stem
    lines = [AUTO_START, "<!-- 由 note.py 自动维护，手写内容请放在区块外 -->", ""]

    atlas = vault / "00-Atlas"
    subs = [d for d in sorted(atlas.iterdir()) if d.is_dir() and not d.name.startswith(".")] if atlas.is_dir() else []
    rows = [(d, _count_notes(d)) for d in subs]
    rows = [(d, n) for d, n in rows if n > 0]
    if rows:
        lines += ["### 知识地图", ""]
        for d, n in rows:
            lines.append(f"- [[00-Atlas/{d.name}/{stem}|{d.name}]]　{n} 篇")
        lines.append("")

    efforts = vault / "10-Efforts"
    labels = {"01-Projects": "项目", "02-Areas": "领域", "03-Resources": "资料"}
    effort_lines = []
    for cat, label in labels.items():
        d = efforts / cat
        if not d.is_dir():
            continue
        for s in sorted(x for x in d.iterdir() if x.is_dir() and not x.name.startswith(".")):
            n = _count_notes(s)
            if n:
                effort_lines.append(f"- {label}：[[10-Efforts/{cat}/{s.name}/{stem}|{s.name}]]　{n} 篇")
        direct = [x for x in d.glob("*.md") if x.name != INDEX_NAME]
        for f in direct:
            effort_lines.append(f"- {label}：[[10-Efforts/{cat}/{f.stem}|{f.stem}]]")
    if effort_lines:
        lines += ["### 在做的事", ""] + effort_lines + [""]

    recent = []
    for p in vault.rglob("*.md"):
        parts = p.relative_to(vault).parts
        if p.name in (INDEX_NAME, HOME_NAME):
            continue
        if any(part.startswith(".") for part in parts) or any(part in SKIP_DIRS for part in parts):
            continue
        recent.append((p.stat().st_mtime, p))
    recent.sort(reverse=True)
    if recent:
        lines += ["### 最近更新", ""]
        for mt, p in recent[:6]:
            link = p.relative_to(vault).with_suffix("").as_posix()
            lines.append(f"- [[{link}]]　{_dt.date.fromtimestamp(mt).isoformat()}")
        lines.append("")

    lines.append(AUTO_END)
    return "\n".join(lines)


def cmd_home(args) -> None:
    vault = resolve_vault(args.vault)
    target = vault / HOME_NAME
    block = home_block(vault)
    today = _dt.date.today().isoformat()
    daily_folder, daily_fmt, _ = periodic_daily_config(vault)
    today_note = _dt.date.today().strftime(moment_to_strftime(daily_fmt))
    stem = Path(INDEX_NAME).stem

    if target.exists():
        text = target.read_text(encoding="utf-8")
        if AUTO_START in text and AUTO_END in text:
            pre = text.split(AUTO_START)[0]
            post = text.split(AUTO_END, 1)[1]
            text = pre.rstrip() + "\n\n" + block + "\n" + post.lstrip("\n")
        else:
            text = text.rstrip() + "\n\n" + block + "\n"
        text = re.sub(r"(?m)^updated:.*$", f"updated: {today}", text, count=1)
        target.write_text(text.rstrip() + "\n", encoding="utf-8")
        ok(f"首页已更新：{HOME_NAME}")
        return

    fm = build_frontmatter(tags=["索引"], summary="vault 首页：三个空间的入口", status="已掌握")
    content = (
        fm + "\n"
        + "# 首页\n\n"
        + "> [!abstract] 这个库在做什么\n"
        + "> 知识在 Atlas，做事在 Efforts，时间流在 Calendar。三者靠双链连通，本体只有一份。\n\n"
        + "## 三个入口\n\n"
        + "| 空间 | 放什么 | 入口 |\n"
        + "|---|---|---|\n"
        + f"| Atlas | 知识点本体 | [[00-Atlas/{stem}\\|知识地图]] |\n"
        + f"| Efforts | 项目、领域、资料 | [[10-Efforts/{stem}\\|在做的事]] |\n"
        + f"| Calendar | 日记、周复盘 | [[{daily_folder}/{today_note}\\|今天的日记]] |\n\n"
        + block + "\n"
    )
    target.write_text(content, encoding="utf-8")
    ok(f"首页已创建：{HOME_NAME}")


# ---------------------------------------------------------------- main

def main() -> None:
    ap = argparse.ArgumentParser(description="Obsidian 知识点笔记工具")
    ap.add_argument("--vault", "--name", dest="vault", default=None,
                    help="指定 vault：序号 / 文件夹名 / 路径（也可写在子命令后面）")

    # 让 --vault 在子命令前后都能用；SUPPRESS 避免子命令的默认值覆盖根级的值
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--vault", "--name", dest="vault", default=argparse.SUPPRESS,
                        help="指定 vault：序号 / 文件夹名 / 路径")

    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("vault", parents=[common], help="列出 vault / 设默认")
    p.add_argument("--set-default", metavar="VAULT", help="把某个 vault 设为默认")
    p.add_argument("--clear-default", action="store_true", help="清除默认 vault")
    p.set_defaults(func=cmd_vault)

    p = sub.add_parser("tree", parents=[common], help="查看目录结构")
    p.add_argument("--depth", type=int, default=2)
    p.set_defaults(func=cmd_tree)

    p = sub.add_parser("search", parents=[common], help="搜索既有笔记")
    p.add_argument("query")
    p.add_argument("--content", action="store_true", help="同时搜索正文")
    p.add_argument("--limit", type=int, default=10)
    p.set_defaults(func=cmd_search)

    p = sub.add_parser("new", parents=[common], help="新建笔记")
    p.add_argument("path")
    p.add_argument("--title")
    p.add_argument("--tags", default="")
    p.add_argument("--domain", default="")
    p.add_argument("--summary", default="")
    p.add_argument("--source", default="")
    p.add_argument("--status", default="待复习")
    p.add_argument("--aliases", default="")
    p.add_argument("--body", help="正文文件，- 表示 stdin")
    p.add_argument("--force", action="store_true")
    p.add_argument("--index", action="store_true", help="同时更新所在目录索引")
    p.set_defaults(func=cmd_new)

    p = sub.add_parser("append", parents=[common], help="追加章节")
    p.add_argument("path")
    p.add_argument("--heading", default="")
    p.add_argument("--body")
    p.set_defaults(func=cmd_append)

    p = sub.add_parser("lint", parents=[common], help="检查排版")
    p.add_argument("paths", nargs="+")
    p.set_defaults(func=cmd_lint)

    p = sub.add_parser("index", parents=[common], help="重建目录索引")
    p.add_argument("folder")
    p.set_defaults(func=cmd_index)

    p = sub.add_parser("css", parents=[common], help="安装/停用排版片段")
    p.add_argument("--disable", action="store_true")
    p.set_defaults(func=cmd_css)

    p = sub.add_parser("init", parents=[common], help="初始化 vault 目录结构（ACE + PARA）")
    p.set_defaults(func=cmd_init)

    p = sub.add_parser("archive", parents=[common], help="归档完结的项目/领域到 90-Archives")
    p.add_argument("path")
    p.add_argument("--month", help="归档前缀，默认 YYYY-MM")
    p.set_defaults(func=cmd_archive)

    p = sub.add_parser("daily", parents=[common], help="创建/打开今天的日记（跟随 periodic-notes 设置）")
    p.add_argument("--date", help="指定日期 YYYY-MM-DD，默认今天")
    p.add_argument("--text", help="追加一行文字")
    p.add_argument("--section", help='追加到指定标题下，如 "## 学到"')
    p.add_argument("--body", help="追加内容文件，- 表示 stdin")
    p.set_defaults(func=cmd_daily)

    p = sub.add_parser("home", parents=[common], help="生成/更新 Home.md 首页")
    p.set_defaults(func=cmd_home)

    args = ap.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
