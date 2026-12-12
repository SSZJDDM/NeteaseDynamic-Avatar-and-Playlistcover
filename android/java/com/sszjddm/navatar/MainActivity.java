package com.sszjddm.navatar;

import android.app.Activity;
import android.content.Intent;
import android.net.Uri;
import android.os.Bundle;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowManager;
import android.webkit.CookieManager;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.FrameLayout;
import android.widget.Toast;

import org.json.JSONObject;
import org.json.JSONTokener;

import java.io.OutputStream;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;

public class MainActivity extends Activity {

    static final int REQ_PICK = 0x51;
    static final int REQ_SAVE = 0x52;

    WebView ui;
    WebView loginView;
    FrameLayout overlay;
    NeteaseClient client;
    Bridge bridge;
    final ExecutorService worker = Executors.newSingleThreadExecutor();

    private ValueCallback<Uri[]> fileCallback;
    private byte[] saveData;
    private Runnable saveDone;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        CookieManager.getInstance().setAcceptCookie(true);

        FrameLayout root = new FrameLayout(this);
        root.setBackgroundColor(0xFFF4F3F5);

        ui = new WebView(this);
        WebSettings s = ui.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setAllowFileAccess(true);
        s.setAllowContentAccess(true);
        s.setAllowFileAccessFromFileURLs(true);
        s.setAllowUniversalAccessFromFileURLs(true);
        s.setMediaPlaybackRequiresUserGesture(false);
        s.setCacheMode(WebSettings.LOAD_DEFAULT);
        ui.setWebViewClient(new WebViewClient());
        bridge = new Bridge(this);
        ui.addJavascriptInterface(bridge, "Android");
        ui.setWebChromeClient(new WebChromeClient() {
            @Override
            public boolean onShowFileChooser(WebView view, ValueCallback<Uri[]> callback, FileChooserParams params) {
                if (fileCallback != null) fileCallback.onReceiveValue(null);
                fileCallback = callback;
                Intent intent = new Intent(Intent.ACTION_OPEN_DOCUMENT);
                intent.addCategory(Intent.CATEGORY_OPENABLE);
                intent.setType("image/*");
                intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
                try {
                    startActivityForResult(intent, REQ_PICK);
                } catch (Exception error) {
                    fileCallback = null;
                    return false;
                }
                return true;
            }
        });
        root.addView(ui, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));

        overlay = new FrameLayout(this);
        overlay.setBackgroundColor(0xFFF4F3F5);
        overlay.setVisibility(View.INVISIBLE);
        loginView = new WebView(this);
        WebSettings ls = loginView.getSettings();
        ls.setJavaScriptEnabled(true);
        ls.setDomStorageEnabled(true);
        ls.setUserAgentString(NeteaseClient.UA);
        ls.setMediaPlaybackRequiresUserGesture(false);
        ls.setMixedContentMode(WebSettings.MIXED_CONTENT_ALWAYS_ALLOW);
        CookieManager.getInstance().setAcceptThirdPartyCookies(loginView, true);
        loginView.addJavascriptInterface(bridge, "Android");
        loginView.setWebViewClient(new WebViewClient());
        overlay.addView(loginView, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));

        Button close = new Button(this);
        close.setText("返回");
        FrameLayout.LayoutParams lp = new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT,
                android.view.Gravity.TOP | android.view.Gravity.END);
        lp.setMargins(0, 16, 16, 0);
        overlay.addView(close, lp);
        close.setOnClickListener(v -> showOverlay(false));

        root.addView(overlay, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));

        client = new NeteaseClient(this);
        setContentView(root);

        getWindow().setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE);
        ui.loadUrl("file:///android_asset/ui/index.html");
    }

    void showOverlay(boolean visible) {
        if (overlay.getVisibility() == (visible ? View.VISIBLE : View.INVISIBLE)) return;
        if (visible) {
            loginView.loadUrl("about:blank");
            overlay.setVisibility(View.VISIBLE);
            overlay.setAlpha(0f);
            overlay.animate().alpha(1f).setDuration(180).start();
        } else {
            overlay.setVisibility(View.INVISIBLE);
        }
    }

    boolean overlayShown() {
        return overlay.getVisibility() == View.VISIBLE;
    }

    /** Evaluate JavaScript in a WebView and return the raw JSON-ish result. Safe from worker threads. */
    String evalJs(WebView view, String js, long timeoutMs) {
        final CountDownLatch latch = new CountDownLatch(1);
        final String[] result = new String[1];
        runOnUiThread(() -> {
            try {
                view.evaluateJavascript(js, value -> {
                    result[0] = value;
                    latch.countDown();
                });
            } catch (Exception error) {
                result[0] = null;
                latch.countDown();
            }
        });
        try {
            latch.await(timeoutMs, TimeUnit.MILLISECONDS);
        } catch (InterruptedException ignored) {
            Thread.currentThread().interrupt();
        }
        return result[0];
    }

    interface JsCallback {
        void onResult(String value);
    }

    /** Await a promise-returning script through the {@code __androidEval} bridge callback. */
    String awaitScript(String js, long timeoutMs) {
        final CountDownLatch latch = new CountDownLatch(1);
        final String[] result = new String[1];
        bridge.awaitValue = value -> {
            result[0] = value;
            latch.countDown();
        };
        runOnUiThread(() -> {
            try {
                loginView.evaluateJavascript(
                        "(function(){"
                                + "window.__androidEval = function (v) { try { Android.awaitResult(v == null ? '' : String(v)); } catch (e) {} };"
                                + "var finish = function (v) { try { window.__androidEval(v); } catch (e) {} };"
                                + "try { Promise.resolve(" + js + ").then(finish, function () { finish(''); }); }"
                                + "catch (e) { finish(''); }"
                                + "})()",
                        null);
            } catch (Exception error) {
                bridge.awaitValue = null;
                latch.countDown();
            }
        });
        try {
            latch.await(timeoutMs, TimeUnit.MILLISECONDS);
        } catch (InterruptedException ignored) {
            Thread.currentThread().interrupt();
        }
        bridge.awaitValue = null;
        return result[0];
    }

    static String unquote(String raw) {
        if (raw == null) return null;
        try {
            Object value = new JSONTokener(raw).nextValue();
            if (value == null || value == JSONObject.NULL) return null;
            if (value instanceof String) return (String) value;
            return String.valueOf(value);
        } catch (Exception error) {
            return null;
        }
    }

    void postToUi(Runnable action) {
        runOnUiThread(action);
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        if (requestCode == REQ_PICK) {
            Uri[] result = null;
            if (resultCode == RESULT_OK && data != null && data.getData() != null) {
                result = new Uri[]{data.getData()};
            }
            if (fileCallback != null) {
                fileCallback.onReceiveValue(result);
                fileCallback = null;
            }
            return;
        }
        if (requestCode == REQ_SAVE) {
            boolean ok = false;
            if (resultCode == RESULT_OK && data != null && data.getData() != null && saveData != null) {
                try (OutputStream stream = getContentResolver().openOutputStream(data.getData())) {
                    stream.write(saveData);
                    ok = true;
                } catch (Exception error) {
                    ok = false;
                }
            }
            if (!ok) Toast.makeText(this, "未保存", Toast.LENGTH_SHORT).show();
            Runnable done = saveDone;
            saveDone = null;
            saveData = null;
            if (done != null) done.run();
        }
    }

    void startSave(byte[] data, String name, Runnable done) {
        saveData = data;
        saveDone = done;
        Intent intent = new Intent(Intent.ACTION_CREATE_DOCUMENT);
        intent.addCategory(Intent.CATEGORY_OPENABLE);
        intent.setType("image/webp");
        intent.putExtra(Intent.EXTRA_TITLE, name);
        try {
            startActivityForResult(intent, REQ_SAVE);
        } catch (Exception error) {
            saveDone = null;
            saveData = null;
            if (done != null) done.run();
            Toast.makeText(this, "无法打开保存窗口", Toast.LENGTH_SHORT).show();
        }
    }

    void openGitHub() {
        try {
            Intent intent = new Intent(Intent.ACTION_VIEW,
                    Uri.parse("https://github.com/SSZJDDM/NeteaseDynamic-Avatar-and-Playlistcover"));
            startActivity(intent);
        } catch (Exception error) {
            Toast.makeText(this, "无法打开浏览器", Toast.LENGTH_SHORT).show();
        }
    }

    void clearCookies() {
        CookieManager manager = CookieManager.getInstance();
        manager.removeAllCookies(null);
        manager.flush();
    }

    @Override
    public void onBackPressed() {
        if (overlayShown()) {
            showOverlay(false);
            return;
        }
        super.onBackPressed();
    }

    @Override
    protected void onDestroy() {
        worker.shutdownNow();
        super.onDestroy();
    }
}
