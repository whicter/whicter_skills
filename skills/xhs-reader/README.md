**中文** | [English](README.en.md)

# xhs-reader

Claude Code 与 Codex 共用的小红书阅读技能。安装方法见[仓库 README](../../README.md)，
Agent 执行时读取 [SKILL.md](SKILL.md)。

## `xhs-reader` 做什么

**给它一个小红书链接，它把里面的内容全部变成文字。**

小红书的正文不是文本——图文帖的正文印在图片里，视频帖的正文是人在说话。
两种都读不了 Ctrl-F。这个 skill 做的就是把它们**统一还原成可读、可搜、可引用的文字**。

| 笔记类型 | 怎么读 | 你拿到什么 |
|---|---|---|
| **图文帖** | 按页下载图片，逐页读 | 每页正文（数字照抄原样）+ 作者写的 desc |
| **视频帖** | ① 抽音轨 → 语音转文字<br>② 抽关键帧 → 逐帧读画面 | **带时间轴的完整 script** + 逐帧画面摘要，两者对账后合并 |

视频为什么要两条腿一起走：口播视频里的图表、数字、参数表**只存在于画面上**，
只做语音转写会把数字全部漏掉——而数字往往正是你要的那部分。

也能**批量读一整个收藏专辑**：一次一条、随机停顿、未登录取内容；每条笔记交给一个
subagent 逐帧读完、写成独立的 markdown 笔记，主 agent 只汇总。2026-09 实测跑完 73 条
（56 视频 + 17 图文），未触发验证码。

它还有一条**汇报纪律**：数字必须精确、区分"作者主张"和"已验证事实"、
笔记内部前后不一致的地方要点名。这类内容常被拿去做决策，照抄结论
等于把作者的错误一起搬进来。

不登录任何账号，也不需要——内容本来就拿得到。

## 示例提示词

把 App 里"复制链接"得到的整段文字贴在提示词后面即可。

| 想要什么 | 中文 | English |
|---|---|---|
| 快速了解 | `总结一下这个笔记：<粘贴分享文案>` | `Summarize this note: <paste the share text>` |
| 完整脚本 + 画面 | `把这个视频整理成完整脚本，带画面：<粘贴分享文案>` | `Turn this video into a full script with images: <paste the share text>` |
| 只要逐字稿 | `只要逐字稿，带时间轴，不用总结：<粘贴分享文案>` | `Just the timestamped transcript, no summary: <paste the share text>` |
| 脚本 + 总结 | `整理成完整脚本，再写一份总结：<粘贴分享文案>` | `Give me the full script and a summary: <paste the share text>` |
| 图文 | `逐页读完这篇图文，把每页文字整理出来：<粘贴分享文案>` | `Read every page of this image post and write out the text: <paste the share text>` |
| 核对说法 | `列出作者的主要观点，标明哪些没有依据：<粘贴分享文案>` | `List the main claims and flag the ones without evidence: <paste the share text>` |
| 翻译 | `用英文总结这个视频：<粘贴分享文案>` | `Summarize this video in English: <paste the share text>` |
| 整个收藏专辑 | `把我这个收藏专辑里的笔记都整理成文字稿，慢慢来：<专辑链接>` | `Turn every note in this collection into text, and take it slowly: <collection link>` |

也可以指定技能：Claude Code 在前面加 `/xhs-reader`，Codex 加 `$xhs-reader`。

## 用到的库

| 环节 | 用什么 | 撰写时实测版本 |
|---|---|---|
| 抓页面、解析 | `curl`（移动端 UA）+ `python3`（标准库 `json`，无第三方包） | 系统自带 |
| **视频解码 / 抽音轨 / 抽帧** | **FFmpeg**（`ffmpeg` + `ffprobe`） | 8.1.1 |
| **语音转文字** | **whisper.cpp**（`whisper-cli`），模型 `ggml-large-v3-turbo`（约 1.5 GB） | whisper-cpp 1.8.4 |
| 画面转文字（仅不能直接看图的 agent） | **Tesseract OCR** + `chi_sim` 中文包 | tesseract 5.5.2 |

几点说明：

- **没有 Python 第三方依赖**，不需要 venv、不需要 pip install。解析用标准库 `json`
  读页面里的 `__INITIAL_STATE__`（2026-09 起从正则改成解析 JSON：旧正则在 desc 含引号时
  会静默截断正文）。
- **FFmpeg 只做解复用和转码**，不重编码视频：抽音轨是 `-vn -ac 1 -ar 16000`
  （whisper 要求 16 kHz 单声道 PCM），抽帧直接出 JPEG。所以很快。
- **whisper.cpp 是本地推理，不调任何云 API**，音频不出本机。模型按需下载到
  `~/.cache/whisper-models/`，只下一次。
- **Tesseract 只在当前会话没有本地图片查看能力时需要**。
  Claude Code 的 Read、Codex 的 `view_image` 或等价视觉工具可以直接逐页读图。

## 兼容性

| 环境 | 图文笔记 | 视频笔记 | 入口 |
|---|---|---|---|
| **Claude Code**（CLI / 桌面 / IDE） | ✅ | ✅ | `SKILL.md`，自动触发 |
| **Codex** | 本地视觉工具；缺失时 OCR | 本地 Whisper + 逐帧视觉／OCR | 同一份 `SKILL.md` + [共享执行流程](SKILL.md)，**端到端待实测** |
| **Cursor / 其它带 shell 的 agent** | 按当前读图能力选择视觉／OCR | 需本地工具与对应权限 | 共享流程，按实际工具适配 |
| Claude.ai 网页版 / 手机 App | ❌ | ❌ | 沙箱访问不了 xiaohongshu.com |

