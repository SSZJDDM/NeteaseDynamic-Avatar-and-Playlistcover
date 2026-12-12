package com.sszjddm.navatar;

import android.util.Base64;
import android.webkit.JavascriptInterface;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.util.Locale;

public class Bridge {

    private final MainActivity activity;
    private final ByteArrayOutputStream payload = new ByteArrayOutputStream();
    volatile MainActivity.JsCallback awaitValue;

    Bridge(MainActivity activity) {
        this.activity = activity;
    }

    @JavascriptInterface
    public void invoke(final String id, final String command, final String arguments) {
        activity.worker.execute(() -> {
            String result;
            boolean ok = true;
            try {
                result = handle(command, arguments == null ? new JSONObject() : new JSONObject(arguments)).toString();
            } catch (Throwable error) {
                ok = false;
                String message = error.getMessage();
                result = JSONObject.quote(message == null || message.isEmpty() ? error.toString() : message);
            }
            final boolean success = ok;
            final String text = result;
            activity.postToUi(() -> activity.ui.evaluateJavascript(
                    "__bridgeResolve(" + JSONObject.quote(id) + "," + success + "," + text + ")", null));
        });
    }

    @JavascriptInterface
    public void awaitResult(String value) {
        MainActivity.JsCallback callback = awaitValue;
        if (callback != null) callback.onResult(value == null ? "" : value);
    }

    @JavascriptInterface
    public synchronized void beginPayload() {
        payload.reset();
    }

    @JavascriptInterface
    public synchronized void pushPayload(String chunk) {
        byte[] bytes = Base64.decode(chunk, Base64.DEFAULT);
        payload.write(bytes, 0, bytes.length);
    }

    @JavascriptInterface
    public synchronized int payloadSize() {
        return payload.size();
    }

    private synchronized byte[] takePayload() {
        byte[] bytes = payload.toByteArray();
        payload.reset();
        return bytes;
    }

    private Object handle(String command, JSONObject args) throws Exception {
        switch (command) {
            case "start_login":
                return startLogin(args.optBoolean("visible", false));
            case "poll_login":
                return pollLogin();
            case "logout":
                activity.client.logout();
                activity.postToUi(activity::clearCookies);
                return Boolean.TRUE;
            case "playlists":
                return activity.client.playlists();
            case "playlist_detail":
                return activity.client.playlistDetail(args.optString("id", ""));
            case "upload_image": {
                byte[] data = takePayload();
                if (data.length == 0) throw new IllegalStateException("没有可上传的图片");
                String token = checkToken();
                return activity.client.upload(data, args.optString("target", "avatar"),
                        args.optString("playlistId", ""), token);
            }
            case "save_image": {
                final byte[] data = takePayload();
                if (data.length == 0) throw new IllegalStateException("没有可保存的图片");
                final java.util.concurrent.CountDownLatch latch = new java.util.concurrent.CountDownLatch(1);
                activity.postToUi(() -> activity.startSave(data, "avatar-animated.webp", latch::countDown));
                latch.await(5, java.util.concurrent.TimeUnit.MINUTES);
                return Boolean.TRUE;
            }
            case "open_project_github":
                activity.postToUi(activity::openGitHub);
                return Boolean.TRUE;
            default:
                throw new IllegalArgumentException("未知操作：" + command);
        }
    }

    private String checkToken() {
        String token = activity.awaitScript(CheckToken.JS, 9000);
        return token == null ? "" : token.trim();
    }

    private Object startLogin(boolean visible) throws Exception {
        if (visible) activity.postToUi(() -> activity.showOverlay(true));
        activity.postToUi(() -> activity.loginView.loadUrl("https://music.163.com/"));
        Thread.sleep(1200);
        String qr = null;
        for (int attempt = 0; attempt < 26; attempt++) {
            activity.evalJs(activity.loginView, OpenLogin.JS, 3000);
            Thread.sleep(600);
            String raw = activity.evalJs(activity.loginView, QrImage.JS, 4000);
            qr = MainActivity.unquote(raw);
            if (qr != null && qr.startsWith("data:image")) break;
            qr = null;
            Thread.sleep(400);
        }
        if (qr == null) {
            throw new IllegalStateException("网易云官网未返回二维码，请点“在官网窗口登录”手动登录");
        }
        return JSONObject.quote(qr);
    }

    private Object pollLogin() throws Exception {
        int code = 801;
        String raw = activity.evalJs(activity.loginView, QrStatus.JS, 3000);
        String plain = MainActivity.unquote(raw);
        if (plain != null) {
            try {
                code = Integer.parseInt(plain.trim());
            } catch (NumberFormatException ignored) {
                code = 801;
            }
        }
        JSONObject result = new JSONObject();
        JSONObject account = activity.client.account();
        if (account != null) {
            code = 803;
            result.put("account", account);
        } else {
            result.put("account", JSONObject.NULL);
            if (code == 801 && activity.client.loggedIn()) code = 806;
        }
        result.put("code", code);
        return result;
    }

    static final class CheckToken {
        static final String JS = "window.WM && typeof window.WM.getToken === 'function'"
                + " ? new Promise(resolve => { const timer = setTimeout(() => resolve(''), 7000);"
                + " try { window.WM.getToken('bd5d2f973ef74cd2a61325a412ae54d9', token => {"
                + " clearTimeout(timer); resolve(token || ''); }); } catch (e) { clearTimeout(timer); resolve(''); } })"
                + " : ''";
    }

    static final class OpenLogin {
        static final String JS = "(() => { try { const control = document.querySelector('a[data-action=\"login\"]');"
                + " if (control && control.getClientRects().length) control.click(); } catch (e) {} return 1; })()";
    }

    static final class QrImage {
        static final String JS = "(() => { try {"
                + " if (!document.body || !document.body.innerText.includes('扫码登录')) return null;"
                + " const qr = [...document.querySelectorAll('canvas')].find(canvas => {"
                + " const box = canvas.getBoundingClientRect();"
                + " return box.width >= 90 && box.width <= 300 && Math.abs(box.width - box.height) < 2; });"
                + " if (!qr || !qr.width) return null;"
                + " return qr.toDataURL('image/png'); } catch (e) { return null; } })()";
    }

    static final class QrStatus {
        static final String JS = "(() => { try {"
                + " if (!document.body) return 801;"
                + " const text = document.body.innerText || '';"
                + " if (/二维码(?:已)?(?:失效|过期)/.test(text)) return 800;"
                + " if (/扫码进行二次验证|原设备扫码验证|设备扫码验证/.test(text)) return 804;"
                + " if (/请在手机上确认|扫描成功|扫码成功/.test(text)) return 802;"
                + " if (/数据加载失败/.test(text)) return 805;"
                + " return 801; } catch (e) { return 801; } })()";
    }

    static String fmt(String pattern, Object... values) {
        return String.format(Locale.US, pattern, values);
    }
}
