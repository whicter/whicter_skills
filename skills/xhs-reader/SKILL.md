---
name: xhs-reader
description: 读取小红书（xiaohongshu / xhslink.cn）笔记的完整内容——图文笔记逐页读图，视频笔记做全片语音转写 + 关键帧逐帧读画面 + 整理带时间轴的完整 script。当用户发来 xhslink.cn 短链或 xiaohongshu.com 链接、要求"看看这个""研究一下这个""总结这篇""把视频内容整理出来"时使用。
---

# 读小红书笔记（图文 + 视频）

## 执行能力

本流程供 Claude Code、Codex 和其它有 shell 的 agent 共用。
Read 表示读取能力：文本可用 shell，图片用当前会话的本地视觉工具（例如 Read 或
view_image，使用绝对路径）。没有视觉工具时走下文 OCR 兜底，不把 desc 当完整正文。
长任务使用当前执行工具的后台／异步能力，等到完成并检查输出。
Claude 专用浏览器命令只适用于有这些工具的环境；其它环境按可用工具处理，拿不到就说明。
素材目录与模型缓存遵循当前写入权限；缺少可用子 agent 时逐条阅读并落盘。

**核心事实：小红书正文在登录墙后面，但内容拿得到——不需要登录，也不需要浏览器。**

`__INITIAL_STATE__` 是**服务端直接渲染在 HTML 里**的，一条 `curl` 就能拿到
（**2026-09-18/21 实测：必须带移动端 UA**，见第一、二步）：
图文笔记的每页图片 URL、视频笔记的 desc 和视频流地址、**首屏评论**，全在那个 script 标签中。
`get_page_text`/WebFetch 只能拿到标题和评论，看不到正文——**但那不代表要开浏览器**。

> **本文档 2026-08-16 版写着"内容是 JS 渲染的，必须有真浏览器执行 JS"，那是错的。**
> 08-17 实测：`curl` 拿到 875KB HTML，`__INITIAL_STATE__`、`imageList`、
> `urlDefault` 全在里面，抽出来的 7 个图片 URL 与浏览器路径**完全一致**。
> 这个错误前提曾让整份 skill 绑死在 Claude Code 上。
>
> **2026-09-18 / 09-21 实测更新**（一轮 73 条笔记的批量，56 视频 + 17 图文）：
> 上面 08-17 那条观测的**细节已不成立**——默认 UA 拿到的不再是 875KB 的桌面版页面，
> 而是 302 到 `/login`；换 iPhone Safari UA 拿到的是**移动版页面**（约 120–150KB），
> `__INITIAL_STATE__` 还在，但**结构变了，`urlDefault` 没有了**。
> "不需要登录、不需要浏览器"这个结论没变，变的是 UA 和 JSON 的形状。
> 不知道是哪天、为什么变的，这里只记现象。
>
> 绝不登录用户的小红书账号——不需要，也不允许。

## 前置条件

| 要读的东西 | 需要 | 缺了会怎样 |
|---|---|---|
| **任何笔记**（第一、二步） | `curl` + `python3` | — |
| **图文笔记**（第三步） | 能看图（Read 之类的多模态读图能力） | 只能拿到 `desc`。**无法直接看图时走第三步的 OCR 兜底** |
| **视频笔记**（第四步） | `ffmpeg`、`ffprobe`、`whisper-cli` | 4A/4B 全挂。装：`brew install ffmpeg whisper-cpp`（macOS）/ 见 README |

**开工前先探一次**，别做到一半才发现缺工具：

```bash
for c in curl python3 ffmpeg ffprobe whisper-cli; do printf '%-12s %s\n' "$c" "$(command -v $c || echo '缺')"; done
```

视频笔记而 `ffmpeg`/`whisper-cli` 缺失时：**直说缺什么、给出安装命令**，
不要退回去只读 `desc` 然后当成读过了——那正是本文档反复警告的事。

## 第一、二步：抓页面 + 提取（一条 curl + 一段 python）

（2026-09-18 / 09-21 实测版。08-17 版的「裸 curl + 正则」已被取代，见本节末尾。）

```bash
D=$(mktemp -d "${TMPDIR:-/tmp}/xhs.XXXXXX") && cd "$D"
UA='Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.5 Mobile/15E148 Safari/604.1'

# 只有 xhslink.cn 短链时，先解析出真实地址。**不要用 -L**——它会一路跟进登录页
curl -sS -o /dev/null -w '%{redirect_url}\n' '<xhslink.cn 短链>'

# 用 discovery/item 形式 + 移动端 UA 抓。查询串（xsec_token 等）原样带上
curl -sS -o raw.html -A "$UA" -w '%{http_code} %{size_download}\n' \
  'https://www.xiaohongshu.com/discovery/item/<id>?xsec_token=<token>&…'
# 期望：200，约 120–150KB。302 ⇒ UA 没带上、路径写成了 /explore/、或 token 缺失/失效
```

