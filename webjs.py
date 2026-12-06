"""In-page JavaScript used by the CDP session."""

OPEN_LOGIN = r"""(() => {
  if (document.readyState === 'loading' || !document.body ||
      document.body.innerText.includes('扫码登录')) return;
  const button = document.querySelector('a[data-action="login"]');
  if (button && button.getClientRects().length) button.click();
})()"""

LOGIN_QR_IMAGE = r"""(() => {
  if (!document.body || !document.body.innerText.includes('扫码登录')) return null;
  const qr = [...document.querySelectorAll('canvas')].find(canvas => {
    const {width, height} = canvas.getBoundingClientRect();
    return width >= 100 && width <= 280 && width === height;
  });
  if (!qr) return null;
  const pixels = qr.getContext('2d').getImageData(0, 0, qr.width, qr.height).data;
  const hasDarkPixels = pixels.some((value, index) => index % 4 === 3 &&
    value > 0 && pixels[index - 3] + pixels[index - 2] + pixels[index - 1] < 384);
  return hasDarkPixels ? qr.toDataURL('image/png') : null;
})()"""

LOGIN_QR_STATUS = r"""(() => {
  const text = document.body?.innerText || '';
  if (/二维码(?:已)?(?:失效|过期)/.test(text)) return 800;
  if (/扫码进行二次验证|原设备扫码验证|设备扫码验证/.test(text)) return 804;
  if (/请在手机上确认|扫描成功|扫码成功/.test(text)) return 802;
  if (/数据加载失败，请关闭后重试/.test(text)) return 805;
  return 801;
})()"""

ACCOUNT = (
    "fetch('/api/nuser/account/get',{credentials:'include'}).then(r=>r.json())"
    ".then(j=>({uid:(j.account&&j.account.id)||0,nickname:(j.profile&&j.profile.nickname)||'',"
    "avatar:(j.profile&&j.profile.avatarUrl)||''}))"
)

PLAYLISTS_TMPL = (
    "fetch('/api/user/playlist?uid=%s&limit=1000&offset=0',{credentials:'include'})"
    ".then(r=>r.json()).then(j=>({list:(j.playlist||[]).map(function(p){return "
    "{id:p.id,name:p.name,count:p.trackCount,cover:p.coverImgUrl,mine:!!(p.creator&&String(p.creator.userId)==String(%s))}})}))"
)

