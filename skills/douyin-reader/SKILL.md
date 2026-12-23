---
name: douyin-reader
description: 读取抖音（douyin.com / v.douyin.com / iesdouyin.com）单条作品的完整内容——视频做本地语音转写 + 关键帧读画面 + 整理带时间轴的 script，图文逐页读图。当用户发来抖音分享文案、v.douyin.com 短链或 douyin.com 作品链接，要求"看看这个""总结这个视频""解析抖音视频""把视频内容整理成文字""整理成完整脚本"时使用。Reads a single Douyin video or image post in full. Use when the user shares a Douyin link or share text and asks to summarize, transcribe, translate, or turn it into a full script.
---

# 读抖音作品（视频 + 图文）

本流程供 Claude Code、Codex 和其它有 shell 的 agent 共用。读图用当前会话的本地视觉工具
（Read、view_image 等，使用绝对路径）；长任务用当前工具的后台能力，等到完成并检查输出。

**公开分享页的 HTML 里就有元数据和素材地址（`window._ROUTER_DATA`），不需要登录，也不需要浏览器。**
不登录用户的抖音账号，不带用户 cookie。遇到验证码或验证页就停下来告诉用户，不绕过。

下文 `<skill>` 指本 SKILL.md 所在目录。

## 1. 取数

```bash
D="$(mktemp -d "${TMPDIR:-/tmp}/douyin.XXXXXX")/item"
python3 <skill>/scripts/fetch.py '<用户发来的整段分享文案、链接或作品 ID>' "$D"
```

- 分享文案整段用**单引号**传入，脚本自己找链接；文案里有单引号就只传链接。
- 每条作品用一个新目录。只看元数据加 `--meta-only`。
- 产出 `meta.json`（desc、作者、日期、互动数、标签、平台提示）、`downloads.json`，
  以及 `video.mp4` 或 `p01.webp …`。`type` 是 `video` 走第 2 步，`images` 走第 3 步。
- 退出码非 0 就是没拿全，按报错处理：

| 报错 | 处理 |
|---|---|
| 没有解析出作品 ID | 链接是主页、直播、合集，或短链失效；请用户重新复制单条作品链接 |
| 分享页没有数据 | 看 `raw.html` 是验证页还是改版。**不要连续重试** |
| 作品不可读 | 已删除、私密或受限，直说 |
| 素材不完整 | 看 `downloads.json` 哪一项失败。网络断连可稍后换新目录重跑一次；403/429 就停 |

`downloads.json` 的 `expected` 是响应头给的字节数，脚本已核对。它为 `null` 时完整性没有核对过，要说明。
`ffprobe` 读得出时长**不代表**文件完整。

## 2. 视频

需要 `ffmpeg`、`ffprobe`、`whisper-cli` 和约 1.5 GB 的模型。模型放共享缓存，缺了才下载：

```bash
M=~/.cache/whisper-models/ggml-large-v3-turbo.bin
[ -f "$M" ] || { mkdir -p "${M%/*}" && curl -fL -o "$M.part" \
  https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-large-v3-turbo.bin && mv "$M.part" "$M"; }
```

```bash
python3 <skill>/scripts/process.py "$D" --prompt '<这条视频的领域术语，顿号分隔>'
```

转写和抽帧并行，全部在本机完成。长视频放后台跑。Metal 分配失败或 whisper 崩溃时加 `--cpu`；
只重跑一半用 `--only audio` 或 `--only frames`。产出：

- `transcript.srt`：带时间轴的转写
- `frames/f_MMmSSs.jpg`：文件名就是时间点，最多 60 帧（超过 30 分钟为 80 帧）
- `sheets/sNN.jpg`：帧的拼图总览，格子顺序见 `process.json` 的 `sheets`
- `script.md`：全部转写和全部帧按时间合并的图文对照初稿，未校对
- `process.json`：语言、最长连续重复行数、帧数

### 读画面

1. 读完**每一张** `sheets/sNN.jpg`。
2. 有图表、表格、代码、参数或小字的格子，打开对应的 `frames/` 原图再读，数字照抄。
3. 口播提到、但帧里没有的图，在那个时间点补抽：
   `ffmpeg -y -loglevel error -ss <秒> -i "$D/video.mp4" -frames:v 1 "$D/extra_<秒>.jpg"`

没有视觉工具时用 `tesseract <图> - -l chi_sim+eng` 逐帧识别，并说明内容来自 OCR、可能有错漏。

### 音画对账

- **画面字幕校正转写**：抖音多数视频自带字幕，同音错字以画面为准。字幕也可能是自动生成的，
  两边都讲不通时标为不确定。
- 数字以画面为准；数量级或方向不一致时把两者都写出来。
- 只在画面上出现的信息单独列出。
- `longestRepeat` ≥ 6 说明 whisper 陷入重复且重跑没救回来，那一段转写不可用。
- 中文转写末尾的「请不吝点赞 订阅 转发 打赏支持明镜与点点栏目」是 whisper 的幻觉，删掉。
- 静音或纯音乐时 whisper 也会编出短句（静音测试片转出了 `Thank you.`），与画面无关的零星短句不要当成口播。
  这类视频以画面为准，不要说"读不到"。

## 3. 图文

逐张读 `p01 … pNN`，每页都读，核对已读张数等于 `imageCount`。正文常拆在多页图片里，
`desc` 只是作者的配文，不能代替图片内容。

## 4. 输出

用户没指定格式时，给：一句话概括、分段要点（带时间点）、只在画面上出现的信息、存疑之处。
用户要"完整脚本"时，在 `script.md` 初稿上整理，另存为 `script_final.md`（重跑 `process.py` 会覆盖初稿）：
合并碎句、按时间分节、用画面字幕改正错字、写出画面上的文字和数字；保留有信息量的图片，删掉重复画面。
图片与 `frames/` 要一起交付，单独发 md 会丢图。

- 区分作者主张与已验证事实。视频里引用的书、论文、数据没有核实过就说没有核实。
- `platformNotice`（如"个人观点，仅供参考"）有内容就带上。
- 分享页不含评论正文，只有评论数；不要写成"评论区没有质疑"。
- 帧是采样得到的，不要宣称看过所有画面。
- 拿不到的部分直说，不用 `desc` 脑补。

## 多条作品

一次处理一条，不并发，条与条之间随机停 25–75 秒；出现验证页、403 或 429 立即停下告诉用户。
这个节奏沿用自 xhs-reader，抖音上没有做过批量实测。本技能不抓主页或合集清单。
素材只用于阅读和整理，不替用户转发或再发布。
