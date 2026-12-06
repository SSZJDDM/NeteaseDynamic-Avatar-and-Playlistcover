"""Netease Cloud Music session: HTTP via requests, checkToken via headless Edge."""
import base64
import io
import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request

import requests

from cdp import CDP
import webjs

EDGE_CANDIDATES = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
]

HOME = "https://music.163.com"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36 Edg/126.0.0.0")
RISK_KEY = "bd5d2f973ef74cd2a61325a412ae54d9"


def dbg(msg):
    try:
        base = os.path.join(os.environ.get("LOCALAPPDATA") or tempfile.gettempdir(), "NeteaseAvatarTool")
        try:
            os.makedirs(base, exist_ok=True)
        except Exception:
            base = tempfile.gettempdir()
        with open(os.path.join(base, "nate-debug.log"), "a", encoding="utf-8") as f:
            f.write(time.strftime("%H:%M:%S ") + str(msg) + "\n")
    except Exception:
        pass


def find_browser():
    for p in EDGE_CANDIDATES:
        if os.path.exists(p):
            return p
    raise RuntimeError("没有找到 Microsoft Edge 或 Chrome")


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def writable(path):
    try:
        os.makedirs(path, exist_ok=True)
        probe = os.path.join(path, ".probe")
        with open(probe, "w") as f:
            f.write("1")
        os.remove(probe)
        return True
    except Exception:
        return False


def base_candidates():
    out = []
    local = os.environ.get("LOCALAPPDATA")
    appdata = os.environ.get("APPDATA")
    if local:
        out.append(os.path.join(local, "NeteaseAvatarTool"))
    if appdata:
        out.append(os.path.join(appdata, "NeteaseAvatarTool"))
    exe_dir = os.path.dirname(os.path.abspath(sys.argv[0]))
    out.append(os.path.join(exe_dir, "data"))
    out.append(os.path.join(tempfile.gettempdir(), "NeteaseAvatarTool"))
    return out


def work_dir():
    for b in base_candidates():
        p = os.path.join(b, "work")
        if writable(p):
            return p
    return tempfile.mkdtemp(prefix="nate-work-")


def profile_candidates():
    env = os.environ.get("NATE_PROFILE")
    out = [env] if env else []
    for b in base_candidates():
        out.append(os.path.join(b, "browser"))
    return out


def clean_env():
    keys = ("SystemRoot", "windir", "SystemDrive", "TEMP", "TMP", "LOCALAPPDATA", "APPDATA",
            "USERPROFILE", "USERNAME", "PATH", "ProgramFiles", "ProgramFiles(x86)",
            "ProgramData", "ComSpec", "USERDOMAIN", "SESSIONNAME",
            "NUMBER_OF_PROCESSORS", "PROCESSOR_ARCHITECTURE")
    return {k: os.environ[k] for k in keys if k in os.environ}


def stop_browser(proc):
    if proc is None or proc.poll() is not None:
        return
    try:
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                       capture_output=True, timeout=8,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if proc.poll() is None:
            proc.kill()
        proc.wait(timeout=5)
    except (OSError, subprocess.TimeoutExpired) as e:
        dbg("stop browser failed: %s" % e)


def count_frames(data):
    if not data or len(data) < 16:
        return 0
    if data[0:4] != b"RIFF" or data[8:12] != b"WEBP":
        return 0
    i = 12
    frames = 0
    while i + 8 <= len(data):
        cid = data[i:i + 4]
        size = int.from_bytes(data[i + 4:i + 8], "little")
        if cid == b"ANMF":
            frames += 1
        i += 8 + size + (size & 1)
    return frames


