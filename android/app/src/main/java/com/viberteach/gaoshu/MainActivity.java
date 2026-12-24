package com.viberteach.gaoshu;

import android.Manifest;
import android.app.Activity;
import android.app.AlertDialog;
import android.content.ActivityNotFoundException;
import android.content.ClipData;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.Matrix;
import android.media.ExifInterface;
import android.net.Uri;
import android.net.http.SslError;
import android.os.Bundle;
import android.provider.MediaStore;
import android.os.Handler;
import android.os.Looper;
import android.speech.RecognitionListener;
import android.speech.RecognizerIntent;
import android.speech.SpeechRecognizer;
import android.util.Base64;
import android.util.Log;
import android.webkit.JavascriptInterface;
import android.webkit.SslErrorHandler;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Toast;

import androidx.core.content.FileProvider;

import com.chaquo.python.Python;

import org.json.JSONObject;
import org.vosk.Model;
import org.vosk.Recognizer;
import org.vosk.android.SpeechService;
import org.vosk.android.StorageService;

import java.io.BufferedReader;
import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.net.HttpURLConnection;
import java.net.Socket;
import java.net.URL;
import java.util.ArrayList;

public class MainActivity extends Activity {
    private static final String TAG = "GaoshuAndroid";
    private static final int PORT = 8765;
    private static boolean pythonServerStarted = false;
    private static final int REQ_FILE_CHOOSER = 2001;
    private static final int REQ_AUDIO_PERMISSION = 2002;
    private static final int REQ_DOC_SCANNER = 2003;
    private static final String UPDATE_MANIFEST_URL = "https://viberteach.com/static/updates/latest.json";
    private static final String UPDATE_PAGE_URL = "https://viberteach.com/intro";