```bash
python3 - <<'PY'
import re, json, datetime
h = open('raw.html', encoding='utf-8', errors='replace').read()
m = re.search(r'window\.__INITIAL_STATE__\s*=\s*(\{.*?\})\s*</script>', h, re.S)
# state 不是合法 JSON：里面有裸的 undefined，先换成 null 再解析
d = json.loads(re.sub(r'\bundefined\b', 'null', m.group(1)))
data = d['noteData']['data']; nd = data['noteData']
v = nd.get('video') or {}
st = (v.get('media') or {}).get('stream') or {}
cand = (st.get('h264') or []) + (st.get('h265') or [])
urls = []
for im in nd.get('imageList') or []:
    u = im.get('url') or im.get('urlSizeLarge')
    if not u and im.get('infoList'): u = im['infoList'][-1].get('url')
    if u: urls.append(u)
def cm(c):   # 评论里是 user.nickname（小写 n），笔记作者是 user.nickName（大写 N）
    return {'user': (c.get('user') or {}).get('nickname'), 'content': c.get('content'),
            'likes': c.get('likeCount'), 'replies': [cm(s) for s in c.get('subComments') or []]}
out = {
  'title': nd.get('title'), 'type': nd.get('type'),          # 'video' / 'normal'(图文)
  'author': (nd.get('user') or {}).get('nickName'),
  'date': datetime.datetime.fromtimestamp(nd['time'] / 1000).strftime('%Y-%m-%d') if nd.get('time') else None,
  'interact': {k: (nd.get('interactInfo') or {}).get(k) for k in ('likedCount', 'collectedCount', 'commentCount', 'shareCount')},
  'tags': [t.get('name') for t in nd.get('tagList') or []],
  'desc': nd.get('desc'),
  'durationSec': (v.get('capa') or {}).get('duration'),      # 秒；stream 里的 duration 是毫秒
  'videoUrl': cand[0]['masterUrl'] if cand else None,
  'videoBackup': (cand[0].get('backupUrls') or [None])[0] if cand else None,
  'videoSize': cand[0].get('size') if cand else None,        # 字节，下载后要拿它对账（第四步）
  'imageCount': len(urls),                                    # 视频笔记也有 1 张（封面）
  'comments': [cm(c) for c in (data.get('commentData') or {}).get('comments') or []],
}
json.dump(out, open('meta.json', 'w'), ensure_ascii=False, indent=2)
open('urls.txt', 'w').write('\n'.join(urls) + '\n')   # 结尾换行不能省，见下
print(json.dumps({k: out[k] for k in out if k != 'comments'}, ensure_ascii=False, indent=2))
print('首屏评论', len(out['comments']), '条，已写入 meta.json')
PY
```

（这段 python 2026-09-21 拿批量存盘的 73 个 `raw.html` 离线回跑过：73/73 解析成功，
标题、desc、图片 URL、视频地址、评论与批量当时的产出逐项一致。）

**移动版页面的 state 形状**（2026-09-18/21 实测，73 页一致）：

```
noteData.data.noteData
  title, desc, type（"video" / "normal"）, time（毫秒时间戳）
  user.nickName                 ← 大写 N
  interactInfo                  likedCount / collectedCount / commentCount / shareCount（值是字符串）
  tagList[].name
  imageList[]                   url, infoList[]{imageScene, url}, width, height, fileId
  video.capa.duration           秒
  video.media.stream.h264[] / h265[]
      masterUrl, backupUrls[], size（字节）, duration（毫秒）
noteData.data.commentData.comments[]      首屏评论，每条带 subComments[]
  content, likeCount, user.nickname       ← 小写 n
```

- **评论不用开浏览器了**：首屏评论（含楼中楼）直接在 state 里。只是**首屏**——
  73 条里每条最多 5 条顶层评论，3 条是 0。汇报时写"首屏评论"，别写成"评论区"。
- **图片在 `imageList[].url`**。`imageList[]` 的条目里没有 `urlDefault`，也没有
  `urlSizeLarge`（207 张图无一例外；整页里 `urlDefault` 这个字符串出现 0 次）。
  代码里的 `urlSizeLarge` / `infoList[-1].url` 只是兜底，这轮没有走到过。
  页面上唯一的 `urlSizeLarge` 在 `noteData.normalNotePreloadData.imagesList[]`，
  每页只有 1 张——**别拿它当图片清单**，那样一篇 29 页的图文只会读到 1 页。
- **视频笔记的 `imageList` 也有 1 项**（封面，56/56 如此）。**按 `type` 分流，
  不要按 `imageCount` 是否为 0 判断是不是图文。**
- h264 流 56/56 都有，h265 是 54/56；取 `h264[0]`，没有再退 h265。

> **`+ '\n'` 是有代价的教训**：不带结尾换行时，下一步的
> `while read -r u` 会**静默丢掉最后一张图**（实测 `imageCount: 7` 只下来 6 张，
> 不报任何错）。图文笔记的结论常在最后一页，丢了不会有人发现。
> 下载后**必须拿文件数和 `imageCount` 对一遍**。

> **`duration` 的单位是秒，不是毫秒**（2026-08-17 实测更正）。本文档此前写
> `int(dur)/1000`，于是一条 2 分 50 秒的视频被报成 `durationSec: 0.17`——
> 那个数字小得**像是抓错了字段**，很容易让人回头怀疑链接或正则，白跑一轮。
> 实测：JSON 里 `"duration":170`，`ffprobe` 给 169.58 秒。
>
> 这个字段只用来**估个数量级**（选抽帧间隔）。真要精确时长，**以 `ffprobe`
> 为准**——它读的是视频本身，不是页面上的元数据：
> ```bash
> ffprobe -v error -show_entries format=duration -of csv=p=0 "<videoUrl>"
> ```
>
> **2026-09-18/21 补充：移动版页面里秒和毫秒两种 `duration` 都有。**
> `video.capa.duration` 是秒，`video.media.stream.h264[].duration` 是毫秒
> （实测同一条：`454` 和 `454200`）。**按路径取，别按字段名取。**
> 09-21 拿 56 个存盘的视频页回测旧正则 `"duration":(\d+)`：第一个命中有
> **6 条是毫秒值**（如 `332279`），其余是秒——同一个正则在不同笔记上单位不一样。
> 另外 **`ffprobe` 的时长也不能证明文件下全了**，见第四步的截断教训。

- `desc` = 作者自己写的正文/摘要，**任何笔记都要读它**
- `type` 为 `normal` ⇒ 图文笔记，走第三步
- `type` 为 `video` ⇒ 视频笔记，走第四步

**`xsec_token` 是必需的，移动端 UA 也是必需的，路径要用 `/discovery/item/<id>`**
（2026-09-18/21 实测）：

