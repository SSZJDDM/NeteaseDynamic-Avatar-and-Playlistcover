package com.sszjddm.navatar;

import android.webkit.CookieManager;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.net.URLEncoder;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;

/** All Netease Cloud Music HTTP calls. Cookies live in the WebView cookie store and are mirrored here. */
public class NeteaseClient {

    static final String UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
            + " (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36";
    static final String BASE = "https://music.163.com";
    static final String RISK_KEY = "bd5d2f973ef74cd2a61325a412ae54d9";
    static final int MAX_UPLOAD = 5 * 1024 * 1024;

    private final MainActivity activity;

    NeteaseClient(MainActivity activity) {
        this.activity = activity;
    }

    // ---------------------------------------------------------------- cookies

    private static String cookieHeader(String url) {
        String value = CookieManager.getInstance().getCookie(url);
        return value == null ? "" : value;
    }

    private static void storeCookies(String url, HttpURLConnection connection) {
        Map<String, List<String>> headers = connection.getHeaderFields();
        if (headers == null) return;
        CookieManager manager = CookieManager.getInstance();
        boolean changed = false;
        for (Map.Entry<String, List<String>> entry : headers.entrySet()) {
            if (entry.getKey() == null || !entry.getKey().equalsIgnoreCase("Set-Cookie")) continue;
            List<String> values = entry.getValue();
            if (values == null) continue;
            for (String cookie : values) {
                manager.setCookie(url, cookie);
                changed = true;
            }
        }
        if (changed) manager.flush();
    }

    // ---------------------------------------------------------------- http core

    private static final class Response {
        int status;
        String text;
    }

    private Response request(String method, String url, byte[] payload, String contentType,
                             Map<String, String> extraHeaders) throws Exception {
        HttpURLConnection connection = (HttpURLConnection) new URL(url).openConnection();
        connection.setRequestMethod(method);
        connection.setConnectTimeout(20000);
        connection.setReadTimeout(45000);
        connection.setInstanceFollowRedirects(true);
        connection.setRequestProperty("User-Agent", UA);
        connection.setRequestProperty("Accept", "application/json, text/plain, */*");
        connection.setRequestProperty("Accept-Encoding", "identity");
        connection.setRequestProperty("Referer", BASE + "/");
        String cookies = cookieHeader(url);
        if (!cookies.isEmpty()) connection.setRequestProperty("Cookie", cookies);
        if (extraHeaders != null) {
            for (Map.Entry<String, String> entry : extraHeaders.entrySet()) {
                connection.setRequestProperty(entry.getKey(), entry.getValue());
            }
        }
        if (payload != null) {
            connection.setDoOutput(true);
            connection.setRequestProperty("Content-Type",
                    contentType == null ? "application/x-www-form-urlencoded" : contentType);
            connection.setFixedLengthStreamingMode(payload.length);
            try (OutputStream stream = connection.getOutputStream()) {
                stream.write(payload);
            }
        }
        Response response = new Response();
        try {
            response.status = connection.getResponseCode();
        } catch (Exception error) {
            connection.disconnect();
            throw error;
        }
        storeCookies(url, connection);
        InputStream stream;
        try {
            stream = response.status >= 400 ? connection.getErrorStream() : connection.getInputStream();
        } catch (Exception error) {
            stream = null;
        }
        response.text = stream == null ? "" : readText(stream);
        connection.disconnect();
        return response;
    }

    private static String readText(InputStream stream) throws Exception {
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        byte[] buffer = new byte[8192];
        int size;
        while ((size = stream.read(buffer)) > 0) {
            out.write(buffer, 0, size);
            if (out.size() > 8 * 1024 * 1024) break;
        }
        stream.close();
        return out.toString("UTF-8");
    }

    static byte[] form(Map<String, String> fields) throws Exception {
        StringBuilder builder = new StringBuilder();
        for (Map.Entry<String, String> entry : fields.entrySet()) {
            if (builder.length() > 0) builder.append('&');
            builder.append(URLEncoder.encode(entry.getKey(), "UTF-8"));
            builder.append('=');
            builder.append(URLEncoder.encode(entry.getValue(), "UTF-8"));
        }
        return builder.toString().getBytes("UTF-8");
    }

