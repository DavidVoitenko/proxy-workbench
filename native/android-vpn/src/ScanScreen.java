// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import android.content.Intent;
import android.graphics.Bitmap;
import android.graphics.ImageDecoder;
import android.net.Uri;
import android.provider.Settings;
import android.view.HapticFeedbackConstants;
import android.view.SurfaceView;
import android.widget.LinearLayout;
import android.widget.TextView;
import java.io.ByteArrayInputStream;
import java.io.IOException;
import java.util.List;

/** Reads QR codes: a key, a link, a task, or keys in a series of codes. The camera runs only here. */
final class ScanScreen extends Screen {
    private QrSeries series = new QrSeries();
    private String seed;            // a part of a series that came another way
    private CodeCamera camera;
    private TextView words;
    private String last = "";
    private boolean asked, refused;

    ScanScreen(String seed) { this.seed = seed; }

    @Override String title() { return t("add_scan"); }

    @Override void build() {
        if (seed != null) {
            series.add(seed);
            seed = null;
        }
        words = ui.message(page, progress(), Ui.IDLE);
        if (app.hasCamera()) {
            SurfaceView view = new SurfaceView(app);
            view.setContentDescription(t("scan_view"));
            android.util.DisplayMetrics screen = app.getResources().getDisplayMetrics();
            boolean upright = screen.heightPixels >= screen.widthPixels;
            int wide = upright ? screen.widthPixels - ui.dp(32) : Math.min(screen.widthPixels - ui.dp(32), screen.heightPixels);
            LinearLayout.LayoutParams place = new LinearLayout.LayoutParams(wide, upright ? wide * 4 / 3 : wide * 3 / 4);
            place.topMargin = ui.dp(8);
            place.gravity = android.view.Gravity.CENTER_HORIZONTAL;
            page.addView(view, place);
            camera = new CodeCamera(view, this::read, () -> app.say(t("scan_broken"), Ui.BAD));
        } else if (refused) {
            ui.message(page, t("scan_refused"), Ui.WAIT);
            ui.button(page, t("scan_settings"), Ui.PRIMARY, () -> app.launch(new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS,
                Uri.fromParts("package", app.getPackageName(), null)), -1, "error_generic"));
        } else {
            ui.label(page, t("scan_permission"), 16);
            ui.button(page, t("scan_allow"), Ui.PRIMARY, app::askForCamera);
            if (!asked) {
                asked = true;
                page.post(app::askForCamera);
            }
        }
        ui.button(page, t("scan_picture"), Ui.SECONDARY, () -> app.pick("image/*"));
    }

    @Override void allowed(boolean granted) {
        refused = !granted && !app.mayAskForCamera(); // until then the page keeps the button that asks
        redraw();
    }

    @Override void refresh() {
        // The person may come back from the settings of Android with the permission.
        if (refused && app.hasCamera()) allowed(true);
    }

    @Override void turned() { if (camera != null) redraw(); }

    @Override void leave() {
        if (camera != null) camera.end();
        camera = null;
        super.leave();
    }

    @Override void resumed() { if (app.hasCamera()) redraw(); }

    @Override boolean awake() { return camera != null || working(); }

    private String progress() {
        if (series.total() == 0) return app.hasCamera() ? t("scan_hint") : ""; // without its picture there is nothing to point
        return Lang.join(t("scan_series", series.have(), series.total()), series.complete() ? "" : t("scan_left", numbers(series.missing())));
    }

    private static String numbers(List<Integer> values) {
        StringBuilder text = new StringBuilder();
        for (int i = 0; i < Math.min(values.size(), 8); i++) text.append(i == 0 ? "" : ", ").append(values.get(i));
        return values.size() > 8 ? text.append("…").toString() : text.toString();
    }

    private void read(String text) {
        if (working() || app.top() != this || text.equals(last)) return; // the camera sees one code thirty times
        last = text;
        page.performHapticFeedback(HapticFeedbackConstants.KEYBOARD_TAP);
        if (!QrSeries.recognized(text)) {
            app.take(text, false);
            return;
        }
        QrSeries.Seen seen = series.add(text);
        switch (seen) {
            case OTHER_SERIES: ui.tell(words, t("scan_other"), Ui.BAD); return;
            case NEWER_VERSION: ui.tell(words, Problem.text("newer_task"), Ui.BAD); return;
            case DAMAGED: case NOT_A_PART: ui.tell(words, t("scan_again"), Ui.WAIT); return;
            default:
        }
        ui.tell(words, progress(), Ui.GOOD);
        if (series.complete()) finish();
    }

    private void finish() {
        QrSeries complete = series;
        run(() -> {
            PoolFile file;
            try { file = new PoolFile(new ByteArrayInputStream(complete.join()), true); }
            catch (OpenNodes.Failure failure) { throw failure; }
            catch (IllegalArgumentException broken) { throw new OpenNodes.Failure("invalid_file"); }
            return file.open == null ? file : OpenNodes.parse(file.open);
        }, null, new Look.Answer<Object>() {
            @Override public void done(Object found) {
                app.replace(found instanceof PoolFile ? new PasswordScreen((PoolFile) found) : new ReviewScreen((OpenNodes.Import) found, null));
            }
            @Override public void failed(String code) {
                series = new QrSeries();
                last = "";
                app.say(Problem.text(code), Ui.BAD);
            }
        });
    }

    /** A code as a picture, for example one that came in a message to this same phone. */
    @Override void picked(Uri document) {
        MainActivity owner = app;
        run(() -> read(owner, document), null, new Look.Answer<String>() {
            @Override public void done(String text) {
                last = "";
                read(text);
            }
            @Override public void failed(String code) { app.say(Problem.text("no_code"), Ui.BAD); }
        });
    }

    /** The text of a code in a picture. */
    static String read(MainActivity app, Uri document) {
        String text = null;
        try {
            Bitmap picture = ImageDecoder.decodeBitmap(ImageDecoder.createSource(app.getContentResolver(), document), (decoder, info, source) -> {
                decoder.setAllocator(ImageDecoder.ALLOCATOR_SOFTWARE);
                int longest = Math.max(info.getSize().getWidth(), info.getSize().getHeight());
                if (longest > 1600) decoder.setTargetSize(Math.max(1, info.getSize().getWidth() * 1600 / longest),
                    Math.max(1, info.getSize().getHeight() * 1600 / longest));
            });
            text = QrReader.read(grey(picture), picture.getWidth(), picture.getHeight(), picture.getWidth());
        } catch (IOException | RuntimeException unreadable) { /* Not a picture, or a damaged one. */ }
        if (text == null) throw new OpenNodes.Failure("no_code");
        return text;
    }

    private static byte[] grey(Bitmap picture) {
        int width = picture.getWidth(), height = picture.getHeight();
        byte[] light = new byte[width * height];
        int[] row = new int[width];
        for (int y = 0; y < height; y++) {
            picture.getPixels(row, 0, width, 0, y, width, 1);
            for (int x = 0; x < width; x++) {
                int c = row[x], alpha = c >>> 24;
                int value = ((c >> 16 & 255) * 77 + (c >> 8 & 255) * 151 + (c & 255) * 28) >> 8;
                light[y * width + x] = (byte) ((value * alpha + 255 * (255 - alpha)) / 255); // a transparent background is white
            }
        }
        return light;
    }
}