| 请求 | 结果 |
|---|---|
| 短链目标 / `discovery/item/<id>?xsec_token=…`，默认 `curl/x.y` UA | 302 → `/login` |
| 同上，桌面 Chrome UA | 302 → `/login` |
| `discovery/item/<id>?xsec_token=…`，iPhone Safari UA | **200**，约 120–150KB，有 `__INITIAL_STATE__` |
| `/explore/<id>`，iPhone Safari UA | 302 |

如果 `type` 是 `normal` 而 `imageCount` 为 0，或者 python 那段在 `m.group` 上报错，
**先回头看 `raw.html` 的 HTTP 状态和大小**，别急着换方案。移动版页面正常是
118–277KB（73 条实测，中位数 145KB）；状态是 302、或大小远不在这个范围，
先对照上表查 UA / 路径 / token。

**2026-10-09 Codex 实测补充**：本次两篇移动页分别为 54,962 和 62,483 字节，
均为 HTTP 200，原 JSON 路径解析成功。118–277KB 只是历史样本范围，
**页面大小只能辅助排查，不能单独判定内容缺失**；同时检查 state、type 和素材清单。

> **本文档 2026-08-17 版这一节写的三件事，2026-09-18/21 实测已不成立**
> （当时是实测过的，不是写错——是后来变了，所以留着记录，不删）：
>
> 1. 「`User-Agent` 反而不需要，默认的 `curl/x.y` 就能拿到 200。连打 5 次未见限流。」
>    ⇒ 现在默认 UA 是 302 → `/login`，见上表。
> 2. 用 `re.findall(r'"urlDefault":"(http[^"]+)"', t)` 抽图片 URL
>    ⇒ 移动版页面上命中 **0 张**（17 条图文 17 条都是 0）。照旧版做会得到
>    `imageCount: 0`，再按旧版的提示去怀疑"链接缺 token"，白跑一轮。
> 3. 「`raw.html` 正常约 800KB+」⇒ 那是桌面版页面的大小。移动版 118–277KB 就是正常的。
>
> **同时弃用正则、改成解析 JSON**，不只是因为字段改名。09-21 拿 73 个存盘页面回测旧正则：
> `"desc":"(.{0,4000}?)"` 在 **9/73** 条上把 desc **静默截断**——desc 里只要出现一个引号
> （页面里是 `\"`），正则就停在那里。最狠的一条原文 198 字、正则只拿到 1 个字符（一个反斜杠），
> 不报任何错。本文档要求"任何笔记都要读 desc"，而旧正则读到的可能只是它的开头。
> 另外 state 不是合法 JSON：73/73 页都含裸的 `undefined`，`json.loads` 前必须先换成 `null`。

### 兜底：浏览器路径（仅 Claude Code）

上面那条 `curl` 失败时（小红书改了渲染方式、或加了反爬），可以退回浏览器：

> **2026-09-21 注：这一小节是 08-16/17 对桌面版页面写的，09-18/21 这轮没有重新验证。**
> 这轮 73 条全部走移动 UA 的 `curl`，一次都没用到浏览器兜底。已知的只有：
> 下面 JS 里的 `urlDefault` 正则在**移动版**页面上命中 0 张；`curl` 带桌面 Chrome UA
> 是 302 → `/login`。真浏览器打开桌面版现在是什么样，没有观测——用之前先看一眼
> `imageCount` 对不对，别默认它还能用。

```
mcp__Claude_Browser__preview_start  {url: "<链接>"}
mcp__Claude_Browser__javascript_tool {action: "javascript_exec", text: "<下面这段>"}
```

```js
(() => {
  const s = [...document.querySelectorAll('script')]
    .find(x => x.textContent.includes('imageList'));
  if (!s) return {err: 'state 未加载，等 2 秒重试'};
  let t = s.textContent.replace(/\\u002F/g, '/');
  const urls = [...new Set([...t.matchAll(/"urlDefault":"(http:[^"]+)"/g)].map(m => m[1]))];
  const desc = (t.match(/"desc":"([^"]{0,4000})"/) || [])[1] || null;
  const vid  = (t.match(/"masterUrl":"(http:[^"]+\.mp4[^"]*)"/) || [])[1] || null;
  const dur  = (t.match(/"duration":(\d+)/) || [])[1] || null;
  return {title: document.title, isVideo: !!vid, imageCount: urls.length,
          durationSec: dur ? +dur : null, desc, urls, videoUrl: vid};  // 秒，不是毫秒
})()
```

登录弹窗**不用管**——内容在 DOM 里，弹窗只遮画面不挡 JS。真要关它：截图返回的
坐标空间是 **800×450** 而图像按 1600×900 渲染，**目测坐标要除以 2**；
✕ 通常在目测 (1249, 200) ⇒ 传 `coordinate: [625, 100]`。

**⚠️ `desc` 是作者对自己内容的转述，不等于内容本身。**
实测遇到过 desc 把视频里的 k=1 单阶信号写成"跌久必涨"多根连跌、
并省略了标的是加密货币这一关键前提。**拿到正文/转写后必须与 desc 对账，
不一致时以正文为准并明确指出差异。**

## 第三步（图文）：下载 → 逐张读

**Read 工具直接能读 webp，不需要转格式**（2026-08-17 用小红书真实图片实测）。
这一步只要 `curl`，没有任何其它依赖。

```bash
i=1; while read -r u || [ -n "$u" ]; do
  [ -z "$u" ] && continue
  curl -sS -o "$(printf 'p%02d.jpg' $i)" -A "$UA" "$u"; i=$((i+1))
  sleep $((RANDOM % 3 + 1))          # 页与页之间停 1–3 秒
done < urls.txt

# 必查两项：张数对不对、有没有 0 字节（签名过期时 curl 会静默产出空文件）
echo "下到 $(ls p*.jpg | wc -l | tr -d ' ') 张，应为 imageCount"
find . -name 'p*.jpg' -size 0 -print
```