取数这一层是**纯 `curl` + `python3`，任何有 shell 的 agent 都一样**——
`__INITIAL_STATE__` 是服务端渲染在 HTML 里的，不需要浏览器执行 JS。
**`curl` 必须带 iPhone Safari 的 User-Agent**（2026-09-18 起）：默认 UA 和桌面 UA
都会被 302 到登录页，移动 UA 拿到的是移动版页面，数据齐全，连首屏评论都在里面。
具体请求方式见 `SKILL.md` 第一、二步。

> 本 README 2026-08-17 上午还写着"必须有真浏览器，别的 agent 要重做一半"。
> 当天下午一条 `curl` 就推翻了它：875KB HTML 里数据齐全，抽出的图片 URL
> 与浏览器路径逐条一致。**那个错误前提让这份 skill 白白独占了 Claude Code。**
>
> （2026-09-18 补：上面说的 875KB 是当时的桌面版页面，现在不带移动 UA 已经拿不到了。
> "不需要浏览器"的结论没变，变的是 UA 和页面里 JSON 的形状。）

读图能力应按当前会话判断：有本地图片查看工具时直接逐页读；没有时使用 OCR。
不能把 Codex 一概描述为“只能接受用户上传图片”。OCR 对数字和中文都可能出错，
表头与特殊符号行可能遗漏；汇报必须说明来源与不确定性，细节见 SKILL.md 的 OCR 兜底。

操作系统方面无限制：macOS / Linux 都可以（2026-08-17 已移除原先唯一的 macOS
专有依赖 `sips`）。Windows 需要 WSL 或自行替换 shell 命令。

## 依赖

| 用途 | 需要 | 装法 |
|---|---|---|
| 抓取 + 解析（一切的前提） | `curl`、`python3` | 系统自带 |
| 读**视频**笔记 | `ffmpeg`、`ffprobe`、`whisper-cli` | macOS：`brew install ffmpeg whisper-cpp`；Debian/Ubuntu：`apt install ffmpeg` + 自行编译 [whisper.cpp](https://github.com/ggerganov/whisper.cpp)（注意其二进制可能叫 `main` 或 `whisper-cli`，按需改命令） |
| **OCR**（只有不能直接看图的 agent 需要） | `tesseract` + 中文包 | macOS：`brew install tesseract tesseract-lang`；Debian/Ubuntu：`apt install tesseract-ocr tesseract-ocr-chi-sim` |

只读图文、且 agent 能看图的话，`curl` + `python3` 就够了。
skill 自己会在开工前探测并报缺什么。

whisper 模型（约 1.5GB）由 skill 按需下载到 `~/.cache/whisper-models/`，
**不入库**，也不会重复下载。

## 使用

安装后，发来带 token 的小红书完整链接或 `xhslink.com`／`xhslink.cn` 短链，要求读取、总结或整理视频。
也可以显式调用：Claude Code 使用 `/xhs-reader`，Codex 使用 `$xhs-reader`。

图文逐页阅读；视频下载一次后做本地语音转写、关键帧阅读与音画对账。
结果注明作者主张、来源和无法读取的部分。具体命令与完整流程以 SKILL.md 为准。

要完整内容时说"整理成完整脚本，带画面"：产出按时间对照的全部口播文字和关键画面图片。
画面是隔几秒采样的，不是每一帧。

取数和转写的代码在 `scripts/`，也可以单独运行：

```bash
python3 scripts/fetch.py '<分享文案或链接>' /tmp/note
python3 scripts/process.py /tmp/note --prompt '术语一、术语二'
```

## 验证范围

文档中的 2026-08／09 实测来自原 Claude 工作流。
2026-10-09 在 Codex 中已安装并被技能列表发现，随后完成两条真实链接的测试：

| 样本 | 验证结果 |
|---|---|
| [陶哲轩访谈](https://xhslink.cn/o/A4UUOGh7Fn2) | 769.021678秒视频；75,001,757字节完整下载；英语音轨转写；封面1/1、采样帧60/60及末尾补帧2/2已视觉查看 |
| [week70图文](https://xhslink.cn/o/5G5Dy3LZyxB) | 正文、首屏评论和图片1/1已读取；视觉与OCR均读到账户数字 |

本次网络请求需要沙箱审批；Whisper默认Metal路径崩溃，改用`-ng` CPU模式后完整转写成功。
页面比历史样本更小，但原解析路径仍有效，排查细节见SKILL.md。

2026-12-23 把内嵌代码拆成 `scripts/`：解析用 230 个存盘页面对比，与拆分前全部一致；
下载、截断后换备用地址、缺图报错用本地假网络测过；转写和抽帧用真实视频跑通。
随后用一条当天复制的视频链接完整跑通：512 秒，76,108,283 字节与页面数据一致，中文转写、
60 帧和 5 张拼图均生成，60/60 帧和 49/49 段转写全部进入 `script.md`。拆分后还没有用真实链接测过图文笔记；上表两条旧链接当天已取不到，见 SKILL.md。

以上结果只验证少数样本，不保证其它链接都能读取；视频采样也不等于逐帧覆盖。

