#!/usr/bin/env python3
"""把学习记录生成阅读网站。

Markdown 文件是正本。网站每次都从头生成到 .site-build/，不要手动修改生成结果，也不要提交它。

用法：
  python3 tools/build_site.py           生成网站到 .site-build/site
  python3 tools/build_site.py --serve   生成后在 http://localhost:8000 本地预览
需要先安装 Zensical：pip install "zensical>=0.1,<0.2"
"""
import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUILD = ROOT / ".site-build"
DOCS = BUILD / "docs"
SITE_URL = "https://regenlau.github.io/aiStudy/"
REPO_URL = "https://github.com/RegenLau/aiStudy"
TOP_PAGES = ["进度.md", "学习路线.md"]
SECTIONS = ["课程", "问答", "练习"]

# 只要写了 markdown_extensions，Zensical 就不再用它的默认扩展，所以这里沿用 Zensical 0.1 的默认设置并调整两处：
# 1. toc 的锚点规则保留中文，避免按 GitHub 规则写的 #第-1-步… 失效；
# 2. 不启用 pymdownx.betterem，避免中文括号紧邻粗体（如 **下一课（...）**会讲）渲染出原始 **。
MARKDOWN_EXTENSIONS = {
    "abbr": {},
    "admonition": {},
    "attr_list": {},
    "def_list": {},
    "footnotes": {},
    "md_in_html": {},
    "toc": {
        "permalink": True,
        "title": "页面导航",
        "slugify": {"object": "pymdownx.slugs.slugify", "kwds": {"case": "lower"}},
    },
    "pymdownx.arithmatex": {"generic": True},
    "pymdownx.caret": {},
    "pymdownx.details": {},
    "pymdownx.emoji": {
        "emoji_generator": "zensical.extensions.emoji.to_svg",
        "emoji_index": "zensical.extensions.emoji.twemoji",
    },
    "pymdownx.highlight": {"anchor_linenums": True, "line_spans": "__span", "pygments_lang_class": True},
    "pymdownx.inlinehilite": {},
    "pymdownx.keys": {},
    "pymdownx.magiclink": {},
    "pymdownx.mark": {},
    "pymdownx.smartsymbols": {},
    "pymdownx.superfences": {"custom_fences": [{"name": "mermaid", "class": "mermaid"}]},
    "pymdownx.tabbed": {"alternate_style": True, "combine_header_slug": True},
    "pymdownx.tasklist": {"custom_checkbox": True},
    "pymdownx.tilde": {},
}

SITE_CSS = ROOT / "tools" / "site.css"
HOME_CSS = ROOT / "tools" / "home.css"
ASSETS_DIR = ROOT / "tools" / "assets"
OVERRIDES_DIR = ROOT / "tools" / "overrides"

THEME_PALETTE = [
    {
        "media": "(prefers-color-scheme)",
        "toggle": {"icon": "lucide/sun-moon", "name": "当前跟随系统，点击切换到浅色模式"},
    },
    {
        "media": "(prefers-color-scheme: light)",
        "scheme": "default",
        "toggle": {"icon": "lucide/sun", "name": "当前浅色模式，点击切换到深色模式"},
    },
    {
        "media": "(prefers-color-scheme: dark)",
        "scheme": "slate",
        "toggle": {"icon": "lucide/moon", "name": "当前深色模式，点击跟随系统"},
    },
]


def natural_key(path):
    # "0-10" 要排在 "0-2" 后面
    return [int(part) if part.isdigit() else part for part in re.split(r"(\d+)", path.name)]


def page_title(md_file):
    for line in md_file.read_text(encoding="utf-8").splitlines():
        if line.startswith("# "):
            return line[2:].strip()
    return md_file.stem


def html_title(html_file):
    match = re.search(r"<title>(.*?)</title>", html_file.read_text(encoding="utf-8"), re.S)
    return match.group(1).strip() if match else html_file.stem


def section_title(folder):
    return re.sub(r"^阶段(\d+)-", r"阶段 \1：", folder.name)


LIST_ITEM_RE = re.compile(r"^\s*(?:[-*+]|\d+\.)\s+")
FENCE_RE = re.compile(r"^\s*(`{3,}|~{3,})")