`|| [ -n "$u" ]` 是给没有结尾换行的 `urls.txt` 兜底的第二道保险——
两道都留着，因为丢的那张不会报错。

> **2026-09-18/21 实测**：移动版页面给的图片 URL 以 `!h5_1080jpg` 结尾，17 条图文
> 共 151 页下载下来用 `file` 看**全部是 JPEG**，所以上面改存成 `.jpg`（08-17 版存的是
> `.webp`）。Read 直接能读，1–29 页的笔记都逐页读完了。
> `-A "$UA"` 和页间停顿是照这轮实际跑的写法抄的；没有单独测过图片 CDN 不带 UA 会怎样。

> **本文档 2026-08-16 版曾写「Read 读不了 webp，必须先转 PNG」，那是错的**
> （或者早已过期）。多出来的 `sips` 转换步骤既浪费一轮命令，又是这份 skill
> 当时唯一的 macOS 专有依赖，白白挡住了 Linux 用户。
>
> **`.webp` 这个后缀还是假的**：URL 以 `webp_3` 结尾，但 CDN 实际返回什么格式
> 看它心情——实测同一篇笔记里 p01 是真 webp、**p02 是 JPEG**。要判格式用
> `file`，别信扩展名。这也是为什么 `dwebp` 会对着某些图报 `BITSTREAM_ERROR`：
> 那根本不是 webp。真需要转格式时用 **`sips`（macOS）或 `ffmpeg`（跨平台）**，
> 两者对真 webp 和 JPEG 都实测可解；**`dwebp` 只吃真 webp，不要用作通用兜底**。

> zsh 坑：目录里没有 `.webp` 时 `rm -f p*.webp` 会报 `no matches found` 并
> **中止那一行**——这是 **shell 自己报的**，`2>/dev/null` 和 `|| true` 都挡不住。
> 所以上面用全新目录，不用 `rm -f` 通配。

然后用 Read 工具**逐张**读 `p01.jpg` … `pNN.jpg`。
长图文常有 20+ 页，**每一页都要读**——正文经常拆在图片里，跳读会漏掉数字。
**边读边记**：正文往往横跨多页（一句话在 p04 结尾、p05 开头接上），
读完一次性重组比读到哪写到哪准确。

### OCR 兜底（仅没有本地图片查看能力时）

需要 `tesseract` 及中文语言包；英文混排时也需要 `eng`。
先用 `tesseract --list-langs` 检查。安装方式见本技能 [README](README.md)；
macOS 可用 `brew install tesseract tesseract-lang`，Debian/Ubuntu 可用
`apt install tesseract-ocr tesseract-ocr-chi-sim tesseract-ocr-eng`。

下面命令从笔记素材目录运行。图文使用 `p*.jpg`，视频改为 `frames/f_*.jpg`
（策略 A/B 的文件在当前目录，使用 `f_*.jpg`）。Python glob 避免 zsh 空匹配问题，
没有图片或任一页识别失败时明确报错；不隐藏 tesseract 的错误。

```bash
python3 - <<'PY'
from pathlib import Path
import subprocess
import sys

files = sorted(Path('.').glob('p*.jpg'))
if not files:
    sys.exit('没有匹配的图片：请检查下载是否完成，以及图片路径和后缀')
for f in files:
    print(f'===== {f} =====', flush=True)
    subprocess.run(['tesseract', str(f), '-', '-l', 'chi_sim+eng'], check=True)
print(f'已处理 {len(files)} 张图片', flush=True)
PY
```

OCR 数字也可能出错；历史样本识别正确不构成准确率保证。表头、特殊符号、
整行文字可能遗漏。保留页／帧对应关系，核对处理张数与素材总数，报告内容来自 OCR。
中文纠错要区分上下文推断与原文；无法确认的数字或符号标为不确定。
工具不可用、关键数字可疑或图表无法重建时，可请用户上传相关页供视觉核对，
不要把 OCR 文本当成已经完整读过画面。


## 第四步（视频）：音轨 + 画面两条腿

视频笔记要走完 4A/4B/4C 三步。**只做 4A 是不够的**——小红书的口播视频
大量信息只在画面上：图表、数字、代码、参数表、"重点"贴纸。
只听音轨会漏掉全部数字，而数字恰恰是最要紧的部分。

**先把 mp4 整个下载到本地、核对字节数，之后 ffprobe / ffmpeg / whisper 全部读本地文件**
（2026-09-18/21 实测后改的。视频 URL 带签名，几小时后过期，过期回第二步重取）：

```bash
WANT=$(python3 -c "import json; print(json.load(open('meta.json'))['videoSize'] or 0)")
curl -sS -L -o video.mp4 -A "$UA" "<videoUrl>"
GOT=$(wc -c < video.mp4 | tr -d ' ')
if [ "$GOT" -lt "$WANT" ]; then            # 被截断了 ⇒ 换 backupUrls[0] 整个重下
  sleep $((RANDOM % 4 + 3))
  curl -sS -L -o video.mp4 -A "$UA" "<videoBackup>"
  GOT=$(wc -c < video.mp4 | tr -d ' ')
fi
echo "下到 $GOT 字节，应为 $WANT"          # 还对不上就**明说这条视频不完整**，别往下装没事

ffprobe -v error -show_entries format=duration,size \
        -show_entries stream=codec_type,width,height -of default=nw=1 video.mp4
```

