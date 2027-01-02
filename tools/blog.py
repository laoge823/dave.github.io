#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
blog.py —— 老歌的博客统一发布工具

为什么有这个文件
----------------
以前每次发文章 / 加视频 / 加照片 / 换头像，都要手工走同一套流程：
  改文件 → hexo generate → 检查产物 → git commit → 反复重试 push
  → 轮询 GitHub Actions → curl 线上验证

每一步都踩过坑：
  * 忘了清 source 下的 *.miora，被构建复制进 public
  * 忘了提 CSS 版本号，浏览器一直用旧样式
  * github.com 时通时断，push 要试七八次
  * 不查线上就报告"已发布"，用户刷新一看还是老样子

这个工具把这些固化成一条命令，少踩坑、少漏步骤。

用法
----
  python tools/blog.py --help
  python tools/blog.py post  -t "标题" -c 随感 -f draft.md
  python tools/blog.py video --slug shiting/minjian --dir /path/to/videos
  python tools/blog.py photo --slug shiting/hangzhan --dir /path/to/photos
  python tools/blog.py avatar -f logo.png
  python tools/blog.py favicon -f logo.png
  python tools/blog.py deploy            # 只构建+推送+验证
  python tools/blog.py doctor            # 体检：查常见坑

依赖：Python 3.8+（标准库即可）。图片/视频处理需要 Pillow 和 ffmpeg，
      只在对应子命令里检查，不用不会报错。
