/* Android bridge: replaces the Tauri command layer and encodes animated WebP in the page. */
(function () {
  "use strict";

  const Android = window.Android;
  const MAX_UPLOAD = 5 * 1024 * 1024;
  const MAX_INPUT = 64 * 1024 * 1024;
  const MAX_FRAMES = 160;
  const CHUNK = 384 * 1024;

  const pending = new Map();
  let seq = 0;

  window.__bridgeResolve = function (id, ok, payload) {
    const entry = pending.get(id);
    if (!entry) return;
    pending.delete(id);
    if (ok) {
      entry.resolve(payload);
    } else {
      entry.reject(new Error(typeof payload === "string" ? payload : "操作失败"));
    }
  };

  function call(command, args) {
    return new Promise(function (resolve, reject) {
      const id = "c" + (++seq) + "-" + Date.now();
      pending.set(id, { resolve: resolve, reject: reject });
      Android.invoke(id, command, JSON.stringify(args || {}));
    });
  }

  const state = { bytes: null, meta: null };

  // ------------------------------------------------------------ payload transfer

  function base64(bytes) {
    let text = "";
    for (let index = 0; index < bytes.length; index += 4096) {
      const slice = bytes.subarray(index, index + 4096);
      try {
        text += String.fromCharCode.apply(null, slice);
      } catch (error) {
        for (let i = 0; i < slice.length; i++) text += String.fromCharCode(slice[i]);
      }
    }
    return btoa(text);
  }

  function sendPayload(bytes) {
    Android.beginPayload();
    for (let offset = 0; offset < bytes.length; offset += CHUNK) {
      Android.pushPayload(base64(bytes.subarray(offset, offset + CHUNK)));
    }
  }

  // ------------------------------------------------------------ byte utilities

  function u16(value) {
    return [value & 0xff, (value >> 8) & 0xff];
  }

  function u24(value) {
    return [value & 0xff, (value >> 8) & 0xff, (value >> 16) & 0xff];
  }

  function u32(value) {
    return [value & 0xff, (value >> 8) & 0xff, (value >> 16) & 0xff, (value >>> 24) & 0xff];
  }

  function ascii(text) {
    const out = new Uint8Array(text.length);
    for (let index = 0; index < text.length; index++) out[index] = text.charCodeAt(index);
    return Array.from(out);
  }

  function readU32(bytes, offset) {
    return (bytes[offset] | (bytes[offset + 1] << 8) | (bytes[offset + 2] << 16)
      | (bytes[offset + 3] << 24)) >>> 0;
  }

  function detectFormat(bytes) {
    if (bytes.length > 12 && bytes[0] === 0x52 && bytes[1] === 0x49 && bytes[2] === 0x46 && bytes[3] === 0x46
      && bytes[8] === 0x57 && bytes[9] === 0x45 && bytes[10] === 0x42 && bytes[11] === 0x50) return "WebP";
    if (bytes.length > 6 && bytes[0] === 0x47 && bytes[1] === 0x49 && bytes[2] === 0x46) return "GIF";
    if (bytes.length > 8 && bytes[0] === 0x89 && bytes[1] === 0x50 && bytes[2] === 0x4e && bytes[3] === 0x47) return "PNG";
    if (bytes.length > 3 && bytes[0] === 0xff && bytes[1] === 0xd8) return "JPEG";
    return "未知";
  }

  function countWebpFrames(bytes) {
    if (bytes.length < 16 || detectFormat(bytes) !== "WebP") return 0;
    let offset = 12;
    let frames = 0;
    while (offset + 8 <= bytes.length) {
      const size = readU32(bytes, offset + 4);
      const tag = String.fromCharCode(bytes[offset], bytes[offset + 1], bytes[offset + 2], bytes[offset + 3]);
      if (tag === "ANMF") frames++;
      if (size > 0x7fffffff) break;
      offset += 8 + size + (size % 2);
      if (offset <= 12) break;
    }
    return frames;
  }

  // ------------------------------------------------------------ decode

  function mimeOf(format) {
    if (format === "WebP") return "image/webp";
    if (format === "GIF") return "image/gif";
    if (format === "PNG") return "image/png";
    if (format === "JPEG") return "image/jpeg";
    return "image/jpeg";
  }

  async function decodeFrames(bytes, format) {
    if (!("ImageDecoder" in window)) throw new Error("当前系统 WebView 不支持解码动图，请升级 Android System WebView");
    const decoder = new ImageDecoder({ data: bytes, type: mimeOf(format), preferAnimation: true });
    await decoder.tracks.ready;
    const track = decoder.tracks.selectedTrack;
    const total = Math.min(track ? track.frameCount : 1, MAX_FRAMES);
    const width = track ? track.videoWidth : 0;
    const height = track ? track.videoHeight : 0;
    const frames = [];
    for (let index = 0; index < Math.max(total, 1); index++) {
      const result = await decoder.decode({ frameIndex: index });
      frames.push(result.image);
    }
    return { frames: frames, width: width, height: height, total: Math.max(total, 1) };
  }

  function drawTo(canvas, image, square) {
    const context = canvas.getContext("2d");
    context.clearRect(0, 0, canvas.width, canvas.height);
    if (!square) {
      context.drawImage(image, 0, 0, canvas.width, canvas.height);
      return;
    }
    const side = Math.max(canvas.width, canvas.height);
    const scale = Math.min(canvas.width / image.displayWidth, canvas.height / image.displayHeight);
    const width = Math.round(image.displayWidth * scale);
    const height = Math.round(image.displayHeight * scale);
    context.drawImage(image, Math.round((canvas.width - width) / 2), Math.round((canvas.height - height) / 2),
      width, height);
    void side;
  }

  function previewOf(image, max) {
    const ratio = Math.min(1, max / Math.max(image.displayWidth, image.displayHeight));
    const canvas = document.createElement("canvas");
    canvas.width = Math.max(1, Math.round(image.displayWidth * ratio));
    canvas.height = Math.max(1, Math.round(image.displayHeight * ratio));
    canvas.getContext("2d").drawImage(image, 0, 0, canvas.width, canvas.height);
    return canvas.toDataURL("image/png");
  }

  // ------------------------------------------------------------ encode

  function extractChunks(bytes) {
    if (detectFormat(bytes) !== "WebP") throw new Error("浏览器没有输出 WebP，无法完成转换");
    let offset = 12;
    const chunks = [];
    let animated = false;
    while (offset + 8 <= bytes.length) {
      const size = readU32(bytes, offset + 4);
      const tag = String.fromCharCode(bytes[offset], bytes[offset + 1], bytes[offset + 2], bytes[offset + 3]);
      if (tag === "ANMF" || tag === "ANIM") animated = true;
      const payload = bytes.subarray(offset, offset + 8 + size + (size % 2));
      if (tag === "ALPH" || tag === "VP8 " || tag === "VP8L") chunks.push(payload);
      if (size > 0x7fffffff) break;
      offset += 8 + size + (size % 2);
    }
    if (animated) throw new Error("浏览器输出的是动画 WebP，无法逐帧拼装");
    if (!chunks.length) throw new Error("浏览器没有输出可用的 WebP 帧");
    return chunks;
  }

  function buildAnimatedWebp(frames, width, height, duration) {
    const body = [];
    body.push.apply(body, ascii("VP8X"));
    body.push.apply(body, u32(10));
    body.push(0x12, 0, 0, 0);
    body.push.apply(body, u24(width - 1));
    body.push.apply(body, u24(height - 1));

    body.push.apply(body, ascii("ANIM"));
    body.push.apply(body, u32(6));
    body.push(0, 0, 0, 0);
    body.push.apply(body, u16(0));

    for (let index = 0; index < frames.length; index++) {
      const frame = frames[index];
      body.push.apply(body, ascii("ANMF"));
      body.push.apply(body, u32(16 + frame.length));
      body.push.apply(body, u24(0));
      body.push.apply(body, u24(0));
      body.push.apply(body, u24(width - 1));
      body.push.apply(body, u24(height - 1));
      body.push.apply(body, u24(duration));
      body.push(0x02);
      for (let i = 0; i < frame.length; i++) body.push(frame[i]);
    }

    const total = body.length + 4;
    const output = new Uint8Array(8 + total);
    output.set([0x52, 0x49, 0x46, 0x46], 0);
    output.set(u32(total), 4);
    output.set([0x57, 0x45, 0x42, 0x50], 8);
    output.set(body, 12);
    return output;
  }

  async function encodeFrames(images, width, height, square, quality, sizeLimit) {
    let level = quality;
    for (let attempt = 0; attempt < 6; attempt++) {
      const canvas = document.createElement("canvas");
      canvas.width = width;
      canvas.height = height;
      const frames = [];
      for (const image of images) {
        drawTo(canvas, image, square);
        const url = canvas.toDataURL("image/webp", Math.max(0.2, level / 100));
        const comma = url.indexOf(",");
        const binary = atob(url.slice(comma + 1));
        const bytes = new Uint8Array(binary.length);
        for (let index = 0; index < binary.length; index++) bytes[index] = binary.charCodeAt(index);
        const parts = [];
        for (const chunk of extractChunks(bytes)) {
          for (let index = 0; index < chunk.length; index++) parts.push(chunk[index]);
        }
        frames.push(parts);
      }
      const container = buildAnimatedWebp(frames, width, height, 100);
      if (container.length <= sizeLimit || attempt === 5) {
        return { bytes: container, quality: level };
      }
      level = Math.max(20, level - 12);
    }
    throw new Error("压缩失败");
  }

  // ------------------------------------------------------------ commands

  function pickFile() {
    return new Promise(function (resolve, reject) {
      const input = document.createElement("input");
      input.type = "file";
      input.accept = "image/*";
      input.style.display = "none";
      document.body.appendChild(input);
      let settled = false;
      input.addEventListener("change", async function () {
        settled = true;
        const file = input.files && input.files[0];
        input.remove();
        if (!file) {
          reject(new Error("没有选择文件"));
          return;
        }
        try {
          resolve(await loadFile(file));
        } catch (error) {
          reject(error);
        }
      });
      input.addEventListener("cancel", function () {
        if (settled) return;
        settled = true;
        input.remove();
        reject(new Error("没有选择文件"));
      });
      input.click();
    });
  }

  async function loadFile(file) {
    const buffer = await file.arrayBuffer();
    const bytes = new Uint8Array(buffer);
    if (!bytes.length) throw new Error("文件是空的");
    if (bytes.length > MAX_INPUT) throw new Error("文件超过 64 MB，请先裁小一点");
    const format = detectFormat(bytes);
    let frames = 0;
    let width = 0;
    let height = 0;
    let preview = "";
    try {
      const decoded = await decodeFrames(bytes, format);
      frames = format === "WebP" ? Math.max(countWebpFrames(bytes), decoded.frames.length) : decoded.total;
      width = decoded.width || decoded.frames[0].displayWidth;
      height = decoded.height || decoded.frames[0].displayHeight;
      preview = previewOf(decoded.frames[0], 260);
      decoded.frames.forEach(function (image) { image.close(); });
    } catch (error) {
      throw new Error("无法解码这个文件：" + (error && error.message ? error.message : error));
    }
    state.bytes = bytes;
    state.meta = {
      name: file.name,
      width: width,
      height: height,
      frames: frames,
      bytes: bytes.length,
      format: format,
      preview: preview,
    };
    return state.meta;
  }

  async function convert(args) {
    if (!state.bytes || !state.meta) throw new Error("先选择一张动图");
    const format = state.meta.format;
    const decoded = await decodeFrames(state.bytes, format);
    const square = !!args.square;
    const limit = Number(args.size) || 0;
    let width = decoded.width || decoded.frames[0].displayWidth;
    let height = decoded.height || decoded.frames[0].displayHeight;
    if (limit > 0) {
      const scale = Math.min(1, limit / Math.max(width, height));
      width = Math.max(1, Math.round(width * scale));
      height = Math.max(1, Math.round(height * scale));
    }
    if (square) {
      const side = Math.max(width, height);
      width = side;
      height = side;
    }
    width = Math.min(width, 1024);
    height = Math.min(height, 1024);
    const encoded = await encodeFrames(decoded.frames, width, height, square,
      Number(args.quality) || 78, MAX_UPLOAD);
    const preview = previewOf(decoded.frames[0], 260);
    decoded.frames.forEach(function (image) { image.close(); });
    state.bytes = encoded.bytes;
    state.meta = {
      name: "animated.webp",
      width: width,
      height: height,
      frames: countWebpFrames(encoded.bytes) || decoded.total,
      bytes: encoded.bytes.length,
      format: "WebP",
      preview: preview,
      quality: encoded.quality,
    };
    return state.meta;
  }

  async function save() {
    if (!state.bytes) throw new Error("还没有可保存的图片");
    sendPayload(state.bytes);
    await call("save_image", {});
    return true;
  }

  async function upload(args) {
    if (!state.bytes) throw new Error("还没有可上传的图片");
    if (state.meta && state.meta.format === "WebP" && state.meta.frames > 1
      && state.meta.bytes <= MAX_UPLOAD && countWebpFrames(state.bytes) < 2) {
      throw new Error("这张 WebP 只有一帧，请先转换");
    }
    sendPayload(state.bytes);
    return call("upload_image", { target: args.target, playlistId: args.playlistId || "" });
  }

  function invoke(command, args) {
    switch (command) {
      case "choose_image": return pickFile();
      case "convert_image": return convert(args || {});
      case "save_image": return save();
      case "upload_image": return upload(args || {});
      default: return call(command, args || {});
    }
  }

  window.__TAURI__ = { core: { invoke: invoke } };
})();