> **下载到的字节数必须和 stream 的 `size` 对一遍**（2026-09-18/21 实测）。
> 这轮有一条视频的下载被截断在**恰好 524288 字节**（curl 报 error 18），
> 而 `ffprobe` 对着这个残缺文件**照样报出完整时长**（moov atom 在文件开头）。
> 结果抽帧和转写都只覆盖了视频的前半段，而所有看起来像自检的东西——
> ffprobe 读得出、时长对、有帧、有转写——**全部通过**。只有字节数对不上。
> （09-21 用合成片复现过：150 秒的 faststart mp4 砍掉后一半字节，`ffprobe` 仍然报
> `150.000000`、退出码 0；实际能解出来的帧只到第 28 秒。）
>
> 处理：换 `backupUrls[0]` 重下，实测成功。**主 URL 不支持断点续传**（range resume
> 没续上），别在它上面耗。为什么会被截断，不知道，只见过这一次。
>
> **这也是改成"只下载一次"的原因**：08-17 版让 4A 和 4B 各自拿 `<videoUrl>` 流式读，
> 等于同一个视频向 CDN 拉两遍，而且两遍各自可能断在不同位置、谁也不知道。
> 下到本地对过字节数，后面就都是确定的。

> **别用 `curl -sI`（HEAD）单独判可达**（2026-08-17 实测更正）。
> 实际观测到的是：同一个视频 URL，`curl -sI` **先返回 404、二十分钟后又返回
> 200**，而这期间 `ffprobe` 一直读得好好的（169.58 秒、720×1560、33 MB）。
>
> **我不知道那次 404 的成因**（CDN 边缘节点差异？瞬时抖动？）——一次观测
> 撑不起一个机制解释，所以这里只写现象：**HEAD 的结果不可靠，而它失败时
> 视频其实是好的**。照旧文档做会把一个完全可用的链接误判成"已失效"，
> 回头重取——而重取拿到的还是同一个 URL，于是陷入"怎么取都是坏的"的错觉。
>
> 用 `ffprobe` 的理由不只是更准，而是**一条命令同时给三样东西**：可达性
> （能读出来就是通的）、真实时长（用来算抽帧间隔）、分辨率。
> 非要用 curl，也该用范围 GET 而不是 HEAD：
> `curl -sr 0-0 -o /dev/null -w '%{http_code}\n' "<url>"`（实测回 206）。
>
> （09-18/21 补充：**"通"不等于"下全了"**。ffprobe 读得出时长只说明文件头在，
> 见上面的截断教训——完整性只能靠字节数。）

### 4A 音轨 → 带时间轴的转写

```bash
# 只抽音轨，16kHz 单声道（whisper 要求）。41 分钟视频约 1-2 分钟
ffmpeg -y -loglevel error -i video.mp4 -vn -ac 1 -ar 16000 -c:a pcm_s16le v.wav

# 模型：whisper-cli 自带的是 575KB 测试桩，不能用，要真模型（约 1.5GB）。
# **固定放共享缓存，不要下到项目里或 scratchpad**——否则每个项目重下一遍。
MODEL=~/.cache/whisper-models/ggml-large-v3-turbo.bin
[ -f "$MODEL" ] || { mkdir -p ~/.cache/whisper-models && curl -sL -o "$MODEL" \
  https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-large-v3-turbo.bin; }

# 默认 GPU；若日志出现 Metal 分配失败／进程崩溃，改为 GPU_ARGS=(-ng) 后重跑下面命令。
# -ng 是 whisper-cli 的 CPU 模式。不要因此重新下载视频或模型。
GPU_ARGS=()

# 转写。**必须出 srt 不是 txt**——没有时间轴就没法和画面对齐，
# 也整理不出 script。先让 whisper 自己判语言（标题语言 ≠ 内容语言）
LANGD=$(whisper-cli "${GPU_ARGS[@]}" -m "$MODEL" -f v.wav -dl 2>&1 | grep -o 'auto-detected language: [a-z]*' | awk '{print $NF}')
if [ "$LANGD" = zh ]; then
  # 中文：-l zh + 一句简体中文 prompt，术语换成这条视频所在领域的词
  whisper-cli "${GPU_ARGS[@]}" -m "$MODEL" -f v.wav -l zh \
    --prompt "以下是简体中文普通话内容，涉及 <领域术语，顿号分隔，如：大模型、Agent、RAG、KV Cache>。" \
    -osrt -otxt -of transcript -pp
else
  whisper-cli "${GPU_ARGS[@]}" -m "$MODEL" -f v.wav -l auto -osrt -otxt -of transcript -pp
fi

# 转完**必须查复读**：连续 ≥6 行完全相同 ⇒ whisper 掉进了重复循环，加 -mc 0 重跑
LOOP=$(python3 -c "
ls=[l.strip() for l in open('transcript.txt',encoding='utf-8',errors='replace') if l.strip()]
run=best=1
for a,b in zip(ls,ls[1:]):
    run = run+1 if a==b else 1
    best=max(best,run)
print(best)")
echo "最长连续重复：$LOOP 行"
WL=auto; [ "$LANGD" = zh ] && WL=zh
[ "$LOOP" -ge 6 ] && whisper-cli "${GPU_ARGS[@]}" -m "$MODEL" -f v.wav -l "$WL" -mc 0 -osrt -otxt -of transcript -pp
```

> **whisper 的两种失败都不报错，转写文件看起来完全正常**（2026-09-18/21 实测，56 条视频）：
>
> 1. **重复循环**：一条 40 分钟的英文讲座，从 27:51 起把同一句话重复了 **333 次**直到结尾——
>    后 12 分钟的内容等于没有，而 `transcript.txt` 的大小、srt 的时间轴都像模像样。
>    检测办法就是上面那段：连续 ≥6 行相同。加 `-mc 0` 重跑后恢复正常。
> 2. **中文音频结尾的幻觉句**：「请不吝点赞 订阅 转发 打赏支持明镜与点点栏目」。
>    42 条中文视频里 3 条出现，都在转写的最后 1–2 行。**这是 whisper 的产物，不是作者说的**——
>    不要写进 script，更不要当成"作者在引流"记到对账里。
>
> `-l zh` + 那句简体 prompt 的效果：实测输出是简体，专业术语也转得更准。
> prompt 里的术语要按视频的领域换，上面尖括号里的只是这轮（AI/大模型主题）用的例子。

