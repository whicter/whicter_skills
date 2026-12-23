#!/usr/bin/env python3
"""处理 fetch.py 下好的 video.mp4：本地转写 + 抽关键帧（两者并行）。

用法：python3 process.py <素材目录> [--prompt '涉及的术语，顿号分隔'] [--cpu] [--only audio|frames]
产出：transcript.srt / transcript.txt、frames/f_MMmSSs.jpg、sheets/sNN.jpg（拼图总览）、
      script.md（转写全文 + 对应时间的画面，图文对照初稿）、process.json
"""
import argparse
import json
import re
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

MODEL = Path.home() / '.cache/whisper-models/ggml-large-v3-turbo.bin'


def run(cmd):
    r = subprocess.run([str(c) for c in cmd], capture_output=True, text=True, errors='replace')
    if r.returncode:
        raise RuntimeError(f'{cmd[0]} 退出码 {r.returncode}：{r.stderr.strip()[-800:]}')
    return r


def probe(path):
    out = run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration:stream=codec_type',
               '-of', 'json', path]).stdout
    d = json.loads(out)
    return float(d['format']['duration']), {s['codec_type'] for s in d['streams']}


def longest_repeat(path):
    lines = [x.strip() for x in path.read_text('utf-8', 'replace').splitlines() if x.strip()]
    best = cur = 1 if lines else 0
    for a, b in zip(lines, lines[1:]):
        cur = cur + 1 if a == b else 1
        best = max(best, cur)
    return best


def audio(d, prompt, cpu):
    wav = d / 'v.wav'
    run(['ffmpeg', '-y', '-loglevel', 'error', '-i', d / 'video.mp4', '-vn', '-ac', '1',
         '-ar', '16000', '-c:a', 'pcm_s16le', wav])
    base = ['whisper-cli', *(['-ng'] if cpu else []), '-m', MODEL, '-f', wav]
    det = run([*base, '-dl'])
    m = re.search(r'auto-detected language: (\w+)', det.stderr + det.stdout)
    lang = m.group(1) if m else 'auto'
    cmd = [*base, '-l', lang, '-osrt', '-otxt', '-of', d / 'transcript']
    if lang == 'zh':
        cmd += ['--prompt', '以下是简体中文普通话内容' + (f'，涉及{prompt}' if prompt else '') + '。']
    run(cmd)
    repeat, retried = longest_repeat(d / 'transcript.txt'), False
    if repeat >= 6:                             # whisper 掉进重复循环，不报错
        run([*cmd, '-mc', '0'])
        repeat, retried = longest_repeat(d / 'transcript.txt'), True
    return {'language': lang, 'longestRepeat': repeat, 'retriedWithMc0': retried,
            'chars': len((d / 'transcript.txt').read_text('utf-8', 'replace').strip())}


