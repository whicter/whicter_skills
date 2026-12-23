[中文](README.md) | **English**

# douyin-reader

A Douyin (抖音) reading skill shared by Claude Code and Codex. See the
[repository README](../../README.en.md) for installation. Agents follow [SKILL.md](SKILL.md) (in Chinese).

## What it does

Give it the share text or link of one Douyin post, and it turns the content into readable, searchable text.

| Type | How it is read | What you get |
|---|---|---|
| Video | Local speech-to-text plus key frames, checked against each other | Timestamped key points, or a full script |
| Image post | Downloads every image and reads each one | Text of every page plus the author's caption |

No login, no browser, and no audio or video uploaded to a transcription service.
Profiles, collections and live streams are not supported, and comment text is not available.

## Sample prompts

Paste the whole text you get from "Copy link" in the app after the prompt.

| Goal | 中文 | English |
|---|---|---|
| Quick summary | `总结一下这个视频：<粘贴分享文案>` | `Summarize this video: <paste the share text>` |
| Full script with images | `把这个视频整理成完整脚本，带画面：<粘贴分享文案>` | `Turn this video into a full script with images: <paste the share text>` |
| Transcript only | `只要逐字稿，带时间轴，不用总结：<粘贴分享文案>` | `Just the timestamped transcript, no summary: <paste the share text>` |
| Script and summary | `整理成完整脚本，再写一份总结：<粘贴分享文案>` | `Give me the full script and a summary: <paste the share text>` |
| Image post | `逐页读完这篇图文，把每页文字整理出来：<粘贴分享文案>` | `Read every page of this image post and write out the text: <paste the share text>` |
| Check the claims | `列出作者的主要观点，标明哪些没有依据：<粘贴分享文案>` | `List the main claims and flag the ones without evidence: <paste the share text>` |
| Translate | `用英文总结这个视频：<粘贴分享文案>` | `Summarize this video in English: <paste the share text>` |

To name the skill explicitly, start with `/douyin-reader` in Claude Code or `$douyin-reader` in Codex.

## Requirements

| For | Needs | Install |
|---|---|---|
| Fetching | `curl` 7.84+, `python3`, no third-party packages | Usually preinstalled |
| Video | `ffmpeg` 5.1+, `whisper-cli` | macOS: `brew install ffmpeg whisper-cpp` |
| Speech model | `ggml-large-v3-turbo.bin`, about 1.5 GB | Downloaded to `~/.cache/whisper-models/` as described in SKILL.md; shared with xhs-reader |
| OCR, only if the agent cannot view images | `tesseract` with Chinese data | macOS: `brew install tesseract tesseract-lang` |

## Usage

Tap "复制链接" (Copy link) in the Douyin app, paste the whole text to the agent, and say what you want.
Explicit call: `/douyin-reader` in Claude Code, `$douyin-reader` in Codex.

A full script contains all the narration with key-frame images, in time order.
Frames are sampled every few seconds, so very brief shots can be missed.

The scripts also run on their own:

```bash
python3 scripts/fetch.py '<share text or link>' /tmp/item
python3 scripts/process.py /tmp/item --prompt 'term one, term two'
```

## What has been tested

Tested on 2026-12-23 with Claude Code on macOS:

| Sample | Result |
|---|---|
| 396-second landscape video, starting from app share text | Short link resolved, 75,417,190 bytes downloaded, Chinese transcription, 60 frames and 5 contact sheets read |
| Image post, 4 images | 4/4 downloaded. On the first run one image failed on a dropped CDN connection and was reported as incomplete; the script now tries every alternate address |
| Another video | Metadata parsing only |
| Full script | For the 396-second video, 60/60 frames and 51/51 transcript segments are in `script.md` |
| Synthetic clip | Times in frame file names match the actual frames |

Not tested: Codex end to end, real portrait or English videos, videos over 30 minutes,
image posts containing short clips, batches, `--cpu`, and the OCR path.
Douyin can change its pages at any time. If fetching fails, look at `raw.html` first.
