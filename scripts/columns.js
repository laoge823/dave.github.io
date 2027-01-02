'use strict';

/**
 * 四个固定栏目的页面生成器
 *
 * 为什么需要它：
 * Hexo 自带的分类生成器只为「已有文章」的分类建页面，
 * 空栏目点进去就是 404。这里给每个栏目兜一个页面：
 * 有文章就按时间列出，没文章就显示引导语。
 *
 * 另：视听栏目下的「民间传说」是视频专栏，
 * 视频不走文章系统，直接在这里登记，生成带播放器的卡片列表。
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
      },
      {
        title: '中国园林：构成五要素与造园七法',
        path: 'manual-yuanlin/',
        desc: '以明清江南私家园林为基准，拆解叠山理水到障景借景的观看逻辑',
        date: '2027-01-02'
      },
      {
        title: '中国园林之叠山详解',
        path: 'manual-yuanlin-dieshan/',
        desc: '从石形山势、石材四品到做法八要与忌病，环秀山庄实例拆解',
        date: '2027-01-02'
      }
    ]
  }
];

/**
 * 子专栏：挂在某个栏目下面，自成列表页。
 * type: 'video'（默认）走播放器卡片，'photo' 走图片网格 + 灯箱。
 * 视频和图片都不走 _posts，直接在这里登记即可。
 */
const SUB_COLUMNS = [
  {
    slug: 'shiting/hangzhan',
    parent: 'shiting',
    parentName: '视听',
    name: '珠海航展',
    type: 'photo',
    icon: 'fas fa-plane-up',
    desc: '第 26 届中国国际航空航天博览会的飞行表演现场。',
    intro:
      '2026 年秋，珠海。天上一天到晚没停过响动，' +
      '抬头就是编队、加力、尾迹和音爆云。<br>' +
      '这里放几张现场拍下的照片，点开可以看大图。',
    items: [
      {
        title: '勇士四机同框',
        date: '2026-11-06',
        src: 'media/shiting/hangzhan/hangzhan-01.jpg',
        thumb: 'media/shiting/hangzhan/hangzhan-01-thumb.jpg',
        desc: '苏-27 四机楔形编队通场，蓝红涂装在天光里格外扎眼。'
      },
      {
        title: '六机编队',
        date: '2026-11-06',
        src: 'media/shiting/hangzhan/hangzhan-02.jpg',
        thumb: 'media/shiting/hangzhan/hangzhan-02-thumb.jpg',
        desc: '六架拉开间距，从右后方斜切过来。'
      },
      {
        title: '歼-20 掠空',
        date: '2026-11-06',
        src: 'media/shiting/hangzhan/hangzhan-05.jpg',
        thumb: 'media/shiting/hangzhan/hangzhan-05-thumb.jpg',
        desc: '一抹深灰从云底滑过去，鸭翼和机身线条看得很清楚。'
      },
      {
        title: '垂直爬升',
        date: '2026-11-06',
        src: 'media/shiting/hangzhan/hangzhan-06.jpg',
        thumb: 'media/shiting/hangzhan/hangzhan-06-thumb.jpg',
        desc: '机头几乎指着天，翼尖拉出一整条白色涡流。'
      },
      {
        title: '大迎角侧身',
        date: '2026-11-06',
        src: 'media/shiting/hangzhan/hangzhan-04.jpg',
        thumb: 'media/shiting/hangzhan/hangzhan-04-thumb.jpg',
        desc: '机身侧着压过来，能看清进气道和垂尾的角度。'
      },
      {
        title: '双机穿云',
        date: '2026-11-06',
        src: 'media/shiting/hangzhan/hangzhan-03.jpg',
        thumb: 'media/shiting/hangzhan/hangzhan-03-thumb.jpg',
        desc: '云层压得低，飞机拖着尾迹从暗处掠过。'
      }
    ]
  },
  {
    slug: 'shiting/minjian',
    parent: 'shiting',
    parentName: '视听',
    name: '民间传说',
    icon: 'fas fa-scroll',
    desc: '宜丰「恒白话」系列动画短片，一集一个老故事。',
    intro:
      '恒白话是赣西宜丰一带流传的机智人物。乡亲们说他嘴皮子利索、心眼儿活络，' +
      '碰上不平事总能想出法子周旋，把强势的那方绕进去。这些故事在田头灶边讲了几代人，' +
      '没有固定的版本，谁讲都带点自己的口气。<br>' +
      '这里用动画短片把它们一集一集重讲一遍，先从一个三十秒的介绍看起。',
    items: [
      {
        title: '恒白话是谁',
        subtitle: '三十秒认识这个宜丰老故事里的机灵人',
        date: '2026-11-16',
        duration: '00:30',
        src: 'media/shiting/minjian/hengbaihua-intro.mp4',
        poster: 'media/shiting/minjian/cover.jpg',
        size: '1.3 MB',
        desc:
          '清乾隆年间的赣西，一个清瘦的读书人，月白粗布衫，收拢的折扇。' +
          '他不做官、不经商，专替乡亲们说话。'
      },
      {
        title: '药鱼',
        subtitle: '六段合集 · 一支谎言引出的连环误会',
        date: '2026-11-30',
        duration: '02:59',
        src: 'media/shiting/minjian/yaoyu-heji.mp4',
        poster: 'media/shiting/minjian/yaoyu-cover.jpg',
        desc:
          '恒白话放话要在塘里药鱼，惹得村里人扛着家伙跟去捞便宜；他又哄着伢子去支开看塘的人，' +
          '自己反倒折回去报了丧。等众人扛着门板半路候着，他又坐下哭起来——这回报的是火讯。' +
          '来来回回六段，一个谎套一个谎，最后自己也被套在里头。',
        // 文件大，标出来，让人心里有数
        size: '6.5 MB'
      }
    ]
  },
  {
    slug: 'shiting/guanziniao',
    parent: 'shiting',
    parentName: '视听',
    name: '新年观鸟',
    type: 'photo',
    icon: 'fas fa-feather',
    desc: '2027 年元旦，树上树下守着拍到的几只白鹭。',
    intro:
      '元旦这两天出去转了转，运气不错，碰上一群小白鹭停在树上。' +
      '黑喙、黑腿、黄脚趾，后颈拖着细长的饰羽，一阵风过来就散开。<br>' +
      '（各张标题与说明待补，照片本身先放上来。）',
    items: [
      {
        title: '观鸟 01',
        date: '2027-01-01',
        src: 'media/shiting/guanziniao/guanziniao-01.jpg',
        thumb: 'media/shiting/guanziniao/guanziniao-01-thumb.jpg',
        desc: ''
      },
      {
        title: '观鸟 02',
        date: '2027-01-01',
        src: 'media/shiting/guanziniao/guanziniao-02.jpg',
        thumb: 'media/shiting/guanziniao/guanziniao-02-thumb.jpg',
        desc: ''
      },
      {
        title: '观鸟 03',
        date: '2027-01-01',
        src: 'media/shiting/guanziniao/guanziniao-03.jpg',
        thumb: 'media/shiting/guanziniao/guanziniao-03-thumb.jpg',
        desc: ''
      },
      {
        title: '观鸟 04',
        date: '2027-01-01',
        src: 'media/shiting/guanziniao/guanziniao-04.jpg',
        thumb: 'media/shiting/guanziniao/guanziniao-04-thumb.jpg',
        desc: ''
      },
      {
        title: '观鸟 05',
        date: '2027-01-01',
        src: 'media/shiting/guanziniao/guanziniao-05.jpg',
        thumb: 'media/shiting/guanziniao/guanziniao-05-thumb.jpg',
        desc: ''
      }
    ]
  }
];