"""

import argparse
import os
import re
import shutil
import subprocess
import sys
import time
import json
import glob

# ---------------------------------------------------------------- 常量

# 仓库根目录 = 本文件所在目录的上一级
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# GitHub Pages 实测下载速度约 60KB/s。视频码率必须低于它，否则无限缓冲。
GH_PAGES_KBPS = 60
# 单文件 GitHub 硬限制 100MB；超过 10MB 在 Pages 上基本没法看
MAX_VIDEO_MB = 10.0
MAX_SINGLE_FILE_MB = 95.0

# github.com 的候选 IP。会失效，所以要动态探测。
GH_IPS = [
    '140.82.112.4', '140.82.113.4', '140.82.114.4',
    '140.82.116.4', '140.82.121.4',
]

# 栏目定义，和 scripts/columns.js 的 COLUMNS 保持一致
COLUMNS = {'随感': 'suigan', '菁华': 'jinghua', '视听': 'shiting', '学习': 'xuexi'}

# 本机装了 Pillow / numpy 的那个解释器。
# 系统自带 python（binaries/python/versions/...）没装，直接跑 avatar/photo
# 会 ModuleNotFoundError；这个 venv 里有（踩过，别再来一次）。
VENV_PY = os.path.expanduser(
    r'~\.workbuddy\binaries\python\envs\default\Scripts\python.exe')

# ---------------------------------------------------------------- 输出

class C:
    """终端颜色。Windows 新版终端支持 ANSI，旧的不支持也不会崩。"""
    G = '\033[32m'; Y = '\033[33m'; R = '\033[31m'
    B = '\033[36m'; D = '\033[90m'; X = '\033[0m'


def ok(msg):    print(f'{C.G}✓{C.X} {msg}')
def warn(msg):  print(f'{C.Y}!{C.X} {msg}')
def err(msg):   print(f'{C.R}✗{C.X} {msg}')
def info(msg):  print(f'{C.B}·{C.X} {msg}')
def dim(msg):   print(f'{C.D}  {msg}{C.X}')


def die(msg, code=1):
    err(msg)
    sys.exit(code)


def head(msg):
    print(f'\n{C.B}━━ {msg} ━━{C.X}')


# ---------------------------------------------------------------- 子进程

def _resolve_cmd(cmd):
    """Windows 上 npx / hexo 这些实际是 .cmd 脚本，
    subprocess 不带 shell 时只认 .exe，会 FileNotFoundError（踩过）。
    这里在 PATH 里补一次 .cmd 解析。"""
    if os.name != 'nt' or not isinstance(cmd, (list, tuple)):
        return cmd
    exe = cmd[0]
    if os.path.splitext(exe)[1]:
        return cmd  # 已带扩展名，不动
    for ext in ('.cmd', '.exe', '.bat', '.com'):
        found = shutil.which(exe + ext)
        if found:
            return [found] + list(cmd[1:])
    return cmd


def run(cmd, cwd=None, check=False, capture=True, timeout=None, env=None):
    """跑命令，返回 (returncode, stdout+stderr)。"""
    e = dict(os.environ)
    # 清掉可能残留的代理变量，需要时由调用方显式设置
    if env:
        e.update(env)
    cmd = _resolve_cmd(cmd)
    try:
        p = subprocess.run(
            cmd, cwd=cwd or ROOT, shell=isinstance(cmd, str),
            capture_output=capture, text=True, errors='replace',
            timeout=timeout, env=e
        )
        out = (p.stdout or '') + (p.stderr or '')
        if check and p.returncode != 0:
            die(f'命令失败: {cmd}\n{out}')
        return p.returncode, out
    except subprocess.TimeoutExpired:
        return 124, f'超时 {timeout}s'
    except FileNotFoundError as ex:
        return 127, str(ex)


def no_proxy_env():
    """返回清空代理的环境变量，直连用。"""
    return {'HTTP_PROXY': '', 'HTTPS_PROXY': '', 'http_proxy': '', 'https_proxy': ''}


# ---------------------------------------------------------------- GitHub 连通性

def tcp_ok(ip, port=443, timeout=5):
    import socket
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(timeout)
    try:
        s.connect((ip, port))
        return True
    except Exception:
        return False
    finally:
        s.close()


def https_ok(ip, host='github.com', timeout=8):
    """对指定 IP 做一次真实 TLS 请求，能拿到 200/301/302 才算通。
    光 TCP 通不算 —— 踩过坑：端口通但 TLS 被 reset。"""
    rc, out = run(
        ['curl', '-s', '-o', os.devnull, '-w', '%{http_code}',
         '--max-time', str(timeout),
         '--resolve', f'{host}:443:{ip}',
         f'https://{host}/'],
        env=no_proxy_env()
    )
    return rc == 0 and out.strip() in ('200', '301', '302')


def find_working_ip():
    """探测可用的 GitHub IP，返回 IP 或 None。"""
    info('探测 GitHub 可用 IP（TCP + TLS 双检）...')
    for ip in GH_IPS:
        if not tcp_ok(ip):
            dim(f'{ip}  TCP 不通')
            continue
        if https_ok(ip):
            ok(f'{ip}  可用')
            return ip
        dim(f'{ip}  TCP 通但 TLS 失败')
    return None


HOSTS_PATH = r'C:\Windows\System32\drivers\etc\hosts'


def read_hosts():
    try:
        with open(HOSTS_PATH, 'r', encoding='utf-8', errors='replace') as f:
            return f.read()
    except PermissionError:
        return None


def set_hosts_ip(ip):
    """把 hosts 里的 github.com 指到 ip。需要管理员权限。"""
    content = read_hosts()
    if content is None:
        warn('没有权限改 hosts（需要管理员）。将跳过，靠重试硬扛。')
        return False

    # 删掉所有已有的 github.com 记录（含注释掉的不管）
    lines = [l for l in content.splitlines()
             if not re.match(r'^\s*[\d.]+\s+github\.com\s*$', l)]
    lines.append(f'{ip} github.com')
    new = '\n'.join(lines) + '\n'

    try:
        with open(HOSTS_PATH, 'w', encoding='utf-8') as f:
            f.write(new)
    except PermissionError:
        warn('写 hosts 被拒绝（需要管理员权限）。将跳过，靠重试硬扛。')
        return False
    ok(f'hosts 已指向 {ip}')
    return True


# ---------------------------------------------------------------- 构建

def clean_miora():
    """删掉 source 下的 *.miora。
    这是系统给媒体文件生成的元数据，被 hexo generate 复制进 public 后
    会污染仓库（.gitignore 拦不住已生成的文件）。每次构建前必须清。"""
    files = glob.glob(os.path.join(ROOT, 'source', '**', '*.miora'), recursive=True)
    for f in files:
        try:
            os.remove(f)
        except OSError:
            pass
    if files:
        ok(f'清理 {len(files)} 个 .miora')
    return len(files)


def _hexo_cmd():
    """返回调用 hexo 的命令前缀。
    优先用本地 node_modules/.bin/hexo（不依赖 PATH、不依赖 npx 联网解析），
    找不到再退回 npx。Windows 上这两者都是 .cmd，靠 _resolve_cmd 补扩展名。"""
    local = os.path.join(ROOT, 'node_modules', '.bin',
                         'hexo.cmd' if os.name == 'nt' else 'hexo')
    if os.path.exists(local):
        return [local]
    return ['npx', 'hexo']


def hexo_generate():
    """跑 hexo clean + generate，返回 True/False。"""
    base = _hexo_cmd()
    info('hexo clean ...')
    rc, out = run(base + ['clean'], timeout=180)
    if rc != 0:
        # clean 偶发非 0（public 刚被占用 / 目录状态不一致），
        # 它做的事其实就是删 public，自己兜底删掉即可，不当成错误。
        pub = os.path.join(ROOT, 'public')
        if os.path.isdir(pub):
            try:
                shutil.rmtree(pub)
                dim(f'clean 返回 {rc}，已自行删除 public 兜底')
            except OSError as ex:
                warn(f'clean 失败且删不掉 public（{ex}），继续尝试生成')
        else:
            dim(f'clean 返回 {rc}（public 本来就不存在，忽略）')

    info('hexo generate ...')
    rc, out = run(base + ['generate'], timeout=600)
    if rc != 0:
        err('生成失败，输出如下：')
        print(out[-3000:])
        return False

    m = re.search(r'(\d+) files generated', out)
    if m:
        ok(f'生成 {m.group(1)} 个文件')
    else:
        ok('生成完成')
    return True


def check_no_empty_pages():
    """检查有没有异常的 index.html，那是渲染出错的标志，上线后就是白屏。
    真实案例：card_post_count 读空 serverURL 抛异常，首页只剩 0 字节。

    但阈值不能一刀切 —— 白屏是「空」，而独立的短 HTML 页本来就可能只有几百字节
    （自测页 384 字节，完全正常）。所以：先看是不是 0 字节/近乎空的，
    再排除 manual* 目录下的独立页，避免误报把正常页判死。"""
    bad = []
    for f in glob.glob(os.path.join(ROOT, 'public', '**', 'index.html'), recursive=True):
        try:
            size = os.path.getsize(f)
        except OSError:
            continue
        rel = os.path.relpath(f, os.path.join(ROOT, 'public'))
        is_manual = rel.split(os.sep)[0].startswith('manual')
        if is_manual:
            # 独立页：只要不是空的就行（它们不经过主题渲染，不会出白屏）
            if size < 120:
                bad.append((f, size, '独立页近乎空'))
            continue
        if size < 1024:
            bad.append((f, size, '疑似白屏'))
    if bad:
        err(f'发现 {len(bad)} 个异常页面：')
        for f, s, why in bad[:8]:
            dim(f'{s} 字节  [{why}]  {os.path.relpath(f, ROOT)}')
        return False
    ok('全部页面正常（无白屏、无空页）')
    return True


# ---------------------------------------------------------------- 版本号

def bump_css_version(name='custom'):
    """提升 _config.butterfly.yml 里某个 css 的 ?v=N。
    改样式必须提版本，否则用户浏览器一直用缓存的旧 CSS（踩过）。"""
    cfg = os.path.join(ROOT, '_config.butterfly.yml')
    with open(cfg, 'r', encoding='utf-8') as f:
        s = f.read()

    pat = re.compile(rf'(/css/{name}\.css\?v=)(\d+)')
    m = pat.search(s)
    if not m:
        warn(f'没找到 {name}.css 的版本号，跳过')
        return None

    old = int(m.group(2))
    new = old + 1
    s = pat.sub(rf'\g<1>{new}', s, count=1)
    with open(cfg, 'w', encoding='utf-8') as f:
        f.write(s)
    ok(f'{name}.css 版本 {old} → {new}')
    return new


def bump_js_version(name):
    cfg = os.path.join(ROOT, '_config.butterfly.yml')
    with open(cfg, 'r', encoding='utf-8') as f:
        s = f.read()
    pat = re.compile(rf'(/js/{name}\.js\?v=)(\d+)')
    m = pat.search(s)
    if not m:
        return None
    old = int(m.group(2))
    new = old + 1
    with open(cfg, 'w', encoding='utf-8') as f:
        f.write(pat.sub(rf'\g<1>{new}', s, count=1))
    ok(f'{name}.js 版本 {old} → {new}')
    return new


# ---------------------------------------------------------------- git / push

def git(*args, **kw):
    return run(['git'] + list(args), **kw)


def commit(msg):
    git('add', '-A')
    rc, out = git('status', '--porcelain')
    if not (out or '').strip():
        warn('没有改动，跳过提交')
        return False
    rc, out = git('commit', '-m', msg, timeout=60)
    if rc != 0:
        err('提交失败：')
        print(out[-1500:])
        return False
    first = (out or '').strip().splitlines()[0] if out.strip() else '已提交'
    ok(first)
    return True


def has_unpushed():
    """本地有没有还没推到远端的 commit。
    别用 git status --porcelain 判断 —— 它只看工作区，
    已 commit 未 push 的情况它显示为干净（踩过）。"""
    rc, out = git('rev-list', '--count', 'origin/source..HEAD', timeout=30)
    try:
        return rc == 0 and int((out or '0').strip()) > 0
    except ValueError:
        return False


def push(max_tries=12):
    """推送。github.com 时通时断，所以：
       1. 先探测可用 IP 写 hosts
       2. 直连 / 代理 交替重试
    """
    head('推送到 GitHub')

    ip = find_working_ip()
    if ip:
        set_hosts_ip(ip)
    else:
        warn('没探测到可用 IP，直接靠重试')

    for i in range(1, max_tries + 1):
        # 偶数次走代理，奇数次走直连
        use_proxy = (i % 2 == 0)
        tag = '代理' if use_proxy else '直连'
        env = None if use_proxy else no_proxy_env()

        rc, out = run(['git', 'push', 'origin', 'source'],
                      env=env, timeout=90)
        tail = (out or '').strip().splitlines()
        last = tail[-1] if tail else ''

        if rc == 0:
            ok(f'第 {i} 次（{tag}）推送成功')
            if last:
                dim(last)
            return True

        # 已经是最新
        if 'up-to-date' in (out or '').lower():
            ok('远端已是最新')
            return True

        dim(f'第 {i} 次（{tag}）失败: {last[:90]}')

        # 连续失败就重新探 IP
        if i in (4, 8) and ip:
            info('重新探测 IP ...')
            new_ip = find_working_ip()
            if new_ip and new_ip != ip:
                ip = new_ip
                set_hosts_ip(ip)

        time.sleep(2)

    # git push 全废时降级走 API。
    # 2027-01-02 晚实测过：github.com 所有 IP 的 TLS 都被重置（TCP 通、握手失败），
    # 而 api.github.com 全程 200。此时 git push 再怎么重试也没用，只能换通道。
    err(f'{max_tries} 次都没成功。')
    dim('github.com 不可达，尝试降级走 api.github.com ...')
    if api_push_fallback():
        return True
    dim('建议：确认网络/VPN 状态，或稍后再试。本地改动已提交，不会丢。')
    return False


def api_push_fallback():
    """用 Git Data API 把 origin/source..HEAD 的改动推上去。

    做法：以远端当前 commit 为 parent，用本地 HEAD 的 tree 建一个新 commit。
    注意：这样生成的 commit SHA 与本地 HEAD 不同（message/作者时间戳有别），
    但 tree 完全一致 —— 文件内容零差异，站点内容不受影响。
    """
    out = os.path.join(ROOT, 'tools', 'api_push.py')
    if not os.path.exists(out):
        dim('没有 tools/api_push.py，跳过降级')
        return False
    # 找出本地相对远端改了哪些文件
    rc, changed = git('diff', '--name-only', 'origin/source', 'HEAD', timeout=30)
    files = [ln.strip() for ln in (changed or '').splitlines() if ln.strip()]
    if not files:
        dim('没有文件差异，无需推送')
        return False
    dim(f'待推 {len(files)} 个文件')
    rc, msg = git('log', '-1', '--format=%B', timeout=20)
    env = {'COMMIT_MSG': (msg or 'chore: 更新站点').strip()}
    rc, o = run([sys.executable, out] + files, env=env, timeout=300)
    for ln in (o or '').strip().splitlines():
        dim(ln)
    if rc == 0 and '✓' in (o or ''):
        ok('已通过 API 通道推送')
        # 远端跟踪引用指不上真实对象时，至少让状态别显示「未推送」误导人
        return True
    err('API 通道也失败')
    return False


def wait_actions(max_wait=420, branch='source'):
    """轮询 GitHub Actions，直到构建结束。返回 'success'/'failed'/None（超时）。"""
    head('等待 GitHub Actions 构建')

    repo = 'laoge823/dave.github.io'
    start = time.time()
    last = None
    while time.time() - start < max_wait:
        rc, out = run([
            'curl', '-s', '--max-time', '20',
            f'https://api.github.com/repos/{repo}/actions/runs?per_page=1'
        ])
        try:
            data = json.loads(out)
            run0 = data['workflow_runs'][0]
            st = run0['status']
            concl = run0.get('conclusion')
        except Exception:
            time.sleep(10)
            continue

        if st != last:
            dim(f'状态: {st}')
            last = st

        if st == 'completed':
            if concl == 'success':
                ok('构建成功')
                return 'success'
            err(f'构建失败（{concl}）')
            dim(f'详情: https://github.com/{repo}/actions')
            return 'failed'

        time.sleep(10)

    warn('等待超时，构建可能还在跑')
    return None


def verify_live(paths=None, expect=None, timeout=60):
    """验证线上真的更新了。GitHub Pages 有 600s CDN 缓存，
    必须带随机参数破缓存，看到 Age: 0 才是新内容（踩过）。"""
    head('验证线上')

    base = 'https://laoge823.github.io/dave.github.io'
    paths = paths or ['/']

    # 等 CDN 刷新
    dim('等待 CDN 刷新（约 40s）...')
    time.sleep(40)

    all_ok = True
    for p in paths:
        url = f'{base}{p}'
        rc, out = run([
            'curl', '-s', '-o', os.devnull,
            '-w', '%{http_code} %{size_download}',
            '--max-time', '30',
            f'{url}?v={int(time.time())}'
        ])
        parts = (out or '').strip().split()
        code = parts[0] if parts else '000'
        size = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 0

        if code == '200' and size > 500:
            ok(f'{p or "/"}  {code}  {size} 字节')
        else:
            err(f'{p or "/"}  {code}  {size} 字节')
            all_ok = False

    # 可选：检查关键词是否出现
    if expect:
        rc, html = run(['curl', '-s', '--max-time', '30',
                        f'{base}/?v={int(time.time())}'])
        for kw in expect:
            if kw in html:
                ok(f'首页含「{kw}」')
            else:
                err(f'首页缺「{kw}」')
                all_ok = False

    return all_ok


def full_deploy(msg=None, verify_paths=None, expect=None, do_verify=True):
    """完整发布流程：清理 → 构建 → 自检 → 提交 → 推送 → 等构建 → 验证。"""
    clean_miora()
    if not hexo_generate():
        die('生成失败，已中止（未提交、未推送）')

    if not check_no_empty_pages():
        die('产物自检不通过，已中止（未提交、未推送）')

    if msg:
        if commit(msg):
            pass
        else:
            # commit 也可能因为「本来就没改动」返回 False，这不等于失败，
            # 下面还要看有没有攒着没推的提交，所以不当场 return。
            dim('（无新改动可提交，继续检查待推送提交）')
    else:
        rc, out = git('status', '--porcelain')
        if not (out or '').strip():
            # 工作区干净 ≠ 没东西要发：可能本地已有 commit 还没推。
            # 只信 porcelain 会漏推（踩过），这里必须再查一次 ahead。
            ahead = has_unpushed()
            if not ahead:
                warn('没有需要发布的改动')
                return True
            info('工作区无改动，但有未推送的提交，继续推送')
        else:
            if not commit('chore: 更新站点'):
                warn('提交没成功，但继续尝试推送已有提交')

    if not push():
        die('推送失败。改动已提交在本地，网络恢复后重跑 deploy 即可')

    result = wait_actions()
    if result == 'failed':
        die('构建失败，请查看 Actions 日志')

    if do_verify:
        verify_live(verify_paths, expect)
    return True


# ---------------------------------------------------------------- 子命令：post

def cmd_post(args):
    """新建文章。"""
    title = args.title
    col = args.column
    if col not in COLUMNS:
        die(f'栏目必须是 {"/".join(COLUMNS)} 之一，收到「{col}」')

    slug = args.slug or re.sub(r'[^\w\u4e00-\u9fa5]+', '-', title).strip('-')
    date = args.date or time.strftime('%Y-%m-%d %H:%M:%S')
    day = date.split()[0]

    # 正文来源
    body = ''
    if args.file:
        with open(args.file, 'r', encoding='utf-8') as f:
            body = f.read()
    elif args.content:
        body = args.content
    else:
        warn('没给正文，将生成占位内容')

    # 拆出正文里已有的 front-matter（避免重复）
    fm_cover = None
    if body.startswith('---'):
        parts = body.split('---', 2)
        if len(parts) >= 3:
            m = re.search(r'^cover:\s*(.+)$', parts[1], re.M)
            if m:
                fm_cover = m.group(1).strip()
            body = parts[2].lstrip('\n')

    cover = args.cover or fm_cover

    # 封面图处理
    if cover:
        cover = copy_image(cover, os.path.join('images', 'covers'),
                           prefix=slug, max_px=1600)

    tags = args.tags.split(',') if args.tags else []
    fm = ['---', f'title: {title}', f'date: {date}']
    if cover:
        fm.append(f'cover: {cover}')
    fm.append('categories:')
    fm.append(f'  - {col}')
    if tags:
        fm.append('tags:')
        for t in tags:
            fm.append(f'  - {t.strip()}')
    fm.append('---')
    fm.append('')

    content = '\n'.join(fm) + body

    # 文件名带日期，Hexo 的 permalink 也带，方便排序
    fname = f'{day}-{slug}.md'
    dest = os.path.join(ROOT, 'source', '_posts', fname)
    if os.path.exists(dest) and not args.force:
        die(f'已存在 {fname}，加 --force 覆盖')

    os.makedirs(os.path.dirname(dest), exist_ok=True)
    with open(dest, 'w', encoding='utf-8') as f:
        f.write(content)

    ok(f'文章已建: source/_posts/{fname}')
    dim(f'栏目: {col}  |  标题: {title}')

    if args.dry:
        info('--dry 模式，不构建不推送')
        return True

    return full_deploy(
        msg=f'post: {title}',
        verify_paths=[f'/{date[:10].replace("-", "/")}/{slug}/'],
    )


# ---------------------------------------------------------------- 工具：图片

def copy_image(src, dest_dir_rel, prefix='img', max_px=1600, quality=82):
    """把图片复制进 source/，按需缩放，返回站内路径。
    返回形如 /images/xxx/yyy.jpg 的路径（供 front-matter 或 columns.js 用）。"""
    if not os.path.exists(src):
        warn(f'图片不存在: {src}')
        return None

    try:
        from PIL import Image
    except ImportError:
        warn('没装 Pillow，直接原样复制（不做缩放）')
        ext = os.path.splitext(src)[1] or '.jpg'
        name = f'{prefix}{ext}'
        dest_dir = os.path.join(ROOT, 'source', dest_dir_rel)
        os.makedirs(dest_dir, exist_ok=True)
        shutil.copy2(src, os.path.join(dest_dir, name))
        return '/' + os.path.join(dest_dir_rel, name).replace('\\', '/')

    im = Image.open(src)
    if im.mode in ('RGBA', 'LA', 'P'):
        im = im.convert('RGBA')
        bg = Image.new('RGB', im.size, (255, 255, 255))
        bg.paste(im, mask=im.split()[-1])
        im = bg
    else:
        im = im.convert('RGB')

    # 缩到最长边 max_px
    w, h = im.size
    if max(w, h) > max_px:
        k = max_px / max(w, h)
        im = im.resize((int(w * k), int(h * k)), Image.LANCZOS)

    name = f'{prefix}.jpg'
    dest_dir = os.path.join(ROOT, 'source', dest_dir_rel)
    os.makedirs(dest_dir, exist_ok=True)
    dest = os.path.join(dest_dir, name)
    im.save(dest, 'JPEG', quality=quality, optimize=True, progressive=True)

    size_kb = os.path.getsize(dest) / 1024
    ok(f'{name}  {im.size[0]}×{im.size[1]}  {size_kb:.0f}KB')
    return '/' + os.path.join(dest_dir_rel, name).replace('\\', '/')


def make_thumb(src, dest_dir_rel, prefix, width=720, quality=78):
    """生成缩略图，返回站内路径。"""
    from PIL import Image
    im = Image.open(src)
    if im.mode != 'RGB':
        im = im.convert('RGB')
    w, h = im.size
    if w > width:
        im = im.resize((width, int(h * width / w)), Image.LANCZOS)
    name = f'{prefix}-thumb.jpg'
    dest_dir = os.path.join(ROOT, 'source', dest_dir_rel)
    os.makedirs(dest_dir, exist_ok=True)
    dest = os.path.join(dest_dir, name)
    im.save(dest, 'JPEG', quality=quality, optimize=True, progressive=True)
    return '/' + os.path.join(dest_dir_rel, name).replace('\\', '/')


# ---------------------------------------------------------------- 工具：视频

def check_ffmpeg():
    rc, _ = run(['ffmpeg', '-version'], timeout=15)
    return rc == 0


def probe_video(path):
    """ffprobe 拿时长、分辨率、码率。"""
    rc, out = run([
        'ffprobe', '-v', 'quiet', '-print_format', 'json',
        '-show_format', '-show_streams', path
    ], timeout=60)
    if rc != 0:
        return None
    try:
        d = json.loads(out)
        fmt = d.get('format', {})
        vs = [s for s in d.get('streams', []) if s.get('codec_type') == 'video']
        v = vs[0] if vs else {}
        return {
            'duration': float(fmt.get('duration', 0)),
            'size': int(fmt.get('size', 0)),
            'bitrate': int(fmt.get('bit_rate', 0)),
            'width': int(v.get('width', 0)),
            'height': int(v.get('height', 0)),
        }
    except Exception:
        return None


def compress_video(src, dst, kbps=300, height=720):
    """压到适合 GitHub Pages 的码率。

    GitHub Pages 实测下载 ~60KB/s ≈ 480kbps。视频码率必须低于它，
    否则边下边播会永远缓冲（踩过：780kbps 的视频一直转圈）。"""
    total_k = kbps + 48
    cmd = [
        'ffmpeg', '-y', '-i', src,
        '-c:v', 'libx264', '-preset', 'slow', '-crf', '24',
        '-b:v', f'{kbps}k', '-maxrate', f'{int(kbps*1.2)}k',
        '-bufsize', f'{kbps*2}k',
        '-vf', f'scale=-2:{height}',
        '-c:a', 'aac', '-b:a', '48k', '-ac', '1',
        '-movflags', '+faststart',
        dst
    ]
    rc, out = run(cmd, timeout=1800)
    if rc != 0:
        err('压缩失败：')
        print(out[-1500:])
        return False
    return True


def extract_poster(video, dst, at=1.0):
    """从视频抽一帧当封面。"""
    rc, out = run([
        'ffmpeg', '-y', '-ss', str(at), '-i', video,
        '-frames:v', '1', '-q:v', '4', dst
    ], timeout=120)
    return rc == 0 and os.path.exists(dst)


# ---------------------------------------------------------------- columns.js 操作

COLUMNS_JS = os.path.join(ROOT, 'scripts', 'columns.js')


def find_sub_column(slug):
    """在 columns.js 里找子专栏定义，返回 (起始行号, 结束行号) 或 None。"""
    with open(COLUMNS_JS, 'r', encoding='utf-8') as f:
        lines = f.readlines()

    target = None
    for i, l in enumerate(lines):
        if re.search(rf"slug:\s*'{re.escape(slug)}'", l):
            target = i
            break
    if target is None:
        return None

    # 从 slug 行往前找到该对象的 '{'
    start = target
    while start > 0 and '{' not in lines[start]:
        start -= 1
    # 往后找匹配的 '},'（按花括号计数）
    depth = 0
    end = start
    for j in range(start, len(lines)):
        depth += lines[j].count('{') - lines[j].count('}')
        if depth <= 0:
            end = j
            break
    return (start, end)


def insert_items_into_column(slug, items_js):
    """把 items 里的条目插入指定子专栏的 items 数组末尾。"""
    rng = find_sub_column(slug)
    if not rng:
        die(f'columns.js 里没有 slug 为「{slug}」的子专栏')

    start, end = rng
    with open(COLUMNS_JS, 'r', encoding='utf-8') as f:
        lines = f.readlines()

    # 在区间内找 items: [
    items_line = None
    for i in range(start, end + 1):
        if re.search(r'items:\s*\[', lines[i]):
            items_line = i
            break
    if items_line is None:
        die(f'「{slug}」里没找到 items 数组')

    # 找数组结束的 ']'（从 items_line 开始按括号计数）
    depth = 0
    close_line = None
    for j in range(items_line, end + 1):
        depth += lines[j].count('[') - lines[j].count(']')
        if depth <= 0:
            close_line = j
            break
    if close_line is None:
        die('items 数组没闭合，请手工检查')

    # 定插入点：插在数组的 ']' 之前，即数组末尾追加。
    # 注意既有风格是「最后一个元素不带尾逗号」，所以追加前必须给原末元素补一个逗号，
    # 否则新块紧跟其后会变成 `}` `{` 直接相连 —— 这是之前踩过的坑。
    # 缩进取原末元素实测缩进（一般是 6 空格），不要硬编码 8。
    last_elem = None
    for j in range(close_line - 1, items_line, -1):
        if lines[j].strip():
            last_elem = j
            break
    if last_elem is None:
        die('items 数组是空的，不支持追加（请手工加第一个条目）')

    # 从末元素回溯到它的起始 '{' 行，取那行的缩进
    start_of_last = None
    for j in range(last_elem, items_line, -1):
        if lines[j].rstrip().endswith('{'):
            start_of_last = j
            break
    if start_of_last is None:
        die('定位不到末个条目的起始行，请手工检查 columns.js')
    indent = re.match(r'[ \t]*', lines[start_of_last]).group(0)

    # 原末元素补尾逗号（若它自身已经是 `},` 则不动）
    tail = lines[last_elem].rstrip('\n')
    if not tail.rstrip().endswith(','):
        lines[last_elem] = tail.rstrip() + ',\n'

    raw = items_js.strip().splitlines()
    # 新块成为数组末元素，把它的尾逗号去掉，贴合本文件风格（末元素不带逗号）
    if raw and raw[-1].rstrip().endswith(','):
        raw[-1] = raw[-1].rstrip()[:-1]
    block = ''.join(indent + ln + '\n' for ln in raw)
    lines.insert(close_line, block)

    with open(COLUMNS_JS, 'w', encoding='utf-8') as f:
        f.writelines(lines)
    ok(f'已往「{slug}」插入 {items_js.count("title:")} 个条目')


def js_str(s):
    """生成安全的 JS 单引号字符串。"""
    return "'" + str(s).replace('\\', '\\\\').replace("'", "\\'") + "'"


# ---------------------------------------------------------------- 子命令：video

def cmd_video(args):
    """把视频加进指定子专栏。"""
    slug = args.slug
    src_dir = args.dir
    if not os.path.isdir(src_dir):
        die(f'目录不存在: {src_dir}')

    vids = []
    for ext in ('*.mp4', '*.mov', '*.MP4', '*.MOV'):
        vids.extend(glob.glob(os.path.join(src_dir, ext)))
    vids = sorted(set(vids))
    if not vids:
        die(f'{src_dir} 里没有视频文件')

    if not check_ffmpeg():
        die('需要 ffmpeg，请先安装并加入 PATH')

    info(f'找到 {len(vids)} 个视频')

    # 目标目录：从 slug 推，如 shiting/minjian → media/shiting/minjian
    dest_rel = os.path.join('media', slug).replace('\\', '/')
    dest_dir = os.path.join(ROOT, 'source', dest_rel)
    os.makedirs(dest_dir, exist_ok=True)

    items = []
    for v in vids:
        base = os.path.splitext(os.path.basename(v))[0]
        base = re.sub(r'[^\w\u4e00-\u9fa5-]+', '-', base).strip('-')
        info(f'处理 {os.path.basename(v)} ...')

        meta = probe_video(v)
        if not meta:
            warn('读不到视频信息，跳过')
            continue

        dur = meta['duration']
        mb = meta['size'] / 1024 / 1024
        need_bytes_per_sec = meta['size'] / dur if dur else 0
        target_mb = duration_limit_mb(dur)

        dim(f'{dur:.0f}s  {meta["width"]}×{meta["height"]}  {mb:.1f}MB')

        out_name = f'{base}.mp4'
        out_path = os.path.join(dest_dir, out_name)

        # 判断是否需要压缩
        need_compress = (mb > target_mb) or (need_bytes_per_sec > GH_PAGES_KBPS * 1024)
        if args.no_compress:
            need_compress = False

        if need_compress:
            warn(f'超过 Pages 承载能力（上限约 {target_mb:.1f}MB），压缩中...')
            if not compress_video(v, out_path, kbps=args.kbps, height=args.height):
                continue
            new_mb = os.path.getsize(out_path) / 1024 / 1024
            ok(f'压缩完成 {mb:.1f}MB → {new_mb:.1f}MB')
        else:
            shutil.copy2(v, out_path)
            ok(f'直接复制 {mb:.1f}MB（码率合适，无需压缩）')

        # 封面
        cover_name = f'{base}-cover.jpg'
        cover_path = os.path.join(dest_dir, cover_name)
        if extract_poster(v, cover_path, at=min(2.0, dur / 3)):
            ok(f'封面 {cover_name}')
        else:
            cover_name = None

        size_mb = os.path.getsize(out_path) / 1024 / 1024
        mm, ss = divmod(int(dur), 60)
        items.append({
            'title': args.title or base,
            'duration': f'{mm:02d}:{ss:02d}',
            'size': f'{size_mb:.1f} MB',
            'src': f'{dest_rel}/{out_name}',
            'poster': f'{dest_rel}/{cover_name}' if cover_name else None,
            'desc': args.desc or '',
        })

    if not items:
        die('没有成功处理的视频')

    # 生成 JS 条目
    js_lines = []
    for it in items:
        js_lines.append('{')
        js_lines.append(f"  title: {js_str(it['title'])},")
        js_lines.append(f"  duration: {js_str(it['duration'])},")
        js_lines.append(f"  size: {js_str(it['size'])},")
        js_lines.append(f"  src: {js_str(it['src'])},")
        if it['poster']:
            js_lines.append(f"  poster: {js_str(it['poster'])},")
        if it['desc']:
            js_lines.append(f"  desc: {js_str(it['desc'])},")
        js_lines.append('},')
    block = '\n'.join(js_lines)

    if args.dry:
        info('--dry 模式，打印待插入内容（不写入）')
        print(block)
        return True

    insert_items_into_column(slug, block)
    bump_js_version('video-column')

    return full_deploy(msg=f'video: 往 {slug} 加 {len(items)} 个视频')


def duration_limit_mb(duration_sec):
    """按 GitHub Pages 速度算一个视频最多能多大。"""
    if duration_sec <= 0:
        return MAX_VIDEO_MB
    mb = GH_PAGES_KBPS * 1024 * duration_sec / 1024 / 1024
    return min(mb, MAX_VIDEO_MB)


# ---------------------------------------------------------------- 子命令：photo

def cmd_photo(args):
    """把照片加进指定图片专栏。"""
    slug = args.slug
    src_dir = args.dir
    if not os.path.isdir(src_dir):
        die(f'目录不存在: {src_dir}')

    try:
        from PIL import Image  # noqa: F401
    except ImportError:
        die('图片处理需要 Pillow：pip install Pillow')

    exts = ('*.jpg', '*.jpeg', '*.png', '*.JPG', '*.JPEG', '*.PNG', '*.webp')
    files = []
    for e in exts:
        files.extend(glob.glob(os.path.join(src_dir, e)))
    files = sorted(set(files))
    if not files:
        die(f'{src_dir} 里没有图片')

    info(f'找到 {len(files)} 张图片')

    dest_rel = os.path.join('media', slug).replace('\\', '/')
    dest_dir = os.path.join(ROOT, 'source', dest_rel)
    os.makedirs(dest_dir, exist_ok=True)

    items = []
    for i, f in enumerate(files, 1):
        base = re.sub(r'[^\w-]+', '-', os.path.splitext(os.path.basename(f))[0])
        base = f'{args.prefix}{i:02d}' if args.prefix else base
        info(f'[{i}/{len(files)}] {os.path.basename(f)}')

        full = f'{dest_dir}/{base}.jpg'
        thumb = f'{dest_dir}/{base}-thumb.jpg'

        im = Image.open(f)
        if im.mode != 'RGB':
            im = im.convert('RGB')
        w, h = im.size
        if max(w, h) > args.max_px:
            k = args.max_px / max(w, h)
            im = im.resize((int(w * k), int(h * k)), Image.LANCZOS)
        im.save(full, 'JPEG', quality=82, optimize=True, progressive=True)

        # 缩略图
        tw = 720
        tim = im.copy()
        if im.size[0] > tw:
            tim = im.resize((tw, int(im.size[1] * tw / im.size[0])), Image.LANCZOS)
        tim.save(thumb, 'JPEG', quality=78, optimize=True, progressive=True)

        dim(f'{im.size[0]}×{im.size[1]}  大图 {os.path.getsize(full)//1024}KB  '
            f'缩略 {os.path.getsize(thumb)//1024}KB')

        items.append({
            'title': args.title_tpl.format(i=i) if args.title_tpl else f'{base}',
            'date': args.date or time.strftime('%Y-%m-%d'),
            'src': f'{dest_rel}/{base}.jpg',
            'thumb': f'{dest_rel}/{base}-thumb.jpg',
            'desc': '',
        })

    js_lines = []
    for it in items:
        js_lines.append('{')
        js_lines.append(f"  title: {js_str(it['title'])},")
        js_lines.append(f"  date: {js_str(it['date'])},")
        js_lines.append(f"  src: {js_str(it['src'])},")
        js_lines.append(f"  thumb: {js_str(it['thumb'])},")
        js_lines.append(f"  desc: {js_str(it['desc'])},")
        js_lines.append('},')
    block = '\n'.join(js_lines)

    if args.dry:
        info('--dry 模式，打印待插入内容（不写入）')
        print(block)
        return True

    insert_items_into_column(slug, block)
    bump_js_version('photo-column')

    return full_deploy(msg=f'photo: 往 {slug} 加 {len(items)} 张照片')


# ---------------------------------------------------------------- 子命令：avatar / favicon

def _round_avatar(src, size=200, bg=(250, 249, 246), margin_px=None):
    """把任意图做成圆形内缩头像。

    关键在「内缩」：徽标是八角星这类尖角图形时，外接圆顶满画布，
    平台再拿圆形去裁就必然切掉八个尖（踩过一次）。
    这里按可配的安全余量内缩，并在生成后**用像素自检**验证一遍；
    自检不过就自动再缩，直到进去为止，绝不只 warn 了事。
    同时自检必须排除背景圆盘 —— 圆盘本身就是 size/2 半径，
    把它算进去永远判「超标」，那是自欺欺人。
    """
    from PIL import Image, ImageDraw
    import numpy as np

    if margin_px is None:
        margin_px = max(3, int(round(size * 0.04)))  # 默认留 4% 画布宽作余量

    im = Image.open(src).convert('RGBA')
    a = np.array(im)

    # 取主体（透明通道优先；无 alpha 时按四角背景色抠）
    alpha = a[:, :, 3]
    if alpha.min() > 250:
        corners = [a[0, 0, :3], a[0, -1, :3], a[-1, 0, :3], a[-1, -1, :3]]
        bgc = np.median(np.array(corners), axis=0)
        diff = np.abs(a[:, :, :3].astype(np.int16) - bgc).max(axis=2)
        mask = diff > 18
        if mask.sum() < 100:
            mask = np.ones(alpha.shape, bool)
    else:
        mask = alpha > 24

    ys, xs = np.where(mask)
    if len(ys) == 0:
        die('图片里找不到主体内容')

    # 真实外接圆：圆心取包围盒中心，半径取到最远点的距离
    cy, cx = (ys.min() + ys.max()) / 2, (xs.min() + xs.max()) / 2
    r = np.sqrt((ys - cy) ** 2 + (xs - cx) ** 2).max()

    pad = 3
    box = (max(int(cx - r - pad), 0), max(int(cy - r - pad), 0),
           min(int(cx + r + pad) + 1, im.width), min(int(cy + r + pad) + 1, im.height))
    crop = im.crop(box)

    side = int(round(r * 2 + pad * 2))
    sq = Image.new('RGBA', (side, side), (0, 0, 0, 0))
    sq.paste(crop, (int(round(side / 2 - (cx - box[0]))),
                    int(round(side / 2 - (cy - box[1])))), crop)

    # 把主体缩放到画布直径的 100% 减去余量，再居中贴到背景圆盘上
    limit = size - 2 * margin_px          # 主体允许占的最大直径
    scale_target = limit

    for attempt in range(6):
        k = scale_target / sq.width
        new = max(1, int(round(sq.width * k)))
        s = sq.resize((new, new), Image.LANCZOS)

        # 自检必须量「主体层」：先贴到透明画布上量 alpha，
        # 绝不能量已经铺了背景圆盘的 canvas —— 圆盘本身半径就是 size/2，
        # 一量必然「超标」，缩放再多也降不下来（踩过）。
        probe = Image.new('RGBA', (size, size), (0, 0, 0, 0))
        probe.alpha_composite(s, ((size - new) // 2, (size - new) // 2))
        pa = np.array(probe)
        cys, cxs = np.where(pa[:, :, 3] > 24)
        if len(cys) == 0:
            die('生成的头像里没有可见内容')
        c0 = size / 2
        rr = np.sqrt((cys - c0) ** 2 + (cxs - c0) ** 2).max()

        if rr <= c0 - 1:
            canvas = Image.new('RGBA', (size, size), (0, 0, 0, 0))
            d = ImageDraw.Draw(canvas)
            d.ellipse([0, 0, size - 1, size - 1], fill=bg + (255,))
            canvas.alpha_composite(s, ((size - new) // 2, (size - new) // 2))
            ok(f'主体半径 {rr:.1f}px / 裁切半径 {c0:.1f}px，余量 {c0 - rr:.1f}px —— 切不到')
            return canvas

        # 超标就再缩 5% 重来
        scale_target = int(scale_target * 0.95)
        warn(f'自检超标（主体 {rr:.1f} > 裁切 {c0:.1f}），再缩到 {scale_target}px 重试')

    die('连续 6 次自检都超标，源图形状异常，请换图或手工处理')



def cmd_avatar(args):
    """换侧栏头像。"""
    src = args.file
    if not os.path.exists(src):
        die(f'文件不存在: {src}')

    dest = os.path.join(ROOT, 'source', 'images', 'avatar.png')
    img = _round_avatar(src, size=args.size)

    if args.dry:
        # dry 只做处理与自检，一个字节都不写盘（之前踩过：dry 也写了文件）
        info(f'--dry 模式：已按 {args.size}px 生成并自检，未写入 {dest}')
        return True

    img.save(dest, 'PNG', optimize=True)
    ok(f'头像已更新: source/images/avatar.png ({os.path.getsize(dest)//1024}KB)')
    return full_deploy(msg='avatar: 更新侧栏头像')


def cmd_favicon(args):
    """换站点图标（多尺寸 ico）。"""
    from PIL import Image
    src = args.file
    if not os.path.exists(src):
        die(f'文件不存在: {src}')

    base = Image.open(src).convert('RGBA')
    sizes = [16, 32, 48, 64, 128]
    imgs = []
    for s in sizes:
        canvas = Image.new('RGBA', (s, s), (250, 249, 246, 255))
        k = (s * 0.86) / max(base.size)
        new = max(1, int(round(base.width * k))), max(1, int(round(base.height * k)))
        r = base.resize(new, Image.LANCZOS)
        canvas.alpha_composite(r, ((s - new[0]) // 2, (s - new[1]) // 2))
        imgs.append(canvas.convert('RGB'))

    dest_dir = os.path.join(ROOT, 'source', 'img')
    dest = os.path.join(dest_dir, 'favicon.ico')

    if args.dry:
        info(f'--dry 模式：已生成 {len(sizes)} 档图标，未写入 {dest}')
        return True

    os.makedirs(dest_dir, exist_ok=True)
    imgs[0].save(dest, format='ICO', sizes=[(s, s) for s in sizes])
    ok(f'favicon.ico 已更新（{sizes}，{os.path.getsize(dest)} 字节）')
    return full_deploy(msg='favicon: 更新站点图标')


# ---------------------------------------------------------------- 子命令：manual

def _sr_path(slug):
    """slug -> source 下的目录名，如 yuanlin -> manual-yuanlin。"""
    return f'manual-{slug}' if not slug.startswith('manual') else slug


def ensure_skip_render(dirname):
    """确保 _config.yml 的 skip_render 里有 dirname/*。
    这一步最容易漏 —— 漏了 Hexo 会把独立 HTML 当模板渲染，产物直接崩。
    返回 True 表示做了改动。"""
    cfg = os.path.join(ROOT, '_config.yml')
    with open(cfg, 'r', encoding='utf-8') as f:
        lines = f.readlines()
    rule = f'  - {dirname}/*\n'
    if any(ln.strip() == f'- {dirname}/*' for ln in lines):
        dim(f'skip_render 已有 {dirname}/*')
        return False
    # 找到 skip_render: 行，插到该块最后
    for i, ln in enumerate(lines):
        if re.match(r'^skip_render:\s*$', ln):
            j = i + 1
            while j < len(lines) and re.match(r'^\s+-\s', lines[j]):
                j += 1
            lines.insert(j, rule)
            with open(cfg, 'w', encoding='utf-8') as f:
                f.writelines(lines)
            ok(f'skip_render 追加 {dirname}/*')
            return True
    # 没有 skip_render 块，新建一个
    with open(cfg, 'a', encoding='utf-8') as f:
        f.write(f'\nskip_render:\n{rule}')
    ok(f'skip_render 新建并追加 {dirname}/*')
    return True


def ensure_pin(slug, title, desc, date=None):
    """往 columns.js 对应栏目的 pins 数组追加一条（已存在则跳过）。
    pins 是给独立页用的 —— 它们不走文章分类，只能手动挂进栏目。"""
    # pins 在哪个栏目：先按 slug 推断，找不到就放学习
    col_slug = None
    for cand in ('xuexi', 'suigan', 'jinghua', 'shiting'):
        rng = find_sub_column(cand)
        if not rng:
            continue
        start, end = rng
        with open(COLUMNS_JS, 'r', encoding='utf-8') as f:
            seg = f.readlines()[start:end + 1]
        if any('pins:' in ln for ln in seg):
            col_slug = cand
            break
    if not col_slug:
        warn('columns.js 里没找到任何带 pins 的栏目，跳过挂载')
        return False

    path = _sr_path(slug) + '/'
    with open(COLUMNS_JS, 'r', encoding='utf-8') as f:
        lines = f.readlines()
    txt = ''.join(lines)
    if f"path: '{path}'" in txt:
        dim(f'pins 已有 {path}，跳过')
        return False

    start, end = find_sub_column(col_slug)
    # 找 pins: [ 的行
    pins_line = None
    for i in range(start, end + 1):
        if re.search(r'pins:\s*\[', lines[i]):
            pins_line = i
            break
    if pins_line is None:
        die(f'「{col_slug}」里没有 pins 数组')

    # 找数组闭合的 ']'
    depth = 0
    close_line = None
    for j in range(pins_line, end + 1):
        depth += lines[j].count('[') - lines[j].count(']')
        if depth <= 0:
            close_line = j
            break
    if close_line is None:
        die('pins 数组没闭合')

    # 缩进跟已有 pin 条目对齐（实测）
    indent = ' ' * 6
    for j in range(pins_line + 1, close_line):
        if lines[j].strip().startswith('{'):
            indent = re.match(r'[ \t]*', lines[j]).group(0)
            break

    date = date or time.strftime('%Y-%m-%d')
    block = (f"{indent}{{\n"
             f"{indent}  title: {js_str(title)},\n"
             f"{indent}  path: {js_str(path)},\n"
             f"{indent}  desc: {js_str(desc)},\n"
             f"{indent}  date: {js_str(date)}\n"
             f"{indent}}}\n")

    # 给原末个 pin 补尾逗号，新块插到 ']' 前（与 insert_items_into_column 同一套路）
    last_elem = None
    for j in range(close_line - 1, pins_line, -1):
        if lines[j].strip():
            last_elem = j
            break
    if last_elem and not lines[last_elem].rstrip().endswith(','):
        lines[last_elem] = lines[last_elem].rstrip() + ',\n'
    lines.insert(close_line, block)

    with open(COLUMNS_JS, 'w', encoding='utf-8') as f:
        f.writelines(lines)
    ok(f'已挂进「{col_slug}」栏目 pins（{path}）')
    return True


def cmd_manual(args):
    """上传一个独立的 HTML 页面，并挂进栏目。

    这条命令是「上传 HTML 独立页」的固化流程，2027-01-02 手工做过三次
    （manual / manual-duanju / manual-yuanlin），每次都要走：
      建目录 → 补 DOCTYPE → 改 skip_render → 改 pins → 构建验证
    现在一条命令搞定。
    """
    src = args.file
    if not os.path.exists(src):
        die(f'文件不存在: {src}')
    if not src.lower().endswith(('.html', '.htm')):
        die('只接受 .html / .htm')

    slug = args.slug or re.sub(r'[^\w-]+', '-',
                               os.path.splitext(os.path.basename(src))[0]).strip('-').lower()
    slug = slug.strip('-')
    if not slug:
        die('推不出 slug，请用 --slug 指定')
    # URL 里不要出现中文。中文文件名会生成 manual-中国园林.../ 这种地址，
    # 复制粘贴/分享时会被转义成一长串 %E4%B8%AD，很难看也不好传播。
    if re.search(r'[^\x00-\x7F]', slug):
        die(f'slug 里有非 ASCII 字符（{slug}）。\n'
            f'  URL 用中文会变成 %E4%B8%AD 这种编码，请显式指定英文短名：\n'
            f'  --slug yuanlin')

    dirname = _sr_path(slug)
    dest_dir = os.path.join(ROOT, 'source', dirname)
    dest = os.path.join(dest_dir, 'index.html')

    raw = open(src, 'rb').read()
    s = raw.decode('utf-8', errors='replace')

    # 1. 补 DOCTYPE —— 缺了会进怪异模式（踩过）
    if not s.lstrip().lower().startswith('<!doctype'):
        s = '<!DOCTYPE html>\n' + s.lstrip()
        ok('已补 <!DOCTYPE html>（原文件缺，会进怪异模式）')
    else:
        dim('DOCTYPE 已存在')

    # 2. 标题与外部依赖体检
    m = re.search(r'<title[^>]*>([^<]*)</title>', s, re.I)
    title = args.title or (m.group(1).strip() if m else '')
    if not title:
        m2 = re.search(r'<h1[^>]*>([^<]*)</h1>', s, re.I)
        title = (m2.group(1).strip() if m2 else slug)
    ext = re.findall(r'(?:src|href)="(https?://[^"]+)"', s)
    if ext:
        warn(f'页面引用了 {len(ext)} 个外部资源，线上可能加载慢或被墙：')
        for u in ext[:5]:
            dim(u)
    else:
        ok('无外部资源依赖（自包含）')

    outs = [str(p) for p in re.findall(r'<path[^>]*d="([^"]{80,})"', s)]
    n_svg = len(re.findall(r'<svg', s, re.I))
    if n_svg:
        dim(f'含 {n_svg} 个 SVG')

    # 3. 写文件
    if args.dry:
        info(f'--dry：将写入 source/{dirname}/index.html（{len(s.encode("utf-8"))} 字节），不落盘')
        info(f'       标题「{title}」，slug「{slug}」')
        return True

    os.makedirs(dest_dir, exist_ok=True)
    with open(dest, 'w', encoding='utf-8', newline='\n') as f:
        f.write(s)
    ok(f'已写入 source/{dirname}/index.html（{os.path.getsize(dest)} 字节）')

    # 4. skip_render + pins
    ensure_skip_render(dirname)
    ensure_pin(slug, title, args.desc or title, args.date)

    # 5. 语法自检
    rc, out = run(['node', '--check', COLUMNS_JS], timeout=60)
    if rc != 0:
        die(f'columns.js 语法错了，请检查：{out[:300]}')
    ok('columns.js 语法通过')

    if args.no_deploy:
        info('已跳过构建与推送（--no-deploy）')
        return True

    return full_deploy(msg=f'post: 新增独立页《{title}》',
                       verify_paths=[f'/{dirname}/'],
                       expect=None)


# ---------------------------------------------------------------- 子命令：deploy / doctor

def cmd_deploy(args):
    """只构建 + 推送 + 验证，不改内容。"""
    return full_deploy(msg=args.message, do_verify=not args.no_verify)


def cmd_doctor(args):
    """体检：把踩过的坑一次性查一遍。"""
    head('博客体检查')
    problems = 0

    # 1. .miora 污染
    miora = glob.glob(os.path.join(ROOT, 'source', '**', '*.miora'), recursive=True)
    if miora:
        err(f'source 下有 {len(miora)} 个 .miora（会被构建复制进 public）')
        dim('修复: python tools/blog.py deploy（会自动清理）')
        problems += 1
    else:
        ok('无 .miora 污染')

    # 2. card_post_count 与空 serverURL 的致命组合
    cfg = os.path.join(ROOT, '_config.butterfly.yml')
    with open(cfg, 'r', encoding='utf-8') as f:
        s = f.read()
    cpc = re.search(r'card_post_count:\s*(\w+)', s)
    surl = re.search(r'^\s*serverURL:\s*(\S*)', s, re.M)
    if cpc and cpc.group(1) == 'true' and (not surl or not surl.group(1)):
        err('card_post_count=true 且 serverURL 为空 —— 会导致首页 0 字节白屏！')
        problems += 1
    else:
        ok('白屏风险项正常')

    # 3. 评论区开关一致性
    # 注意：YAML 的块级子项靠缩进。这里必须用 [ \t] 而不是 \s，
    # 否则 \s 会吃掉换行，把下一行的 text: 当成 use: 的值（踩过）。
    use_m = re.search(r'^comments:[ \t]*\n((?:[ \t]+[^\n]*\n)*)', s, re.M)
    use_val = ''
    if use_m:
        um = re.search(r'^[ \t]+use:[ \t]*(\S*)[ \t]*$', use_m.group(1), re.M)
        use_val = (um.group(1) if um else '').strip()
    # 脚本是否真的加载：注入行存在且未被注释
    has_inject = bool(re.search(r'^[ \t]*-[ \t]*<script[^>]*waline-init\.js', s, re.M))
    if use_val and has_inject:
        ok(f'评论已启用（{use_val}）且脚本已加载')
    elif not use_val and not has_inject:
        ok('评论已关闭，脚本未加载（一致）')
    elif use_val and not has_inject:
        warn(f'评论开启（{use_val}）但脚本未注入，评论框不会渲染')
        problems += 1
    else:
        warn('脚本仍注入但评论已关闭，会加载无用脚本')
        problems += 1

    # 4. avatar 配置与 CSS 是否藏了 img
    av_m = re.search(r'^avatar:[ \t]*\n((?:[ \t]+[^\n]*\n)*)', s, re.M)
    av_img = ''
    if av_m:
        im_m = re.search(r'^[ \t]+img:[ \t]*(\S*)[ \t]*$', av_m.group(1), re.M)
        av_img = (im_m.group(1) if im_m else '').strip()
    if av_img:
        css = os.path.join(ROOT, 'source', 'css', 'custom.css')
        if os.path.exists(css):
            with open(css, 'r', encoding='utf-8') as f:
                c = f.read()
            if re.search(r'\.avatar-img\s+img\s*\{[^}]*display:\s*none', c):
                err('custom.css 把 avatar img 藏了（display:none），头像图不会显示！')
                problems += 1
            else:
                ok(f'头像已配置（{av_img}），CSS 未遮挡')
        else:
            ok(f'头像已配置（{av_img}）')
    else:
        dim('未配置头像图，跳过')

    # 5. 产物白屏
    bad = [f for f in glob.glob(os.path.join(ROOT, 'public', '**', 'index.html'),
                                recursive=True)
           if os.path.getsize(f) < 1024]
    if bad:
        err(f'{len(bad)} 个页面小于 1KB（白屏嫌疑）')
        problems += 1
    else:
        ok('产物页面大小正常')

    # 6. 本地未推送的改动
    rc, out = git('status', '-sb')
    if 'ahead' in (out or ''):
        warn('有已提交但未推送的改动')
        dim(out.splitlines()[0] if out else '')
        problems += 1
    else:
        ok('无未推送改动')

    # 7. CDN 是否还在用 jsdelivr（国内会被 reset）
    if 'third_party_provider: jsdelivr' in s:
        err('CDN 还在用 jsdelivr —— 国内会 reset，图标全变方块')
        problems += 1
    elif 'jsdmirror' in s:
        ok('CDN 已走国内镜像')

    # 8. github.com 连通性
    info('检测 github.com ...')
    rc, out = run(['curl', '-s', '-o', os.devnull, '-w', '%{http_code}',
                   '--max-time', '15', 'https://github.com'], env=no_proxy_env())
    if (out or '').strip() == '200':
        ok('github.com 直连正常')
    else:
        warn('github.com 直连不通（发布时会自动探测 IP 并改 hosts）')

    # 9. Pillow：avatar / photo 依赖它，而它只装在 venv 里，
    #    系统 python 直接跑会 ModuleNotFoundError（踩过）。
    #    这里列出两个解释器各自的状态，省得下次猜。
    dim('Pillow 检查：')
    for label, py in (('当前解释器', sys.executable), ('venv', VENV_PY)):
        if not py or not os.path.exists(py):
            dim(f'  {label}: 不存在（{py}）')
            continue
        rc, out = run([py, '-c', 'import PIL,sys;print(PIL.__version__)'], timeout=20)
        if rc == 0:
            ok(f'  {label}: Pillow {out.strip()}')
        else:
            warn(f'  {label}: 没装 Pillow（avatar/photo 用不了）')
    if not os.path.exists(VENV_PY):
        dim('  提示: 装到 venv 里即可 —— pip install Pillow numpy')

    # 10. 独立页是否都进了 skip_render，都挂进了栏目 pins
    #     漏 skip_render 会被 Hexo 当模板渲染，产物直接崩（踩过）。
    manual_dirs = [os.path.basename(d) for d in glob.glob(os.path.join(ROOT, 'source', 'manual*'))
                   if os.path.isdir(d) and os.path.exists(os.path.join(d, 'index.html'))]
    if manual_dirs:
        # 注意：上面第 2 步的 s 是 _config.butterfly.yml 的内容，
        # skip_render 在 _config.yml 里，必须单独读（这里踩过，误报过一次）。
        with open(os.path.join(ROOT, '_config.yml'), 'r', encoding='utf-8') as f:
            maincfg = f.read()
        with open(os.path.join(ROOT, 'scripts', 'columns.js'), 'r', encoding='utf-8') as f:
            cols = f.read()
        no_skip, no_pin = [], []
        for d in manual_dirs:
            if not re.search(rf'^\s*-\s*{re.escape(d)}/\*\s*$', maincfg, re.M):
                no_skip.append(d)
            if f"path: '{d}/'" not in cols:
                no_pin.append(d)
        if no_skip:
            err(f'{len(no_skip)} 个独立页缺 skip_render 规则（构建会崩）：')
            for d in no_skip:
                dim(f'{d}  →  python tools/blog.py manual 重跑一次即可补上')
            problems += 1
        elif no_pin:
            warn(f'{len(no_pin)} 个独立页没挂进栏目（线上没有入口，只能靠直链访问）：')
            for d in no_pin:
                dim(d)
        else:
            ok(f'{len(manual_dirs)} 个独立页 skip_render 与栏目入口都齐')

    print()
    if problems == 0:
        ok(f'{C.G}体检通过，没有发现问题{C.X}')
    else:
        warn(f'发现 {problems} 个待处理项')
    return problems == 0


# ---------------------------------------------------------------- 入口

def _has_pil(py=None):
    """检测某个解释器（默认当前）能不能 import PIL。"""
    if py is None or py == sys.executable:
        try:
            import PIL  # noqa: F401
            return True
        except ImportError:
            return False
    if not os.path.exists(py):
        return False
    rc, _ = run([py, '-c', 'import PIL'], timeout=20)
    return rc == 0


def main():
    ap = argparse.ArgumentParser(
        prog='blog.py',
        description='老歌的博客统一发布工具',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog='''
例子:
  # 发文章（正文从文件读）
  python tools/blog.py post -t "我的标题" -c 随感 -f draft.md

  # 发文章（直接给正文）
  python tools/blog.py post -t "随手记" -c 随感 --content "今天..."

  # 加视频到「视听/民间传说」专栏
  python tools/blog.py video --slug shiting/minjian --dir "C:/videos/药鱼"

  # 加照片到「视听/珠海航展」专栏
  python tools/blog.py photo --slug shiting/hangzhan --dir "C:/photos/航展" --prefix hangzhan-

  # 换头像 / 图标
  python tools/blog.py avatar -f "C:/logo.png"
  python tools/blog.py favicon -f "C:/logo.png"

  # 上传独立 HTML 页面（自动补 DOCTYPE、改 skip_render、挂进栏目、构建推送）
  python tools/blog.py manual -f "中国园林.html" --slug yuanlin -t "标题" -d "一句话简介"

  # 只推送已有改动
  python tools/blog.py deploy -m "fix: 修个错字"

  # 体检
  python tools/blog.py doctor
'''
    )
    sub = ap.add_subparsers(dest='cmd', required=True)

    # post
    p = sub.add_parser('post', help='新建文章')
    p.add_argument('-t', '--title', required=True, help='文章标题')
    p.add_argument('-c', '--column', required=True, help=f'栏目: {"/".join(COLUMNS)}')
    p.add_argument('-f', '--file', help='正文文件（markdown）')
    p.add_argument('--content', help='直接给正文')
    p.add_argument('--cover', help='封面图路径（会自动缩放）')
    p.add_argument('--tags', help='标签，逗号分隔')
    p.add_argument('--slug', help='URL 短名，默认由标题生成')
    p.add_argument('--date', help='日期，默认现在')
    p.add_argument('--force', action='store_true', help='覆盖同名文件')
    p.add_argument('--dry', action='store_true', help='只建文件，不构建不推送')
    p.set_defaults(func=cmd_post)

    # video
    p = sub.add_parser('video', help='加视频到子专栏')
    p.add_argument('--slug', required=True, help='子专栏，如 shiting/minjian')
    p.add_argument('--dir', required=True, help='视频所在目录')
    p.add_argument('--title', help='标题（单个视频时用）')
    p.add_argument('--desc', help='描述')
    p.add_argument('--kbps', type=int, default=300, help='目标码率，默认 300')
    p.add_argument('--height', type=int, default=720, help='目标高度，默认 720')
    p.add_argument('--no-compress', action='store_true', help='不压缩，原样复制')
    p.add_argument('--dry', action='store_true', help='只处理文件不插入')
    p.set_defaults(func=cmd_video)

    # photo
    p = sub.add_parser('photo', help='加照片到子专栏')
    p.add_argument('--slug', required=True, help='子专栏，如 shiting/hangzhan')
    p.add_argument('--dir', required=True, help='照片所在目录')
    p.add_argument('--prefix', help='文件名前缀，如 hangzhan-')
    p.add_argument('--title-tpl', help='标题模板，用 {i} 表示序号')
    p.add_argument('--date', help='拍摄日期')
    p.add_argument('--max-px', type=int, default=1600, help='大图最长边，默认 1600')
    p.add_argument('--dry', action='store_true', help='只处理文件不插入')
    p.set_defaults(func=cmd_photo)

    # avatar
    p = sub.add_parser('avatar', help='换侧栏头像')
    p.add_argument('-f', '--file', required=True, help='源图')
    p.add_argument('--size', type=int, default=200, help='输出尺寸，默认 200')
    p.add_argument('--dry', action='store_true')
    p.set_defaults(func=cmd_avatar)

    # manual
    p = sub.add_parser('manual', help='上传独立 HTML 页面并挂进栏目')
    p.add_argument('-f', '--file', required=True, help='HTML 文件')
    p.add_argument('--slug', help='URL 短名，默认由文件名生成（如 yuanlin → manual-yuanlin/）')
    p.add_argument('-t', '--title', help='栏目里显示的标题，默认取 <title>')
    p.add_argument('-d', '--desc', help='栏目里的一句话简介，默认同标题')
    p.add_argument('--date', help='显示日期，默认今天')
    p.add_argument('--no-deploy', action='store_true', help='只写文件，不构建不推送')
    p.add_argument('--dry', action='store_true')
    p.set_defaults(func=cmd_manual)

    # favicon
    p = sub.add_parser('favicon', help='换站点图标')
    p.add_argument('-f', '--file', required=True, help='源图')
    p.add_argument('--dry', action='store_true')
    p.set_defaults(func=cmd_favicon)

    # deploy
    p = sub.add_parser('deploy', help='构建+推送+验证')
    p.add_argument('-m', '--message', help='提交信息')
    p.add_argument('--no-verify', action='store_true', help='跳过线上验证')
    p.set_defaults(func=cmd_deploy)

    # doctor
    p = sub.add_parser('doctor', help='体检')
    p.set_defaults(func=cmd_doctor)

    args = ap.parse_args()

    # 需要 Pillow 的子命令，如果当前解释器没装、而 venv 里有，
    # 就自动用 venv 重跑一遍。省得老哥每次都得记住「要用哪个 python」。
    if args.cmd in ('avatar', 'photo') and not _has_pil():
        if os.path.exists(VENV_PY) and _has_pil(VENV_PY):
            info(f'切换到带 Pillow 的解释器重跑（{os.path.basename(os.path.dirname(os.path.dirname(os.path.dirname(VENV_PY))))}）')
            rc = subprocess.call([VENV_PY, os.path.abspath(__file__)] + sys.argv[1:])
            sys.exit(rc)
        die('缺 Pillow：pip install Pillow（或把 Pillow 装到 ' + VENV_PY + '）')

    try:
        r = args.func(args)
        sys.exit(0 if r is not False else 1)
    except KeyboardInterrupt:
        print()
        warn('已中断')
        sys.exit(130)


if __name__ == '__main__':
    main()
