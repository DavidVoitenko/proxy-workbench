// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.screens;

import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.ContentResolver;
import android.content.ContentValues;
import android.content.Context;
import android.graphics.Bitmap;
import android.graphics.Outline;
import android.net.Uri;
import android.os.Build;
import android.os.Environment;
import android.provider.MediaStore;
import android.view.Gravity;
import android.view.View;
import android.view.ViewOutlineProvider;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.TextView;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.OutputStream;
import java.util.function.Consumer;
import org.proxyworkbench.vpn.MainActivity;
import org.proxyworkbench.vpn.ShareFiles;
import org.proxyworkbench.vpn.check.Look;
import org.proxyworkbench.vpn.state.Lang;
import org.proxyworkbench.vpn.state.ResultCard;
import org.proxyworkbench.vpn.ui.CardPicture;
import org.proxyworkbench.vpn.ui.Parts;
import org.proxyworkbench.vpn.ui.Ui;

/** A result as a picture. The person sees it here first, reads what others will learn from it, and only then sends it. */
final class CardScreen extends Screen {
    private static CardPicture.Shape shape = CardPicture.Shape.SQUARE;
    private final ResultCard card;
    private boolean country = true;
    private Bitmap picture;
    private ImageView view;

    CardScreen(ResultCard card) { this.card = card; }

    /** The quiet row below a result. What the picture tells others stands on its page, above the button that sends it. */
    static void offer(Parts p, ResultCard card) {
        p.row(p.page, "share", Parts.GREEN, Lang.t("card_share"), () -> p.app.open(new CardScreen(card)));
    }

    @Override public String title() { return t("card_share"); }

    /** Only the check or the search has the numbers, so after the end of the app they are shown there again. */
    @Override public String saved() { return null; }

    @Override public void build() {
        Parts p = new Parts(this);
        p.head(title(), false, true);
        android.util.DisplayMetrics screen = app.getResources().getDisplayMetrics();
        int wide = Math.min(screen.widthPixels - p.dp(32), p.dp(560));
        int high = Math.min(wide * shape.height / shape.width, Math.max(p.dp(180), screen.heightPixels * (p.shortScreen() ? 1 : 2) / (p.shortScreen() ? 3 : 5)));
        view = new ImageView(app);
        view.setOutlineProvider(new ViewOutlineProvider() {
            @Override public void getOutline(View box, Outline outline) { outline.setRoundRect(0, 0, box.getWidth(), box.getHeight(), p.dp(Ui.RADIUS_CARD)); }
        });
        view.setClipToOutline(true);
        view.setElevation(p.dp(6));
        view.setImageBitmap(picture);
        view.setContentDescription(card.text(country));
        LinearLayout.LayoutParams place = new LinearLayout.LayoutParams(high * shape.width / shape.height, high);
        place.gravity = Gravity.CENTER_HORIZONTAL;
        place.topMargin = p.dp(12);
        page.addView(view, place);
        Parts.Flow shapes = p.chips(page);
        for (CardPicture.Shape one : CardPicture.Shape.values())
            p.chip(shapes, null, t(one == CardPicture.Shape.SQUARE ? "card_square" : "card_wide"), one == shape, () -> {
                if (one == shape) return;
                shape = one;
                again();
            });
        p.hint(page, "people", t(card.vpn ? "card_safe_vpn" : "card_safe_proxies"), Parts.AMBER);
        p.main(page, t("share"), () -> file(uri -> app.launch(ShareFiles.share(uri, ShareFiles.PICTURE, t("card_share"), card.text(country)), -1, "error_generic")));
        if (card.vpn && !card.countries.isEmpty()) {
            LinearLayout row = p.bare(page, null);
            p.text(row, t("card_country"), "");
            p.toggle(row, country, on -> {
                country = on;
                again();
                return true;
            });
        }
        LinearLayout more = p.group(page);
        p.deed(more, "picture", Parts.GREEN, t(Build.VERSION.SDK_INT < 29 ? "save" : "card_save"), this::save);
        p.deed(more, "copy", Parts.AZURE, t("card_copy"), () -> file(uri -> copy(ClipData.newUri(app.getContentResolver(), title(), uri))));
        p.deed(more, "link", Parts.BLUE, t("card_copy_text"), () -> copy(ClipData.newPlainText(title(), card.text(country))));
        LinearLayout words = p.details(page, false);
        p.section(words, t("card_words"));
        p.note(words, card.text(country)).setTextIsSelectable(!ui.tv);
        p.note(words, t("card_note"));
        if (picture == null) draw();
    }

    private void again() {
        picture = null;
        redrawHere();
    }

