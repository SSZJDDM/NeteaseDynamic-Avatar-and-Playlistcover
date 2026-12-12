const invoke = window.__TAURI__.core.invoke;
const el = id => document.getElementById(id);
const maxUpload = 5 * 1024 * 1024;
const noticeKey = "first-use-notice-seen";
const state = {
  account: null,
  authBusy: false,
  authEpoch: 0,
  visibleLogin: false,
  pollTimer: null,
  lastCode: null,
  image: null,
  mediaBusy: false,
  uploading: false,
  playlist: null,
  playlistItems: new Map(),
  playlistRequest: 0,
};

function message(id, text, error = false) {
  const node = el(id);
  node.textContent = text;
  node.toggleAttribute("data-error", error);
}

function log(text) {
  const list = el("logs");
  const item = document.createElement("li");
  const stamp = document.createElement("time");
  stamp.textContent = new Date().toLocaleTimeString("zh-CN", { hour12: false });
  item.append(stamp, document.createTextNode(text));
  list.prepend(item);
  if (list.children.length > 100) list.lastElementChild.remove();
}

function image(id, source) {
  const element = el(id);
  element.hidden = !source;
  if (source) element.src = source;
  else element.removeAttribute("src");
}

function showQr(source, placeholder = "") {
  image("qr", source);
  el("qr-placeholder").hidden = !!source;
  el("qr-placeholder").textContent = placeholder;
}

function target() {
  return document.querySelector('input[name="target"]:checked').value;
}

function updateControls() {
  const loggedIn = !!state.account;
  const hasWebp = state.image?.format === "WebP";
  const ready = hasWebp && state.image.frames > 1 && state.image.bytes <= maxUpload;
  const busy = state.mediaBusy || state.uploading;
  el("account").textContent = loggedIn ? (state.account.nickname || "已登录") : "未登录";
  el("account").toggleAttribute("data-online", loggedIn);
  el("logout").hidden = !loggedIn;
  for (const id of ["refresh", "browser-login", "logout"]) {
    el(id).disabled = state.authBusy || state.uploading;
  }
  el("pick").disabled = busy;
  el("convert").disabled = busy || !state.image;
  el("save").disabled = busy || !hasWebp;
  el("upload").disabled = busy || !loggedIn || !ready || (target() === "playlist" && !state.playlist);
  for (const id of ["playlist-list", "playlist-input", "lookup"]) el(id).disabled = state.uploading;
  for (const choice of document.querySelectorAll('input[name="target"]')) choice.disabled = state.uploading;
}

function selectPlaylist(data) {
  state.playlist = data;
  el("chosen").hidden = !data;
  el("playlist-name").textContent = data ? `${data.name} · ${data.count} 首` : "";
  image("cover", data?.cover);
  updateControls();
}

function resetAccount() {
  state.account = null;
  state.playlistRequest++;
  state.playlistItems.clear();
  el("playlist-list").replaceChildren(new Option("选择歌单", ""));
  selectPlaylist(null);
}

function queuePoll(epoch) {
  clearTimeout(state.pollTimer);
  state.pollTimer = setTimeout(() => poll(epoch), 2200);
}

async function startLogin(visible, signOut = false) {
  if (state.authBusy || state.uploading) return;
  clearTimeout(state.pollTimer);
  const epoch = ++state.authEpoch;
  state.authBusy = true;
  state.visibleLogin = visible;
  state.lastCode = null;
  resetAccount();
  if (signOut) message("upload-status", "登录并选择一张动画 WebP");
  showQr(null, visible ? "请在网易云官网窗口登录" : "正在加载二维码…");
  message("login-status", visible ? "正在打开官网窗口…" : "正在连接网易云官网…");
  try {
    if (signOut) {
      await invoke("logout");
      log("已退出登录");
    }
    const qr = await invoke("start_login", { visible });
    if (qr) {
      showQr(qr);
      log("官网二维码已生成");
    }
    message("login-status", visible ? "在官网窗口扫码并完成手机确认" : "用网易云音乐 App 扫码，在手机上确认");
    queuePoll(epoch);
  } catch (error) {
    showQr(null, "登录页未加载");
    message("login-status", String(error), true);
    log(String(error));
  } finally {
    state.authBusy = false;
    updateControls();
  }
}

async function poll(epoch) {
  try {
    const result = await invoke("poll_login");
    if (epoch !== state.authEpoch) return;
    if (result.account) {
      state.account = result.account;
      showQr(null, "已登录");
      message("login-status", "已验证网易云账号");
      log("扫码登录成功");
      updateControls();
      if (target() === "playlist") loadPlaylists();
      return;
    }
    const messages = {
      801: "等待扫码",
      802: "已扫码，等待手机确认",
      804: "网易云要求设备验证，请在官网窗口完成",
      805: "网易云网页登录加载失败，请刷新后重试",
      806: "已收到登录会话，正在验证账号",
    };
    if (result.code === 800) {
      if (!state.visibleLogin) {
        log("二维码已过期，正在刷新");
        await startLogin(false);
      } else {
        message("login-status", "二维码已过期，请在官网窗口刷新");
        queuePoll(epoch);
      }
      return;
    }
    if (result.code in messages && result.code !== state.lastCode) {
      message("login-status", messages[result.code], result.code === 805);
      if (result.code !== 801) log(messages[result.code]);
      state.lastCode = result.code;
    }
    if (state.visibleLogin || ![804, 805].includes(result.code)) queuePoll(epoch);
  } catch (error) {
    if (epoch !== state.authEpoch) return;
    showQr(null, "请刷新二维码");
    message("login-status", String(error), true);
    log(String(error));
  }
}