class NeteaseSession:
    def __init__(self):
        self.proc = None
        self.cdp = None
        self.sid = None
        self.port = None
        self._qr_active = False
        self._last_code = None
        self.http = requests.Session()
        self.http.headers.update({"User-Agent": UA, "Referer": HOME + "/", "Origin": HOME,
                                  "Accept": "application/json, text/plain, */*"})

    # ---------------- browser ----------------
    def login_via_browser(self, cancelled=None):
        """Fallback: open a real (visible) Edge window so the user can scan on the site itself."""
        if self.has_login_cookie():
            self.logout()
        if self._qr_active:
            self.cdp.send("Page.navigate", {"url": HOME + "/"})
            self._qr_active = False
        self.http.cookies.clear()
        exe = find_browser()
        with tempfile.TemporaryDirectory(prefix="nate-login-", ignore_cleanup_errors=True) as profile:
            port = free_port()
            args = [exe, "--no-first-run", "--no-default-browser-check", "--disable-extensions",
                    "--user-data-dir=" + profile, "--remote-debugging-port=%d" % port,
                    "--window-size=1180,820", "about:blank"]
            proc = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            browser = None
            authenticated = False
            try:
                for _ in range(30):
                    if cancelled and cancelled():
                        return None
                    if proc.poll() is not None:
                        break
                    try:
                        with urllib.request.urlopen("http://127.0.0.1:%d/json/version" % port, timeout=1):
                            break
                    except OSError:
                        time.sleep(0.5)
                else:
                    raise RuntimeError("浏览器启动失败")
                if proc.poll() is not None:
                    raise RuntimeError("浏览器窗口已关闭")
                browser = CDP(port, timeout=10)
                _, sid = browser.new_target(HOME + "/")
                self._wait_for_login_qr(browser, sid, cancelled=cancelled)
                end = time.monotonic() + 180
                while time.monotonic() < end:
                    if cancelled and cancelled():
                        return None
                    if proc.poll() is not None:
                        raise RuntimeError("浏览器窗口已关闭")
                    if self.sync_from_browser(browser, replace=True) and self.has_login_cookie():
                        acc = self.account(retries=2)
                        if acc.get("uid"):
                            self.push_to_browser()
                            authenticated = True
                            return acc
                    time.sleep(2)
                raise RuntimeError("等待扫码超时（3 分钟）")
            finally:
                if browser:
                    browser.close()
                stop_browser(proc)
                if not authenticated:
                    self.http.cookies.clear()

    def _try_launch(self, exe, prof, wait=12.0):
        port = free_port()
        try:
            os.makedirs(prof, exist_ok=True)
        except Exception as e:
            dbg("profile not creatable %s: %s" % (prof, e))
            return False
        args = [exe, "--headless=new", "--disable-gpu", "--no-sandbox",
                "--disable-dev-shm-usage", "--no-first-run", "--no-default-browser-check",
                "--disable-extensions", "--user-data-dir=" + prof,
                "--remote-debugging-port=%d" % port, "about:blank"]
        try:
            log = open(os.path.join(tempfile.gettempdir(), "nate-edge.log"), "a")
        except Exception:
            log = subprocess.DEVNULL
        dbg("try profile=%s port=%d" % (prof, port))
        try:
            p = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=log,
                                 env=clean_env(), creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except Exception as e:
            dbg("popen failed: %s" % e)
            return False
        end = time.time() + wait
        while time.time() < end:
            if p.poll() is not None:
                break
            try:
                urllib.request.urlopen("http://127.0.0.1:%d/json/version" % port, timeout=1).read()
                self.port, self.proc = port, p
                dbg("port open %d" % port)
                return True
            except Exception:
                time.sleep(0.35)
        dbg("launch failed profile=%s rc=%s" % (prof, p.poll()))
        stop_browser(p)
        return False

    def start(self):
        if self.cdp:
            return
        exe = find_browser()
        ok = False
        for prof in profile_candidates():
            if self._try_launch(exe, prof):
                ok = True
                break
        if not ok:
            ok = self._try_launch(exe, tempfile.mkdtemp(prefix="nate-prof-"), wait=15)
        if not ok:
            raise RuntimeError("内置浏览器启动失败（Edge 无法打开调试端口）")
        try:
            self.cdp = CDP(self.port, timeout=25)
            self.target, self.sid = self.cdp.new_target(HOME + "/")
            self.cdp.wait_ready(self.sid, 15)
            time.sleep(0.6)
            if self.has_login_cookie():
                self.cdp.clear_site_data(HOME)
                self.push_to_browser()
            else:
                self.sync_from_browser(self.cdp)
        except Exception:
            self.close()
            raise

    def close(self):
        if self.cdp:
            self.cdp.close()
        stop_browser(self.proc)
        self.cdp = self.proc = self.port = self.sid = None
        self._qr_active = False

    def _eval(self, expr):
        self.start()
        return self.cdp.evaluate(self.sid, expr, True)

    # ---------------- cookies ----------------
    def has_login_cookie(self):
        return any(c.name == "MUSIC_U" and c.value and not c.is_expired() for c in self.http.cookies)

    def sync_from_browser(self, browser, replace=False):
        try:
            cookies = browser.cookies()
        except Exception as e:
            dbg("read browser cookies failed: %s" % e)
            return False
        if replace:
            self.http.cookies.clear()
        for c in cookies:
            if c.get("domain", "").lstrip(".") in ("music.163.com", "163.com"):
                self.http.cookies.set(c["name"], c["value"], domain=c["domain"], path=c.get("path", "/"),
                                      secure=c.get("secure", False),
                                      expires=int(c["expires"]) if c.get("expires", -1) > 0 else None,
                                      rest={"HttpOnly": True} if c.get("httpOnly") else {})
        return True

    def push_to_browser(self):
        if not self.cdp:
            return
        for c in self.http.cookies:
            if c.domain.lstrip(".") not in ("music.163.com", "163.com") or c.is_expired():
                continue
            try:
                self.cdp.set_cookie(c.name, c.value, domain=c.domain, path=c.path or "/",
                                    secure=c.secure, http_only=c.has_nonstandard_attr("HttpOnly"),
                                    expires=c.expires)
            except Exception as e:
                dbg("set_cookie failed %s: %s" % (c.name, e))
        try:
            self.cdp.send("Page.reload", {})
            time.sleep(1.5)
        except Exception:
            pass

    def get_check_token(self):
        js = ("new Promise(function(res){ if(!window.WM||!window.WM.getToken){return res('')}"
              "var done=false; var t=setTimeout(function(){if(!done){done=true;res('')}},8000);"
              "try{window.WM.getToken('" + RISK_KEY + "',function(x){if(done)return;done=true;"
              "clearTimeout(t);res(x||'')})}catch(e){done=true;clearTimeout(t);res('')}})")
        try:
            return self._eval(js) or ""
        except Exception as e:
            dbg("getToken failed: %s" % e)
            return ""

    # ---------------- http helpers ----------------
    def _json(self, path, params=None, data=None):
        url = path if path.startswith("http") else HOME + path
        try:
            if data is None:
                r = self.http.get(url, params=params, timeout=15)
            else:
                r = self.http.post(url, params=params, data=data, timeout=15)
            return r.json()
        except Exception as e:
            dbg("http %s failed: %s" % (path, e))
            return {}

    # ---------------- login ----------------
    def _wait_for_login_qr(self, browser, sid, cancelled=None):
        end = time.monotonic() + 22
        while time.monotonic() < end:
            if cancelled and cancelled():
                return None
            png = browser.evaluate(sid, webjs.LOGIN_QR_IMAGE)
            if isinstance(png, str) and png.startswith("data:image/png;base64,"):
                return base64.b64decode(png.split(",", 1)[1], validate=True)
            browser.evaluate(sid, webjs.OPEN_LOGIN)
            time.sleep(0.6)
        return None

    def new_qr(self):
        self.start()
        self.sync_from_browser(self.cdp)
        if self.has_login_cookie():
            dbg("already logged in, clearing cookies before new qr")
            self.logout()
        elif self._qr_active:
            self.cdp.send("Page.navigate", {"url": HOME + "/"})
        self._last_code = None
        self._qr_active = True
        png = self._wait_for_login_qr(self.cdp, self.sid)
        if not png:
            raise RuntimeError("网易云网页登录页未生成二维码，可用官网窗口扫码")
        return png

    def poll(self):
        if not self._qr_active:
            return 800
        if self.sync_from_browser(self.cdp, replace=True) and self.has_login_cookie():
            code = 803
            self._qr_active = False
        else:
            code = self.cdp.evaluate(self.sid, webjs.LOGIN_QR_STATUS)
        if self._last_code != code:
            dbg("official QR status=%s" % code)
        self._last_code = code
        return code

    def account(self, retries=3):
        data = {}
        acc = {}
        for i in range(max(1, retries)):
            data = self._json("/api/nuser/account/get")
            acc = data.get("account") or {}
            if acc.get("id"):
                dbg("account verified")
                break
            if i + 1 < retries:
                time.sleep(0.8)
        if not acc.get("id"):
            dbg("account raw: %s" % json.dumps(data, ensure_ascii=False)[:300])
        prof = data.get("profile") or {}
        return {"uid": acc.get("id") or 0, "nickname": prof.get("nickname") or "",
                "avatar": prof.get("avatarUrl") or ""}

    def playlists(self, uid, with_cover=True, max_cover=40):
        data = self._json("/api/user/playlist", params={"uid": uid, "limit": 1000, "offset": 0})
        items = []
        for p in data.get("playlist") or []:
            if not p.get("id"):
                continue
            items.append({"id": p["id"], "name": p.get("name") or "", "count": p.get("trackCount") or 0,
                          "cover": p.get("coverImgUrl") or "",
                          "mine": bool((p.get("creator") or {}).get("userId") == uid)})
        if with_cover:
            for it in items[:max_cover]:
                it["cover_bytes"] = self._cover_bytes(it.get("cover"), 80)
        return items

    def playlist_detail(self, plid):
        data = self._json("/api/v6/playlist/detail", params={"id": plid, "timestamp": int(time.time() * 1000)})
        p = data.get("playlist") or {}
        if not p.get("id"):
            raise RuntimeError("没找到这个歌单（ID 是否正确？）")
        return {"id": p["id"], "name": p.get("name") or "", "count": p.get("trackCount") or 0,
                "creator": (p.get("creator") or {}).get("nickname") or "",
                "cover_url": p.get("coverImgUrl") or "",
                "cover": self._cover_bytes(p.get("coverImgUrl"), 120)}

    def _cover_bytes(self, url, px):
        if not url:
            return None
        small = url.replace("http://", "https://") + ("&" if "?" in url else "?") + "param=%dy%d" % (px, px)
        try:
            r = self.http.get(small, timeout=10)
            if r.status_code != 200:
                return None
            data = r.content
            if len(data) > 120 * 1024:
                from PIL import Image
                im = Image.open(io.BytesIO(data)).convert("RGB")
                im.thumbnail((px, px))
                buf = io.BytesIO()
                im.save(buf, format="JPEG", quality=82)
                data = buf.getvalue()
            return data
        except Exception as e:
            dbg("cover fetch failed: %s" % e)
            return None

    def send_captcha(self, phone):
        data = self._json("/api/sms/captcha/sent", params={"phone": phone, "ctcode": 86})
        return {"ok": data.get("code") == 200, "code": data.get("code"),
                "message": data.get("message") or data.get("msg") or ""}

    def login_phone(self, phone, code):
        form = {"phone": phone, "captcha": code, "countrycode": 86, "rememberLogin": "true"}
        data = self._json("/api/login/cellphone", data=form)
        if data.get("code") != 200:
            raise RuntimeError(data.get("message") or data.get("msg") or ("登录失败 code=%s" % data.get("code")))
        acc = self.account(retries=3)
        if not acc.get("uid"):
            raise RuntimeError("登录接口返回成功，但取账号失败")
        self.push_to_browser()
        return acc

    def logout(self):
        try:
            self._json("/api/logout", data={})
        finally:
            self._qr_active = False
            self._last_code = None
            self.http.cookies.clear()
            if self.cdp:
                self.cdp.clear_site_data(HOME)
                self.cdp.send("Page.navigate", {"url": HOME + "/"})
        return True

    # ---------------- upload ----------------
    def _alloc(self, kind):
        ext = "jpg"
        form = {"filename": "upload." + ext, "ext": ext, "type": "image" if kind == "avatar" else "other",
                "bucket": "yyimgs", "local": "false", "nos_product": "0",
                "return_body": json.dumps({"code": 200, "size": "$(ObjectSize)"})}
        data = self._json("/api/nos/token/alloc", data=form)
        if data.get("code") != 200:
            raise RuntimeError("取上传凭证失败（code=%s）" % data.get("code"))
        return data["result"]

    def _nos_host(self, bucket):
        try:
            r = self.http.get("https://wanproxy.127.net/lbs", params={"version": "1.0", "bucketname": bucket}, timeout=8)
            hosts = (r.json() or {}).get("upload") or []
            if hosts:
                h = hosts[0]
                return h if h.startswith("http") else "https://" + h
        except Exception:
            pass
        return "https://nosup-hz1.127.net"

    def _upload_bytes(self, raw, kind):
        alloc = self._alloc(kind)
        bucket, key, token = alloc["bucket"], alloc["objectKey"], alloc["token"]
        doc_id = alloc.get("docId") or str(key).split("/")[-1]
        host = self._nos_host(bucket)
        url = host + "/" + bucket + "/" + key + "?offset=0&complete=true&version=1.0"
        r = self.http.post(url, data=raw, headers={"x-nos-token": token, "Content-Type": "image/webp"}, timeout=60)
        if r.status_code != 200:
            raise RuntimeError("NOS 上传失败（HTTP %s）" % r.status_code)
        return doc_id

    def upload(self, path, kind, playlist_id=""):
        logs = []
        with open(path, "rb") as f:
            raw = f.read()
        logs.append("图片 %.1f KB" % (len(raw) / 1024.0))
        if len(raw) > 5 * 1024 * 1024:
            return {"ok": False, "logs": logs + ["超过 5MB 硬限制"]}
        try:
            doc_id = self._upload_bytes(raw, kind)
            logs.append("NOS 直传成功 docId=%s" % doc_id)
        except Exception as e:
            return {"ok": False, "logs": logs + [str(e)]}
        token = self.get_check_token()
        logs.append("checkToken " + ("已获取(%d)" % len(token) if token else "未获取（将不带风控令牌尝试）"))
        if kind == "avatar":
            form = {"imgid": doc_id}
            if token:
                form["checkToken"] = token
            data = self._json("/api/user/avatar/upload/v1", data=form)
            logs.append("设头像返回 code=%s %s" % (data.get("code"), data.get("message") or ""))
            if data.get("code") != 200:
                return {"ok": False, "logs": logs}
            url = data.get("url") or (self.account().get("avatar") or "")
        else:
            csrf = (self.http.cookies.get("__csrf") or "")
            attempts = []
            base = {"id": playlist_id, "coverImgId": doc_id}
            if token:
                attempts.append(("coverImgId+checkToken", dict(base, checkToken=token)))
            if csrf:
                attempts.append(("coverImgId+csrf", dict(base, csrf_token=csrf)))
            attempts.append(("coverImgId", dict(base)))
            if token:
                attempts.append(("imgId+checkToken", {"id": playlist_id, "imgId": doc_id, "checkToken": token}))
            data = {}
            for name, form in attempts:
                data = self._json("/api/playlist/cover/update", data=form)
                logs.append("尝试 %s → code=%s" % (name, data.get("code")))
                if data.get("code") == 200:
                    break
            if data.get("code") != 200:
                return {"ok": False, "logs": logs}
            det = self._json("/api/v6/playlist/detail", params={"id": playlist_id, "timestamp": int(time.time() * 1000)})
            url = ((det.get("playlist") or {}).get("coverImgUrl") or "")
        if not url:
            return {"ok": False, "logs": logs + ["接口成功但读不到图片地址"]}
        try:
            r = self.http.get(url.replace("http://", "https://"), params={"t": int(time.time())}, timeout=15)
            frames = count_frames(r.content)
            logs.append("回读 动画帧数=%s 体积=%s" % (frames, len(r.content)))
        except Exception as e:
            logs.append("回读失败：%s" % e)
            frames = 0
        return {"ok": frames > 1, "frames": frames, "logs": logs}