    private JSONObject getJson(String path) throws Exception {
        Response response = request("GET", BASE + path, null, null, null);
        JSONObject json = parse(response.text);
        if (json == null && response.status != 200) {
            throw new IllegalStateException("请求失败（HTTP " + response.status + "）");
        }
        return json;
    }

    private JSONObject postJson(String path, Map<String, String> fields) throws Exception {
        Response response = request("POST", BASE + path, form(fields), null, null);
        JSONObject json = parse(response.text);
        return json == null ? new JSONObject() : json;
    }

    private static JSONObject parse(String text) {
        if (text == null || text.trim().isEmpty()) return null;
        try {
            return new JSONObject(text.trim());
        } catch (Exception error) {
            return null;
        }
    }

    // ---------------------------------------------------------------- login

    boolean loggedIn() {
        try {
            return account() != null;
        } catch (Exception error) {
            return false;
        }
    }

    JSONObject account() throws Exception {
        JSONObject json = getJson("/api/nuser/account/get");
        if (json == null) return null;
        JSONObject profile = json.optJSONObject("profile");
        if (profile == null) profile = json.optJSONObject("account");
        if (profile == null) return null;
        long uid = profile.optLong("userId", 0);
        String nickname = profile.optString("nickname", "");
        if (uid == 0 || nickname.isEmpty()) return null;
        JSONObject result = new JSONObject();
        result.put("uid", String.valueOf(uid));
        result.put("nickname", nickname);
        result.put("avatar", profile.optString("avatarUrl", ""));
        return result;
    }

    void logout() {
        try {
            request("GET", BASE + "/api/logout", null, null, null);
        } catch (Exception ignored) {
            // best effort
        }
    }

    // ---------------------------------------------------------------- playlists

    JSONArray playlists() throws Exception {
        JSONObject account = account();
        if (account == null) throw new IllegalStateException("还没有登录，先扫码");
        String uid = account.getString("uid");
        JSONObject json = getJson("/api/user/playlist?uid=" + uid + "&limit=1000&offset=0");
        JSONArray result = new JSONArray();
        JSONArray source = json == null ? null : json.optJSONArray("playlist");
        if (source == null) return result;
        for (int index = 0; index < source.length(); index++) {
            JSONObject item = source.optJSONObject(index);
            if (item == null) continue;
            JSONObject creator = item.optJSONObject("creator");
            String creatorId = creator == null ? "" : creator.optString("userId", "");
            if (!creatorId.isEmpty() && !creatorId.equals(uid)) continue;
            JSONObject entry = new JSONObject();
            entry.put("id", String.valueOf(item.optLong("id", 0)));
            entry.put("name", item.optString("name", ""));
            entry.put("count", item.optInt("trackCount", 0));
            entry.put("cover", item.optString("coverImgUrl", ""));
            result.put(entry);
        }
        return result;
    }

    JSONObject playlistDetail(String id) throws Exception {
        if (!id.matches("[0-9]{1,20}")) throw new IllegalStateException("请先选择有效的歌单");
        JSONObject json = getJson("/api/v6/playlist/detail?id=" + id);
        JSONObject playlist = json == null ? null : json.optJSONObject("playlist");
        if (playlist == null) throw new IllegalStateException("没有读取到歌单信息");
        JSONObject result = new JSONObject();
        result.put("id", String.valueOf(playlist.optLong("id", 0)));
        result.put("name", playlist.optString("name", ""));
        result.put("count", playlist.optInt("trackCount", 0));
        result.put("cover", playlist.optString("coverImgUrl", ""));
        JSONObject creator = playlist.optJSONObject("creator");
        result.put("creator", creator == null ? "" : creator.optString("nickname", ""));
        return result;
    }

    // ---------------------------------------------------------------- upload