function showMedia(info) {
  state.image = info;
  image("preview", info.preview);
  el("preview-placeholder").hidden = true;
  message("file-info", `${info.name} · ${info.width} × ${info.height} · ${info.frames} 帧 · ${(info.bytes / 1024).toFixed(1)} KiB`);
  if (info.format !== "WebP") message("media-status", "转换后可上传动画 WebP");
  else if (info.bytes > maxUpload) message("media-status", "超过 5 MB，请降低尺寸或画质", true);
  else if (info.frames < 2) message("media-status", "只有一帧，请选用动图");
  else message("media-status", info.quality ? `已转换 · 画质 ${info.quality}` : "可直接上传原始动画 WebP");
}

async function mediaAction(command, args) {
  state.mediaBusy = true;
  updateControls();
  if (command === "convert_image") message("media-status", "正在转换和压缩…");
  try {
    const result = await invoke(command, args);
    if (command === "save_image") {
      if (result) log("WebP 已保存");
    } else if (result) {
      showMedia(result);
      log(command === "choose_image" ? `已导入 ${result.name}` : `已生成 ${result.frames} 帧 WebP`);
    }
  } catch (error) {
    message("media-status", String(error), true);
    log(String(error));
  } finally {
    state.mediaBusy = false;
    updateControls();
  }
}

async function loadPlaylists() {
  const account = state.account;
  if (!account) return;
  try {
    const results = await invoke("playlists");
    if (account !== state.account) return;
    state.playlistItems = new Map(results.map(item => [item.id, item]));
    el("playlist-list").replaceChildren(new Option("选择歌单", ""),
      ...results.map(item => new Option(`${item.name}（${item.count} 首）`, item.id)));
    if (state.playlist && state.playlistItems.has(state.playlist.id)) el("playlist-list").value = state.playlist.id;
    if (!results.length) log("未找到自建歌单");
  } catch (error) {
    if (account === state.account) log(String(error));
  }
}

function extractId(text) {
  const input = text.trim();
  return /^\d{1,20}$/.test(input) ? input : input.match(/(?:[?&#]id=|\/playlist\/)(\d{1,20})(?!\d)/)?.[1];
}

async function lookup(id) {
  if (!id) {
    log("请输入歌单 ID 或粘贴歌单链接");
    return;
  }
  const request = ++state.playlistRequest;
  try {
    const item = await invoke("playlist_detail", { id });
    if (request !== state.playlistRequest || state.uploading) return;
    selectPlaylist(item);
    el("playlist-list").value = state.playlistItems.has(id) ? id : "";
    log(`已选择歌单 ${item.name}`);
  } catch (error) {
    if (request === state.playlistRequest) log(String(error));
  }
}

async function upload() {
  const destination = target();
  const playlistId = destination === "playlist" ? state.playlist?.id : null;
  state.uploading = true;
  updateControls();
  message("upload-status", "正在上传并检查线上图片…");
  try {
    const result = await invoke("upload_image", { target: destination, playlistId });
    for (const line of result.logs) log(line);
    message("upload-status", result.ok ? `上传成功，线上检测到 ${result.frames} 帧` : "已提交，尚未验证线上动画", !result.ok);
  } catch (error) {
    message("upload-status", String(error), true);
    log(String(error));
  } finally {
    state.uploading = false;
    updateControls();
  }
}

el("refresh").onclick = () => startLogin(false, !!state.account);
el("browser-login").onclick = () => startLogin(true, !!state.account);
el("logout").onclick = () => startLogin(false, true);
el("pick").onclick = () => mediaAction("choose_image");
el("convert").onclick = () => mediaAction("convert_image", {
  size: Number(el("size").value), quality: Number(el("quality").value), square: el("square").checked,
});
el("save").onclick = () => mediaAction("save_image");
el("clear").onclick = () => el("logs").replaceChildren();
el("quality").oninput = () => { el("quality-value").value = el("quality").value; };
el("lookup").onclick = () => lookup(extractId(el("playlist-input").value));
el("playlist-input").onkeydown = event => { if (event.key === "Enter") el("lookup").click(); };
el("playlist-list").onchange = () => {
  const id = el("playlist-list").value;
  const item = state.playlistItems.get(id);
  state.playlistRequest++;
  selectPlaylist(item || null);
  if (item) lookup(id);
};
for (const input of document.querySelectorAll('input[name="target"]')) {
  input.onchange = () => {
    const isPlaylist = target() === "playlist";
    el("playlists").hidden = !isPlaylist;
    if (isPlaylist && !state.playlistItems.size) loadPlaylists();
    updateControls();
  };
}
el("upload").onclick = upload;

async function openGitHub() {
  try {
    await invoke("open_project_github");
  } catch (error) {
    log(String(error));
    if (el("first-use").open) {
      el("notice-status").hidden = false;
      message("notice-status", String(error), true);
    }
  }
}

el("github").onclick = openGitHub;
el("notice-github").onclick = openGitHub;
el("first-use").addEventListener("cancel", event => event.preventDefault());
el("notice-accept").onclick = () => {
  try {
    localStorage.setItem(noticeKey, "1");
  } catch {
    log("无法保存首次使用状态，下次打开时可能再次提示");
  }
  el("first-use").close();
  startLogin(false);
};

let noticeSeen = false;
try {
  noticeSeen = localStorage.getItem(noticeKey) === "1";
} catch {
  // The app remains available if the WebView's settings storage is unavailable.
}
if (noticeSeen) startLogin(false);
else el("first-use").showModal();
