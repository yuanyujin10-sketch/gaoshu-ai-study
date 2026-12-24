package com.viberteach.gaoshu;

import android.content.Context;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Point;
import android.graphics.Rect;
import android.graphics.pdf.PdfRenderer;
import android.os.ParcelFileDescriptor;

import com.google.android.gms.tasks.Tasks;
import com.google.mlkit.vision.common.InputImage;
import com.google.mlkit.vision.text.Text;
import com.google.mlkit.vision.text.TextRecognition;
import com.google.mlkit.vision.text.TextRecognizer;
import com.google.mlkit.vision.text.chinese.ChineseTextRecognizerOptions;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.File;
import java.io.FileOutputStream;
import java.util.concurrent.TimeUnit;

public final class NativeBridge {
    private static Context appContext;
    private static TextRecognizer recognizer;
    private static final Object OCR_LOCK = new Object();
    private static final Object PDF_LOCK = new Object();

    private NativeBridge() {
    }

    public static void setContext(Context context) {
        if (context != null) {
            appContext = context.getApplicationContext();
        }
    }

    /**
     * Recognize Chinese/Latin text with ML Kit. Returns JSON:
     * {"width":W,"height":H,"text":"...","lines":[{"text":"...","x0":..,"y0":..,"x1":..,"y1":..}]}
     * The method is blocking and must be called from a worker thread.
     */
    public static String ocrImage(String path) {
        if (appContext == null) {
            return errorJson("context unavailable");
        }
        Bitmap bitmap = null;
        try {
            bitmap = BitmapFactory.decodeFile(path);
            if (bitmap == null) {
                return errorJson("cannot decode image");
            }
            InputImage image = InputImage.fromBitmap(bitmap, 0);
            Text result;
            synchronized (OCR_LOCK) {
                if (recognizer == null) {
                    recognizer = TextRecognition.getClient(
                            new ChineseTextRecognizerOptions.Builder().build()
                    );
                }
                result = Tasks.await(recognizer.process(image), 60, TimeUnit.SECONDS);
            }
            JSONObject root = new JSONObject();
            root.put("width", bitmap.getWidth());
            root.put("height", bitmap.getHeight());
            JSONArray lines = new JSONArray();
            StringBuilder allText = new StringBuilder();
            for (Text.TextBlock block : result.getTextBlocks()) {
                for (Text.Line line : block.getLines()) {
                    String text = line.getText();
                    if (text == null) {
                        continue;
                    }
                    JSONObject item = new JSONObject();
                    item.put("text", text);
                    Rect box = line.getBoundingBox();
                    if (box != null) {
                        item.put("x0", box.left);
                        item.put("y0", box.top);
                        item.put("x1", box.right);
                        item.put("y1", box.bottom);
                    }
                    Point[] corners = line.getCornerPoints();
                    if (corners != null && corners.length >= 4) {
                        JSONArray points = new JSONArray();
                        for (int i = 0; i < 4; i++) {
                            JSONObject point = new JSONObject();
                            point.put("x", corners[i].x);
                            point.put("y", corners[i].y);
                            points.put(point);
                        }
                        item.put("points", points);
                    }
                    lines.put(item);
                    if (allText.length() > 0) {
                        allText.append('\n');
                    }
                    allText.append(text);
                }
            }
            root.put("lines", lines);
            root.put("text", allText.toString());
            return root.toString();
        } catch (Exception e) {
            return errorJson(e.getMessage() == null ? e.getClass().getSimpleName() : e.getMessage());
        } finally {
            if (bitmap != null) {
                bitmap.recycle();
            }
        }
    }

    public static int pdfPageCount(String path) {
        ParcelFileDescriptor descriptor = null;
        PdfRenderer renderer = null;
        try {
            descriptor = ParcelFileDescriptor.open(new File(path), ParcelFileDescriptor.MODE_READ_ONLY);
            synchronized (PDF_LOCK) {
                renderer = new PdfRenderer(descriptor);
                return renderer.getPageCount();
            }
        } catch (Exception e) {
            return 0;
        } finally {
            if (renderer != null) {
                try {
                    renderer.close();
                } catch (Exception ignored) {
                }
            }
            if (descriptor != null) {
                try {
                    descriptor.close();
                } catch (Exception ignored) {
                }
            }
        }
    }

    /**
     * Render one zero-based PDF page to JPEG. Returns false on any failure
     * (encrypted PDFs, invalid page index, invalid scale, read-only output).
     */
    public static boolean renderPdfPageToJpeg(
            String pdfPath,
            int pageIndex,
            double scale,
            String outPath
    ) {
        if (scale <= 0 || scale > 6) {
            return false;
        }
        ParcelFileDescriptor descriptor = null;
        PdfRenderer renderer = null;
        PdfRenderer.Page page = null;
        Bitmap bitmap = null;
        try {
            descriptor = ParcelFileDescriptor.open(new File(pdfPath), ParcelFileDescriptor.MODE_READ_ONLY);
            synchronized (PDF_LOCK) {
                renderer = new PdfRenderer(descriptor);
                if (pageIndex < 0 || pageIndex >= renderer.getPageCount()) {
                    return false;
                }
                page = renderer.openPage(pageIndex);
                int width = (int) Math.ceil(page.getWidth() * scale);
                int height = (int) Math.ceil(page.getHeight() * scale);
                if (width <= 0 || height <= 0 || width > 12000 || height > 16000) {
                    return false;
                }
                bitmap = Bitmap.createBitmap(width, height, Bitmap.Config.ARGB_8888);
                Canvas canvas = new Canvas(bitmap);
                canvas.drawColor(Color.WHITE);
                page.render(bitmap, null, null, PdfRenderer.Page.RENDER_MODE_FOR_PRINT);
            }
            File out = new File(outPath);
            File parent = out.getParentFile();
            if (parent != null && !parent.exists() && !parent.mkdirs()) {
                return false;
            }
            try (FileOutputStream stream = new FileOutputStream(out)) {
                return bitmap.compress(Bitmap.CompressFormat.JPEG, 90, stream);
            }
        } catch (Exception e) {
            return false;
        } finally {
            if (page != null) {
                try {
                    page.close();
                } catch (Exception ignored) {
                }
            }
            if (renderer != null) {
                try {
                    renderer.close();
                } catch (Exception ignored) {
                }
            }
            if (descriptor != null) {
                try {
                    descriptor.close();
                } catch (Exception ignored) {
                }
            }
            if (bitmap != null) {
                bitmap.recycle();
            }
        }
    }

    private static String errorJson(String message) {
        try {
            JSONObject root = new JSONObject();
            root.put("error", message);
            root.put("lines", new JSONArray());
            root.put("text", "");
            return root.toString();
        } catch (Exception e) {
            return "{\"error\":\"ocr_failed\",\"lines\":[],\"text\":\"\"}";
        }
    }
}