def normalize_markdown(md_file):
    """构建期规范化副本 Markdown（不改动源码仓正本），抹平 GitHub/Obsidian 与 Python-Markdown 的渲染差异。"""
    text = md_file.read_text(encoding="utf-8")
    # 1. 目录链接指向生成的 index.md
    text = re.sub(r"\]\(((?!https?:)[^)\s#]+/)\)", r"](\1index.md)", text)

    lines = text.splitlines()

    # 2. 保留课头元信息卡（紧跟 H1 的第一个引用块）内的单换行，并防止 ISO 日期在窄屏断行
    h1_idx = next((i for i, line in enumerate(lines) if line.startswith("# ")), None)
    if h1_idx is not None:
        i = h1_idx + 1
        while i < len(lines) and not lines[i].strip():
            i += 1
        if i < len(lines) and lines[i].startswith(">"):
            end = i
            while end < len(lines) and lines[end].startswith(">"):
                end += 1
            for k in range(i, end):
                lines[k] = re.sub(r"\b(\d{4}-\d{2}-\d{2})\b", r'<span class="meta-date">\1</span>', lines[k])
            for k in range(i, end - 1):
                cur_body = lines[k][1:].strip()
                nxt_body = lines[k + 1][1:].strip()
                if cur_body and nxt_body and not lines[k].endswith("  "):
                    lines[k] = lines[k] + "  "

    # 3. 为无前置空行的紧凑列表补空行，防止 Python-Markdown 把列表项合并进上一段
    out = []
    in_fence = False
    fence_char = ""
    for line in lines:
        fence_match = FENCE_RE.match(line)
        if fence_match:
            marker = fence_match.group(1)[0]
            if not in_fence:
                in_fence = True
                fence_char = marker
            elif marker == fence_char:
                in_fence = False
                fence_char = ""
            out.append(line)
            continue

        if not in_fence and LIST_ITEM_RE.match(line) and out:
            prev = out[-1]
            prev_stripped = prev.strip()
            is_plain_para = (
                bool(prev_stripped)
                and not LIST_ITEM_RE.match(prev)
                and not prev.startswith(("  ", "\t"))
                and not prev_stripped.startswith(("#", ">", "|", "<", "---", "***", "___"))
            )
            if is_plain_para:
                out.append("")
        out.append(line)

    normalized = "\n".join(out) + ("\n" if text.endswith("\n") else "")
    if normalized != md_file.read_text(encoding="utf-8"):
        md_file.write_text(normalized, encoding="utf-8")


def parse_roadmap_stages():
    """从 学习路线.md 的总览表解析全部编号阶段，作为网站课程导航的唯一真相源。"""
    roadmap = ROOT / "学习路线.md"
    stages = []
    if not roadmap.exists():
        return stages
    in_overview = False
    for line in roadmap.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if stripped.startswith("## "):
            in_overview = stripped == "## 总览"
            continue
        if not in_overview or not stripped.startswith("|"):
            continue
        cols = [c.strip() for c in stripped.strip("|").split("|")]
        if len(cols) >= 4 and cols[0].isdigit():
            stages.append({
                "num": int(cols[0]),
                "module": cols[1],
                "question": cols[2],
                "output": cols[3],
            })
    return sorted(stages, key=lambda s: s["num"])


def stage_folder_num(folder):
    match = re.match(r"^阶段(\d+)-", folder.name)
    return int(match.group(1)) if match else None


