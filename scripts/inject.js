/* global hexo */

/**
 * 文章增强：自动插入视频播放器与封面图
 * 支持：
 *   video: BV1xx411c7mD  或  https://www.bilibili.com/video/BV1xx411c7mD
 *   video: https://example.com/xx.mp4
 *   cover: /images/xxx.jpg
 */

function buildVideo(code) {
  const v = String(code).trim();

  // B 站：BV 号或完整链接
  const bv = v.match(/BV[0-9A-Za-z]+/);
  if (bv) {
    return (
      '<div class="post-video" style="position:relative;width:100%;padding-bottom:56.25%;margin:0 0 24px;border-radius:8px;overflow:hidden;background:#000">' +
      '<iframe src="https://player.bilibili.com/player.html?bvid=' +
      bv[0] +
      '&autoplay=0&high_quality=1" ' +
      'scrolling="no" frameborder="0" allowfullscreen="true" ' +
      'style="position:absolute;top:0;left:0;width:100%;height:100%"></iframe></div>'
    );
  }

  // 直链视频（mp4 / webm / ogv）
  if (/\.(mp4|webm|ogv)(\?|$)/i.test(v)) {
    const type = v.match(/\.(mp4|webm|ogv)/i)[1].toLowerCase();
    return (
      '<div class="post-video" style="margin:0 0 24px">' +
      '<video controls preload="metadata" style="width:100%;border-radius:8px;display:block" ' +
      'src="' +
      v +
      '"><source src="' +
      v +
      '" type="video/' +
      type +
      '">你的浏览器不支持视频播放。</video></div>'
    );
  }

  // YouTube
  const yt = v.match(/(?:youtube\.com\/watch\?v=|youtu\.be\/)([\w-]{11})/);
  if (yt) {
    return (
      '<div class="post-video" style="position:relative;width:100%;padding-bottom:56.25%;margin:0 0 24px;border-radius:8px;overflow:hidden">' +
      '<iframe src="https://www.youtube.com/embed/' +
      yt[1] +
      '" frameborder="0" allowfullscreen ' +
      'style="position:absolute;width:100%;height:100%"></iframe></div>'
    );
  }

  return '';
}

hexo.extend.filter.register('after_post_render', function (data) {
  let extra = '';

  // 封面图：放在正文最前面
  if (data.cover) {
    extra +=
      '<p class="post-cover"><img src="' +
      data.cover +
      '" alt="' +
      (data.title || '') +
      '" style="width:100%;border-radius:8px;display:block;margin:0 0 24px"></p>';
  }

  // 视频
  if (data.video) {
    extra += buildVideo(data.video);
  }

  if (extra) {
    data.content = extra + data.content;
  }

  return data;
});
