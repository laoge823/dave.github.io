'use strict';

/**
 * 四个固定栏目的页面生成器
 *
 * 为什么需要它：
 * Hexo 自带的分类生成器只为「已有文章」的分类建页面，
 * 空栏目点进去就是 404。这里给每个栏目兜一个页面：
 * 有文章就按时间列出，没文章就显示引导语。
 */

const COLUMNS = [
  {
    slug: 'suigan',
    name: '随感',
    desc: '原创文章，想到哪写到哪。',
    icon: 'fas fa-feather-alt'
  },
  {
    slug: 'jinghua',
    name: '菁华',
    desc: '转载的好文，注明出处，只留精华。',
    icon: 'fas fa-bookmark'
  },
  {
    slug: 'shiting',
    name: '视听',
    desc: '原创照片、图片与视频。',
    icon: 'fas fa-photo-video'
  },
  {
    slug: 'xuexi',
    name: '学习',
    desc: '技术笔记，踩过的坑与通了的思路。',
    icon: 'fas fa-graduation-cap',
    // 固定条目：独立 HTML 页面不会走文章分类，手动挂进栏目
    pins: [
      {
        title: 'AI 动漫风格选型手册',
        path: 'manual/',
        desc: '主流 AI 动漫画风的横向对比与选型参考',
        date: '2026-12-31'
      },
      {
        title: 'AI 短剧电影风格选型手册',
        path: 'manual-duanju/',
        desc: 'AI 短剧与电影感的风格谱系、镜头语言与选型对照',
        date: '2026-12-31'
      }
    ]
  }
];

// 供其他脚本（菜单、后台）复用
hexo.extend.helper.register('column_list', () => COLUMNS);

function esc(str) {
  return String(str == null ? '' : str)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

function fmtDate(date) {
  if (!date) return '';
  const d = new Date(date);
  const p = n => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`;
}

function buildList(posts, root, pins) {
  const pinItems = (pins || []).map(pin => `<li class="column-item">
  <a class="column-item__title" href="${root + pin.path}">${esc(pin.title)}</a>
  <div class="column-item__meta"><time>${esc(pin.date)}</time><span class="column-item__cat">专页</span></div>
</li>`);

  const postItems = posts.map(post => {
    const title = esc(post.title || '(无标题)');
    const href = root + String(post.path).replace(/^\//, '');
    const date = fmtDate(post.date);
    const cats = (post.categories ? post.categories.toArray() : [])
      .map(c => `<span class="column-item__cat">${esc(c.name)}</span>`)
      .join('');

    return `<li class="column-item">
  <a class="column-item__title" href="${href}">${title}</a>
  <div class="column-item__meta"><time>${date}</time>${cats}</div>
</li>`;
  });

  const items = pinItems.concat(postItems);
  if (!items.length) return '';

  return `<ul class="column-list">\n${items.join('\n')}\n</ul>`;
}

function buildEmpty(col, root) {
  return `<div class="column-empty">
  <p class="column-empty__title">${esc(col.name)}</p>
  <p class="column-empty__desc">${esc(col.desc)}</p>
  <p class="column-empty__hint">这个栏目还没有内容。去 <a href="${root}admin/">后台</a> 新建一篇，分类选「${esc(col.name)}」，它就会出现在这里。</p>
</div>`;
}

hexo.extend.generator.register('columns', function (locals) {
  const root = this.config.root || '/';
  const allPosts = locals.posts.sort('-date').toArray();

  return COLUMNS.map(col => {
    const posts = allPosts.filter(post => {
      const cats = post.categories ? post.categories.toArray() : [];
      return cats.some(c => c.name === col.name);
    });

    const pins = col.pins || [];
    const body = posts.length || pins.length
      ? buildList(posts, root, pins)
      : buildEmpty(col, root);
    const total = posts.length + pins.length;
    const count = total
      ? `<p class="column-count">共 ${total} 项</p>`
      : '';

    return {
      path: `${col.slug}/index.html`,
      layout: ['page'],
      data: {
        title: col.name,
        top_img: false,
        comments: false,
        content: `<div class="column-page">${count}${body}</div>`
      }
    };
  });
});