def prepare_courses(courses_dir):
    """按 学习路线.md 补齐全部阶段目录页，并生成 /课程/index.md 总目录。"""
    stages = parse_roadmap_stages()
    existing = {}
    for child in courses_dir.iterdir():
        if child.is_dir():
            num = stage_folder_num(child)
            if num is not None:
                existing[num] = child

    rows = []
    stage_entries = []
    handled_folders = set()
    for stage in stages:
        num = stage["num"]
        module = stage["module"]
        label = f"阶段 {num}：{module}"
        if num in existing:
            folder = existing[num]
            ensure_index(folder)
            lessons = [
                c for c in sorted(folder.iterdir(), key=natural_key)
                if c.suffix == ".md" and c.name != "index.md"
            ]
            demos = [c for c in folder.iterdir() if c.suffix == ".html"]
            if lessons and all(c.name.startswith("旧版-") for c in lessons):
                status = f"旧版草稿 {len(lessons)} 课"
            elif demos:
                status = f"已有 {len(lessons)} 课、{len(demos)} 演示"
            else:
                status = f"已有 {len(lessons)} 课"
        else:
            slug = re.sub(r"\s+", "", module)
            folder = courses_dir / f"阶段{num}-{slug}"
            folder.mkdir(parents=True, exist_ok=True)
            lines = [
                f"# {label}",
                "",
                "> 状态：待学习 ｜ 完整计划见 [学习路线](../../学习路线.md) ｜ 当前进展见 [学习进度](../../进度.md)",
                "",
                "本阶段尚未开始授课，下面是从 [学习路线](../../学习路线.md) 同步的阶段规划。正式讲课并写入课程文件后，这里会自动切换为课程列表。",
                "",
                "## 本阶段规划",
                "",
                "| 维度 | 内容 |",
                "|---|---|",
                f"| **核心问题** | {stage['question']} |",
                f"| **PM 产出** | {stage['output']} |",
                "",
            ]
            (folder / "index.md").write_text("\n".join(lines), encoding="utf-8")
            lessons = []
            status = "待学习"

        handled_folders.add(folder.name)
        rel_index = (folder / "index.md").relative_to(DOCS).as_posix()
        rows.append(f"| [{label}]({folder.name}/index.md) | {stage['question']} | {status} |")
        if lessons:
            stage_entries.append({
                label: [rel_index, *[c.relative_to(DOCS).as_posix() for c in lessons]]
            })
        else:
            stage_entries.append({label: rel_index})

    # 若存在未在路线表中的额外子目录，按自然顺序附在末尾
    for child in sorted(courses_dir.iterdir(), key=natural_key):
        if child.is_dir() and child.name not in handled_folders:
            stage_entries.append({section_title(child): nav_for(child)})

    index_lines = [
        "# 课程目录",
        "",
        "> 按 [学习路线](../学习路线.md) 展示全部阶段（阶段 0 至阶段 8），当前学到哪里见 [学习进度](../进度.md)。",
        "",
        "| 阶段 | 核心问题 | 状态 |",
        "|---|---|---|",
        *rows,
        "",
    ]
    (courses_dir / "index.md").write_text("\n".join(index_lines), encoding="utf-8")
    return [(courses_dir / "index.md").relative_to(DOCS).as_posix(), *stage_entries]


def ensure_index(folder):
    """每个文件夹都需要 index.md 作为分组首页。有 README.md 就用它，没有就自动生成目录页。"""
    index = folder / "index.md"
    readme = folder / "README.md"
    if readme.exists():
        readme.rename(index)
    if not index.exists():
        lines = [f"# {section_title(folder)}", ""]
        for child in sorted(folder.iterdir(), key=natural_key):
            if child.is_dir():
                lines.append(f"- [{section_title(child)}]({child.name}/index.md)")
            elif child.suffix == ".md" and child.name != "index.md":
                lines.append(f"- [{page_title(child)}]({child.name})")
            elif child.suffix == ".html":
                lines.append(f"- [{html_title(child)}]({child.name})")
        index.write_text("\n".join(lines) + "\n", encoding="utf-8")


def nav_for(folder):
    ensure_index(folder)
    entries = [(folder / "index.md").relative_to(DOCS).as_posix()]
    for child in sorted(folder.iterdir(), key=natural_key):
        if child.is_dir():
            entries.append({section_title(child): nav_for(child)})
        elif child.suffix == ".md" and child.name != "index.md":
            entries.append(child.relative_to(DOCS).as_posix())
    return entries


def toml_value(value):
    # TOML 1.0 不允许内联表跨行，所以全部写成单行
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, list):
        return "[" + ", ".join(toml_value(v) for v in value) + "]"
    if isinstance(value, dict):
        return "{ " + ", ".join(f"{json.dumps(k, ensure_ascii=False)} = {toml_value(v)}" for k, v in value.items()) + " }"
    raise TypeError(value)