// 供其他脚本（菜单、后台）复用
hexo.extend.helper.register('column_list', () => COLUMNS);
hexo.extend.helper.register('sub_column_list', () => SUB_COLUMNS);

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

/* ---------- 图片专栏 ---------- */

function buildPhotoItem(item, root, index) {
  const full = root + item.src;
  const thumb = root + (item.thumb || item.src);
  return `<figure class="photo-item">
  <button class="photo-item__btn" type="button" data-full="${esc(full)}" data-title="${esc(item.title)}" ${item.desc ? `data-desc="${esc(item.desc)}"` : ''} aria-label="查看大图：${esc(item.title)}">
    <img class="photo-item__img" src="${esc(thumb)}" alt="${esc(item.title)}" loading="${index < 2 ? 'eager' : 'lazy'}" />
    <span class="photo-item__zoom"><i class="fas fa-expand"></i></span>
  </button>
  <figcaption class="photo-item__cap">
    <h3 class="photo-item__title">${esc(item.title)}</h3>
    ${item.desc ? `<p class="photo-item__desc">${esc(item.desc)}</p>` : ''}
    ${item.date ? `<time class="photo-item__date">${esc(item.date)}</time>` : ''}
  </figcaption>
</figure>`;
}

function buildPhotoColumn(sub, root) {
  const list = sub.items || [];
  const photos = list.map((it, i) => buildPhotoItem(it, root, i)).join('\n');
  const count = list.length ? `<p class="column-count">共 ${list.length} 张照片</p>` : '';

  return `<div class="sub-column">
  <nav class="sub-column__crumb">
    <a href="${root}${sub.parent}/">${esc(sub.parentName)}</a>
    <span class="sub-column__sep">/</span>
    <span>${esc(sub.name)}</span>
  </nav>
  <h1 class="sub-column__title">${esc(sub.name)}</h1>
  ${sub.desc ? `<p class="sub-column__desc">${esc(sub.desc)}</p>` : ''}
  ${sub.intro ? `<div class="sub-column__intro">${sub.intro}</div>` : ''}
  ${count}
  <div class="photo-grid">${photos}</div>
</div>`;
}