> **2026-10-09 Codex 实测**：默认 GPU 路径出现 `ggml_metal_buffer_init` 分配失败，
> whisper-cli 退出码 139；用 `-ng` 后语言检测成功（英语），769秒视频的完整转写完成，最长连续复读为1行。
> GPU_ARGS 要用于语言检测、完整转写及复读重试三个调用，不只改其中一个。

### 4B 关键帧 → 逐帧读画面

**先量体裁衣**：用第四步开头 `ffprobe` 拿到的时长，按内容形态选抽帧策略
（别再跑一遍——那条命令已经同时给了可达性、时长和分辨率）。

**下面两条命令 2026-08-16 实测通过**（合成测试片：4 个纯色段各 3 秒）。
草稿里想当然写的版本两条都是坏的，坑写在后面。

```bash
# 策略 B（默认，推荐）：固定间隔。**时间戳由序号推算，不需要 metadata**：
#   第 i 张（1-indexed）= (i-1) × N 秒
# N = 时长秒数 / 目标帧数，例如 40 分钟(2400s)要 60 帧 ⇒ N=40
ffmpeg -y -loglevel error -i video.mp4 -vf "fps=1/40:round=up" -q:v 3 f_%03d.jpg
```

```bash
# 策略 B+（2026-09-18/21 批量实测，56 条视频都用它）：密一点采样 + 去掉近似重复帧。
# D=时长(秒，取整)。N = D/90 夹在 [4,20]；2 分钟以内的视频 N=2。上限 60 帧，>30 分钟放到 80
N=$(( D / 90 )); [ "$N" -lt 4 ] && N=4; [ "$N" -gt 20 ] && N=20; [ "$D" -lt 120 ] && N=2
CAP=60; [ "$D" -gt 1800 ] && CAP=80
mkdir -p _f frames
ffmpeg -y -loglevel error -i video.mp4 \
  -vf "fps=1/${N}:round=up,mpdecimate=hi=64*16:lo=64*6:frac=0.25,scale='min(1280,iw)':-2" \
  -vsync vfr -frame_pts 1 -q:v 4 _f/%06d.jpg

# -frame_pts 1 让文件名 = pts 序号（不是"第几张"），所以去重之后仍然有：时间 = 序号 × N
# 超过上限就均匀抽稀；最后把文件名改成时间点，读图的人（或 subagent）不用再换算
N="$N" CAP="$CAP" python3 - <<'PY'
import os, shutil
N = int(os.environ['N']); CAP = int(os.environ['CAP'])
fs = sorted(f for f in os.listdir('_f') if f.endswith('.jpg'))
if len(fs) > CAP:
    step = len(fs) / CAP
    fs = [fs[int(i * step)] for i in range(CAP)]
for f in fs:
    t = int(f.split('.')[0]) * N
    shutil.move(os.path.join('_f', f), os.path.join('frames', 'f_%02dm%02ds.jpg' % (t // 60, t % 60)))
shutil.rmtree('_f')
PY
```

> **B+ 的两个实测要点**（2026-09-18/21）：
> - **没有 `-frame_pts 1` 就别用 `mpdecimate`**。去重之后"第 i 张"和时间不再对应，
>   策略 B 的"按序号推算"会整个错位；加了之后文件名里是 pts 序号，时间 = 序号 × N 照样成立。
> - **`mpdecimate` 不能调得太狠**。试过 `hi=64*48`：**真实的幻灯片换页被当成重复帧丢掉了**——
>   那几页是小字号的文字页。上面的 `hi=64*16:lo=64*6:frac=0.25` 是这轮最后定下来、
>   跑完 56 条的参数。宁可多留几帧重复的，也别漏一页。
>
> 这轮 56 条视频的帧数落在 6–80 张。

> **`round=up` 不能省**（2026-12-23 合成片实测）。`fps` 滤镜默认 `round=near`，第 i 帧取到的
> 是 `i×N + N/2` 附近的画面，标称时间因此**早约半个间隔**：N=8 时标 0/8/16 秒的帧，
> 实际是约 3/11/19 秒（按整秒读数）。加上 `round=up` 后标称与实际一致。
> 此前用旧命令产出的笔记，画面时间都带这个偏差；画面内容和转写时间轴不受影响。

```bash
# 策略 A：场景切换检测。只在"幻灯片式换页、且要精确抓到每次换页时刻"时用。
# eq(n,0) 那一项不能省——否则**封面帧一定丢**（第 0 帧没有前帧可比）
ffmpeg -y -loglevel error -i video.mp4 \
  -vf "select='eq(n,0)+gt(scene,0.2)',metadata=print:file=frames.txt" \
  -vsync vfr -q:v 3 f_%03d.jpg
grep -o 'pts_time:[0-9.]*' frames.txt   # 与 4A 的 srt 对齐用
```

**为什么默认是 B 而不是 A**——实测 A 在 4 段纯色片上只抽到 2/3 次切换：
红→绿那次**连 `gt(scene,0)` 都没触发**，score 根本没产生。
不是阈值调低就能救的，它就是会漏。小红书视频的信息大量是画面上的数字，
**漏一次换页就漏一整屏数字**，而 B 覆盖更均匀，但短于采样间隔的画面仍可能遗漏。
发现口播提到的图表不在采样帧中时，围绕对应时间补抽更密的帧；不要宣称完整覆盖所有画面。
A 只在"必须知道换页发生在第几秒"时才值得用，且用完要对帧数。

**帧数控制在 30–80 张**：每帧都要过一次视觉，100+ 帧是几万 token 且大半重复。
太多就调大 N 重抽，别硬读。