def frames(d, dur):
    n = 2 if dur < 120 else max(4, min(20, int(dur // 90)))
    cap = 80 if dur > 1800 else 60
    tmp, out = d / '_f', d / 'frames'
    for p in (tmp, out):
        shutil.rmtree(p, ignore_errors=True)
        p.mkdir()
    # round=up：第 i 帧取 t<=i*N 的最后一帧，文件名时间才准；-frame_pts 让去重后序号仍对应时间
    run(['ffmpeg', '-y', '-loglevel', 'error', '-i', d / 'video.mp4', '-vf',
         f"fps=1/{n}:round=up,mpdecimate=hi=64*16:lo=64*6:frac=0.25,scale='min(1280,iw)':-2",
         '-fps_mode', 'vfr', '-frame_pts', '1', '-q:v', '4', tmp / '%06d.jpg'])
    fs = sorted(tmp.glob('*.jpg'))
    sampled = len(fs)
    if sampled > cap:
        fs = [fs[int(i * sampled / cap)] for i in range(cap)]
    for f in fs:
        t = int(f.stem) * n
        f.rename(out / f'f_{t // 60:02d}m{t % 60:02d}s.jpg')
    shutil.rmtree(tmp)
    return {'intervalSec': n, 'sampled': sampled, 'kept': len(fs), 'sheets': sheets(d, out)}


def sheets(d, src):
    """把帧按时间顺序拼成总览图，返回 {拼图文件: [帧文件, ...]}（从左到右、从上到下）。"""
    out = d / 'sheets'
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir()
    fs = sorted(src.glob('*.jpg'), key=lambda f: [int(x) for x in re.findall(r'\d+', f.stem)])
    if not fs:
        return {}
    w, h = map(int, run(['ffprobe', '-v', 'error', '-show_entries', 'stream=width,height',
                         '-of', 'csv=p=0:s=x', fs[0]]).stdout.strip().split('x'))
    cols, rows, width = (3, 4, 512) if w >= h else (5, 2, 360)
    index = {}
    for i in range(0, len(fs), cols * rows):
        part = fs[i:i + cols * rows]
        name = f's{i // (cols * rows) + 1:02d}.jpg'
        listing = out / 'list.txt'
        listing.write_text(''.join(f"file '../frames/{f.name}'\n" for f in part), 'utf-8')
        run(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'concat', '-safe', '0', '-i', listing,
             '-vf', f'scale={width}:-2,tile={cols}x{rows}:padding=6', '-frames:v', '1', '-q:v', '3', out / name])
        listing.unlink()
        index[name] = [f.stem for f in part]
    return index


def script(d):
    """把全部转写和全部帧按时间合并成 script.md。返回 {帧数, 转写段数}，两者都不会被丢掉。"""
    items = []
    for f in (d / 'frames').glob('*.jpg'):
        m, sec = map(int, re.findall(r'\d+', f.stem))
        items.append((m * 60 + sec, 0, f'![{m:02d}:{sec:02d}](frames/{f.name})'))
    shots = len(items)
    srt = d / 'transcript.srt'
    for block in re.split(r'\n\s*\n', srt.read_text('utf-8', 'replace') if srt.exists() else ''):
        m = re.search(r'(\d+):(\d+):(\d+)[,.](\d+) --> [^\n]*\n(.+)', block, re.S)
        if m:
            h, mi, sec, ms = map(int, m.groups()[:4])
            items.append((h * 3600 + mi * 60 + sec + ms / 1000, 1, ' '.join(m.group(5).split())))
    meta = json.loads((d / 'meta.json').read_text('utf-8')) if (d / 'meta.json').exists() else {}
    title = meta.get('title') or (meta.get('desc') or '完整脚本').split('\n')[0]
    lines = [f'# {title}', '', ' · '.join(str(meta[k]) for k in ('author', 'date') if meta.get(k)), '',
             '> 自动转写与采样画面按时间合并的初稿，未校对。', '']
    prev = None
    for t, kind, text in sorted(items):
        if kind == 0:
            lines += ['', text, '']
        else:
            if prev != 1:
                lines.append(f'**{int(t) // 60:02d}:{int(t) % 60:02d}**  ')
            lines.append(text + '  ')
        prev = kind
    (d / 'script.md').write_text('\n'.join(lines) + '\n', 'utf-8')
    return {'frames': shots, 'segments': len(items) - shots}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('dir', type=Path)
    ap.add_argument('--prompt', default='')
    ap.add_argument('--cpu', action='store_true')
    ap.add_argument('--only', choices=['audio', 'frames'])
    a = ap.parse_args()
    d = a.dir.resolve()
    if not (d / 'video.mp4').is_file():
        sys.exit(f'{d} 里没有 video.mp4：先确认 fetch.py 成功，且作品是视频')
    do_audio, do_frames = a.only != 'frames', a.only != 'audio'
    need = ['ffmpeg', 'ffprobe'] + (['whisper-cli'] if do_audio else [])
    missing = [c for c in need if not shutil.which(c)]
    if missing:
        sys.exit(f'缺少 {", ".join(missing)}（macOS：brew install ffmpeg whisper-cpp）')
    if do_audio and not MODEL.exists():
        sys.exit(f'缺少 whisper 模型：{MODEL}（下载方法见 SKILL.md）')

    dur, kinds = probe(d / 'video.mp4')
    res, failed = {'durationSec': round(dur, 2)}, False
    with ThreadPoolExecutor() as ex:
        jobs = {}
        if do_audio and 'audio' in kinds:
            jobs['audio'] = ex.submit(audio, d, a.prompt, a.cpu)
        elif do_audio:
            res['audio'] = '没有音轨'
        if do_frames:
            jobs['frames'] = ex.submit(frames, d, dur)
        for k, j in jobs.items():
            try:
                res[k] = j.result()
            except Exception as e:
                res[k], failed = {'error': str(e)}, True
    if (d / 'frames').is_dir() or (d / 'transcript.srt').exists():
        res['script'] = script(d)
    (d / 'process.json').write_text(json.dumps(res, ensure_ascii=False, indent=2), 'utf-8')
    print(json.dumps(res, ensure_ascii=False, indent=2))
    sys.exit(1 if failed else 0)


if __name__ == '__main__':
    main()