def prepare():
    shutil.rmtree(BUILD, ignore_errors=True)
    DOCS.mkdir(parents=True)
    readme_text = (ROOT / "README.md").read_text(encoding="utf-8")
    (DOCS / "index.md").write_text("---\ntemplate: home.html\n---\n\n" + readme_text, encoding="utf-8")
    for name in TOP_PAGES:
        shutil.copy(ROOT / name, DOCS / name)
    for name in SECTIONS:
        shutil.copytree(ROOT / name, DOCS / name, ignore=shutil.ignore_patterns(".DS_Store"))
    assets_dir = DOCS / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)
    if SITE_CSS.exists():
        shutil.copy(SITE_CSS, assets_dir / "site.css")
    if HOME_CSS.exists():
        shutil.copy(HOME_CSS, assets_dir / "home.css")
    if ASSETS_DIR.exists():
        for asset in ASSETS_DIR.iterdir():
            if asset.is_file() and asset.name != ".DS_Store":
                shutil.copy(asset, assets_dir / asset.name)
    if OVERRIDES_DIR.exists():
        shutil.copytree(OVERRIDES_DIR, BUILD / "overrides", ignore=shutil.ignore_patterns(".DS_Store"))
    course_nav = prepare_courses(DOCS / "课程")
    nav = [{"首页": "index.md"}, *TOP_PAGES]
    for name in SECTIONS:
        if name == "课程":
            nav.append({name: course_nav})
        else:
            nav.append({name: nav_for(DOCS / name)})
    for md_file in DOCS.rglob("*.md"):
        normalize_markdown(md_file)
    project = {
        "site_name": "跟着 AI 学 AI",
        "site_description": "一位 AI 产品经理的系统学习记录",
        "site_url": SITE_URL,
        "repo_url": REPO_URL,
        "repo_name": "RegenLau/aiStudy",
        "edit_uri": "blob/main/",
        "docs_dir": "docs",
        "site_dir": "site",
        # 演示页是和课程放在一起的 HTML 文件，用 .html 形式的地址，课程里的相对链接才不会错位
        "use_directory_urls": False,
        "extra_css": ["assets/site.css"],
        "nav": nav,
    }
    theme = {
        "language": "zh",
        "custom_dir": "overrides",
        "favicon": "assets/favicon.png",
        "font": False,
        "features": [
            "navigation.indexes",
            "navigation.sections",
            "navigation.expand",
            "navigation.path",
            "navigation.footer",
            "navigation.top",
            "navigation.tracking",
            "toc.follow",
            "search.highlight",
            "content.code.copy",
        ],
    }
    lines = ["[project]"] + [f"{k} = {toml_value(v)}" for k, v in project.items()]
    lines += ["", "[project.theme]"] + [f"{k} = {toml_value(v)}" for k, v in theme.items()]
    for entry in THEME_PALETTE:
        lines.append("")
        lines.append("[[project.theme.palette]]")
        for k, v in entry.items():
            lines.append(f"{k} = {toml_value(v)}")
    lines += ["", "[project.markdown_extensions]"]
    lines += [f"{json.dumps(k)} = {toml_value(v)}" for k, v in MARKDOWN_EXTENSIONS.items()]
    (BUILD / "zensical.toml").write_text("\n".join(lines) + "\n", encoding="utf-8")


def zensical():
    found = shutil.which("zensical") or shutil.which("zensical", path=str(Path(sys.executable).parent))
    if not found:
        sys.exit('找不到 zensical，请先运行：pip install "zensical>=0.1,<0.2"')
    return found


def main():
    parser = argparse.ArgumentParser(description="生成学习记录的阅读网站")
    parser.add_argument("--serve", action="store_true", help="生成后启动本地预览")
    args = parser.parse_args()
    prepare()
    command = [zensical(), "serve"] if args.serve else [zensical(), "build", "--clean", "--strict"]
    sys.exit(subprocess.run(command, cwd=BUILD).returncode)


if __name__ == "__main__":
    main()