```bash
ls f_*.jpg | wc -l        # 策略 B+ 的帧在 frames/ 下：ls frames | wc -l
```

然后用 Read 工具**逐帧**读。**边读边写帧级摘要**，一帧一行，格式见 4C。
**读完核对"已读张数 = ls 张数"**，差一张就回去补（09-18/21 实测：这个数会被报错，见「批量」一节）。

### 4B 的四个坑（都是实测踩出来的，不是推测）

1. **`metadata=print` 配 `fps` 滤镜输出的是空文件**——`fps` 生成的帧不带
   metadata。策略 B 别指望它给时间戳，按序号算
   （B+ 去重后序号不连续，靠 `-frame_pts 1` 把 pts 序号写进文件名）。
2. **`showinfo` 的输出在 stderr 的 info 级**，`-loglevel error` 会把它整个压掉，
   看起来像"没输出"。要用它就别压 loglevel。
3. **zsh 的 `no matches found`**：`rm -f f_*.jpg` 在没有匹配文件时
   zsh 会**报错并中止那一行**，`2>/dev/null` 挡不住（是 shell 报的不是 rm 报的）。
   可靠做法是每次用全新目录：`rm -rf "$D" && mkdir -p "$D" && cd "$D"`。
4. **变量后面紧跟 `:s=` 会被 zsh 当参数替换修饰符吃掉**
   （`"color=c=$c:s=640x360"` 里的 `$c:s=...` 被解析成替换，报
   `Cannot find color 'red10'`）。ffmpeg 滤镜串里凡是 `$var` 后面跟冒号，
   一律写成 `${var}`。

### 4C 合成：帧级摘要 + 完整 script

两份产出，都写进 scratchpad 落盘，别只留在上下文里：

**① `frames_summary.md` — 逐帧摘要**（每帧一行，读一帧写一行）

```
| # | 时间 | 画面 | 画面上的文字/数字（照抄，不要转述） |
|---|------|------|--------------------------------|
| 01 | 00:00 | 封面 | 「2026 中期选举预测」 |
| 02 | 01:23 | 折线图 | 标普 7610 → 7406，标注 −2.7% |
```

画面文字**照抄原样**，不要顺手改写或换算——这是后面能和音轨对账的前提。

**② `script.md` — 完整 script**

把 srt 的碎句合并成自然段（whisper 断句按停顿，一句常被切三段），
在对应的时间点插入画面信息：

```
## 00:00–01:20  开场
（口播）今天讲一下中期选举年的回撤规律……
> 🖼 01:23 画面：折线图，标普 7610 → 7406，标注 −2.7%

## 01:20–04:05  历史数据
……
```

**这一步的价值全在对账**，不是排版：
- 音轨说"跌了大概三个点"，画面写 `−2.68%` ⇒ **以画面为准**，口播是约数
- 画面有、音轨完全没提的数字/图表 ⇒ 单独列一节「只在画面上出现」
- 音轨有、画面无从印证的断言 ⇒ 标为作者口述主张

### 视频部分的实测要点

- **用 `run_in_background: true` 跑 ffmpeg / 模型下载 / whisper**——都是分钟级。
  4A 和 4B 互不依赖，**同时发出去并行跑**，别串行等。
  （09-18/21 更正：两边都读**本地的 `video.mp4`**。08-17 版让它们各自拿 URL 流式读，
  那是把同一个视频向 CDN 拉两遍，见第四步开头。）
- **标题语言 ≠ 内容语言**。标题中文的笔记，视频可能全英文（实测遇到过；
  09-18/21 这轮 56 条视频里 14 条音轨是英文，其中 12 条的标题是中文）。
  用 `-dl` 先判语言（见 4A），或转写后看结果再决定要不要重跑。
- whisper 会把专业词转错：`mean reversion` → `meme reversion`、
  `Sharpe` → `shop`。**读的时候按上下文还原，别当成作者原话引用。**
  画面上的英文术语通常是对的，可以拿来校正音轨。
- 转写文本约 1KB/分钟，41 分钟约 36KB ≈ 9k token，可以整篇 Read。
- **纯静音视频**（配乐 + 字幕卡）不是失败：4A 会转出空的或全是拟声词的结果，
  这时 4B 就是全部内容。**别因为转写为空就说"读不到"。**

## 批量：收藏专辑 / 多条笔记（2026-09-18 / 09-21 实测，73 条）

前面几步都是"一条笔记"的做法。用户丢过来的是一个**收藏专辑**或一串链接时，
多出三件事：拿清单、控制节奏、别让主 agent 的上下文被几千张帧撑爆。

### 拿专辑的笔记清单

专辑页要登录态才看得到，这轮是在**用户自己已经登录着的浏览器**里读的——agent 不替用户登录、
不碰凭据（文档开头那条不变）。**登录态下只读清单这一页；笔记内容一条都不在登录态下取**，
取内容全部回到未登录的 `curl`。

清单在页面的 store 里：

```
window.__INITIAL_STATE__.board.boardFeedsMap[<boardId>].notes
    每项：noteId, xsecToken, type, displayTitle
```

- **里面是 Vue ref**，直接读拿到的是包装对象，要解 `_rawValue` / `_value`。
- **列表是虚拟滚动的**，DOM 里的卡片不是全部。**慢慢往下滚**让它逐页加载，
  然后**读 store，不要数 DOM**。
- **这些 `xsecToken` 在未登录状态下能用**，`xsec_source` 填 `pc_board`：
  `https://www.xiaohongshu.com/discovery/item/<noteId>?xsec_token=<xsecToken>&xsec_source=pc_board`
  （这轮实际请求的 URL 末尾还带了 `&type=video` / `&type=normal`；没测过不带会怎样。）
