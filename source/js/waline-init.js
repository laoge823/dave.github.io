/* ============================================================
   Waline 评论接入
   为什么不用主题自带的那段：
     1. 主题从 unpkg/jsdelivr 拉脚本和样式，国内经常连不上（之前图标
        全变方块就是这个原因）。这里自己选了个能通的 CDN，并做了兜底。
     2. 主题逻辑在 serverURL 为空时会照样初始化，导致控制台报错刷屏。
        这里先判断，没配地址就显示一句人话提示。
     3. 主题不处理暗色模式切换，这里跟着 data-theme 一起切。

   部署完把 SERVER_URL 填上即可。
   ============================================================ */
(function () {
  'use strict';

  // ↓↓↓ 腾讯云开发部署完，把访问地址填这里 ↓↓↓
  var SERVER_URL = '';
  // ↑↑↑ 形如 https://xxx.service.tcloudbase.com ↑↑↑

  var VERSION = '3';
  // 依次尝试，前面挂了自动换下一个。
  // jsdmirror 是 jsDelivr 的国内镜像，路径规则一致 —— 直接用 jsdelivr 会被 reset。
  var CDNS = [
    'https://cdn.jsdmirror.com/npm/@waline/client@' + VERSION + '/dist/',
    'https://npm.elemecdn.com/@waline/client@' + VERSION + '/dist/',
    'https://unpkg.com/@waline/client@' + VERSION + '/dist/'
  ];

  var loaded = false;

  function ready(fn) {
    if (document.readyState === 'loading') {
      document.addEventListener('DOMContentLoaded', fn);
    } else {
      fn();
    }
  }

  function isDark() {
    return document.documentElement.getAttribute('data-theme') === 'dark';
  }

  // 找评论容器：主题给的是 #waline-wrap；没有就自己造一个
  function getMount() {
    var el = document.getElementById('waline-wrap');
    if (el) return el;
    var box = document.getElementById('post-comment');
    if (!box) return null;
    el = document.createElement('div');
    el.id = 'waline-wrap';
    box.appendChild(el);
    return el;
  }

  function tip(mount, text) {
    if (!mount) return;
    mount.innerHTML =
      '<div class="wl-tip">' + text + '</div>';
  }

  // 依次加载 CDN，任意一个成功就停
  function loadCss(urls) {
    var i = 0;
    function next() {
      if (i >= urls.length) return;
      var url = urls[i++];
      var link = document.createElement('link');
      link.rel = 'stylesheet';
      link.href = url;
      link.onerror = next;
      document.head.appendChild(link);
    }
    next();
  }

  function loadJs(path, cb) {
    var i = 0;
    function next() {
      if (i >= CDNS.length) {
        cb(new Error('all cdn failed'));
        return;
      }
      var url = CDNS[i++] + path;
      var s = document.createElement('script');
      s.src = url;
      s.onload = function () { cb(null); };
      s.onerror = next;
      document.body.appendChild(s);
    }
    next();
  }

  function init() {
    if (loaded) return;
    var mount = getMount();
    if (!mount) return;

    if (!SERVER_URL) {
      // 没配地址：给人话提示，别让访客看一屏报错
      tip(mount, '评论区还在配置中，先看着，过两天再来聊。');
      return;
    }

    loaded = true;
    loadCss(CDNS.map(function (b) { return b + 'waline.css'; }));

    loadJs('waline.js', function (err) {
      if (err || typeof window.initWaline !== 'function') {
        tip(mount, '评论组件没加载出来，多半是网络问题，刷新试试。');
        loaded = false;
        return;
      }
      var instance = window.initWaline({
        el: '#waline-wrap',
        serverURL: SERVER_URL,
        lang: 'zh-CN',
        reaction: true,
        login: 'disable',
        requiredMeta: ['nick'],
        pageSize: 10,
        imageUploader: false,
        dark: isDark() ? 'html[data-theme="dark"]' : false,
        // 补一个：暗色切换时实时跟着变
        search: false
      });

      // 跟随站点暗色切换
      var obs = new MutationObserver(function () {
        if (!instance || !instance.update) return;
        try {
          instance.update({
            dark: isDark() ? 'html[data-theme="dark"]' : false
          });
        } catch (e) {}
      });
      obs.observe(document.documentElement, {
        attributes: true,
        attributeFilter: ['data-theme']
      });
    });
  }

  ready(init);
  // PJAX 切页后评论容器会被重建，重新来一遍
  document.addEventListener('pjax:complete', function () {
    loaded = false;
    var old = document.getElementById('waline-wrap');
    if (old) old.innerHTML = '';
    init();
  });
})();
