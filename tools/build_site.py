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

# 只要写了 markdown_extensions，Zensical 就不再用它的默认扩展，所以这里照抄 Zensical 0.1 的默认设置，
# 只改了一处：toc 的锚点规则。默认规则会丢掉中文，课程目录里按 GitHub 规则写的 #第-1-步… 就会失效。
MARKDOWN_EXTENSIONS = {
    "abbr": {},
    "admonition": {},
    "attr_list": {},
    "def_list": {},
    "footnotes": {},
    "md_in_html": {},
    "toc": {"permalink": True, "slugify": {"object": "pymdownx.slugs.slugify", "kwds": {"case": "lower"}}},
    "pymdownx.arithmatex": {"generic": True},
    "pymdownx.betterem": {},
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


def fix_directory_links(md_file):
    # 仓库里写 [课程](课程/) 方便在 GitHub 上看目录；网站里目录要指向生成的 index.md
    text = md_file.read_text(encoding="utf-8")
    fixed = re.sub(r"\]\(((?!https?:)[^)\s#]+/)\)", r"](\1index.md)", text)
    if fixed != text:
        md_file.write_text(fixed, encoding="utf-8")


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
    shutil.copy(ROOT / "README.md", DOCS / "index.md")
    for name in TOP_PAGES:
        shutil.copy(ROOT / name, DOCS / name)
    for name in SECTIONS:
        shutil.copytree(ROOT / name, DOCS / name, ignore=shutil.ignore_patterns(".DS_Store"))
    for md_file in DOCS.rglob("*.md"):
        fix_directory_links(md_file)

    nav = [{"首页": "index.md"}, *TOP_PAGES]
    nav += [{name: nav_for(DOCS / name)} for name in SECTIONS]
    project = {
        "site_name": "跟着 AI 学 AI",
        "site_description": "一位 AI 产品经理的系统学习记录",
        "site_url": SITE_URL,
        "repo_url": REPO_URL,
        "repo_name": "RegenLau/aiStudy",
        "docs_dir": "docs",
        "site_dir": "site",
        # 演示页是和课程放在一起的 HTML 文件，用 .html 形式的地址，课程里的相对链接才不会错位
        "use_directory_urls": False,
        "nav": nav,
    }
    theme = {
        "language": "zh",
        "features": [
            "navigation.indexes",
            "navigation.sections",
            "navigation.expand",
            "navigation.footer",
            "navigation.top",
            "search.highlight",
            "content.code.copy",
        ],
    }
    lines = ["[project]"] + [f"{k} = {toml_value(v)}" for k, v in project.items()]
    lines += ["", "[project.theme]"] + [f"{k} = {toml_value(v)}" for k, v in theme.items()]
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
