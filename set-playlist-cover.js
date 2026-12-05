// ============================================================
// 网易云音乐 · 歌单动态封面（浏览器 Console 版）
// 基于 yuan-dev39/netease-dynamic-avatar 的 NOS 直传思路（MIT）。
// 歌单封面接口与参数兼容逻辑为本项目补充；实验性脚本。
//
// 用法:
//   1. 登录 https://music.163.com
//   2. 打开任意 music.163.com 页面（顶层页面，不要停在别的站点）
//   3. F12 -> Console -> 整段粘贴 -> 回车 -> 选择动画 WebP
//
// 说明:
//   跳过网页版封面裁切，直传 NOS 原始动画 WebP，
//   再用原始 docId 调 /api/playlist/cover/update。
//   只用于自己的歌单，或已获得编辑权限的歌单。
// ============================================================
(async () => {
  const RISK_KEY = 'bd5d2f973ef74cd2a61325a412ae54d9';
  const log = (...a) => console.log('%c[歌单封面]', 'color:#2488d8;font-weight:bold', ...a);

  // 不用 window.prompt：prompt 会消耗掉用户手势，导致后续 file input 无法弹出。
  // 改成页面内小面板：输入 ID 后点按钮（或按回车），在同一个用户手势里打开文件选择器。
  const selection = await new Promise((resolve) => {
    const panel = document.createElement('div');
    panel.style.cssText = 'position:fixed;right:18px;bottom:18px;z-index:2147483647;width:330px;background:#fff;border:1px solid #d9eaf6;border-radius:16px;padding:16px;box-shadow:0 18px 48px rgba(20,60,90,.22);font:13px/1.5 "Microsoft YaHei",system-ui;color:#13283d;text-align:left';
    panel.innerHTML =
      '<div style="font-weight:800;font-size:14px;margin-bottom:8px">歌单动态封面</div>' +
      '<input id="pc-id" type="text" placeholder="输入歌单 ID，或粘贴编辑页链接" style="width:100%;box-sizing:border-box;padding:9px 10px;border:1px solid #cfe3f2;border-radius:9px;font:13px system-ui;outline:none">' +
      '<div id="pc-err" style="min-height:18px;margin:6px 0;color:#c0392b;font-size:12px"></div>' +
      '<div style="display:flex;gap:8px">' +
      '<button id="pc-go" type="button" style="flex:1;border:0;border-radius:9px;padding:10px 12px;background:#2488d8;color:#fff;font-weight:700;cursor:pointer">选择图片并上传</button>' +
      '<button id="pc-cancel" type="button" style="border:1px solid #cfe3f2;border-radius:9px;padding:10px 12px;background:#f5fbff;color:#41627a;cursor:pointer">取消</button>' +
      '</div>' +
      '<input id="pc-file" type="file" accept="image/webp,image/gif,image/*" style="display:none">';
    document.body.appendChild(panel);

    const idInput = panel.querySelector('#pc-id');
    const fileInput = panel.querySelector('#pc-file');
    const err = panel.querySelector('#pc-err');
    const go = panel.querySelector('#pc-go');
    const cancel = panel.querySelector('#pc-cancel');

    const finish = (value) => { panel.remove(); resolve(value); };
    const submit = () => {
      const raw = idInput.value.trim();
      const m = raw.match(/^(\d+)$/) || raw.match(/(?:^|[?&#])id=(\d+)/);
      if (!m) {
        err.textContent = '请输入数字歌单 ID，或粘贴编辑页链接';
        idInput.focus();
        return;
      }
      err.textContent = '已读取 ID，请在文件选择器里选择图片…';
      fileInput.onchange = () => {
        const file = fileInput.files && fileInput.files[0];
        if (file) finish({ id: m[1], file });
        else err.textContent = '没有选择文件，请重试';
      };
      fileInput.click();
    };

    go.addEventListener('click', submit);
    idInput.addEventListener('keydown', (e) => {
      if (e.key === 'Enter') { e.preventDefault(); submit(); }
    });
    cancel.addEventListener('click', () => finish(null));
    idInput.focus();
  });

  if (!selection) return log('已取消');
  const { id: PLAYLIST_ID, file } = selection;
  log('歌单 ID=' + PLAYLIST_ID);

  const f = document.querySelector('#g_iframe');
  const W = (f && f.contentWindow) || window;
  if (!file) return log('没有选文件，已退出');
  log('选中', file.name, (file.size / 1024).toFixed(1) + ' KB', file.type || '(无 type)');
  if (file.size > 5 * 1024 * 1024) return log('❌ 超过 5MB 硬限制，先压缩');

  const buf = await file.arrayBuffer();
  const head = new Uint8Array(buf.slice(0, 12));
  const isWebp = head[0] === 0x52 && head[1] === 0x49 && head[2] === 0x46 && head[3] === 0x46 &&
                 head[8] === 0x57 && head[9] === 0x45 && head[10] === 0x42 && head[11] === 0x50;
  const isGif = head[0] === 0x47 && head[1] === 0x49 && head[2] === 0x46;
  log('魔数', Array.from(head).map(b => b.toString(16).padStart(2, '0')).join(' '), 'WebP=', isWebp, 'GIF=', isGif);
  if (!isWebp && !isGif) return log('❌ 不是 WebP/GIF，已退出');

  // 歌单封面最终会被裁成方形；长宽比过大时提前提醒。
  const dims = await new Promise((resolve) => {
    const url = URL.createObjectURL(file);
    const img = new Image();
    img.onload = () => { resolve({ w: img.naturalWidth, h: img.naturalHeight }); URL.revokeObjectURL(url); };
    img.onerror = () => { URL.revokeObjectURL(url); resolve(null); };
    img.src = url;
  });
  if (dims && dims.w && dims.h) {
    const ratio = Math.max(dims.w, dims.h) / Math.min(dims.w, dims.h);
    log('尺寸', dims.w + '×' + dims.h, '长宽比', ratio.toFixed(2));
    if (ratio > 1.25) log('⚠️ 长宽比偏大，可能上传失败或被裁切；建议使用 1:1 方形图');
  } else {
    log('⚠️ 无法读取图片尺寸；建议使用 1:1 方形图');
  }

  // ---- 1. 取 NOS 上传凭证 ----
  const q = new URLSearchParams({
    filename: 'cover.jpg', ext: 'jpg', type: 'other', bucket: 'yyimgs',
    local: 'false', nos_product: '0',
    return_body: JSON.stringify({ code: 200, size: '$(ObjectSize)' })
  });
  const allocRes = await W.fetch('/api/nos/token/alloc', {
    method: 'POST', credentials: 'include',
    headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    body: q.toString()
  });
  const alloc = await allocRes.json();
  if (alloc.code !== 200) return log('❌ 取上传凭证失败', alloc);

  const { bucket, objectKey, token } = alloc.result;
  const docId = alloc.result.docId || String(objectKey).split('/').pop();
  log('凭证 OK  docId=' + docId);

  // ---- 2. 直传 NOS（不调 /upload/img/op） ----
  let host = 'https://nosup-hz1.127.net';
  try {
    const lbs = await (await W.fetch('https://wanproxy.127.net/lbs?version=1.0&bucketname=' + bucket)).json();
    const first = lbs.upload && lbs.upload[0];
    if (first && /^https:/i.test(first)) host = first; // 避免 https 页面加载 http 节点
  } catch (e) { /* 用默认节点 */ }

  const putUrl = host + '/' + bucket + '/' + objectKey + '?offset=0&complete=true&version=1.0';
  const up = await W.fetch(putUrl, {
    method: 'POST',
    headers: { 'x-nos-token': token, 'Content-Type': isWebp ? 'image/webp' : 'image/gif' },
    body: buf
  });
  const upText = await up.text();
  log('NOS 上传', up.status, upText.slice(0, 300));
  if (up.status !== 200) return log('❌ NOS 上传失败');

  // ---- 3. 风控 token / csrf ----
  const getToken = (k) => new Promise((r) => {
    const wm = W.WM || window.WM;
    if (!wm || !wm.getToken) return r('');
    wm.getToken(k, r);
  });
  const checkToken = await getToken(RISK_KEY);
  const csrf = (document.cookie.match(/(?:^|;\s*)__csrf=([^;]+)/) || [])[1] || '';
  log('checkToken', checkToken ? checkToken.slice(0, 18) + '…' : '(空)', 'csrf', csrf ? '有' : '(空)');

  // ---- 4. 设封面：尝试几种常见参数组合 ----
  const base = { id: PLAYLIST_ID, coverImgId: docId };
  const attempts = [];
  if (checkToken) attempts.push({ name: 'coverImgId+checkToken', body: { ...base, checkToken } });
  if (csrf) attempts.push({ name: 'coverImgId+csrf', body: { ...base, csrf_token: csrf } });
  attempts.push({ name: 'coverImgId', body: base });
  if (checkToken) attempts.push({ name: 'imgId+checkToken', body: { id: PLAYLIST_ID, imgId: docId, checkToken } });
  if (csrf) attempts.push({ name: 'imgId+csrf', body: { id: PLAYLIST_ID, imgId: docId, csrf_token: csrf } });

  let setResult = null;
  for (const attempt of attempts) {
    const res = await W.fetch('/api/playlist/cover/update', {
      method: 'POST', credentials: 'include',
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
      body: new URLSearchParams(attempt.body).toString()
    });
    const text = await res.text();
    let data = null;
    try { data = JSON.parse(text); } catch (e) {}
    log('尝试', attempt.name, 'HTTP', res.status, data || text.slice(0, 300));
    if (data && data.code === 200) { setResult = { attempt, data }; break; }
  }

  if (!setResult) return log('❌ 所有参数组合都没成功；把上面的日志发我');

  // ---- 5. 回读歌单封面并验证帧数 ----
  const detailRes = await W.fetch('/api/v6/playlist/detail?id=' + PLAYLIST_ID + '&timestamp=' + Date.now(), {
    credentials: 'include', cache: 'no-store'
  });
  const detail = await detailRes.json();
  const coverUrl = detail.playlist && detail.playlist.coverImgUrl;
  log('歌单封面 URL', coverUrl);
  if (!coverUrl) return log('⚠️ 接口成功，但读不到 coverImgUrl；去页面刷新看看');

  const bytes = await (await W.fetch(coverUrl.replace(/^http:/, 'https:'), { cache: 'no-store' })).arrayBuffer();
  const u = new Uint8Array(bytes);
  const magic = String.fromCharCode(u[0], u[1], u[2], u[3]);
  let frames = 0;
  if (magic === 'RIFF' && String.fromCharCode(u[8], u[9], u[10], u[11]) === 'WEBP') {
    const dv = new DataView(bytes);
    let i = 12;
    while (i + 8 <= bytes.byteLength) {
      const id = String.fromCharCode(u[i], u[i + 1], u[i + 2], u[i + 3]);
      const sz = dv.getUint32(i + 4, true);
      if (id === 'ANMF') frames++;
      i += 8 + sz + (sz & 1);
    }
  }
  log('回读魔数=' + magic + '  动画帧数=' + frames + '  体积=' + bytes.byteLength);
  if (frames > 1) {
    log('🎉 动态封面保住了。刷新歌单页 / 重开客户端查看（URL 后缀 .jpg 但内容是 WebP，正常）');
  } else {
    log('⚠️ 封面仍是静态（帧数=' + frames + '）。服务端可能二次编码，把日志发我');
  }
})().catch((e) => console.error('[歌单封面] ❌ 脚本异常', e));