UPLOAD_TMPL = r"""
(async () => {
  var LOGS = [];
  function log(m) { LOGS.push(m) }
  var RISK = 'bd5d2f973ef74cd2a61325a412ae54d9';
  var HOME = 'https://music.163.com';
  var KIND = __KIND__;
  var PLID = __PLID__;
  var B64 = __B64__;

  function b64ToBytes(b64) {
    var bin = atob(b64);
    var u = new Uint8Array(bin.length);
    for (var i = 0; i < bin.length; i++) u[i] = bin.charCodeAt(i);
    return u;
  }
  function countFrames(buf) {
    var u = new Uint8Array(buf);
    if (u.length < 16) return 0;
    var magic = String.fromCharCode(u[0], u[1], u[2], u[3]);
    if (magic !== 'RIFF') return 0;
    if (String.fromCharCode(u[8], u[9], u[10], u[11]) !== 'WEBP') return 0;
    var dv = new DataView(buf); var i = 12; var frames = 0;
    while (i + 8 <= u.length) {
      var id = String.fromCharCode(u[i], u[i + 1], u[i + 2], u[i + 3]);
      var sz = dv.getUint32(i + 4, true);
      if (id === 'ANMF') frames++;
      i += 8 + sz + (sz & 1);
    }
    return frames;
  }
  function getToken() {
    return new Promise(function (resolve) {
      if (!window.WM || !window.WM.getToken) return resolve('');
      var done = false;
      var timer = setTimeout(function () { if (!done) { done = true; resolve('') } }, 8000);
      try {
        window.WM.getToken(RISK, function (t) { if (done) return; done = true; clearTimeout(timer); resolve(t || '') });
      } catch (e) { done = true; clearTimeout(timer); resolve('') }
    });
  }
  function csrf() {
    var m = (document.cookie || '').match(/(?:^|;s*)__csrf=([^;]+)/);
    return m ? decodeURIComponent(m[1]) : '';
  }
  try {
    var bytes = b64ToBytes(B64);
    log('图片 ' + (bytes.length / 1024).toFixed(1) + ' KB');
    if (bytes.length > 5 * 1024 * 1024) { log('超过 5MB 硬限制'); return { ok: false, logs: LOGS } }
    var ext = 'jpg';
    var q = new URLSearchParams({ filename: 'upload.' + ext, ext: ext, type: KIND === 'avatar' ? 'image' : 'other',
      bucket: 'yyimgs', local: 'false', nos_product: '0',
      return_body: JSON.stringify({ code: 200, size: '$(ObjectSize)' }) });
    var alloc = await (await fetch(HOME + '/api/nos/token/alloc', { method: 'POST', credentials: 'include',
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' }, body: q.toString() })).json();
    if (alloc.code !== 200) { log('取上传凭证失败 code=' + alloc.code); return { ok: false, logs: LOGS } }
    var bucket = alloc.result.bucket, objectKey = alloc.result.objectKey, token = alloc.result.token;
    var docId = alloc.result.docId || String(objectKey).split('/').pop();
    log('凭证 OK docId=' + docId);
    var host = 'https://nosup-hz1.127.net';
    try {
      var lbs = await (await fetch('https://wanproxy.127.net/lbs?version=1.0&bucketname=' + bucket)).json();
      if (lbs && lbs.upload && lbs.upload[0]) host = lbs.upload[0];
    } catch (e) {}
    if (!/^https?:/.test(host)) host = 'https://' + host;
    var put = host + '/' + bucket + '/' + objectKey + '?offset=0&complete=true&version=1.0';
    var up = await fetch(put, { method: 'POST', headers: { 'x-nos-token': token, 'Content-Type': 'image/webp' }, body: bytes });
    if (up.status !== 200) { log('NOS 上传失败 ' + up.status + ' ' + (await up.text()).slice(0, 120)); return { ok: false, logs: LOGS } }
    log('NOS 上传成功');
    var ct = await getToken();
    log('checkToken ' + (ct ? '已获取(' + ct.length + ')' : '获取失败'));
    if (KIND === 'avatar') {
      var body = new URLSearchParams({ imgid: docId });
      if (ct) body.set('checkToken', ct);
      var res = await (await fetch(HOME + '/api/user/avatar/upload/v1', { method: 'POST', credentials: 'include',
        headers: { 'Content-Type': 'application/x-www-form-urlencoded' }, body: body.toString() })).json();
      log('设头像 code=' + res.code + ' ' + (res.message || ''));
      if (res.code !== 200) return { ok: false, logs: LOGS };
      var me = await (await fetch(HOME + '/api/nuser/account/get', { credentials: 'include' })).json();
      var url = me && me.profile && me.profile.avatarUrl;
      if (!url) { log('回读失败：读不到 avatarUrl'); return { ok: false, logs: LOGS } }
      var buf = await (await fetch(url.replace(/^http:/, 'https:') + '?t=' + Date.now(), { cache: 'no-store' })).arrayBuffer();
      var f = countFrames(buf);
      log('回读 动画帧数=' + f + ' 体积=' + buf.byteLength);
      return { ok: f > 1, frames: f, logs: LOGS };
    }
    var cs = csrf();
    var base = { id: PLID, coverImgId: docId };
    var attempts = [];
    if (ct) attempts.push({ n: 'coverImgId+checkToken', b: Object.assign({}, base, { checkToken: ct }) });
    if (cs) attempts.push({ n: 'coverImgId+csrf', b: Object.assign({}, base, { csrf_token: cs }) });
    attempts.push({ n: 'coverImgId', b: base });
    if (ct) attempts.push({ n: 'imgId+checkToken', b: { id: PLID, imgId: docId, checkToken: ct } });
    var ok = null;
    for (var i = 0; i < attempts.length; i++) {
      var a = attempts[i];
      var r = await fetch(HOME + '/api/playlist/cover/update', { method: 'POST', credentials: 'include',
        headers: { 'Content-Type': 'application/x-www-form-urlencoded' }, body: new URLSearchParams(a.b).toString() });
      var t = await r.text();
      var d = null; try { d = JSON.parse(t) } catch (e) {}
      log('尝试 ' + a.n + ' → code=' + (d ? d.code : r.status));
      if (d && d.code === 200) { ok = d; break }
    }
    if (!ok) return { ok: false, logs: LOGS };
    var det = await (await fetch(HOME + '/api/v6/playlist/detail?id=' + PLID + '&timestamp=' + Date.now(), { credentials: 'include' })).json();
    var cu = det && det.playlist && det.playlist.coverImgUrl;
    if (!cu) { log('接口成功但读不到封面地址'); return { ok: true, frames: 0, logs: LOGS } }
    var cb = await (await fetch(cu.replace(/^http:/, 'https:') + '?t=' + Date.now(), { cache: 'no-store' })).arrayBuffer();
    var f2 = countFrames(cb);
    log('回读 动画帧数=' + f2 + ' 体积=' + cb.byteLength);
    return { ok: f2 > 1, frames: f2, logs: LOGS };
  } catch (e) {
    log('出错: ' + (e && e.message ? e.message : String(e)));
    return { ok: false, logs: LOGS };
  }
})()
"""


def upload_js(b64, kind, playlist_id):
    return (UPLOAD_TMPL
            .replace("__KIND__", "'%s'" % kind)
            .replace("__PLID__", "'%s'" % playlist_id)
            .replace("__B64__", repr(b64)))
