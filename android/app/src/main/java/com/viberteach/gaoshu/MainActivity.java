package com.viberteach.gaoshu;

import android.app.Activity;
import android.net.http.SslError;
import android.os.Bundle;
import android.util.Log;
import android.webkit.SslErrorHandler;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;

import com.chaquo.python.Python;

import java.net.Socket;

public class MainActivity extends Activity {
    private static final String TAG = "GaoshuAndroid";
    private static final int PORT = 8765;

    private WebView web;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);

        web = new WebView(this);
        WebSettings settings = web.getSettings();
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(true);
        settings.setAllowFileAccess(false);
        settings.setAllowContentAccess(true);
        web.setWebViewClient(new WebViewClient() {
            @Override
            public void onReceivedSslError(WebView view, SslErrorHandler handler, SslError error) {
                handler.cancel();
            }
        });
        setContentView(web);

        Thread pythonThread = new Thread(() -> {
            try {
                Python.getInstance().getModule("mobile_main").callAttr("start_server", PORT);
            } catch (Throwable t) {
                Log.e(TAG, "Python server failed", t);
            }
        }, "gaoshu-python");
        pythonThread.start();

        Thread waitThread = new Thread(() -> {
            for (int i = 0; i < 160; i++) {
                try (Socket ignored = new Socket("127.0.0.1", PORT)) {
                    runOnUiThread(() -> web.loadUrl("http://127.0.0.1:" + PORT + "/"));
                    return;
                } catch (Exception e) {
                    try {
                        Thread.sleep(250);
                    } catch (InterruptedException interrupted) {
                        return;
                    }
                }
            }
            runOnUiThread(() -> web.loadDataWithBaseURL(
                    null,
                    "<html><body><h2>Python 后端启动失败</h2><p>请连接电脑查看 Logcat（GaoshuAndroid / python.stderr）。</p></body></html>",
                    "text/html",
                    "UTF-8",
                    null
            ));
        }, "gaoshu-wait");
        waitThread.start();
    }

    @Override
    protected void onDestroy() {
        if (web != null) {
            web.destroy();
            web = null;
        }
        super.onDestroy();
    }
}
