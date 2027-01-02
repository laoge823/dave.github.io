"""github.com 直连不通时的备用推送通道：走 api.github.com 的 Git Data API。

为什么需要它
------------
2027-01-02 晚 github.com 全 IP 的 TLS 都被重置（TCP 通、握手失败），
但 api.github.com 正常。git push 走的是 github.com，必然失败。

所以这里用 Git Data API 手动造一个 commit：
  1. 取远端 source 分支当前 commit 与它的 tree
  2. 逐个文件建 blob
  3. 用原 tree 建新 tree（只覆盖这几个 path）
  4. 建 commit（parent 指向远端当前 commit）
  5. 更新 branch ref

好处：本地不必先 commit，页面内容直接以磁盘为准。
"""
import base64
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request

SRC = r'D:\workBuddy工作区\2026-12-31-11-02-50\blog\src'
OWNER, REPO, BRANCH = 'laoge823', 'dave.github.io', 'source'
API = 'https://api.github.com'


def token():
    inp = 'protocol=https\nhost=github.com\n\n'
    p = subprocess.run(['git', 'credential', 'fill'], input=inp, text=True,
                       capture_output=True, timeout=30)
    for ln in (p.stdout or '').splitlines():
        if ln.startswith('password='):
            return ln.split('=', 1)[1]
    sys.exit('取不到 token')


TOK = token()


def req(method, path, body=None):
    url = path if path.startswith('http') else API + path
    data = json.dumps(body).encode() if body is not None else None
    r = urllib.request.Request(url, data=data, method=method)
    r.add_header('Authorization', 'Bearer ' + TOK)
    r.add_header('Accept', 'application/vnd.github+json')
    r.add_header('X-GitHub-Api-Version', '2022-11-28')
    if data:
        r.add_header('Content-Type', 'application/json')
    # 走本机代理（api.github.com 在代理下可用）
    proxy = os.environ.get('HTTPS_PROXY') or os.environ.get('https_proxy')
    if proxy:
        op = urllib.request.build_opener(urllib.request.ProxyHandler({'https': proxy, 'http': proxy}))
    else:
        op = urllib.request.build_opener()
    try:
        with op.open(r, timeout=45) as resp:
            return resp.status, json.loads(resp.read().decode() or '{}')
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode() or '{}')


def main():
    files = sys.argv[1:]
    msg = os.environ.get('COMMIT_MSG', 'chore: 更新站点')
    if not files:
        sys.exit('用法: api_push.py <file1> <file2> ...')

    # 1. 远端分支当前状态
    st, ref = req('GET', f'/repos/{OWNER}/{REPO}/git/ref/heads/{BRANCH}')
    if st != 200:
        sys.exit(f'取 ref 失败 {st}: {ref}')
    parent = ref['object']['sha']
    st, cm = req('GET', f'/repos/{OWNER}/{REPO}/git/commits/{parent}')
    if st != 200:
        sys.exit(f'取 commit 失败 {st}: {cm}')
    base_tree = cm['tree']['sha']
    print(f'远端 {BRANCH} 当前: {parent[:7]}  tree {base_tree[:7]}')

    # 2. 建 blob
    tree_items = []
    for rel in files:
        p = os.path.join(SRC, rel.replace('/', os.sep))
        content = open(p, 'rb').read()
        st, blob = req('POST', f'/repos/{OWNER}/{REPO}/git/blobs',
                       {'content': base64.b64encode(content).decode(), 'encoding': 'base64'})
        if st not in (200, 201):
            sys.exit(f'建 blob 失败 {rel} {st}: {blob}')
        tree_items.append({'path': rel, 'mode': '100644', 'type': 'blob', 'sha': blob['sha']})
        print(f'  blob {rel:42s} {len(content):>7d} 字节  {blob["sha"][:7]}')

    # 3. 建 tree（base_tree 保留其它文件）
    st, tree = req('POST', f'/repos/{OWNER}/{REPO}/git/trees',
                   {'base_tree': base_tree, 'tree': tree_items})
    if st not in (200, 201):
        sys.exit(f'建 tree 失败 {st}: {tree}')
    print(f'新 tree: {tree["sha"][:7]}')

    # 4. 建 commit
    st, nc = req('POST', f'/repos/{OWNER}/{REPO}/git/commits',
                 {'message': msg, 'tree': tree['sha'], 'parents': [parent]})
    if st not in (200, 201):
        sys.exit(f'建 commit 失败 {st}: {nc}')
    print(f'新 commit: {nc["sha"][:7]}')

    # 5. 更新 ref
    st, ur = req('PATCH', f'/repos/{OWNER}/{REPO}/git/refs/heads/{BRANCH}',
                 {'sha': nc['sha'], 'force': False})
    if st not in (200, 201):
        sys.exit(f'更新 ref 失败 {st}: {ur}')
    print(f'✓ 已更新 {BRANCH} -> {nc["sha"][:7]}')
    print('SHA=' + nc['sha'])


if __name__ == '__main__':
    main()
