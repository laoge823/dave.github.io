/* ============================================================
   视频卡片播放逻辑
   要点：
   1. 封面是 <button>，点了才把 data-src 挂到 video 上，
      不点就不加载视频 —— 6.6MB 的文件不会拖慢首屏。
   2. 页面上一支视频开始播，其他自动暂停，避免混音。
   3. 播完把封面放回来，方便重看。
   4. PJAX 切页会重建 DOM，用 pjax:complete 重新绑定。
   ============================================================ */
(function () {
  'use strict';

  function ready(fn) {
    if (document.readyState === 'loading') {
      document.addEventListener('DOMContentLoaded', fn);
    } else {
      fn();
    }
  }

  function pauseOthers(current) {
    var all = document.querySelectorAll('.video-card__video');
    for (var i = 0; i < all.length; i++) {
      if (all[i] !== current && !all[i].paused) {
        try { all[i].pause(); } catch (e) {}
      }
    }
    // 视频有声音，背景音乐必须让路，否则两个音轨叠在一起听不成
    // 只在音乐本来在放的时候记一笔，播完才好恢复
    if (!document.documentElement.hasAttribute('data-bgm-ducked')) {
      var playing = window.__bgmIsPlaying
        ? window.__bgmIsPlaying()
        : (window.__bgmAudio && !window.__bgmAudio.paused);
      if (playing) {
        document.documentElement.setAttribute('data-bgm-ducked', '1');
        if (window.__bgmPause) window.__bgmPause();
        else if (window.__bgmAudio) window.__bgmAudio.pause();
      }
    }
  }

  // 视频暂停/播完后，如果音乐之前是被我们暂停的，就接着放
  function resumeBgm() {
    if (!document.documentElement.hasAttribute('data-bgm-ducked')) return;
    var anyPlaying = false;
    var all = document.querySelectorAll('.video-card__video');
    for (var i = 0; i < all.length; i++) {
      if (!all[i].paused && !all[i].ended) { anyPlaying = true; break; }
    }
    if (anyPlaying) return;
    document.documentElement.removeAttribute('data-bgm-ducked');
    if (window.__bgmPlay) window.__bgmPlay();
    else if (window.__bgmAudio) {
      try { window.__bgmAudio.play(); } catch (e) {}
    }
  }

  function playCard(card) {
    var video = card.querySelector('.video-card__video');
    if (!video) return;

    // 第一次点才挂真实地址
    var src = video.getAttribute('data-src');
    if (src && !video.src) {
      video.src = src;
      // 大文件要缓冲，先给个「载入中」，等到能播再撤
      card.classList.add('is-buffering');
    }

    pauseOthers(video);

    var p = video.play();
    if (p && typeof p.catch === 'function') {
      p.catch(function () {
        // 自动播放被拦（少见，因为这是用户点击触发），保持封面不动
        card.classList.remove('is-buffering');
      });
    }
    card.classList.add('is-playing');
  }

  function bind() {
    var cards = document.querySelectorAll('.video-card');
    for (var i = 0; i < cards.length; i++) {
      var card = cards[i];
      if (card.dataset.vcBound === '1') continue;
      card.dataset.vcBound = '1';

      var cover = card.querySelector('.video-card__cover');
      var video = card.querySelector('.video-card__video');

      if (cover) {
        cover.addEventListener('click', function (e) {
          e.preventDefault();
          playCard(this.closest('.video-card'));
        });
      }

      if (video) {
        // 缓冲进度：能播了就把「载入中」撤掉
        video.addEventListener('canplay', function () {
          var c = this.closest('.video-card');
          if (c) c.classList.remove('is-buffering');
        });
        video.addEventListener('playing', function () {
          var c = this.closest('.video-card');
          if (c) c.classList.remove('is-buffering');
        });
        video.addEventListener('waiting', function () {
          var c = this.closest('.video-card');
          if (c) c.classList.add('is-buffering');
        });

        // 暂停时把封面放回来，方便再点一次
        video.addEventListener('pause', function () {
          var c = this.closest('.video-card');
          // 播到结尾也算这里，退出全屏后能看到封面
          if (c && this.ended) c.classList.remove('is-playing');
          resumeBgm();
        });
        video.addEventListener('ended', function () {
          var c = this.closest('.video-card');
          if (c) {
            c.classList.remove('is-playing');
            c.classList.remove('is-buffering');
            this.currentTime = 0;
          }
          resumeBgm();
        });
        // 点播放器的原生播放键也要同步封面状态
        video.addEventListener('play', function () {
          var c = this.closest('.video-card');
          if (c) c.classList.add('is-playing');
          pauseOthers(this);
        });
      }
    }
  }

  ready(bind);
  document.addEventListener('pjax:complete', bind);
  document.addEventListener('pjax:success', bind);
})();