    JSONObject upload(byte[] raw, String target, String playlistId, String checkToken) throws Exception {
        JSONArray logs = new JSONArray();
        boolean avatar = !"playlist".equals(target);
        if (!avatar && !playlistId.matches("[0-9]{1,20}")) {
            throw new IllegalStateException("请先选择有效的歌单");
        }
        int frames = countWebpFrames(raw);
        if (raw.length > MAX_UPLOAD || frames < 2) {
            throw new IllegalStateException("请选择不超过 5 MB 的动画 WebP（当前 " + frames + " 帧）");
        }
        logs.put("动画 WebP 校验通过：" + frames + " 帧，" + kb(raw.length) + " KB");

        Map<String, String> allocFields = new LinkedHashMap<>();
        allocFields.put("filename", "upload.jpg");
        allocFields.put("ext", "jpg");
        allocFields.put("type", avatar ? "image" : "other");
        allocFields.put("bucket", "yyimgs");
        allocFields.put("local", "false");
        allocFields.put("nos_product", "0");
        allocFields.put("return_body", "{\"code\":200,\"size\":\"$(ObjectSize)\"}");
        JSONObject alloc = postJson("/api/nos/token/alloc", allocFields);
        JSONObject token = alloc == null ? null : alloc.optJSONObject("result");
        if (token == null) throw new IllegalStateException("没有申请到上传凭证");
        String bucket = token.optString("bucket", "");
        String objectKey = token.optString("objectKey", "");
        String nosToken = token.optString("token", "");
        String docId = token.optString("docId", "");
        if (objectKey.isEmpty()) throw new IllegalStateException("上传凭证缺少 objectKey");
        if (docId.isEmpty()) {
            int slash = objectKey.lastIndexOf('/');
            docId = slash >= 0 ? objectKey.substring(slash + 1) : objectKey;
        }
        logs.put("已申请上传凭证 docId=" + docId);

        String host = uploadHost(bucket);
        String uploadUrl = "https://" + host + "/" + bucket + "/" + objectKey
                + "?offset=0&complete=true&version=1.0";
        logs.put("上传节点 " + host);
        Map<String, String> headers = new LinkedHashMap<>();
        headers.put("x-nos-token", nosToken);
        Response stored = request("POST", uploadUrl, raw, "image/webp", headers);
        if (stored.status < 200 || stored.status >= 300) {
            throw new IllegalStateException("上传到网易对象存储失败（HTTP " + stored.status + "）");
        }
        logs.put("原始字节已传到网易对象存储");

        String remote;
        if (avatar) {
            Map<String, String> fields = new LinkedHashMap<>();
            fields.put("imgid", docId);
            if (checkToken != null && !checkToken.isEmpty()) fields.put("checkToken", checkToken);
            JSONObject json = postJson("/api/user/avatar/upload/v1", fields);
            if (json == null || json.optInt("code", 0) != 200) {
                throw new IllegalStateException("头像更新失败");
            }
            remote = json.optString("url", "");
            if (remote.isEmpty()) {
                JSONObject account = account();
                remote = account == null ? "" : account.optString("avatar", "");
            }
            logs.put("网易云已接收头像");
        } else {
            boolean accepted = false;
            String[] keys = {"coverImgId", "coverImgId", "coverImgId", "imgId"};
            for (int index = 0; index < 4 && !accepted; index++) {
                Map<String, String> fields = new LinkedHashMap<>();
                fields.put("id", playlistId);
                fields.put(keys[index], docId);
                if (index == 0 && checkToken != null && !checkToken.isEmpty()) fields.put("checkToken", checkToken);
                if (index == 1) fields.put("csrf_token", privacyCsrf());
                if (index == 3 && checkToken != null && !checkToken.isEmpty()) fields.put("checkToken", checkToken);
                JSONObject json = postJson("/api/playlist/cover/update", fields);
                int code = json == null ? 0 : json.optInt("code", 0);
                if (code == 200) {
                    accepted = true;
                } else if (index == 3) {
                    logs.put("封面接口返回 code=" + code);
                }
            }
            if (!accepted) throw new IllegalStateException("歌单封面更新失败");
            JSONObject detail = playlistDetail(playlistId);
            remote = detail.optString("cover", "");
            logs.put("网易云已接收歌单封面");
        }

        if (remote == null || remote.isEmpty()) throw new IllegalStateException("上传成功但没有回读到封面地址");
        int got = countWebpFrames(download(remote));
        if (got <= 1) throw new IllegalStateException("回读校验失败：服务端存成了静态图（" + got + " 帧）");
        logs.put("回读校验通过：" + got + " 帧");

        JSONObject result = new JSONObject();
        result.put("ok", true);
        result.put("frames", got);
        result.put("logs", logs);
        return result;
    }

