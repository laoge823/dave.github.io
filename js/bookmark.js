/* ============================================================
   收藏本站
   为什么不用「关注我」链到 GitHub：
     国内网络打不开 github.com，访客点了一律白屏，体验反而更差。
   这里做纯本地收藏引导，不依赖任何外网服务，100% 可用。
   三种路径依次兜底：
     1. 现代浏览器有 navigator.share → 调系统分享面板
     2. 支持 window.print 的（桌面端为主）→ 弹出「按 Ctrl+D」浮层
     3. 其余 → 直接复制网址，提示已复制
   ============================================================ */
(function () {
  'use strict';

  var TIP_ID = 'bm-tip';

  function ready(fn) {
    if (document.readyState === 'loading') {
      document.addEventListener('DOMContentLoaded', fn);
    } else {
      fn();
    }
  }

  // 判断是不是 Mac，决定提示里的快捷键文案
  function isMac() {
    return /Mac|iPhone|iPad|iPod/.test(navigator.platform || navigator.userAgent);
  }

  // 桌面版 Chrome 也挂着 navigator.share，但调用后什么也不会发生（或直接报错），
  // 所以不能只看 navigator.share 存不存在，必须看是不是真的移动端。
  function isMobile() {
    var ua = navigator.userAgent || '';
    var touch = ('ontouchstart' in window) || navigator.maxTouchPoints > 0;
    return /Android|iPhone|iPad|iPod|HarmonyOS|Mobile|Windows Phone/i.test(ua) && touch;
  }

  function getTip() {
    var tip = document.getElementById(TIP_ID);
    if (tip) return tip;
    tip = document.createElement('div');
    tip.id = TIP_ID;
    tip.className = 'bm-tip';
    tip.innerHTML =
      '<div class="bm-tip__body">' +
      '  <p class="bm-tip__title">收藏本站</p>' +
      '  <p class="bm-tip__desc" id="bm-tip-desc"></p>' +
      '  <div class="bm-tip__kbd" id="bm-tip-kbd"></div>' +
      '  <input class="bm-tip__url" id="bm-tip-url" readonly />' +
      '  <div class="bm-tip__actions">' +
      '    <button class="bm-tip__btn bm-tip__btn--primary" id="bm-tip-copy">复制网址</button>' +
      '    <button class="bm-tip__btn" id="bm-tip-close">知道了</button>' +
      '  </div>' +
      '</div>';
    document.body.appendChild(tip);

    tip.addEventListener('click', function (e) {
      if (e.target === tip) closeTip();
    });
    tip.querySelector('#bm-tip-close').addEventListener('click', closeTip);
    tip.querySelector('#bm-tip-copy').addEventListener('click', function () {
      copyText(document.getElementById('bm-tip-url').value);
      var btn = this;
      var old = btn.textContent;
      btn.textContent = '已复制';
      setTimeout(function () { btn.textContent = old; }, 1600);
    });
    return tip;
  }

  function closeTip() {
    var tip = document.getElementById(TIP_ID);
    if (tip) tip.classList.remove('is-open');
  }

  function copyText(text) {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).catch(function () { fallbackCopy(text); });
    } else {
      fallbackCopy(text);
    }
  }

  function fallbackCopy(text) {
    var input = document.getElementById('bm-tip-url');
    if (!input) return;
    input.removeAttribute('readonly');
    input.select();
    input.setSelectionRange(0, 99999);
    try { document.execCommand('copy'); } catch (e) {}
    input.setAttribute('readonly', 'readonly');
  }

  function showTip() {
    var url = window.location.href.split('#')[0];
    var tip = getTip();

    // 标题栏：非 https 或移动端，直接引导键盘/分享
    var desc = document.getElementById('bm-tip-desc');
    var kbd = document.getElementById('bm-tip-kbd');
    document.getElementById('bm-tip-url').value = url;

    if (isMac()) {
      desc.textContent = '按下面快捷键，把这个页面存进你的浏览器书签：';
      kbd.innerHTML = '<span class="bm-key">⌘</span><span class="bm-plus">+</span><span class="bm-key">D</span>';
    } else {
      desc.textContent = '按下面快捷键，把这个页面存进你的浏览器书签：';
      kbd.innerHTML = '<span class="bm-key">Ctrl</span><span class="bm-plus">+</span><span class="bm-key">D</span>';
    }

    tip.classList.add('is-open');

    // 自动把网址选中，方便手动 Ctrl+C
    setTimeout(function () {
      var input = document.getElementById('bm-tip-url');
      if (input) { input.focus(); input.select(); }
    }, 260);
  }

  function doBookmark(e) {
    if (e) e.preventDefault();

    // 只有真·移动端才走系统分享面板（桌面 Chrome 的 share 是空壳）
    if (isMobile() && navigator.share) {
      navigator.share({
        title: document.title,
        url: window.location.href.split('#')[0]
      }).catch(function () {
        // 用户取消分享不算错误，但为了不漏掉提示，这里兜底再弹一次浮层
        showTip();
      });
      return;
    }
    showTip();
  }

  function bind() {
    var btn = document.getElementById('card-info-btn');
    if (!btn || btn.dataset.bmBound === '1') return;
    btn.dataset.bmBound = '1';
    btn.removeAttribute('target');
    btn.removeAttribute('rel');
    btn.removeAttribute('href');
    btn.setAttribute('role', 'button');
    btn.setAttribute('tabindex', '0');
    btn.addEventListener('click', doBookmark);
    btn.addEventListener('keydown', function (e) {
      if (e.key === 'Enter' || e.key === ' ') doBookmark(e);
    });
  }

  ready(bind);

  // PJAX 切页会重建侧栏，重新绑定
  document.addEventListener('pjax:complete', bind);
  document.addEventListener('pjax:success', bind);
})();