def decode_frames(path, max_side=220, limit=90):
    """Decode an animated GIF/WebP into (png_bytes, delay_ms) pairs for preview."""
    from PIL import Image, ImageSequence
    out = []
    im = Image.open(path)
    for f in ImageSequence.Iterator(im):
        try:
            delay = int(f.info.get("duration") or 100)
        except Exception:
            delay = 100
        fr = f.convert("RGBA")
        fr.thumbnail((max_side, max_side), Image.LANCZOS)
        buf = io.BytesIO()
        fr.save(buf, "PNG")
        out.append((buf.getvalue(), max(20, delay)))
        if len(out) >= limit:
            break
    return out


def convert_gif(src, size=240, quality=78, square=True, max_bytes=5 * 1024 * 1024):
    from PIL import Image, ImageSequence

    im = Image.open(src)
    frames = []
    delays = []
    for frame in ImageSequence.Iterator(im):
        delays.append(frame.info.get("duration", 100))
        frames.append(frame.convert("RGBA"))
    if not frames:
        raise RuntimeError("读不到帧")

    if size and square:
        side = max(frames[0].size)
        out = []
        for f in frames:
            canvas = Image.new("RGBA", (side, side), (0, 0, 0, 0))
            canvas.paste(f, ((side - f.size[0]) // 2, (side - f.size[1]) // 2))
            out.append(canvas.resize((size, size), Image.LANCZOS))
        frames = out
    elif size:
        w, h = frames[0].size
        scale = size / float(max(w, h))
        frames = [f.resize((max(1, int(w * scale)), max(1, int(h * scale))), Image.LANCZOS) for f in frames]

    delays = [max(20, int(d or 100)) for d in delays]
    q = quality
    data = None
    for _ in range(6):
        buf = io.BytesIO()
        frames[0].save(buf, format="WEBP", save_all=True, append_images=frames[1:],
                       duration=delays, loop=0, quality=q, method=4)
        data = buf.getvalue()
        if len(data) <= max_bytes:
            break
        q = max(25, q - 12)
    stem = os.path.splitext(os.path.basename(src))[0] or "animated"
    out_path = os.path.join(work_dir(), "%s-%dx%d.webp" % (stem, frames[0].size[0], frames[0].size[1]))
    with open(out_path, "wb") as f:
        f.write(data)
    return {"path": out_path, "bytes": len(data), "frames": len(frames),
            "width": frames[0].size[0], "height": frames[0].size[1],
            "quality": q, "too_big": len(data) > max_bytes}