    private String privacyCsrf() {
        String cookies = cookieHeader(BASE + "/");
        for (String part : cookies.split(";")) {
            String trimmed = part.trim();
            if (trimmed.startsWith("__csrf=")) return trimmed.substring("__csrf=".length());
        }
        return "";
    }

    private static String kb(int bytes) {
        return String.format(Locale.US, "%.1f", bytes / 1024.0);
    }

    /** The uploader host is resolved through the NOS lbs gateway. */
    private String uploadHost(String bucket) {
        try {
            Response response = request("GET",
                    "https://wanproxy.127.net/lbs?version=1.0&bucketname=" + URLEncoder.encode(bucket, "UTF-8"),
                    null, null, null);
            JSONObject json = parse(response.text);
            JSONArray uploads = json == null ? null : json.optJSONArray("upload");
            if (uploads != null && uploads.length() > 0) {
                String host = bareHost(uploads.optString(0, ""));
                if (!host.isEmpty() && trustedHost(host)) return host;
            }
        } catch (Exception ignored) {
            // fall through to the default host
        }
        return "nosup-hz1.127.net";
    }

    /** lbs may answer with a full URL such as http://nosup-hz1.127.net: keep only the host. */
    private static String bareHost(String value) {
        if (value == null) return "";
        String host = value.trim();
        if (host.startsWith("https://")) host = host.substring(8);
        else if (host.startsWith("http://")) host = host.substring(7);
        int slash = host.indexOf('/');
        if (slash >= 0) host = host.substring(0, slash);
        int colon = host.indexOf(':');
        if (colon >= 0) host = host.substring(0, colon);
        return host;
    }

    private static boolean trustedHost(String host) {
        String value = host.toLowerCase(Locale.US);
        return value.endsWith("127.net") || value.endsWith("126.net") || value.endsWith("163.com")
                || value.endsWith("netease.com");
    }

    private byte[] download(String url) throws Exception {
        if (url.startsWith("//")) url = "https:" + url;
        URL parsed = new URL(url);
        if (!trustedHost(parsed.getHost())) throw new IllegalStateException("封面地址不在网易域内，已跳过校验");
        String withStamp = url + (url.contains("?") ? "&" : "?") + "t=" + System.currentTimeMillis();
        HttpURLConnection connection = (HttpURLConnection) new URL(withStamp).openConnection();
        connection.setConnectTimeout(20000);
        connection.setReadTimeout(45000);
        connection.setRequestProperty("User-Agent", UA);
        connection.setRequestProperty("Accept", "image/webp,image/*,*/*");
        InputStream stream = connection.getInputStream();
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        byte[] buffer = new byte[8192];
        int size;
        while ((size = stream.read(buffer)) > 0) {
            out.write(buffer, 0, size);
            if (out.size() > 12 * 1024 * 1024) break;
        }
        stream.close();
        connection.disconnect();
        return out.toByteArray();
    }

    /**
     * Counts animation frames in a WebP file: walks RIFF chunks and counts ANMF records, so a static
     * image (a single VP8/VP8L chunk) reports 0 and a server-compressed still frame reports 1.
     */
    static int countWebpFrames(byte[] raw) {
        if (raw == null || raw.length < 16) return 0;
        if (raw[0] != 'R' || raw[1] != 'I' || raw[2] != 'F' || raw[3] != 'F') return 0;
        if (raw[8] != 'W' || raw[9] != 'E' || raw[10] != 'B' || raw[11] != 'P') return 0;
        int offset = 12;
        int frames = 0;
        while (offset + 8 <= raw.length) {
            int size = (raw[offset + 4] & 0xFF) | ((raw[offset + 5] & 0xFF) << 8)
                    | ((raw[offset + 6] & 0xFF) << 16) | ((raw[offset + 7] & 0xFF) << 24);
            if (raw[offset] == 'A' && raw[offset + 1] == 'N' && raw[offset + 2] == 'M' && raw[offset + 3] == 'F') {
                frames++;
            }
            if (size < 0) break;
            offset += 8 + size + (size % 2);
        }
        return frames;
    }
}
