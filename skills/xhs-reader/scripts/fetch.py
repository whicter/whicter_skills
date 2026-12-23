#!/usr/bin/env python3
"""取一条小红书笔记：解析链接 → 抓移动版页面 → 写 meta.json → 下载视频或图片。

用法：python3 fetch.py '<分享文案、短链或带 xsec_token 的完整链接>' <输出目录> [--meta-only]
      python3 fetch.py --parse <已存的 raw.html>      只离线解析，打印 JSON，不联网
只依赖 python3 标准库和 curl。不登录，不带 cookie，一次只处理一条，失败不自动重抓页面。
"""
import datetime
import json
import random
import re
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import urlparse

# 移动端 UA 是必需的：默认 UA 和桌面 UA 都会 302 到 /login
UA = ('Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) AppleWebKit/605.1.15 '
      '(KHTML, like Gecko) Version/17.5 Mobile/15E148 Safari/604.1')
HOSTS = ('xiaohongshu.com', 'rednote.com', 'xhslink.cn', 'xhslink.com')


def curl(url, *args):
    if urlparse(url).scheme not in ('http', 'https'):
        sys.exit(f'拒绝非 http(s) 地址：{url}')
    r = subprocess.run(['curl', '-sS', '--proto', '=http,https', '--proto-redir', '=http,https',
                        '--connect-timeout', '15', '-A', UA, *args, '--', url],
                       capture_output=True, text=True)
    if r.returncode:
        print(f'curl 退出码 {r.returncode}：{r.stderr.strip()}', file=sys.stderr)
    return r.returncode, r.stdout


def resolve(text):
    """返回 (笔记 ID, discovery/item 形式的 URL)。查询串原样保留，xsec_token 在里面。"""
    for url in re.findall(r'https?://[A-Za-z0-9\-._~:/?#\[\]@!$&()*+,;=%]+', text):
        for _ in range(4):                      # 逐跳解析，不用 -L：它会一路跟进登录页
            p = urlparse(url)
            host = p.hostname or ''
            if not any(host == h or host.endswith('.' + h) for h in HOSTS):
                break
            m = re.search(r'/(?:discovery/item|explore|board/[^/]+|user/profile/[^/]+)/([0-9a-f]{24})', p.path)
            if m:
                if 'xsec_token=' not in p.query:
                    print('⚠️ 链接没有 xsec_token，很可能被重定向到登录页', file=sys.stderr)
                return m.group(1), f'https://www.xiaohongshu.com/discovery/item/{m.group(1)}?{p.query}'
            _, nxt = curl(url, '-m', '30', '-o', '/dev/null', '-w', '%{redirect_url}')
            if not nxt:
                break
            url = nxt
    sys.exit('没有解析出笔记 ID：请确认是单条笔记的分享链接')


def get_page(url, raw):
    _, w = curl(url, '-m', '40', '-o', str(raw), '-w', '%{http_code}\t%{redirect_url}')
    return (w.split('\t') + ['', ''])[:2]


def comment(c):     # 评论里是 user.nickname（小写 n），笔记作者是 user.nickName（大写 N）
    return {'user': (c.get('user') or {}).get('nickname'), 'content': c.get('content'),
            'likes': c.get('likeCount'), 'replies': [comment(s) for s in c.get('subComments') or []]}


def parse(html):
    m = re.search(r'window\.__INITIAL_STATE__\s*=\s*(\{.*?\})\s*</script>', html, re.S)
    if not m:
        raise ValueError('页面里没有 __INITIAL_STATE__')
    # state 不是合法 JSON：里面有裸的 undefined
    data = json.loads(re.sub(r'\bundefined\b', 'null', m.group(1)))['noteData']['data']
    nd = data['noteData']
    v = nd.get('video') or {}
    st = (v.get('media') or {}).get('stream') or {}
    cand = (st.get('h264') or []) + (st.get('h265') or [])
    images = nd.get('imageList') or []
    urls = []
    for im in images:
        u = im.get('url') or im.get('urlSizeLarge')
        if not u and im.get('infoList'):
            u = im['infoList'][-1].get('url')
        if u:
            urls.append(u)
    return {
        'title': nd.get('title'), 'type': nd.get('type'),       # 'video' / 'normal'（图文）
        'author': (nd.get('user') or {}).get('nickName'),
        'date': datetime.datetime.fromtimestamp(nd['time'] / 1000).strftime('%Y-%m-%d') if nd.get('time') else None,
        'interact': {k: (nd.get('interactInfo') or {}).get(k)
                     for k in ('likedCount', 'collectedCount', 'commentCount', 'shareCount')},
        'tags': [t.get('name') for t in nd.get('tagList') or []],
        'desc': nd.get('desc'),
        'durationSec': (v.get('capa') or {}).get('duration'),   # 秒；stream 里的 duration 是毫秒
        'videoUrl': cand[0]['masterUrl'] if cand else None,
        'videoBackup': (cand[0].get('backupUrls') or [None])[0] if cand else None,
        'videoSize': cand[0].get('size') if cand else None,     # 字节，下载后拿它对账
        'imageCount': len(images),                              # 视频笔记也有 1 张（封面）
        'imageUrls': urls,
        'comments': [comment(c) for c in (data.get('commentData') or {}).get('comments') or []],
    }