    private WebView web;
    private ValueCallback<Uri[]> filePathCallback;
    private SpeechRecognizer speechRecognizer;
    private Uri pendingScanUri;
    private boolean pendingVoiceStart = false;
    private Model voskModel;
    private SpeechService voskService;
    private boolean usingVosk = false;
    private boolean voskInitStarted = false;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);

        NativeBridge.setContext(getApplicationContext());
        initVoskAsync();
        web = new WebView(this);
        WebSettings settings = web.getSettings();
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(true);
        settings.setAllowFileAccess(false);
        settings.setAllowContentAccess(true);
        settings.setMediaPlaybackRequiresUserGesture(false);
        // Local FastAPI assets change with each APK update; never let the
        // WebView reuse an older cached index.html/app.js.
        settings.setCacheMode(WebSettings.LOAD_NO_CACHE);
        web.addJavascriptInterface(new VoiceBridge(), "GaoshuNative");
        web.setWebViewClient(new WebViewClient() {
            @Override
            public void onReceivedSslError(WebView view, SslErrorHandler handler, SslError error) {
                handler.cancel();
            }

            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                return openExternalUrlIfNeeded(request.getUrl().toString());
            }

            @Override
            @SuppressWarnings("deprecation")
            public boolean shouldOverrideUrlLoading(WebView view, String url) {
                return openExternalUrlIfNeeded(url);
            }
        });
        web.setWebChromeClient(new WebChromeClient() {
            @Override
            public boolean onShowFileChooser(
                    WebView view,
                    ValueCallback<Uri[]> callback,
                    WebChromeClient.FileChooserParams params
            ) {
                if (filePathCallback != null) {
                    filePathCallback.onReceiveValue(null);
                }
                filePathCallback = callback;
                Intent intent;
                try {
                    intent = params.createIntent();
                } catch (Exception e) {
                    intent = new Intent(Intent.ACTION_GET_CONTENT);
                    intent.addCategory(Intent.CATEGORY_OPENABLE);
                    intent.setType("*/*");
                }
                try {
                    startActivityForResult(Intent.createChooser(intent, "选择文件"), REQ_FILE_CHOOSER);
                } catch (ActivityNotFoundException e) {
                    filePathCallback = null;
                    callback.onReceiveValue(null);
                    return false;
                }
                return true;
            }
        });
        setContentView(web);
        new Handler(Looper.getMainLooper()).postDelayed(this::checkForAppUpdate, 2200);

        if (!pythonServerStarted) {
            pythonServerStarted = true;
            Thread pythonThread = new Thread(() -> {
                try {
                    Python.getInstance().getModule("mobile_main").callAttr("start_server", PORT);
                } catch (Throwable t) {
                    Log.e(TAG, "Python server failed", t);
                }
            }, "gaoshu-python");
            pythonThread.start();
        }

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

    private class VoiceBridge {
        @JavascriptInterface
        public void postMessage(String json) {
            try {
                JSONObject object = new JSONObject(json);
                String type = object.optString("type");
                if ("voice-start".equals(type)) {
                    runOnUiThread(MainActivity.this::handleVoiceStart);
                } else if ("voice-stop".equals(type)) {
                    runOnUiThread(MainActivity.this::handleVoiceStop);
                }
            } catch (Exception e) {
                Log.w(TAG, "bad native voice message", e);
            }
        }

        @JavascriptInterface
        public void openFileBase64(String base64, String filename, String mime) {
            runOnUiThread(() -> openBase64File(base64, filename, mime));
        }

        @JavascriptInterface
        public void startDocumentScan() {
            runOnUiThread(MainActivity.this::launchDocumentScanner);
        }
    }

    private void openBase64File(String base64, String filename, String mime) {
        try {
            String safe = filename == null ? "" : filename.trim();
            safe = safe.replaceAll("[^\\p{L}\\p{N}._-]", "_");
            if (safe.isEmpty()) {
                safe = "download.pdf";
            }
            if (safe.length() > 120) {
                safe = safe.substring(safe.length() - 120);
            }
            String type = (mime == null || mime.trim().isEmpty()) ? "application/octet-stream" : mime.trim();
            byte[] bytes = Base64.decode(base64 == null ? "" : base64, Base64.DEFAULT);
            File dir = new File(getCacheDir(), "shared");
            if (!dir.exists() && !dir.mkdirs()) {
                throw new IllegalStateException("无法创建缓存目录");
            }
            File file = new File(dir, safe);
            try (FileOutputStream out = new FileOutputStream(file)) {
                out.write(bytes);
            }
            Uri uri = FileProvider.getUriForFile(this, getPackageName() + ".fileprovider", file);
            Intent intent = new Intent(Intent.ACTION_VIEW);
            intent.setDataAndType(uri, type);
            intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_ACTIVITY_NEW_TASK);
            startActivity(Intent.createChooser(intent, "打开文件"));
        } catch (Exception e) {
            Log.e(TAG, "open downloaded file failed", e);
            Toast.makeText(this, "没有可打开该文件的阅读器，或文件保存失败", Toast.LENGTH_LONG).show();
        }
    }

    private void launchDocumentScanner() {
        try {
            Intent intent = new Intent(MediaStore.ACTION_IMAGE_CAPTURE);
            if (intent.resolveActivity(getPackageManager()) == null) {
                dispatchScanError("没有可用的相机应用，请改用“从相册选择”");
                return;
            }
            File dir = new File(getCacheDir(), "scan");
            if (!dir.exists() && !dir.mkdirs()) {
                throw new IllegalStateException("无法创建拍照缓存目录");
            }
            File file = new File(dir, "capture-" + System.currentTimeMillis() + ".jpg");
            pendingScanUri = FileProvider.getUriForFile(this, getPackageName() + ".fileprovider", file);
            intent.putExtra(MediaStore.EXTRA_OUTPUT, pendingScanUri);
            intent.addFlags(Intent.FLAG_GRANT_WRITE_URI_PERMISSION | Intent.FLAG_GRANT_READ_URI_PERMISSION);
            startActivityForResult(intent, REQ_DOC_SCANNER);
        } catch (Throwable t) {
            Log.e(TAG, "camera launch failed", t);
            pendingScanUri = null;
            dispatchScanError("相机不可用，请改用“从相册选择”");
        }
    }

    private void handleDocumentScanResult(int resultCode, Intent data) {
        Uri uri = pendingScanUri;
        pendingScanUri = null;
        if (resultCode == RESULT_CANCELED) {
            dispatchScanError("已取消拍照");
            return;
        }
        if (resultCode != RESULT_OK || uri == null) {
            dispatchScanError("拍照失败，请重试");
            return;
        }
        dispatchScanSuccess(uri);
    }

    private void dispatchScanSuccess(Uri uri) {
        try {
            byte[] raw;
            try (InputStream input = "file".equals(uri.getScheme())
                    ? new java.io.FileInputStream(new File(uri.getPath()))
                    : getContentResolver().openInputStream(uri)) {
                if (input == null) {
                    throw new IllegalStateException("没有扫描图片输入流");
                }
                ByteArrayOutputStream buffer = new ByteArrayOutputStream();
                byte[] chunk = new byte[64 * 1024];
                int read;
                while ((read = input.read(chunk)) != -1) {
                    buffer.write(chunk, 0, read);
                }
                raw = buffer.toByteArray();
            }
            if ("file".equals(uri.getScheme())) {
                try {
                    new File(uri.getPath()).delete();
                } catch (Exception ignored) {
                    // 缓存文件清理失败不影响本次扫描。
                }
            }
            byte[] jpeg = raw;
            try {
                int orientation = ExifInterface.ORIENTATION_NORMAL;
                try {
                    ExifInterface exif = new ExifInterface(new ByteArrayInputStream(raw));
                    orientation = exif.getAttributeInt(
                            ExifInterface.TAG_ORIENTATION, ExifInterface.ORIENTATION_NORMAL);
                } catch (Exception ignored) {
                    // 没有 EXIF 时按正常方向处理。
                }
                Bitmap bitmap = BitmapFactory.decodeByteArray(raw, 0, raw.length);
                if (bitmap != null) {
                    Matrix matrix = new Matrix();
                    if (orientation == ExifInterface.ORIENTATION_ROTATE_90) {
                        matrix.postRotate(90);
                    } else if (orientation == ExifInterface.ORIENTATION_ROTATE_180) {
                        matrix.postRotate(180);
                    } else if (orientation == ExifInterface.ORIENTATION_ROTATE_270) {
                        matrix.postRotate(270);
                    } else if (orientation == ExifInterface.ORIENTATION_FLIP_HORIZONTAL) {
                        matrix.postScale(-1, 1);
                    } else if (orientation == ExifInterface.ORIENTATION_FLIP_VERTICAL) {
                        matrix.postScale(1, -1);
                    }
                    if (!matrix.isIdentity()) {
                        bitmap = Bitmap.createBitmap(
                                bitmap, 0, 0, bitmap.getWidth(), bitmap.getHeight(), matrix, true);
                    }
                    int width = bitmap.getWidth();
                    int height = bitmap.getHeight();
                    int maxSide = Math.max(width, height);
                    if (maxSide > 2600) {
                        float scale = 2600f / maxSide;
                        bitmap = Bitmap.createScaledBitmap(
                                bitmap,
                                Math.max(1, Math.round(width * scale)),
                                Math.max(1, Math.round(height * scale)),
                                true
                        );
                    }
                    ByteArrayOutputStream compressed = new ByteArrayOutputStream();
                    bitmap.compress(Bitmap.CompressFormat.JPEG, 90, compressed);
                    jpeg = compressed.toByteArray();
                    bitmap.recycle();
                }
            } catch (Throwable ignored) {
                // 二维码/异常图片无法解码时，回退到原始扫描结果。
            }
            JSONObject payload = new JSONObject();
            payload.put("ok", true);
            payload.put("mime", "image/jpeg");
            payload.put("base64", Base64.encodeToString(jpeg, Base64.NO_WRAP));
            evaluateScanResult(payload.toString());
        } catch (Exception e) {
            Log.e(TAG, "scan result encoding failed", e);
            dispatchScanError("读取扫描图片失败");
        }
    }

    private void dispatchScanError(String message) {
        try {
            JSONObject payload = new JSONObject();
            payload.put("ok", false);
            payload.put("error", message);
            evaluateScanResult(payload.toString());
        } catch (Exception e) {
            Log.w(TAG, "scan error dispatch failed", e);
        }
    }

    private void evaluateScanResult(String json) {
        if (web == null) {
            return;
        }
        if (Looper.myLooper() != Looper.getMainLooper()) {
            runOnUiThread(() -> evaluateScanResult(json));
            return;
        }
        web.evaluateJavascript(
                "window.__gaoshuScanResult && window.__gaoshuScanResult(" + JSONObject.quote(json) + ");",
                null
        );
    }

    private void checkForAppUpdate() {
        new Thread(() -> {
            HttpURLConnection conn = null;
            try {
                URL url = new URL(UPDATE_MANIFEST_URL);
                conn = (HttpURLConnection) url.openConnection();
                conn.setConnectTimeout(6000);
                conn.setReadTimeout(6000);
                conn.setRequestMethod("GET");
                conn.setUseCaches(false);
                conn.setRequestProperty("Cache-Control", "no-cache");
                int code = conn.getResponseCode();
                if (code < 200 || code >= 300) return;
                StringBuilder body = new StringBuilder();
                try (BufferedReader reader = new BufferedReader(
                        new InputStreamReader(conn.getInputStream(), "UTF-8"))) {
                    String line;
                    while ((line = reader.readLine()) != null) {
                        body.append(line).append('\n');
                    }
                }
                JSONObject root = new JSONObject(body.toString());
                JSONObject app = root.optJSONObject("app");
                if (app == null) return;
                int latestCode = app.optInt("versionCode", 0);
                if (latestCode <= BuildConfig.VERSION_CODE) {
                    runOnUiThread(() -> {
                        if (!isFinishing() && !isDestroyed()) {
                            Toast.makeText(MainActivity.this,
                                    "当前已是最新版本 " + BuildConfig.VERSION_NAME, Toast.LENGTH_SHORT).show();
                        }
                    });
                    return;
                }
                final String latestName = app.optString("versionName", String.valueOf(latestCode));
                final String apkUrl = app.optString("url", "");
                final long size = app.optLong("size", 0);
                final String changelog = app.optString("changelog", "");
                runOnUiThread(() -> {
                    if (isFinishing() || isDestroyed()) return;
                    String msg = "当前版本：" + BuildConfig.VERSION_NAME
                            + "\n最新版本：" + latestName;
                    if (size > 0) msg += "\n更新包大小：约 " + (size / 1048576) + " MB";
                    if (!changelog.isEmpty()) msg += "\n\n更新内容：\n" + changelog;
                    msg += "\n\n点击“下载更新”会打开浏览器下载 APK，下载完成后安装即可。";
                    new AlertDialog.Builder(MainActivity.this)
                            .setTitle("发现新版本")
                            .setMessage(msg)
                            .setPositiveButton("下载更新", (dialog, which) -> {
                                String target = (apkUrl == null || apkUrl.isEmpty()) ? UPDATE_PAGE_URL : apkUrl;
                                openExternalUrlIfNeeded(target);
                            })
                            .setNegativeButton("稍后", null)
                            .show();
                });
            } catch (Exception e) {
                Log.d(TAG, "update check skipped: " + e.getMessage());
            } finally {
                if (conn != null) conn.disconnect();
            }
        }, "gaoshu-update-check").start();
    }

    private boolean openExternalUrlIfNeeded(String url) {
        if (url == null || url.isEmpty()) {
            return false;
        }
        Uri uri = Uri.parse(url);
        String scheme = uri.getScheme();
        String host = uri.getHost();
        if (("http".equals(scheme) || "https".equals(scheme))
                && ("127.0.0.1".equals(host) || "localhost".equals(host))
                && uri.getPort() == PORT) {
            return false;
        }
        if ("about".equals(scheme) || "javascript".equals(scheme)) {
            return false;
        }
        try {
            startActivity(new Intent(Intent.ACTION_VIEW, uri));
        } catch (Exception e) {
            Log.w(TAG, "cannot open external url", e);
            Toast.makeText(this, "无法打开外部链接，请确认已安装浏览器", Toast.LENGTH_LONG).show();
        }
        return true;
    }

    private void initVoskAsync() {
        if (voskInitStarted) {
            return;
        }
        voskInitStarted = true;
        new Thread(() -> {
            try {
                File dir = new File(getFilesDir(), "model-cn");
                String path;
                if (new File(dir, ".ready").exists()) {
                    path = dir.getAbsolutePath();
                } else {
                    path = StorageService.sync(getApplicationContext(), "model-cn", "model-cn");
                    try (FileOutputStream marker = new FileOutputStream(new File(path, ".ready"))) {
                        marker.write(1);
                    }
                }
                Model model = new Model(path);
                runOnUiThread(() -> voskModel = model);
            } catch (Throwable t) {
                Log.w(TAG, "Vosk model init failed; will fall back to system speech", t);
            }
        }, "gaoshu-vosk-init").start();
    }

    private void handleVoiceStart() {
        if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
            pendingVoiceStart = true;
            requestPermissions(new String[]{Manifest.permission.RECORD_AUDIO}, REQ_AUDIO_PERMISSION);
            return;
        }
        startVoiceRecognition();
    }

    private void startVoiceRecognition() {
        if (voskModel != null) {
            startVoskRecognition();
        } else {
            startSystemVoiceRecognition();
        }
    }

    private void startVoskRecognition() {
        try {
            if (voskService != null) {
                voskService.shutdown();
                voskService = null;
            }
            Recognizer recognizer = new Recognizer(voskModel, 16000.0f);
            SpeechService service = new SpeechService(recognizer, 16000.0f);
            voskService = service;
            usingVosk = true;
            boolean started = service.startListening(new org.vosk.android.RecognitionListener() {
                @Override
                public void onPartialResult(String hypothesis) {
                }

                @Override
                public void onResult(String hypothesis) {
                    if (!usingVosk) {
                        return;
                    }
                    String text = voskText(hypothesis);
                    if (!text.isEmpty()) {
                        finishVosk(text);
                    }
                }

                @Override
                public void onFinalResult(String hypothesis) {
                    if (!usingVosk) {
                        return;
                    }
                    String text = voskText(hypothesis);
                    if (!text.isEmpty()) {
                        finishVosk(text);
                    } else {
                        finishVoskVoice();
                        dispatchVoiceError("没有识别出文字，请靠近麦克风再说一次");
                    }
                }

                @Override
                public void onError(Exception e) {
                    Log.w(TAG, "Vosk recognition error", e);
                    if (usingVosk) {
                        finishVoskVoice();
                        dispatchVoiceError("离线语音识别失败，请检查麦克风");
                    }
                }

                @Override
                public void onTimeout() {
                    if (usingVosk) {
                        finishVoskVoice();
                        dispatchVoiceError("没有听到声音，请再说一次");
                    }
                }
            });
            if (!started) {
                finishVoskVoice();
                startSystemVoiceRecognition();
                return;
            }
            dispatchVoice("{\"type\":\"voice-state\",\"state\":\"listening\"}");
        } catch (Throwable t) {
            Log.e(TAG, "Vosk start failed", t);
            finishVoskVoice();
            startSystemVoiceRecognition();
        }
    }

    private String voskText(String hypothesis) {
        try {
            JSONObject object = new JSONObject(hypothesis);
            return object.optString("text", "").trim();
        } catch (Exception e) {
            return "";
        }
    }

    private void finishVosk(String text) {
        finishVoskVoice();
        try {
            JSONObject payload = new JSONObject();
            payload.put("type", "voice-result");
            payload.put("text", text);
            dispatchVoice(payload.toString());
        } catch (Exception e) {
            dispatchVoiceError("语音结果处理失败");
        }
    }

    private void finishVoskVoice() {
        usingVosk = false;
        final SpeechService service = voskService;
        voskService = null;
        if (service != null) {
            runOnUiThread(() -> {
                try {
                    service.stop();
                } catch (Exception ignored) {
                }
                try {
                    service.shutdown();
                } catch (Exception ignored) {
                }
            });
        }
    }

    private void startSystemVoiceRecognition() {
        if (speechRecognizer == null) {
            if (!SpeechRecognizer.isRecognitionAvailable(this)) {
                dispatchVoiceError("本机没有可用的系统语音识别服务");
                return;
            }
            speechRecognizer = SpeechRecognizer.createSpeechRecognizer(this);
            speechRecognizer.setRecognitionListener(new RecognitionListener() {
                @Override
                public void onReadyForSpeech(Bundle params) {
                    dispatchVoice("{\"type\":\"voice-state\",\"state\":\"listening\"}");
                }

                @Override
                public void onBeginningOfSpeech() {
                }

                @Override
                public void onRmsChanged(float rmsdB) {
                }

                @Override
                public void onBufferReceived(byte[] buffer) {
                }

                @Override
                public void onEndOfSpeech() {
                }

                @Override
                public void onError(int error) {
                    dispatchVoiceError(voiceErrorMessage(error));
                }

                @Override
                public void onResults(Bundle results) {
                    ArrayList<String> matches = results.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION);
                    String text = "";
                    if (matches != null && !matches.isEmpty() && matches.get(0) != null) {
                        text = matches.get(0).trim();
                    }
                    if (text.isEmpty()) {
                        dispatchVoiceError("没有识别出文字，请靠近麦克风再说一次");
                    } else {
                        try {
                            JSONObject payload = new JSONObject();
                            payload.put("type", "voice-result");
                            payload.put("text", text);
                            dispatchVoice(payload.toString());
                        } catch (Exception e) {
                            dispatchVoiceError("语音结果处理失败");
                        }
                    }
                }

                @Override
                public void onPartialResults(Bundle partialResults) {
                }

                @Override
                public void onEvent(int eventType, Bundle params) {
                }
            });
        }
        startSystemRecognizerStart();
    }

    private void startSystemRecognizerStart() {
        if (speechRecognizer == null) {
            dispatchVoiceError("语音识别组件不可用");
            return;
        }
        Intent intent = new Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH);
        intent.putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM);
        intent.putExtra(RecognizerIntent.EXTRA_LANGUAGE, "zh-CN");
        intent.putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, false);
        intent.putExtra(RecognizerIntent.EXTRA_MAX_RESULTS, 1);
        intent.putExtra(RecognizerIntent.EXTRA_PREFER_OFFLINE, true);
        speechRecognizer.startListening(intent);
        dispatchVoice("{\"type\":\"voice-state\",\"state\":\"listening\"}");
    }

    private void handleVoiceStop() {
        if (usingVosk) {
            finishVoskVoice();
        }
        if (speechRecognizer != null) {
            speechRecognizer.stopListening();
        }
    }

    private String voiceErrorMessage(int error) {
        switch (error) {
            case SpeechRecognizer.ERROR_NO_MATCH:
            case SpeechRecognizer.ERROR_SPEECH_TIMEOUT:
                return "没有听到声音，请再说一次";
            case SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS:
                return "没有麦克风权限";
            case SpeechRecognizer.ERROR_NETWORK:
            case SpeechRecognizer.ERROR_NETWORK_TIMEOUT:
                return "系统语音识别服务暂时不可用";
            case SpeechRecognizer.ERROR_RECOGNIZER_BUSY:
                return "语音识别正在忙，请稍后再试";
            case SpeechRecognizer.ERROR_AUDIO:
                return "麦克风录音失败";
            default:
                return "语音识别失败，请检查系统语音服务或麦克风";
        }
    }

    private void dispatchVoiceError(String message) {
        try {
            JSONObject payload = new JSONObject();
            payload.put("type", "voice-error");
            payload.put("message", message);
            dispatchVoice(payload.toString());
        } catch (Exception e) {
            Log.w(TAG, "voice error payload failed", e);
        }
    }

    private void dispatchVoice(String json) {
        if (web == null) {
            return;
        }
        String quoted = JSONObject.quote(json);
        runOnUiThread(() -> {
            if (web != null) {
                web.evaluateJavascript(
                        "window.__gaoshuNativeDispatch && window.__gaoshuNativeDispatch(" + quoted + ");",
                        null
                );
            }
        });
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        if (requestCode == REQ_DOC_SCANNER) {
            handleDocumentScanResult(resultCode, data);
            return;
        }
        if (requestCode != REQ_FILE_CHOOSER) {
            return;
        }
        Uri[] results = null;
        if (resultCode == RESULT_OK && data != null) {
            ClipData clip = data.getClipData();
            if (clip != null) {
                results = new Uri[clip.getItemCount()];
                for (int i = 0; i < clip.getItemCount(); i++) {
                    results[i] = clip.getItemAt(i).getUri();
                }
            } else if (data.getData() != null) {
                results = new Uri[]{data.getData()};
            }
        }
        if (filePathCallback != null) {
            filePathCallback.onReceiveValue(results);
            filePathCallback = null;
        }
    }

    @Override
    public void onRequestPermissionsResult(int requestCode, String[] permissions, int[] grantResults) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults);
        if (requestCode != REQ_AUDIO_PERMISSION) {
            return;
        }
        boolean granted = grantResults.length > 0
                && grantResults[0] == PackageManager.PERMISSION_GRANTED;
        if (pendingVoiceStart) {
            pendingVoiceStart = false;
            if (granted) {
                startVoiceRecognition();
            } else {
                dispatchVoiceError("没有麦克风权限，请在系统设置中允许本应用使用麦克风");
            }
        }
    }

    @Override
    public void onBackPressed() {
        if (web != null && web.canGoBack()) {
            web.goBack();
        } else {
            super.onBackPressed();
        }
    }

    @Override
    protected void onDestroy() {
        finishVoskVoice();
        if (voskModel != null) {
            voskModel.close();
            voskModel = null;
        }
        if (speechRecognizer != null) {
            speechRecognizer.destroy();
            speechRecognizer = null;
        }
        if (web != null) {
            web.destroy();
            web = null;
        }
        super.onDestroy();
    }
}