- **网页清单可能比专辑标的数量少**：这个专辑页头写着 **86** 条，store 里滚到底是
  **73 条且 `hasMore=false`**。差的 13 条在网页端没拿到，原因不知道。
  **向用户交代时两个数字都要报**，别把 73 说成"整个专辑"。

```js
// 路径是实测的；这段 JS 本身只在 mock 对象上测过（ref 包在哪一层当时没记下来，所以每层都解一遍）
(() => {
  const un = x => (x && typeof x === 'object' && ('_rawValue' in x || '_value' in x)) ? (x._rawValue ?? x._value) : x;
  const map = un(un(window.__INITIAL_STATE__.board).boardFeedsMap);
  const id = Object.keys(map)[0];                       // 或者直接填 boardId
  const feed = un(map[id]);
  const notes = (un(feed.notes) || []).map(un);
  return {boardId: id, count: notes.length, feedKeys: Object.keys(feed),   // hasMore 在 feedKeys 里找
          notes: notes.map(n => ({noteId: n.noteId, xsecToken: n.xsecToken, type: n.type, title: n.displayTitle}))};
})()
```

### 节奏：一次一条，慢慢来

73 条跑完**没有触发过一次验证码或 403**，用的节奏是：

- **一次只处理一条笔记**，没有并发，也没有"for 循环一口气抓完"的脚本——
  主 agent 每次调一回"处理单条"的脚本，处理完再调下一条。
- 每条开始前**随机停 25–75 秒**；页面和视频下载之间再停 2–5 秒；图文的页与页之间 1–3 秒。
- **全部未登录**抓取（移动 UA 的 `curl`）。
- 73 个 `raw.html` 的修改时间落在 09-21 的 01:05–03:07（本地时间），前后约两小时。

这只说明**这个节奏没出事**，不说明更快也没事——更快的没测过，也不要去测。
慢的代价只是时间。

每条笔记一个目录、结尾写一个 `status.json`（`ok`、卡在哪一步 `stage`、帧数、
`truncatedDownload`），`raw.html` 已存在就不重抓——中途断了可以接着跑，
失败的条目一眼看得出，不会混在"成功"里。

### 每条笔记交给一个 subagent 读

一条视频最多 60–80 帧（这轮实际 6–80），73 条加起来是几千张图，主 agent 自己读不完。
实测可行的分工：

- **主 agent**：跑抓取脚本、看 `status.json`、派活、收 3–6 行回执、最后汇总。**只传文件路径**
  （素材目录、要写的 md 路径、序号），不传内容，也不把 subagent 写的笔记读回来。
- **每条笔记一个阅读 subagent**（Claude 可用 Sonnet；Codex 用当前可用的 agent）：读 `meta.json` + 转写全文 + **逐张读完每一帧**，
  写出 markdown 笔记和一个 `summary.json`（分类、难度、质量分、一句话概括、要点、存疑），
  后者供主 agent 最后做索引和汇总。**subagent 不联网**——素材全在本地，
  指令里要明写"不要访问 xiaohongshu.com 或任何 CDN"，抓取节奏只由主 agent 一处控制。
- whisper 原文用 `cat >>` **机械地追加**到 md 末尾，不让 subagent 重打一遍。
- 前面的「汇报纪律」原样写进给 subagent 的指令里（数字照抄画面、看不清就写看不清、
  区分作者主张与事实、转写为空以画面为准）。

> **subagent 有时会把"读了多少帧"报错**（2026-09-18/21 实测）。
> 指令里要求它：先 `ls frames` 拿总张数，动笔前核对"已读张数 = ls 张数"，差一张就回去补，
> **并在回执里把两个数字都报出来**。漏读的帧在成品笔记里不会留下任何痕迹，
> 这两个数字是主 agent 唯一能查的东西。

> **不要在 bash 脚本还有实例在跑的时候改它**（2026-09-18/21 实测）。bash 是边读边执行的，
> 文件被改了之后，正在跑的那个实例在脚本末尾报了一个**假的 syntax error**——
> 那个报错是假的，改完的脚本本身没有语法问题。要改脚本，等当前这条跑完。

## 汇报纪律

这类内容会被拿去做交易决策，**准确性优先于完整性**：

1. **拿不到的部分明确说拿不到**，不要用 desc 脑补正文。附件（.docx 等）
   需要登录下载，通常拿不到——直说。
2. **数字要精确**，不要约等于。图上被遮挡的数字如果是倒推出来的，
   必须标明"倒推"并给出验算依据。
3. **区分作者主张与已验证事实**。笔记里的回测数字几乎都不含成本、
   样本量常常极小（实测见过 n=9 报 PF 10.71）——照搬前先看样本量和成本口径。
4. **评论区常有最要害的质疑**，一并读（`get_page_text` 可拿到；
   **2026-09-18/21 实测：不用开浏览器**——移动版页面的 state 里自带首屏评论和楼中楼，
   第二步已经写进 `meta.json`。只有首屏，汇报里照实写"首屏评论"）。
   评论区空的（显示"这是一片荒地"）也要说一句——**"没人质疑"本身是信息**，
   和"我没去看"是两回事。顺带记下赞/藏数：个位数互动的笔记，
   不存在"经过市场检验"这回事。
5. **音轨与画面冲突时以画面为准**，并明确写出两者分别说了什么。
   口播讲约数（"跌了大概三个点"）、画面是精确值（`−2.68%`），这不算冲突；
   **数量级或方向不一致才是**，那种必须单独指出来。
6. **图文笔记同样要做内部对账**。实测这条：同一篇里 P4 写高点 7609、
   P6 按 7610 算档位；P3 声称"五次里四次"，但 P2 的表格只撑得起三次
   （另一次要靠后文另一段补，且那段没给数字）。
   **笔记内部不自洽的地方，是最该在汇报里点名的地方**——
   照抄结论等于把作者的错误一起搬进决策。
