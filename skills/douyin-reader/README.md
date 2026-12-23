**中文** | [English](README.en.md)

# douyin-reader

Claude Code 与 Codex 共用的抖音阅读技能。安装方法见[仓库 README](../../README.md)，
Agent 执行时读取 [SKILL.md](SKILL.md)。

## 用途

给它一条抖音作品的分享文案或链接，它把内容变成可读、可搜的文字。

| 类型 | 怎么读 | 产出 |
|---|---|---|
| 视频 | 本地语音转写 + 关键帧读画面，两者对账 | 带时间点的要点，或完整 script |
| 图文 | 下载全部图片，逐页读 | 每页正文 + 作者配文 |

不登录账号，不需要浏览器，音视频不上传到任何云服务。
不支持主页、合集、直播，也拿不到评论正文。

## 示例提示词

把 App 里"复制链接"得到的整段文字贴在提示词后面即可。

| 想要什么 | 中文 | English |
|---|---|---|
| 快速了解 | `总结一下这个视频：<粘贴分享文案>` | `Summarize this video: <paste the share text>` |
| 完整脚本 + 画面 | `把这个视频整理成完整脚本，带画面：<粘贴分享文案>` | `Turn this video into a full script with images: <paste the share text>` |
| 只要逐字稿 | `只要逐字稿，带时间轴，不用总结：<粘贴分享文案>` | `Just the timestamped transcript, no summary: <paste the share text>` |
| 脚本 + 总结 | `整理成完整脚本，再写一份总结：<粘贴分享文案>` | `Give me the full script and a summary: <paste the share text>` |
| 图文 | `逐页读完这篇图文，把每页文字整理出来：<粘贴分享文案>` | `Read every page of this image post and write out the text: <paste the share text>` |
| 核对说法 | `列出作者的主要观点，标明哪些没有依据：<粘贴分享文案>` | `List the main claims and flag the ones without evidence: <paste the share text>` |
| 翻译 | `用英文总结这个视频：<粘贴分享文案>` | `Summarize this video in English: <paste the share text>` |

也可以指定技能：Claude Code 在前面加 `/douyin-reader`，Codex 加 `$douyin-reader`。

## 依赖

| 用途 | 需要 | 安装 |
|---|---|---|
| 取数 | `curl`（7.84 以上）、`python3`，无第三方包 | 系统自带 |
| 视频 | `ffmpeg` 5.1 以上、`whisper-cli` | macOS：`brew install ffmpeg whisper-cpp` |
| 语音模型 | `ggml-large-v3-turbo.bin`，约 1.5 GB | 按 SKILL.md 下载到 `~/.cache/whisper-models/`，与 xhs-reader 共用 |
| OCR（仅无视觉工具时） | `tesseract` + 中文包 | macOS：`brew install tesseract tesseract-lang` |

## 使用

直接把抖音 App 里"复制链接"得到的整段文案发给 agent，说"总结一下"或"整理成文字稿"。
要完整内容时说"整理成完整脚本，带画面"：产出按时间对照的全部口播文字和关键画面图片。
画面是隔几秒采样的，不是每一帧。
也可显式调用：Claude Code 用 `/douyin-reader`，Codex 用 `$douyin-reader`。

脚本可以单独运行：

```bash
python3 scripts/fetch.py '<分享文案或链接>' /tmp/item
python3 scripts/process.py /tmp/item --prompt '术语一、术语二'
```

## 验证范围

2026-12-23 在 macOS 的 Claude Code 中实测：

| 样本 | 结果 |
|---|---|
| 横屏视频，396 秒，从 App 分享文案开始 | 短链解析、下载 75,417,190 字节、中文转写、60 帧抽取和 5 张拼图阅读均完成 |
| 图文，4 张 | 4/4 下载成功；首次运行有 1 张因 CDN 断连失败，脚本报了不完整，之后改为依次尝试全部备用地址 |
| 另一条视频 | 只验证了元数据解析 |
| 完整脚本 | 上面 396 秒的视频：60/60 帧和 51/51 段转写全部进入 `script.md` |
| 合成片 | 抽帧文件名的时间与画面实际时间一致 |

没有验证：Codex 端到端、真实的竖屏视频和英文视频、超过 30 分钟的视频、
实况图（图文里带短视频的作品）、批量处理、`--cpu`、OCR 路径。
抖音页面结构随时可能变，取数失败时先看 `raw.html`。
