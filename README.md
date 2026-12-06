# 跟着 AI 学 AI

一位 AI 产品经理的系统学习记录：从提示词工程一路学到 AI 产品的工程化。

**阅读网站**：[https://regenlau.github.io/aiStudy/](https://regenlau.github.io/aiStudy/)（有导航和中文搜索，课程里的互动演示页也要在这里打开）

## 从哪里开始看

- [进度](进度.md)：学到哪了、下一步是什么、做过哪些决定
- [学习路线](学习路线.md)：完整路线和各阶段的课程表
- [课程](课程/)：每课一个文件，按阶段分文件夹
- [问答](问答/)：课程之外的提问
- [练习](练习/)：练习的过程和结果

## 换客户端或换电脑后怎么接着学

- **能读本地文件的 AI 工具**（Droid、Claude Code、Codex、Cursor 等）：打开这个文件夹，说"继续学习"。AI 会按 `AGENTS.md` 的要求，先读进度再接着讲，讲完后把新课存回来。
- **网页版聊天**（ChatGPT、Claude 等）：上传 `AGENTS.md` 和 `进度.md`，说"继续学习"。讲完后把 AI 输出的课程和进度改动存回这个文件夹。
- **换电脑**：`git clone https://github.com/RegenLau/aiStudy.git`，之后每次开始学习前先 `git pull`。
- **用 Obsidian 阅读**：在 Obsidian 里选"打开文件夹作为仓库"，选中这个文件夹。

## 本地预览网站

```bash
pip install "zensical>=0.1,<0.2"
python3 tools/build_site.py --serve
```

然后打开 http://localhost:8000 。只检查能否生成、不预览的话，去掉 `--serve`。

## 文件说明

| 文件 | 作用 |
|---|---|
| `AGENTS.md` | 写给 AI 的说明：学习者情况、讲课方式、每课讲完后要做什么 |
| `CLAUDE.md` | 让 Claude Code 也读取 `AGENTS.md` |
| `tools/build_site.py` | 从 Markdown 生成阅读网站 |
| `tools/site.css` | 教程页样式表（参考 VitePress 排版与深浅色主题） |
| `tools/home.css` | 首页落地页样式表 |
| `tools/overrides/` | Zensical 模板覆写（10 段式首页与 VitePress 风格页眉/页脚） |
| `tools/assets/` | 首页使用的本地静态插画素材 |
| `tools/设计规范.md` | 阅读网站与互动演示页的视觉和排版规范（改动页面或样式时同步更新） |
| `.github/workflows/site.yml` | 推送到 main 后自动生成并发布网站 |
| `sessions/` | 会话转换脚本，从别的客户端迁移旧会话时用。早期会话的内容已经整理进课程和问答 |