def download(url, dest, size=None):
    """下载并核对字节数（优先用页面给的 size，其次响应头）。返回 (是否完整, 说明)。"""
    code, out = curl(url, '-L', '-m', '900', '-o', str(dest), '-w',
                     '%{http_code}\t%header{content-length}\t%{content_type}')
    status, length, ctype = (out.split('\t') + ['', '', ''])[:3]
    want = size or (int(length) if length.isdigit() else None)
    got = dest.stat().st_size if dest.exists() else 0
    ok = code == 0 and status == '200' and got > 0 and (want is None or got == want)
    return ok, {'file': dest.name, 'http': status, 'bytes': got, 'expected': want, 'contentType': ctype}


def fetch_one(urls, dest, size=None):
    ok, info = False, {'file': dest.name, 'error': '没有下载地址'}
    for i, url in enumerate(u for u in urls if u):
        if i:
            time.sleep(random.uniform(3, 6))
        ok, info = download(url, dest, size)
        if ok or info['http'] in ('403', '429'):
            break
    if ok and dest.suffix == '.img':            # 按实际格式改后缀，URL 里的后缀不可信
        ext = {'image/webp': '.webp', 'image/jpeg': '.jpg', 'image/png': '.png'}.get(info['contentType'].split(';')[0])
        if ext:
            info['file'] = dest.rename(dest.with_suffix(ext)).name
    info['ok'] = ok
    return info


def main():
    args = [a for a in sys.argv[1:] if a != '--meta-only']
    if len(args) != 2:
        sys.exit(__doc__)
    if args[0] == '--parse':
        print(json.dumps(parse(Path(args[1]).read_text('utf-8', 'replace')), ensure_ascii=False, indent=2))
        return
    out = Path(args[1])
    out.mkdir(parents=True, exist_ok=True)
    if (out / 'meta.json').exists():
        sys.exit(f'{out} 已有 meta.json：每条笔记用一个新目录')

    nid, url = resolve(args[0])
    raw = out / 'raw.html'
    status, redirect = get_page(url, raw)
    # 部分网络出口会被转到国际站的同一篇笔记，页面结构相同：只跟这一跳，其它跳转（登录、拦截）都不跟
    p = urlparse(redirect)
    if status in ('301', '302') and p.hostname == 'www.rednote.com' and p.path == f'/discovery/item/{nid}':
        time.sleep(random.uniform(2, 5))
        url = redirect
        status, redirect = get_page(url, raw)
    html = raw.read_text('utf-8', 'replace') if raw.exists() else ''
    try:
        if status != '200':
            if 'xhs_sec_server' in redirect or '/404/sec_' in redirect:
                raise ValueError('被安全系统拦截')
            raise ValueError(f'重定向到 {redirect.split("?")[0]}' if redirect else '状态异常')
        meta = {'id': nid, 'url': url, **parse(html)}
    except (ValueError, KeyError, TypeError) as e:
        sys.exit(f'页面没有笔记数据（HTTP {status}，{len(html)} 字符）：{e!r}。'
                 '可能是 token 失效、笔记不可见、验证页或页面改版，停下来看 raw.html，不要连续重试')
    (out / 'meta.json').write_text(json.dumps(meta, ensure_ascii=False, indent=2), 'utf-8')
    hide = ('url', 'videoUrl', 'videoBackup', 'imageUrls', 'comments')
    print(json.dumps({k: x for k, x in meta.items() if k not in hide}, ensure_ascii=False, indent=2))
    print(f'首屏评论 {len(meta["comments"])} 条，在 meta.json')
    if '--meta-only' in sys.argv:
        return

    is_video = meta['type'] == 'video'          # 按 type 分流：视频笔记的 imageCount 也是 1
    results = []
    if is_video:
        time.sleep(random.uniform(2, 5))
        results.append(fetch_one([meta['videoUrl'], meta['videoBackup']], out / 'video.mp4', meta['videoSize']))
    for i, u in enumerate(meta['imageUrls'], 1):
        time.sleep(random.uniform(1, 3))
        results.append(fetch_one([u], out / (f'cover{i:02d}.img' if is_video else f'p{i:02d}.img')))
    (out / 'downloads.json').write_text(json.dumps(results, ensure_ascii=False, indent=2), 'utf-8')
    print(json.dumps(results, ensure_ascii=False, indent=2))
    bad = sum(not r['ok'] for r in results) + meta['imageCount'] - len(meta['imageUrls'])
    if bad or not results:
        sys.exit(f'素材不完整：{bad} 项失败')


if __name__ == '__main__':
    main()
