// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.screens.keys;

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
import org.proxyworkbench.vpn.MainActivity;
import org.proxyworkbench.vpn.check.Look;
import org.proxyworkbench.vpn.qr.CodeCamera;
import org.proxyworkbench.vpn.qr.QrReader;
import org.proxyworkbench.vpn.qr.QrSeries;
import org.proxyworkbench.vpn.screens.MoveScreen;
import org.proxyworkbench.vpn.screens.Screen;
import org.proxyworkbench.vpn.servers.Handoff;
import org.proxyworkbench.vpn.servers.OpenNodes;
import org.proxyworkbench.vpn.servers.PoolFile;
import org.proxyworkbench.vpn.state.Lang;
import org.proxyworkbench.vpn.state.PhoneMove;
import org.proxyworkbench.vpn.state.Problem;
import org.proxyworkbench.vpn.ui.Parts;
import org.proxyworkbench.vpn.ui.Remote;
import org.proxyworkbench.vpn.ui.Ui;

/** Reads QR codes: a key, a link, a task, or keys in a series of codes. The camera runs only here. */
public final class ScanScreen extends Screen {
    private QrSeries series = new QrSeries();
    private String seed;            // a part of a series that came another way
    private CodeCamera camera;
    private TextView words;
    private String last = "";
    private boolean asked, refused;

    public ScanScreen(String seed) { this.seed = seed; }

    @Override public String title() { return t("add_scan"); }

