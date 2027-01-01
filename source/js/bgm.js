/* ============================================================
   背景音乐播放器逻辑
   关键点：
   1. 浏览器禁止无交互自动出声，所以首次进站只显示提示气泡
   2. 用户点任意处（或点提示、点唱针）即视为交互，可正常播放
   3. localStorage 记住「关闭」选择，关过的下次不再自动弹提示
   ============================================================ */
(function () {
  'use strict';

  var AUDIO_SRC = '/dave.github.io/music/chongyang-wangxiang.mp3';
  var STORE_KEY = 'bgm_muted';
  var HINT_SEEN = 'bgm_hint_seen';
  var HINT_DELAY = 1600;
  var HINT_AUTO_HIDE = 6000;

  function ready(fn) {
    if (document.readyState === 'loading') {
      document.addEventListener('DOMContentLoaded', fn);
    } else {
      fn();
    }
  }

  ready(function () {
    // PJAX 会重建页面元素，音频对象挂在 window 上，切页不中断
    if (document.getElementById('bgm-player')) return;

    var audio = window.__bgmAudio;
    if (!audio) {
      audio = new Audio();
      audio.src = AUDIO_SRC;
      audio.loop = true;
      audio.preload = 'none';
      audio.volume = 0.55;
      window.__bgmAudio = audio;
    }

    // ---- 构建 DOM ----
    var wrap = document.createElement('div');
    wrap.id = 'bgm-player';
    wrap.innerHTML =
      '<div id="bgm-panel">' +
      '  <p class="bgm-title">重阳望乡时</p>' +
      '  <p class="bgm-desc">词曲：老歌　编曲：AI</p>' +
      '  <div class="bgm-progress" id="bgm-progress">' +
      '    <div class="bgm-progress__bar" id="bgm-bar"></div>' +
      '  </div>' +
      '  <div class="bgm-meta">' +
      '    <span id="bgm-current">00:00</span>' +
      '    <span id="bgm-duration">00:00</span>' +
      '  </div>' +
      '  <div class="bgm-actions">' +
      '    <button class="bgm-btn bgm-btn--primary" id="bgm-play">播放</button>' +
      '    <button class="bgm-btn" id="bgm-close">关闭音乐</button>' +
      '  </div>' +
      '</div>' +
      '<button id="bgm-toggle" aria-label="背景音乐" title="背景音乐">' +
      '  <span class="bgm-icon">&#9835;</span>' +
      '</button>';

    document.body.appendChild(wrap);

    var hint = document.createElement('div');
    hint.id = 'bgm-hint';
    hint.textContent = '点这里听听《重阳望乡时》';
    document.body.appendChild(hint);

    var toggle = document.getElementById('bgm-toggle');
    var panel = document.getElementById('bgm-panel');
    var playBtn = document.getElementById('bgm-play');
    var closeBtn = document.getElementById('bgm-close');
    var bar = document.getElementById('bgm-bar');
    var curEl = document.getElementById('bgm-current');
    var durEl = document.getElementById('bgm-duration');
    var progress = document.getElementById('bgm-progress');

    var muted = localStorage.getItem(STORE_KEY) === '1';
    var loaded = false;

    // ---- 工具 ----
    function fmt(sec) {
      if (!isFinite(sec) || sec < 0) sec = 0;
      var m = Math.floor(sec / 60);
      var s = Math.floor(sec % 60);
      return (m < 10 ? '0' : '') + m + ':' + (s < 10 ? '0' : '') + s;
    }

    function ensureLoaded() {
      if (loaded) return;
      loaded = true;
      audio.preload = 'auto';
      audio.load();
    }

    function showHint() {
      if (muted) return;
      if (localStorage.getItem(HINT_SEEN) === '1') return;
      setTimeout(function () {
        hint.classList.add('show');
        // 自动收起：这只是一句引导，不该长期浮在页面上挡内容
        // （尤其手机端会压在视频封面上）
        setTimeout(function () {
          hint.classList.remove('show');
        }, HINT_AUTO_HIDE);
      }, HINT_DELAY);
    }

    function hideHint() {
      hint.classList.remove('show');
      localStorage.setItem(HINT_SEEN, '1');
    }

    function syncUI() {
      var playing = !audio.paused && !audio.ended;
      wrap.classList.toggle('playing', playing);
      playBtn.textContent = playing ? '暂停' : '播放';
      toggle.querySelector('.bgm-icon').innerHTML = playing ? '&#9834;' : '&#9835;';
    }

    // ---- 播放 / 暂停 ----
    function play() {
      ensureLoaded();
      var p = audio.play();
      if (p && p.catch) {
        p.catch(function () {
          // 被浏览器策略拦下：不报错，静默等待用户再次交互
          syncUI();
        });
      }
      hideHint();
      syncUI();
    }

    function pause() {
      audio.pause();
      syncUI();
    }

    // 暴露给视频专栏用：视频开播要让音乐让路，播完再接着放
    window.__bgmPlay = play;
    window.__bgmPause = pause;
    window.__bgmIsPlaying = function () {
      return !audio.paused && !audio.ended;
    };

    // ---- 事件 ----
    toggle.addEventListener('click', function (e) {
      e.stopPropagation();
      wrap.classList.toggle('open');
      hideHint();
    });

    playBtn.addEventListener('click', function () {
      if (audio.paused) {
        play();
      } else {
        pause();
      }
    });

    closeBtn.addEventListener('click', function () {
      pause();
      muted = true;
      localStorage.setItem(STORE_KEY, '1');
      wrap.classList.remove('open');
      hint.classList.remove('show');
    });

    hint.addEventListener('click', function () {
      play();
      wrap.classList.add('open');
    });

    // 点击面板外收起
    document.addEventListener('click', function (e) {
      if (!wrap.contains(e.target)) wrap.classList.remove('open');
    });

    // 进度
    audio.addEventListener('timeupdate', function () {
      if (audio.duration) {
        bar.style.width = (audio.currentTime / audio.duration) * 100 + '%';
        curEl.textContent = fmt(audio.currentTime);
      }
    });

    audio.addEventListener('loadedmetadata', function () {
      durEl.textContent = fmt(audio.duration);
    });

    audio.addEventListener('play', syncUI);
    audio.addEventListener('pause', syncUI);

    progress.addEventListener('click', function (e) {
      if (!audio.duration) return;
      var rect = progress.getBoundingClientRect();
      var ratio = (e.clientX - rect.left) / rect.width;
      audio.currentTime = ratio * audio.duration;
    });

    // ---- 首次提示 ----
    showHint();

    // 若用户之前关过音乐，不弹提示
    if (!muted) {
      // 任意一次点击后仍可主动播放（不强制，仅提供入口）
      document.addEventListener(
        'click',
        function once() {
          hideHint();
          document.removeEventListener('click', once);
        },
        { once: true }
      );
    }
  });
})();
