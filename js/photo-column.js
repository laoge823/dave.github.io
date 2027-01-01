/* ============================================================
   图片专栏的灯箱
   点照片弹全屏大图，支持左右翻页、Esc 关闭、点击背景关闭。
   图源用 data-full 指向大图，网格里加载的是缩略图，
   所以首屏不会被 1600px 原图拖慢。
   ============================================================ */
(function () {
  'use strict';

  var LB_ID = 'photo-lb';

  function ready(fn) {
    if (document.readyState === 'loading') {
      document.addEventListener('DOMContentLoaded', fn);
    } else {
      fn();
    }
  }

  function buildLb() {
    var lb = document.getElementById(LB_ID);
    if (lb) return lb;

    lb = document.createElement('div');
    lb.id = LB_ID;
    lb.className = 'lb';
    lb.setAttribute('role', 'dialog');
    lb.setAttribute('aria-modal', 'true');
    lb.innerHTML =
      '<button class="lb__close" type="button" aria-label="关闭"><i class="fas fa-xmark"></i></button>' +
      '<button class="lb__nav lb__nav--prev" type="button" aria-label="上一张"><i class="fas fa-chevron-left"></i></button>' +
      '<button class="lb__nav lb__nav--next" type="button" aria-label="下一张"><i class="fas fa-chevron-right"></i></button>' +
      '<div class="lb__stage">' +
      '  <img class="lb__img" alt="" />' +
      '  <div class="lb__cap">' +
      '    <p class="lb__title"></p>' +
      '    <p class="lb__desc"></p>' +
      '    <span class="lb__idx"></span>' +
      '  </div>' +
      '</div>';

    document.body.appendChild(lb);

    lb.querySelector('.lb__close').addEventListener('click', close);
    lb.querySelector('.lb__nav--prev').addEventListener('click', function (e) {
      e.stopPropagation();
      step(-1);
    });
    lb.querySelector('.lb__nav--next').addEventListener('click', function (e) {
      e.stopPropagation();
      step(1);
    });
    // 点空白处关闭，点图片本身不关
    lb.addEventListener('click', function (e) {
      if (e.target === lb) close();
    });

    return lb;
  }

  // 当前专栏里所有照片（顺序即页面顺序）
  function collect() {
    var btns = document.querySelectorAll('.photo-item__btn');
    return Array.prototype.map.call(btns, function (b) {
      return {
        full: b.getAttribute('data-full'),
        title: b.getAttribute('data-title') || '',
        desc: b.getAttribute('data-desc') || ''
      };
    });
  }

  var photos = [];
  var cur = 0;

  function render() {
    var lb = document.getElementById(LB_ID);
    if (!lb || !photos.length) return;
    var p = photos[cur];

    var img = lb.querySelector('.lb__img');
    img.src = p.full;
    img.alt = p.title;

    lb.querySelector('.lb__title').textContent = p.title;
    var descEl = lb.querySelector('.lb__desc');
    descEl.textContent = p.desc;
    descEl.style.display = p.desc ? '' : 'none';

    lb.querySelector('.lb__idx').textContent = (cur + 1) + ' / ' + photos.length;

    // 只有一张时不显示翻页
    var multi = photos.length > 1;
    var prev = lb.querySelector('.lb__nav--prev');
    var next = lb.querySelector('.lb__nav--next');
    prev.style.display = multi ? '' : 'none';
    next.style.display = multi ? '' : 'none';
    prev.disabled = cur === 0;
    next.disabled = cur === photos.length - 1;
  }

  function open(index) {
    photos = collect();
    if (!photos.length) return;
    cur = Math.max(0, Math.min(index, photos.length - 1));
    var lb = buildLb();
    render();
    lb.classList.add('is-open');
    document.documentElement.style.overflow = 'hidden';
  }

  function close() {
    var lb = document.getElementById(LB_ID);
    if (lb) lb.classList.remove('is-open');
    document.documentElement.style.overflow = '';
  }

  function step(dir) {
    var next = cur + dir;
    if (next < 0 || next >= photos.length) return;
    cur = next;
    render();
  }

  function bind() {
    var btns = document.querySelectorAll('.photo-item__btn');
    for (var i = 0; i < btns.length; i++) {
      if (btns[i].dataset.lbBound === '1') continue;
      btns[i].dataset.lbBound = '1';
      (function (index) {
        btns[index].addEventListener('click', function (e) {
          e.preventDefault();
          open(index);
        });
      })(i);
    }
  }

  // 键盘：Esc 关、左右翻
  document.addEventListener('keydown', function (e) {
    var lb = document.getElementById(LB_ID);
    if (!lb || !lb.classList.contains('is-open')) return;
    if (e.key === 'Escape') close();
    else if (e.key === 'ArrowLeft') step(-1);
    else if (e.key === 'ArrowRight') step(1);
  });

  ready(bind);
  document.addEventListener('pjax:complete', bind);
  document.addEventListener('pjax:success', bind);
})();
