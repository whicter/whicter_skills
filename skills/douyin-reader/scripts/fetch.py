#!/usr/bin/env python3
"""取一条抖音作品：解析链接 → 抓公开分享页 → 写 meta.json → 下载视频或图片。

用法：python3 fetch.py '<分享文案、短链、完整链接或作品 ID>' <输出目录> [--meta-only]
只依赖 python3 标准库和 curl。不登录，不带 cookie，一次只处理一条，失败不自动重试。
"""
import datetime
import json
import random
import re
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import parse_qs, urlparse

UA = ('Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) AppleWebKit/605.1.15 '
      '(KHTML, like Gecko) Version/17.5 Mobile/15E148 Safari/604.1')
HOSTS = ('douyin.com', 'iesdouyin.com')


def curl(url, *args):
    if urlparse(url).scheme != 'https':
        sys.exit(f'拒绝非 https 地址：{url}')
    r = subprocess.run(['curl', '-sS', '--proto', '=https', '--proto-redir', '=https',
                        '--connect-timeout', '15', '-A', UA, *args, '--', url], capture_output=True, text=True)
    if r.returncode:
        print(f'curl 退出码 {r.returncode}：{r.stderr.strip()}', file=sys.stderr)
    return r.returncode, r.stdout


def id_from_url(url):
    p = urlparse(url)
    m = re.search(r'/(?:video|note|slides|shipin)/(\d{15,20})', p.path)
    if m:
        return m.group(1)
    q = parse_qs(p.query)
    for key in ('modal_id', 'aweme_id', 'item_id'):
        if re.fullmatch(r'\d{15,20}', q.get(key, [''])[0]):
            return q[key][0]
    return None


def resolve(text):
    if re.fullmatch(r'\s*\d{15,20}\s*', text):
        return text.strip()
    for url in re.findall(r'https?://[A-Za-z0-9\-._~:/?#\[\]@!$&()*+,;=%]+', text):
        url = re.sub(r'^http:', 'https:', url)
        for _ in range(4):                      # 逐跳解析，每一跳都核对域名
            host = urlparse(url).hostname or ''
            if not any(host == h or host.endswith('.' + h) for h in HOSTS):
                break
            found = id_from_url(url)
            if found:
                return found
            _, nxt = curl(url, '-m', '30', '-o', '/dev/null', '-w', '%{redirect_url}')
            if not nxt:
                break
            url = re.sub(r'^http:', 'https:', nxt)
    sys.exit('没有解析出作品 ID：请确认是单条作品链接（不是主页、直播间或合集）')


def download(url, dest):
    """下载并用响应的 Content-Length 核对字节数。返回 (是否完整, 说明)。"""
    code, out = curl(url, '-L', '-m', '900', '-o', str(dest), '-w',
                     '%{http_code}\t%header{content-length}\t%{content_type}')
    status, want, ctype = (out.split('\t') + ['', '', ''])[:3]
    got = dest.stat().st_size if dest.exists() else 0
    ok = code == 0 and status == '200' and got > 0
    if ok and want.isdigit():
        ok = got == int(want)
    return ok, {'file': dest.name, 'http': status, 'bytes': got,
                'expected': int(want) if want.isdigit() else None, 'contentType': ctype}


def main():
    args = [a for a in sys.argv[1:] if a != '--meta-only']
    if len(args) != 2:
        sys.exit(__doc__)
    out = Path(args[1])
    out.mkdir(parents=True, exist_ok=True)
    if (out / 'meta.json').exists():
        sys.exit(f'{out} 已有 meta.json：每条作品用一个新目录')

    vid = resolve(args[0])
    raw = out / 'raw.html'
    _, status = curl(f'https://www.iesdouyin.com/share/video/{vid}/', '-m', '40',
                     '-o', str(raw), '-w', '%{http_code}')
    html = raw.read_text('utf-8', 'replace') if raw.exists() else ''
    m = re.search(r'window\._ROUTER_DATA\s*=\s*(\{.*?\})\s*</script>', html, re.S)
    if status != '200' or not m:
        sys.exit(f'分享页没有数据（HTTP {status}，{len(html)} 字符）。可能是验证页或页面改版，停下来看 raw.html，不要连续重试')
    res = next((p['videoInfoRes'] for p in json.loads(m.group(1))['loaderData'].values()
                if isinstance(p, dict) and p.get('videoInfoRes')), {})
    items = res.get('item_list') or []
    if not items:
        sys.exit(f'作品不可读（已删除、私密或受限）：{json.dumps(res.get("filter_list"), ensure_ascii=False)}')

    it = items[0]
    v, st = it.get('video') or {}, it.get('statistics') or {}
    images = [im['url_list'] for im in it.get('images') or [] if im.get('url_list')]
    meta = {
        'id': vid, 'url': f'https://www.douyin.com/{"note" if it.get("images") else "video"}/{vid}',
        'type': 'images' if it.get('images') else 'video', 'awemeType': it.get('aweme_type'),
        'desc': it.get('desc'), 'author': (it.get('author') or {}).get('nickname'),
        'date': datetime.datetime.fromtimestamp(it['create_time']).strftime('%Y-%m-%d') if it.get('create_time') else None,
        'tags': [t['hashtag_name'] for t in it.get('text_extra') or [] if t.get('hashtag_name')],
        'stats': {k: st.get(k) for k in ('digg_count', 'collect_count', 'comment_count', 'share_count')},
        'platformNotice': (it.get('risk_infos') or {}).get('content') or None,
        'durationSec': (v.get('duration') or 0) / 1000 or None,
        'imageCount': len(it.get('images') or []),
        'videoUrls': (v.get('play_addr') or {}).get('url_list') or [], 'imageUrls': images,
    }
    (out / 'meta.json').write_text(json.dumps(meta, ensure_ascii=False, indent=2), 'utf-8')
    print(json.dumps({k: x for k, x in meta.items() if not k.endswith('Urls')}, ensure_ascii=False, indent=2))
    if '--meta-only' in sys.argv:
        return

    results, bad = [], 0
    if meta['type'] == 'video':
        jobs = [(meta['videoUrls'], out / 'video.mp4')]
    else:
        jobs = [(u, out / f'p{i:02d}.img') for i, u in enumerate(images, 1)]
        bad = meta['imageCount'] - len(images)
    for urls, dest in jobs:
        time.sleep(random.uniform(1, 4))
        ok, info = False, {'file': dest.name, 'error': '没有下载地址'}
        for url in urls[:4]:                    # 同一素材的不同 CDN 地址，依次各试一次
            ok, info = download(url, dest)
            if ok or info['http'] in ('403', '429'):
                break
            time.sleep(random.uniform(3, 6))
        if ok and dest.suffix == '.img':        # 按实际格式改后缀，读图工具要靠它识别
            ext = {'image/webp': '.webp', 'image/jpeg': '.jpg', 'image/png': '.png'}.get(info['contentType'].split(';')[0])
            if ext:
                info['file'] = dest.rename(dest.with_suffix(ext)).name
        info['ok'] = ok
        bad += not ok
        results.append(info)
    (out / 'downloads.json').write_text(json.dumps(results, ensure_ascii=False, indent=2), 'utf-8')
    print(json.dumps(results, ensure_ascii=False, indent=2))
    if bad or not results:
        sys.exit(f'素材不完整：{bad} 项失败')


if __name__ == '__main__':
    main()
