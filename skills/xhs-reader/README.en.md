[中文](README.md) | **English**

# xhs-reader

A Xiaohongshu (小红书 / RedNote) reading skill shared by Claude Code and Codex. See the
[repository README](../../README.en.md) for installation. Agents follow [SKILL.md](SKILL.md) (in Chinese).

## What it does

**Give it a Xiaohongshu link and it turns everything in the note into text.**

The real content of a note is usually not text: image notes print it inside pictures,
and video notes speak it aloud. This skill turns both into something you can read, search and quote.

| Note type | How it is read | What you get |
|---|---|---|
| **Image note** | Downloads every page and reads each one | Text of every page, with numbers copied exactly, plus the author's caption |
| **Video note** | Speech-to-text on the audio, plus key frames read one by one | **A timestamped full script** and frame notes, checked against each other |

Charts, figures and parameter tables often appear **only on screen**, so a transcript alone would miss them.

It can also work through a **whole collection**, one note at a time with random pauses and without logging in
for the note content. A run of 73 notes (56 videos, 17 image notes) in September 2026 triggered no captcha.
Listing a collection requires a browser where you are already signed in.

Reports keep the author's claims separate from verified facts, copy numbers exactly,
and point out contradictions inside a note. The skill never logs in to an account.

## Sample prompts

Paste the whole text you get from "Copy link" in the app after the prompt.

| Goal | 中文 | English |
|---|---|---|
| Quick summary | `总结一下这个笔记：<粘贴分享文案>` | `Summarize this note: <paste the share text>` |
| Full script with images | `把这个视频整理成完整脚本，带画面：<粘贴分享文案>` | `Turn this video into a full script with images: <paste the share text>` |
| Transcript only | `只要逐字稿，带时间轴，不用总结：<粘贴分享文案>` | `Just the timestamped transcript, no summary: <paste the share text>` |
| Script and summary | `整理成完整脚本，再写一份总结：<粘贴分享文案>` | `Give me the full script and a summary: <paste the share text>` |
| Image post | `逐页读完这篇图文，把每页文字整理出来：<粘贴分享文案>` | `Read every page of this image post and write out the text: <paste the share text>` |
| Check the claims | `列出作者的主要观点，标明哪些没有依据：<粘贴分享文案>` | `List the main claims and flag the ones without evidence: <paste the share text>` |
| Translate | `用英文总结这个视频：<粘贴分享文案>` | `Summarize this video in English: <paste the share text>` |
| A whole collection | `把我这个收藏专辑里的笔记都整理成文字稿，慢慢来：<专辑链接>` | `Turn every note in this collection into text, and take it slowly: <collection link>` |

To name the skill explicitly, start with `/xhs-reader` in Claude Code or `$xhs-reader` in Codex.

## Tools used

| Step | Tool | Version tested |
|---|---|---|
| Fetching and parsing | `curl` with a mobile user agent, `python3` standard library | System versions |
| Audio extraction and frames | FFmpeg (`ffmpeg`, `ffprobe`) | 8.1.1 |
| Speech-to-text | whisper.cpp (`whisper-cli`) with `ggml-large-v3-turbo`, about 1.5 GB | 1.8.4 |
| OCR, only if the agent cannot view images | Tesseract with `chi_sim` | 5.5.2 |

There are no third-party Python packages. Transcription runs locally, so audio is not sent to a transcription service.

## Compatibility

| Environment | Image notes | Video notes | Notes |
|---|---|---|---|
| **Claude Code** (CLI, desktop, IDE) | ✅ | ✅ | Triggers automatically |
| **Codex** | Local image viewing, or OCR | Local Whisper plus frames or OCR | Two real links tested in October 2026, before the code moved to `scripts/`; not retested since |
| **Cursor and other agents with a shell** | Depends on image support | Needs the local tools and permissions | Not tested |
| Claude.ai on the web or phone | ❌ | ❌ | The sandbox cannot reach xiaohongshu.com |

macOS and Linux should both work; testing was on macOS. Windows needs WSL or adapted commands.
OCR can misread numbers and Chinese text or drop whole lines, so OCR results are labelled as such.

## Requirements

| For | Needs | Install |
|---|---|---|
| Everything | `curl` 7.84+, `python3` | Usually preinstalled |
| **Video** notes | `ffmpeg` 5.1+, `ffprobe`, `whisper-cli` | macOS: `brew install ffmpeg whisper-cpp`. Debian/Ubuntu: `apt install ffmpeg` and build [whisper.cpp](https://github.com/ggerganov/whisper.cpp) |
| **OCR** | `tesseract` with Chinese data | macOS: `brew install tesseract tesseract-lang`. Debian/Ubuntu: `apt install tesseract-ocr tesseract-ocr-chi-sim` |

The Whisper model is downloaded once to `~/.cache/whisper-models/` and is never committed.

## Usage

Copy a link in the Xiaohongshu app (`xhslink.com`, `xhslink.cn`, or a full link with its `xsec_token`),
paste it to the agent, and say what you want.
Explicit call: `/xhs-reader` in Claude Code, `$xhs-reader` in Codex.

A full script contains all the narration with key-frame images, in time order.
Frames are sampled every few seconds, so very brief shots can be missed.

The scripts also run on their own:

```bash
python3 scripts/fetch.py '<share text or link>' /tmp/note
python3 scripts/process.py /tmp/note --prompt 'term one, term two'
```

## What has been tested

- **August and September 2026, Claude Code:** the original workflow, including the 73-note run.
- **2026-10-09, Codex:** one 769-second English video and one single-image note, both read in full.
  Whisper crashed on the default Metal path and succeeded in CPU mode (`-ng`).
- **2026-12-23, after moving the code to `scripts/`:**
  - Parsing matched the earlier code on all 230 saved pages.
  - Truncated downloads, missing images and redirects were tested against a simulated network.
  - A freshly copied 512-second video link ran end to end: 76,108,283 bytes matching the page data,
    with 60/60 frames and 49/49 transcript segments in `script.md`.
  - Image notes have not been retested with a real link since the move.
  - The two October links can no longer be fetched. See SKILL.md for details.

These results cover a few samples and do not guarantee that every link can be read.