    private void draw() {
        CardPicture next = new CardPicture(ui, card, country, shape);
        run(next::draw, null, new Look.Answer<Bitmap>() {
            @Override public void done(Bitmap drawn) {
                picture = drawn;
                view.setImageBitmap(drawn);
            }
            @Override public void failed(String code) { app.say(t("card_failed"), Ui.BAD); }
        });
    }

    private String name() { return "proxy-workbench-" + shape.width + "x" + shape.height + ".png"; }

    private static byte[] packed(Bitmap picture) throws IOException {
        ByteArrayOutputStream bytes = new ByteArrayOutputStream(1 << 20);
        if (!picture.compress(Bitmap.CompressFormat.PNG, 100, bytes)) throw new IOException();
        return bytes.toByteArray();
    }

    /** The picture as a file that one chosen app may read. */
    private void file(Consumer<Uri> then) {
        Bitmap now = ready();
        MainActivity owner = app;
        if (now != null) run(() -> ShareFiles.save(owner, name(), packed(now)), null, answer(then));
    }

    /** The picture, or null and a word about it: a button that does nothing looks broken. */
    private Bitmap ready() {
        if (picture == null) app.notice(t("card_wait"));
        if (picture == null && !working()) draw();
        return picture;
    }

    /**
     * Saves the picture and says how it ended, also when the person has gone to another page meanwhile. Nobody looks into the
     * gallery at once, so a picture that is not there would be missed much later.
     */
    private void keep(Work<Uri> work, String good) {
        MainActivity owner = app;
        run(() -> {
            String word = "card_not_saved";
            try {
                Uri place = work.run();
                word = good;
                return place;
            } finally {
                String end = word;
                owner.runOnUiThread(() -> {
                    if (owner.isDestroyed()) return;
                    if (end.equals(good) || owner.top() != this) owner.notice(t(end));
                    else owner.say(t(end), Ui.BAD);
                });
            }
        }, null, new Look.Answer<Uri>() {
            @Override public void done(Uri place) { /* said above */ }
            @Override public void failed(String code) { /* said above */ }
        });
    }

    private <T> Look.Answer<T> answer(Consumer<T> then) {
        return new Look.Answer<T>() {
            @Override public void done(T result) { then.accept(result); }
            @Override public void failed(String code) { app.say(t("card_failed"), Ui.BAD); }
        };
    }

    /**
     * Into the gallery. Android asks nothing for a picture that the app itself adds. Before Android 10 that took the permission for
     * all files, so there the person chooses the place and the app sees nothing else.
     */
    private void save() {
        Bitmap now = ready();
        if (now == null) return;
        if (Build.VERSION.SDK_INT < 29) {
            app.place(ShareFiles.PICTURE, name());
            return;
        }
        ContentResolver gallery = app.getContentResolver();
        keep(() -> {
            byte[] bytes = packed(now);
            ContentValues row = new ContentValues();
            row.put(MediaStore.Images.Media.DISPLAY_NAME, name());
            row.put(MediaStore.Images.Media.MIME_TYPE, ShareFiles.PICTURE);
            row.put(MediaStore.Images.Media.RELATIVE_PATH, Environment.DIRECTORY_PICTURES + "/Workbench VPN");
            row.put(MediaStore.Images.Media.IS_PENDING, 1);
            Uri place = gallery.insert(MediaStore.Images.Media.EXTERNAL_CONTENT_URI, row);
            if (place == null) throw new IOException();
            try {
                try (OutputStream file = gallery.openOutputStream(place)) {
                    if (file == null) throw new IOException();
                    file.write(bytes);
                    file.flush();
                }
                row.clear();
                row.put(MediaStore.Images.Media.IS_PENDING, 0);
                // Without this the gallery would hide the picture and delete it after a week.
                if (gallery.update(place, row, null, null) != 1) throw new IOException();
            } catch (IOException | RuntimeException full) {
                gallery.delete(place, null, null);
                throw full;
            }
            return place;
        }, "card_saved");
    }

    @Override public void picked(Uri place) {
        Bitmap now = picture;
        ContentResolver files = app.getContentResolver();
        if (now == null) { // Android has stopped the app while the person chose the place
            app.say(t("card_not_saved"), Ui.BAD);
            return;
        }
        keep(() -> {
            try (OutputStream file = files.openOutputStream(place)) {
                if (file == null) throw new IOException();
                file.write(packed(now));
                file.flush();
            }
            return place;
        }, "saved");
    }

    /** Its word is a small window near the finger, because the message line of the page is far above. */
    private void copy(ClipData clip) {
        ((ClipboardManager) app.getSystemService(Context.CLIPBOARD_SERVICE)).setPrimaryClip(clip);
        app.notice(t("copied"));
    }

    @Override public void turned() { redrawHere(); }

    /** The person left before the picture was ready. */
    @Override public void resumed() { if (picture == null) redrawHere(); }
}
