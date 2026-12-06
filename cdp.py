"""Minimal Chrome DevTools Protocol client: browser socket for target management,
page socket for commands (no flattened sessions)."""
import json
import os
import tempfile
import time
import urllib.request

import websocket


def dbg(msg):
    try:
        p = os.path.join(tempfile.gettempdir(), "nate-debug.log")
        with open(p, "a", encoding="utf-8") as f:
            f.write(time.strftime("%H:%M:%S ") + "cdp: " + str(msg) + "\n")
    except Exception:
        pass


class CDP:
    def __init__(self, port=9333, timeout=25):
        self.port = port
        self.timeout = timeout
        self._id = 0
        self._events = []
        info = self._http("/json/version")
        dbg("version ok " + str(info.get("Browser")))
        self.browser = websocket.create_connection(
            info["webSocketDebuggerUrl"], max_size=64 * 1024 * 1024, timeout=timeout,
            suppress_origin=True)
        self._browser = self._Endpoint(self.browser, self)
        self.page = None
        dbg("browser ws ok")
        v = self._browser.call("Browser.getVersion", {})
        dbg("ping ok " + str(v.get("product")))

    # ---------- plumbing ----------
    def _http(self, path):
        url = "http://127.0.0.1:%d%s" % (self.port, path)
        with urllib.request.urlopen(url, timeout=10) as r:
            return json.loads(r.read().decode("utf-8"))

    class _Endpoint:
        def __init__(self, ws, owner):
            self.ws = ws
            self.owner = owner

        def call(self, method, params=None, timeout=None):
            o = self.owner
            o._id += 1
            self.ws.send(json.dumps({"id": o._id, "method": method, "params": params or {}}))
            deadline = time.time() + (timeout or o.timeout)
            while time.time() < deadline:
                try:
                    raw = self.ws.recv()
                except Exception as e:
                    dbg("recv failed %s %s" % (method, e))
                    raise
                data = json.loads(raw)
                if data.get("id") == o._id:
                    if "error" in data:
                        raise RuntimeError("%s -> %s" % (method, data["error"]))
                    return data.get("result", {})
                if "method" in data:
                    o._events.append(data)
            raise TimeoutError(method)

    # ---------- targets ----------
    def new_target(self, url):
        dbg("create target " + url)
        res = self._browser.call("Target.createTarget", {"url": url, "background": False})
        tid = res["targetId"]
        dbg("target " + tid)
        ws_url = None
        for _ in range(40):
            try:
                for item in self._http("/json/list"):
                    if item.get("id") == tid and item.get("webSocketDebuggerUrl"):
                        ws_url = item["webSocketDebuggerUrl"]
                        break
            except Exception as e:
                dbg("list failed %s" % e)
            if ws_url:
                break
            time.sleep(0.25)
        if not ws_url:
            raise RuntimeError("打不开页面调试通道")
        ws = websocket.create_connection(ws_url, max_size=64 * 1024 * 1024,
                                         timeout=self.timeout, suppress_origin=True)
        self.page = self._Endpoint(ws, self)
        dbg("page ws ok")
        self.target = tid
        return tid, None

    def close_target(self, target):
        try:
            self._browser.call("Target.closeTarget", {"targetId": target}, timeout=8)
        except Exception:
            pass

    # ---------- commands ----------
    def send(self, method, params=None, session=None, timeout=None):
        ep = self.page or self._browser
        return ep.call(method, params or {}, timeout=timeout)

    def evaluate(self, session, expr, await_promise=True):
        res = self.send("Runtime.evaluate", {
            "expression": expr,
            "awaitPromise": await_promise,
            "returnByValue": True,
            "userGesture": True,
        })
        if "exceptionDetails" in res:
            detail = res["exceptionDetails"]
            raise RuntimeError(detail.get("text", "eval error"))
        return res.get("result", {}).get("value")

    def wait_ready(self, session, timeout=20.0):
        end = time.time() + timeout
        while time.time() < end:
            try:
                st = self.evaluate(session, "document.readyState", False)
                if st in ("interactive", "complete"):
                    return True
            except Exception:
                pass
            time.sleep(0.4)
        return False

    def set_cookie(self, name, value, domain, path, secure, http_only, expires=None):
        params = {
            "name": name, "value": value, "domain": domain, "path": path,
            "secure": secure, "httpOnly": http_only,
        }
        if expires is not None:
            params["expires"] = expires
        return self.send("Network.setCookie", params)

    def clear_site_data(self, origin):
        self._browser.call("Storage.clearCookies", {})
        self.send("Storage.clearDataForOrigin", {"origin": origin, "storageTypes": "all"})

    def cookies(self):
        return self._browser.call("Storage.getCookies", {}).get("cookies", [])

    def close(self):
        sockets = [self.browser]
        if self.page:
            sockets.insert(0, self.page.ws)
        for sock in sockets:
            try:
                sock.close()
            except Exception:
                pass