    @Override public void build() {
        Parts p = new Parts(this);
        p.head(title(), false, true);
        if (seed != null) {
            series.add(seed);
            seed = null;
        }
        if (app.hasCamera()) {
            SurfaceView view = new SurfaceView(app);
            view.setContentDescription(t("scan_view"));
            android.util.DisplayMetrics screen = app.getResources().getDisplayMetrics();
            boolean upright = screen.heightPixels >= screen.widthPixels;
            int wide = upright ? screen.widthPixels - ui.edge() * 2 : Math.min(screen.widthPixels - ui.edge() * 2, screen.heightPixels);
            // The corners of the picture are round, and the bright ones above it show where the code belongs.
            android.widget.FrameLayout frame = new android.widget.FrameLayout(app);
            frame.setOutlineProvider(new android.view.ViewOutlineProvider() {
                @Override public void getOutline(android.view.View v, android.graphics.Outline outline) { outline.setRoundRect(0, 0, v.getWidth(), v.getHeight(), ui.dp(Ui.RADIUS_CARD)); }
            });
            frame.setClipToOutline(true);
            frame.addView(view, new android.widget.FrameLayout.LayoutParams(-1, -1));
            android.view.View corners = new android.view.View(app);
            corners.setBackground(p.line("scan", 240, 0xFF4BF0AE));
            frame.addView(corners, new android.widget.FrameLayout.LayoutParams(wide * 3 / 5, wide * 3 / 5, android.view.Gravity.CENTER));
            LinearLayout.LayoutParams place = new LinearLayout.LayoutParams(wide, upright ? wide * 11 / 10 : wide * 3 / 4);
            place.topMargin = ui.dp(12);
            place.gravity = android.view.Gravity.CENTER_HORIZONTAL;
            page.addView(frame, place);
            camera = new CodeCamera(view, this::read, () -> app.say(t("scan_broken"), Ui.BAD));
        } else if (!Remote.camera(app)) {
            p.lead(page, t("scan_no_camera"), false);
        } else {
            p.lead(page, t(refused ? "scan_refused" : "scan_permission"), false);
            if (refused) {
                p.main(page, t("scan_settings"), () -> app.launch(new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS,
                    Uri.fromParts("package", app.getPackageName(), null)), -1, "error_generic"));
            } else {
                p.main(page, t("scan_allow"), app::askForCamera);
                if (!asked) {
                    asked = true;
                    page.post(app::askForCamera);
                }
            }
        }
        words = p.lead(page, "", false);
        words.setMinLines(1);
        words.setAccessibilityLiveRegion(android.view.View.ACCESSIBILITY_LIVE_REGION_POLITE);
        words.setPadding(0, p.dp(12), 0, p.dp(4));
        tell(progress(), Ui.IDLE);
        LinearLayout other = p.group(page);
        p.row(other, "picture", Parts.PURPLE, t("scan_picture"), () -> pick("image/*"));
        p.row(other, "file", Parts.BLUE, t("add_file"), () -> pick("*/*"));
    }

    private boolean picture;

    private void pick(String type) {
        picture = type.startsWith("image");
        app.pick(type);
    }

    private void tell(String text, int tone) {
        words.setVisibility(text.isEmpty() ? android.view.View.INVISIBLE : android.view.View.VISIBLE);
        Ui.put(words, text);
        words.setTextColor(ui.tone(tone));
    }

    @Override public void allowed(boolean granted) {
        refused = !granted && !app.mayAskForCamera(); // until then the page keeps the button that asks
        redraw();
    }

    @Override public void refresh() {
        // The person may come back from the settings of Android with the permission.
        if (refused && app.hasCamera()) allowed(true);
    }

    @Override public void turned() { if (camera != null) redraw(); }

    @Override public void leave() {
        AddScreen.given = false;
        if (camera != null) camera.end();
        camera = null;
        super.leave();
    }

    @Override public void resumed() { if (app.hasCamera()) redraw(); }

    @Override public boolean awake() { return camera != null || working(); }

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
            AddScreen.given = true; // the camera of this page has read it
            app.take(text, false);
            return;
        }
        QrSeries.Seen seen = series.add(text);
        switch (seen) {
            case OTHER_SERIES: tell(t("scan_other"), Ui.BAD); return;
            case NEWER_VERSION: tell(Problem.text("newer_task"), Ui.BAD); return;
            case DAMAGED: case NOT_A_PART: tell(t("scan_again"), Ui.WAIT); return;
            default:
        }
        tell(progress(), Ui.GOOD);
        if (series.complete()) finish();
    }

    private void finish() {
        QrSeries complete = series;
        run(() -> {
            if (complete.isMove()) {
                Handoff bundle = new Handoff(PhoneMove.channel(complete.join()));
                if (!bundle.hasPhoneMove()) {
                    bundle.close();
                    throw new OpenNodes.Failure("bundle_damaged");
                }
                return bundle;
            }
            PoolFile file;
            try { file = new PoolFile(new ByteArrayInputStream(complete.join()), true); }
            catch (OpenNodes.Failure failure) { throw failure; }
            catch (IllegalArgumentException broken) { throw new OpenNodes.Failure("invalid_file"); }
            return file.open == null ? file : OpenNodes.parse(file.open);
        }, null, new Look.Answer<Object>() {
            @Override public void done(Object found) {
                if (found instanceof Handoff) app.replace(new MoveScreen((Handoff) found));
                else app.replace(found instanceof PoolFile ? new PasswordScreen((PoolFile) found) : new ReviewScreen((OpenNodes.Import) found, null));
            }
            @Override public void failed(String code) {
                series = new QrSeries();
                last = "";
                app.say(Problem.text(code), Ui.BAD);
            }
        });
    }

    /** A code as a picture, for example one that came in a message to this same phone. */
    @Override public void picked(Uri document) {
        if (!picture) {
            app.openFile(document);
            return;
        }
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
    public static String read(MainActivity app, Uri document) {
        String text = null;
        try {
            Bitmap picture;
            if (android.os.Build.VERSION.SDK_INT >= 28) {
                picture = ImageDecoder.decodeBitmap(ImageDecoder.createSource(app.getContentResolver(), document), (decoder, info, source) -> {
                    decoder.setAllocator(ImageDecoder.ALLOCATOR_SOFTWARE);
                    int longest = Math.max(info.getSize().getWidth(), info.getSize().getHeight());
                    if (longest > 1600) decoder.setTargetSize(Math.max(1, info.getSize().getWidth() * 1600 / longest),
                        Math.max(1, info.getSize().getHeight() * 1600 / longest));
                });
            } else {
                android.graphics.BitmapFactory.Options bounds = new android.graphics.BitmapFactory.Options();
                bounds.inJustDecodeBounds = true;
                try (java.io.InputStream first = app.getContentResolver().openInputStream(document)) {
                    if (first == null) throw new IOException();
                    android.graphics.BitmapFactory.decodeStream(first, null, bounds);
                }
                int longest = Math.max(bounds.outWidth, bounds.outHeight);
                int sample = 1;
                while (longest / sample > 1600) sample *= 2;
                android.graphics.BitmapFactory.Options opts = new android.graphics.BitmapFactory.Options();
                opts.inSampleSize = sample;
                try (java.io.InputStream second = app.getContentResolver().openInputStream(document)) {
                    if (second == null) throw new IOException();
                    picture = android.graphics.BitmapFactory.decodeStream(second, null, opts);
                }
                if (picture == null) throw new IOException();
            }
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