/* ---------- 视频专栏 ---------- */

function buildVideoCard(item, root) {
  const poster = item.poster ? root + item.poster : '';
  const src = root + item.src;
  return `<article class="video-card">
  <div class="video-card__player">
    <video class="video-card__video" controls preload="none" playsinline
      ${poster ? `poster="${esc(poster)}" ` : ''}data-src="${esc(src)}"></video>
    <button class="video-card__cover" type="button" aria-label="播放《${esc(item.title)}》">
      ${poster ? `<img src="${esc(poster)}" alt="${esc(item.title)}" loading="lazy" />` : ''}
      <span class="video-card__play"><i class="fas fa-play"></i></span>
      ${item.duration ? `<span class="video-card__duration">${esc(item.duration)}</span>` : ''}
      <span class="video-card__loading"><span class="video-card__spinner"></span>载入中</span>
    </button>
  </div>
  <div class="video-card__body">
    <h2 class="video-card__title">${esc(item.title)}</h2>
    ${item.subtitle ? `<p class="video-card__subtitle">${esc(item.subtitle)}</p>` : ''}
    ${item.desc ? `<p class="video-card__desc">${esc(item.desc)}</p>` : ''}
    <div class="video-card__meta">
      <time>${esc(item.date || '')}</time>
      ${item.duration ? `<span class="video-card__tag">${esc(item.duration)}</span>` : ''}
      ${item.size ? `<span class="video-card__tag">${esc(item.size)}</span>` : ''}
    </div>
  </div>
</article>`;
}

function buildSubColumn(sub, root) {
  // 按类型分派：图片专栏走网格 + 灯箱，其余（默认）走视频卡片
  if (sub.type === 'photo') return buildPhotoColumn(sub, root);

  const list = sub.items || [];
  const cards = list.map(it => buildVideoCard(it, root)).join('\n');
  const count = list.length ? `<p class="column-count">共 ${list.length} 支视频</p>` : '';

  return `<div class="sub-column">
  <nav class="sub-column__crumb">
    <a href="${root}${sub.parent}/">${esc(sub.parentName)}</a>
    <span class="sub-column__sep">/</span>
    <span>${esc(sub.name)}</span>
  </nav>
  ${sub.intro ? `<div class="sub-column__intro">${sub.intro}</div>` : ''}
  ${count}
  <div class="video-grid">${cards}</div>
</div>`;
}

function buildSubEntry(sub, root) {
  const n = (sub.items || []).length;
  const unit = sub.type === 'photo' ? '张照片' : '支视频';
  return `<a class="sub-entry" href="${root + sub.slug}/">
  <span class="sub-entry__icon"><i class="${esc(sub.icon || 'fas fa-folder')}"></i></span>
  <span class="sub-entry__text">
    <span class="sub-entry__title">${esc(sub.name)}</span>
    <span class="sub-entry__desc">${esc(sub.desc)}</span>
  </span>
  <span class="sub-entry__count">${n} ${unit}</span>
  <span class="sub-entry__arrow"><i class="fas fa-chevron-right"></i></span>
</a>`;
}

/* ---------- 生成器 ---------- */

hexo.extend.generator.register('columns', function (locals) {
  const root = this.config.root || '/';
  const allPosts = locals.posts.sort('-date').toArray();

  const pages = COLUMNS.map(col => {
    const posts = allPosts.filter(post => {
      const cats = post.categories ? post.categories.toArray() : [];
      return cats.some(c => c.name === col.name);
    });

    // 该栏目下的子专栏，作为入口列在栏目页顶部
    const subs = SUB_COLUMNS.filter(s => s.parent === col.slug);
    const subBlock = subs.length
      ? `<div class="sub-entries">${subs.map(s => buildSubEntry(s, root)).join('')}</div>`
      : '';

    const pins = col.pins || [];
    const hasContent = posts.length || pins.length || subs.length;
    const body = hasContent ? buildList(posts, root, pins) : buildEmpty(col, root);
    const total = posts.length + pins.length;
    const count = total ? `<p class="column-count">共 ${total} 项</p>` : '';

    return {
      path: `${col.slug}/index.html`,
      layout: ['page'],
      data: {
        title: col.name,
        top_img: false,
        comments: false,
        content: `<div class="column-page">${subBlock}${count}${body}</div>`
      }
    };
  });

  // 子专栏自己的页面
  const subPages = SUB_COLUMNS.map(sub => ({
    path: `${sub.slug}/index.html`,
    layout: ['page'],
    data: {
      title: `${sub.name} · ${sub.parentName}`,
      top_img: false,
      comments: false,
      content: `<div class="column-page">${buildSubColumn(sub, root)}</div>`
    }
  }));

  return pages.concat(subPages);
});
