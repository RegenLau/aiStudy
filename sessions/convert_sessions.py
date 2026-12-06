#!/usr/bin/env python3
"""Convert Claude desktop session exports in this folder into Markdown transcripts and Droid session files."""
import json
import re
import sys
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROJECT_CWD = str(HERE.parent)
DROID_DIR = Path.home() / ".factory" / "sessions" / PROJECT_CWD.replace("/", "-")
# Fixed namespace so rerunning the script overwrites the same Droid session instead of creating duplicates.
NAMESPACE = uuid.UUID("7d4f1c2e-9a51-4b8e-8c33-2f6a0d1e5b77")
SKIPPED_TOOLS = {"mcp__ccd_turn__update_plan", "mcp__ccd_turn__wrap_up", "SendUserFile"}


def clean_user_text(text):
    text = re.sub(r"</?pasted_content[^>]*>", "", text)
    return text.strip()


def load_turns(transcript):
    """Return [{'role','timestamp','parts'}]; parts are ('text', str) or ('file', path, content)."""
    turns = []
    for line in transcript.open(encoding="utf-8"):
        try:
            o = json.loads(line)
        except json.JSONDecodeError:
            continue
        if o.get("type") not in ("user", "assistant") or o.get("isSidechain"):
            continue
        content = (o.get("message") or {}).get("content")
        role = o["type"]
        parts = []
        if role == "user":
            # Tool results and injected context come back as user records; only plain prompts are human turns.
            if not isinstance(content, str) or o.get("turnOrigin") not in (None, "human"):
                continue
            text = clean_user_text(content)
            if text:
                parts.append(("text", text))
        else:
            for block in content if isinstance(content, list) else []:
                kind = block.get("type")
                if kind == "text" and block.get("text", "").strip():
                    parts.append(("text", block["text"].strip()))
                elif kind == "tool_use" and block.get("name") == "Write":
                    inp = block.get("input", {})
                    parts.append(("file", inp.get("file_path", ""), inp.get("content", "")))
                elif kind == "tool_use" and block.get("name") not in SKIPPED_TOOLS:
                    parts.append(("text", f"（调用了工具 `{block.get('name')}`）"))
        if not parts:
            continue
        if turns and turns[-1]["role"] == role == "assistant":
            turns[-1]["parts"].extend(parts)
        else:
            turns.append({"role": role, "timestamp": o.get("timestamp"), "parts": parts})
    return turns


def demote_headings(text, levels=2):
    out, in_fence = [], False
    for line in text.split("\n"):
        if line.lstrip().startswith(("```", "~~~")):
            in_fence = not in_fence
        elif not in_fence and re.match(r"#{1,6} ", line):
            hashes = len(line) - len(line.lstrip("#"))
            line = "#" * min(6, hashes + levels) + line[hashes:]
        out.append(line)
    return "\n".join(out)


def to_markdown(title, meta, turns):
    out = [f"# {title}", "", f"- 来源：Claude 桌面端会话导出（`{meta.get('cliSessionId', '')}`）",
           f"- 模型：{meta.get('model', '未知')}", f"- 原工作目录：`{meta.get('cwd', '')}`", "", "---", ""]
    n = 0
    for t in turns:
        ts = (t["timestamp"] or "")[:16].replace("T", " ")
        if t["role"] == "user":
            n += 1
            out += [f"## 第 {n} 轮 · 用户（{ts} UTC）", ""]
        else:
            out += ["### AI 回复", ""]
        for p in t["parts"]:
            if p[0] == "text":
                out += [demote_headings(p[1]) if t["role"] == "assistant" else p[1], ""]
            else:
                out += ["<details>", f"<summary>AI 生成的文件：<code>{p[1]}</code>（点击展开）</summary>", "",
                        demote_headings(p[2]), "", "</details>", ""]
        out += ["---", ""]
    return "\n".join(out)


def part_text(p):
    if p[0] == "text":
        return p[1]
    return f"（当时创建了文件 `{p[1]}`，内容如下）\n\n{p[2]}"


def to_droid(session_id, title, turns, template_start):
    start = {"type": "session_start", "id": session_id, "title": title, "isSessionTitleManuallySet": True,
             "version": 2, "cwd": PROJECT_CWD}
    for key in ("owner", "organizationId", "hostId"):
        if key in template_start:
            start[key] = template_start[key]
    lines = [start]
    parent = None
    for seq, t in enumerate(turns):
        mid = str(uuid.uuid5(NAMESPACE, f"{session_id}:{seq}"))
        rec = {"type": "message", "id": mid, "timestamp": t["timestamp"],
               "message": {"role": t["role"], "content": [{"type": "text", "text": "\n\n".join(part_text(p) for p in t["parts"])}]},
               "seq": seq}
        if parent:
            rec["parentId"] = parent
        lines.append(rec)
        parent = mid
    return "\n".join(json.dumps(x, ensure_ascii=False) for x in lines) + "\n"


def find_template_start():
    for f in sorted(DROID_DIR.glob("*.jsonl")):
        try:
            first = json.loads(f.open(encoding="utf-8").readline())
        except (json.JSONDecodeError, OSError):
            continue
        if first.get("type") == "session_start" and first.get("owner"):
            return first
    return {}


def main():
    write_droid = "--no-droid" not in sys.argv
    template = find_template_start()
    for folder in sorted(p for p in HERE.iterdir() if p.is_dir()):
        transcript = folder / "transcript.jsonl"
        if not transcript.exists():
            continue
        meta = json.loads((folder / "metadata.json").read_text(encoding="utf-8"))
        title = meta.get("title") or folder.name
        turns = load_turns(transcript)
        md_path = HERE / f"{folder.name}.md"
        md_path.write_text(to_markdown(title, meta, turns), encoding="utf-8")
        print(f"Markdown: {md_path} ({sum(t['role'] == 'user' for t in turns)} 轮)")
        if write_droid:
            sid = str(uuid.uuid5(NAMESPACE, meta.get("cliSessionId", folder.name)))
            DROID_DIR.mkdir(parents=True, exist_ok=True)
            (DROID_DIR / f"{sid}.jsonl").write_text(to_droid(sid, f"[导入] {title}", turns, template), encoding="utf-8")
            settings = {"model": meta.get("model", "claude-opus-5-5"), "reasoningEffort": "high",
                        "interactionMode": "auto", "autonomyLevel": "medium", "autonomyMode": "auto-medium"}
            (DROID_DIR / f"{sid}.settings.json").write_text(json.dumps(settings, indent=2), encoding="utf-8")
            print(f"Droid 会话: {DROID_DIR / (sid + '.jsonl')}")


if __name__ == "__main__":
    main()
