// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.acceptance;

import android.accessibilityservice.AccessibilityServiceInfo;
import android.app.Activity;
import android.app.ActivityManager;
import android.app.Instrumentation;
import android.app.UiAutomation;
import android.content.ContentResolver;
import android.content.ContentValues;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.pm.ApplicationInfo;
import android.database.Cursor;
import android.net.Uri;
import android.net.VpnService;
import android.os.Bundle;
import android.os.SystemClock;
import android.provider.MediaStore;
import android.view.View;
import android.view.ViewGroup;
import android.view.accessibility.AccessibilityEvent;
import android.view.accessibility.AccessibilityNodeInfo;
import android.view.inspector.WindowInspector;
import android.widget.CompoundButton;
import android.widget.EditText;
import android.widget.TextView;

import java.io.File;
import java.io.FileNotFoundException;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.security.Key;
import java.security.KeyStore;
import java.security.SecureRandom;
import java.util.Arrays;
import java.util.List;
import java.util.UUID;
import java.util.concurrent.FutureTask;
import java.util.function.BooleanSupplier;
import javax.crypto.Cipher;
import javax.crypto.SecretKeyFactory;
import javax.crypto.spec.GCMParameterSpec;
import javax.crypto.spec.PBEKeySpec;
import javax.crypto.spec.SecretKeySpec;

/** Exercises the installed app. No app classes or hooks are linked into the runner. */
public final class DeviceCheck extends Instrumentation {
    private static final String APP = "org.proxyworkbench.vpn.test";
    private static final String KEY = "owned-pool-v1";
    private static final String DNS = "9.9.9.9";
    private static final String NODE = "1. server.example  ·  8.8.8.8:443";
    private static final long TIMEOUT = 12000;
    private String stage = "initialization";
    private UiAutomation ui;

    @Override public void onCreate(Bundle args) {
        super.onCreate(args);
        start();
    }

    @Override public void onStart() {
        Bundle report = new Bundle();
        int code = Activity.RESULT_CANCELED;
        try {
            exercise();
            stage = "passed";
            code = Activity.RESULT_OK;
        } catch (Exception | AssertionError failure) {
            // Never dump view trees, file contents or exception messages to adb.
            report.putString("error", failure.getClass().getSimpleName());
        }
        report.putString("stage", stage);
        finish(code, report);
    }

    private static void check(boolean ok) {
        if (!ok) throw new AssertionError();
    }

    private static void await(BooleanSupplier condition) {
        long deadline = SystemClock.elapsedRealtime() + TIMEOUT;
        while (!condition.getAsBoolean()) {
            check(SystemClock.elapsedRealtime() < deadline);
            SystemClock.sleep(60);
        }
    }

    // Use in-process windows for the activity and its dialogs, including FLAG_SECURE views.
    private static TextView find(View view, String text) {
        if (!view.isShown()) return null;
        if (view instanceof TextView && (text == null ? view instanceof EditText
                : text.contentEquals(((TextView) view).getText()))) return (TextView) view;
        if (view instanceof ViewGroup) {
            ViewGroup group = (ViewGroup) view;
            for (int i = 0; i < group.getChildCount(); i++) {
                TextView result = find(group.getChildAt(i), text);
                if (result != null) return result;
            }
        }
        return null;
    }

    private static TextView find(String text) {
        for (View root : WindowInspector.getGlobalWindowViews()) {
            TextView result = find(root, text);
            if (result != null) return result;
        }
        return null;
    }

    private void onMain(BooleanSupplier condition) {
        await(() -> {
            FutureTask<Boolean> task = new FutureTask<>(condition::getAsBoolean);
            runOnMainSync(task);
            try { return task.get(); }
            catch (Exception e) { throw new AssertionError(e); }
        });
    }

    private void click(String label) {
        onMain(() -> {
            TextView button = find(label);
            if (button == null || !button.isEnabled()) return false;
            // CompoundButton toggles before dispatching the optional click listener.
            // Without a listener Android can report false after a successful toggle.
            CompoundButton choice = button instanceof CompoundButton ? (CompoundButton) button : null;
            boolean before = choice != null && choice.isChecked();
            boolean handled = button.performClick();
            check(handled || (choice != null && choice.isChecked() != before));
            return true;
        });
    }

    /** The private pool is behind two pages. A row of a page has its title in the first line. */
    private void openPool() {
        click("Ещё");
        for (String title : new String[]{"Для опытных", "Пул своих серверов"}) onMain(() -> {
            for (View root : WindowInspector.getGlobalWindowViews()) {
                TextView row = row(root, title + "\n");
                if (row != null && row.isEnabled()) return row.performClick();
            }
            return false;
        });
        onMain(() -> find("Открыть файл") != null || find("Заменить пул") != null);
    }

    private static TextView row(View view, String start) {
        if (!view.isShown()) return null;
        if (view instanceof TextView && ((TextView) view).getText().toString().startsWith(start)) return (TextView) view;
        for (int i = 0; view instanceof ViewGroup && i < ((ViewGroup) view).getChildCount(); i++) {
            TextView result = row(((ViewGroup) view).getChildAt(i), start);
            if (result != null) return result;
        }
        return null;
    }

    private void importFile(byte[] bytes, String action, String next) throws Exception {
        ContentResolver resolver = getTargetContext().getContentResolver();
        ContentValues metadata = new ContentValues();
        boolean protectedFile = "Расшифровать".equals(next);
        metadata.put(MediaStore.MediaColumns.DISPLAY_NAME,
            "acceptance-" + UUID.randomUUID() + (protectedFile ? ".pwb" : ".txt"));
        metadata.put(MediaStore.MediaColumns.MIME_TYPE, protectedFile ? "application/octet-stream" : "text/plain");
        metadata.put(MediaStore.MediaColumns.IS_PENDING, 1);
        Uri document = resolver.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, metadata);
        check(document != null);
        try {
            try (OutputStream out = resolver.openOutputStream(document)) {
                out.write(bytes);
            }
            // Substitute only the system file chooser. The app still opens the content URI.
            IntentFilter filter = new IntentFilter(Intent.ACTION_OPEN_DOCUMENT, "*/*");
            filter.addCategory(Intent.CATEGORY_OPENABLE);
            ActivityMonitor chooser = addMonitor(filter,
                new ActivityResult(Activity.RESULT_OK, new Intent().setData(document)), true);
            try {
                if (next != null) {
                    click(action);
                    onMain(() -> find(next) != null && find(null) != null);
                } else {
                    ui.executeAndWaitForEvent(() -> click(action), event ->
                        event.getEventType() == AccessibilityEvent.TYPE_NOTIFICATION_STATE_CHANGED &&
                        event.getText().toString().contains("Файл не принят"), TIMEOUT);
                }
                check(chooser.getHits() == 1);
            } finally {
                removeMonitor(chooser);
            }
        } finally {
            // MediaStore's affected-row count can include a parent entry.
            // Verify the actual test document and its bytes instead.
            String previous = stage;
            stage = "remove-test-document";
            resolver.delete(document, null, null);
            await(() -> removed(resolver, document));
            stage = previous;
        }
    }

    private static KeyStore keys() throws Exception {
        KeyStore keys = KeyStore.getInstance("AndroidKeyStore");
        keys.load(null);
        return keys;
    }

    private static boolean removed(ContentResolver resolver, Uri document) {
        String[] fields = {MediaStore.MediaColumns._ID};
        try (Cursor row = resolver.query(document, fields, null, null, null)) {
            if (row == null || row.moveToFirst()) return false;
        }
        try (InputStream stream = resolver.openInputStream(document)) {
            return false;
        } catch (FileNotFoundException gone) {
            return true;
        } catch (IOException failure) {
            throw new AssertionError(failure);
        }
    }

    private static void verifySaved(File file, Key key, String expected) throws Exception {
        byte[] sealed = Files.readAllBytes(file.toPath());
        Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
        cipher.init(Cipher.DECRYPT_MODE, key, new GCMParameterSpec(128, sealed, 0, 12));
        check(Arrays.equals(cipher.doFinal(sealed, 12, sealed.length - 12),
            (DNS + "\n" + expected).getBytes(StandardCharsets.US_ASCII)));
    }

    private static byte[] transfer(String text, String password) throws Exception {
        SecureRandom random = new SecureRandom();
        byte[] salt = new byte[16], iv = new byte[12];
        random.nextBytes(salt);
        random.nextBytes(iv);
        byte[] header = ByteBuffer.allocate(36).put("PWBPOOL\001".getBytes(StandardCharsets.US_ASCII))
            .put(salt).put(iv).array();
        PBEKeySpec spec = new PBEKeySpec(password.toCharArray(), salt, 600_000, 256);
        byte[] key = SecretKeyFactory.getInstance("PBKDF2WithHmacSHA256").generateSecret(spec).getEncoded();
        Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
        cipher.init(Cipher.ENCRYPT_MODE, new SecretKeySpec(key, "AES"), new GCMParameterSpec(128, iv));
        cipher.updateAAD(header);
        byte[] sealed = cipher.doFinal(text.getBytes(StandardCharsets.US_ASCII));
        return ByteBuffer.allocate(header.length + sealed.length).put(header).put(sealed).array();
    }

    private void encryptedImport(File file, byte[] original, Key key, String replacement) throws Exception {
        stage = "protected-open";
        String password = "Фраза " + UUID.randomUUID();
        byte[] document = transfer(replacement, password);
        importFile(document, "Заменить пул", "Расшифровать");
        stage = "protected-wrong-passphrase";
        runOnMainSync(() -> find(null).setText(password + "x"));
        click("Расшифровать");
        onMain(() -> find(null) != null && find(null).getError() != null && find(null).length() == 0
            && find("Подтверждаю") == null);
        check(Arrays.equals(original, Files.readAllBytes(file.toPath())));

        stage = "protected-review";
        runOnMainSync(() -> find(null).setText(password));
        click("Расшифровать");
        onMain(() -> find("Подтверждаю") != null && find(null) != null && DNS.contentEquals(find(null).getText()));
        click("Отмена");
        onMain(() -> find("Подтверждаю") == null && find(NODE) != null);
        check(Arrays.equals(original, Files.readAllBytes(file.toPath())));

        stage = "protected-replace";
        importFile(document, "Заменить пул", "Расшифровать");
        runOnMainSync(() -> find(null).setText(password));
        click("Расшифровать");
        onMain(() -> find("Подтверждаю") != null && find(null) != null);
        check(Arrays.equals(original, Files.readAllBytes(file.toPath())));
        click("Подтверждаю");
        onMain(() -> find("Подтверждаю") == null && find(NODE) != null);
        verifySaved(file, key, replacement);
        check(!Arrays.equals(original, Files.readAllBytes(file.toPath())));
    }

    private void exercise() throws Exception {
        Context app = getTargetContext();
        check(APP.equals(app.getPackageName()));
        check((app.getApplicationInfo().flags & ApplicationInfo.FLAG_TEST_ONLY) != 0);
        File file = new File(app.getNoBackupFilesDir(), "pool-v1");
        check(!file.exists() && !keys().containsAlias(KEY));
        ui = getUiAutomation();
        AccessibilityServiceInfo serviceInfo = ui.getServiceInfo();
        serviceInfo.flags |= AccessibilityServiceInfo.FLAG_REPORT_VIEW_IDS;
        ui.setServiceInfo(serviceInfo);
        Activity initial = startActivitySync(new Intent().setClassName(APP, "org.proxyworkbench.vpn.MainActivity")
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
        stage = "first-page";
        onMain(() -> find("Добавить ключ") != null && find("У меня нет ключа") != null && find("Не подключено") != null);
        openPool();
        stage = "import";
        String secret = UUID.randomUUID().toString();
        String link = "trojan://" + secret + "@8.8.8.8:443?sni=server.example";
        String pool = link + "\n" + link.replace(":443", ":8443") + "\n";
        importFile(pool.getBytes(StandardCharsets.US_ASCII), "Открыть файл", "Подтверждаю");
        check(!file.exists() && !keys().containsAlias(KEY));
        runOnMainSync(() -> find(null).setText(DNS));
        click("Подтверждаю");
        onMain(() -> find(NODE) != null && find("2. server.example  ·  8.8.8.8:8443") != null);

        stage = "keystore";
        Key key = keys().getKey(KEY, null);
        check(key != null && "AES".equals(key.getAlgorithm()) && key.getEncoded() == null);
        byte[] sealed = Files.readAllBytes(file.toPath());
        check(!new String(sealed, StandardCharsets.US_ASCII).contains(secret));
        verifySaved(file, key, pool);
        stage = "check-cancel";
        click("Проверить пул без VPN");
        onMain(() -> find("Проверить все") != null && find("Проверить все").getFilterTouchesWhenObscured());
        click("Отмена");
        onMain(() -> find("Проверить все") == null && ((CompoundButton) find(NODE)).isChecked());

        stage = "check-recreate";
        click("Проверить пул без VPN");
        onMain(() -> find("Проверить все") != null);
        runOnMainSync(initial::recreate);
        onMain(() -> initial.isDestroyed() && find(NODE) != null && find("Проверить все") == null);
        check(Arrays.equals(sealed, Files.readAllBytes(file.toPath())));
        check(VpnService.prepare(app) != null);

        stage = "invalid-file";
        importFile((link + "\n" + link).getBytes(StandardCharsets.US_ASCII), "Заменить пул", null);
        onMain(() -> find("Подтверждаю") == null && find(NODE) != null);
        check(Arrays.equals(sealed, Files.readAllBytes(file.toPath())));

        stage = "edit-cancel";
        click("2. server.example  ·  8.8.8.8:8443");
        click("Исключить сервер");
        click("Отмена");
        onMain(() -> find("Сохранить") == null && find(NODE) != null);
        check(Arrays.equals(sealed, Files.readAllBytes(file.toPath())));

        stage = "edit-first";
        String backup = "Если проверка DNS не пройдёт, разрешаю пробовать другие серверы этого пула по порядку";
        click(backup);
        click("Сделать первым");
        click("Сохранить");
        String first = "1. server.example  ·  8.8.8.8:8443";
        String second = "2. server.example  ·  8.8.8.8:443";
        onMain(() -> find("Сохранить") == null && find(first) != null && find(second) != null
            && ((CompoundButton) find(first)).isChecked() && !((CompoundButton) find(backup)).isChecked());
        verifySaved(file, key, link.replace(":443", ":8443") + "\n" + link + "\n");

        stage = "edit-remove";
        click("Исключить сервер");
        click("Сохранить");
        onMain(() -> find("Сохранить") == null && find(NODE) != null && find(first) == null
            && find("Исключить сервер") == null && find(backup) == null);
        verifySaved(file, key, link + "\n");

        // The two successful edits replaced the encrypted pool.
        byte[] afterEdits = Files.readAllBytes(file.toPath());
        check(!Arrays.equals(sealed, afterEdits));
        stage = "app-selection";
        String split = "Только выбранные приложения на этот сеанс";
        click(split);
        onMain(() -> find(null) != null);
        for (String invalid : new String[]{"", APP, "org.example.missing,"}) {
            runOnMainSync(() -> {
                find(null).setError(null);
                find(null).setText(invalid);
            });
            click("Подключить");
            onMain(() -> find(null).getError() != null && find("Подключить выбранные") == null);
            check(VpnService.prepare(app) != null);
        }
        click(split);
        onMain(() -> find(null) == null && !((CompoundButton) find(split)).isChecked());
        check(Arrays.equals(afterEdits, Files.readAllBytes(file.toPath())));

        encryptedImport(file, afterEdits, key, link.replace(secret, UUID.randomUUID().toString()) + "\n");

        stage = "vpn-consent";
        Intent consent = VpnService.prepare(app);
        check(consent != null && consent.getComponent() != null);
        String systemPackage = consent.getComponent().getPackageName();
        check(!APP.equals(systemPackage));
        click("Подключить");
        await(() -> {
            AccessibilityNodeInfo window = ui.getRootInActiveWindow();
            return window != null && systemPackage.contentEquals(window.getPackageName());
        });
        stage = "vpn-cancel";
        // Android 13's ConfirmDialog ignores Back. Never guess a coordinate
        // or click the positive button when the expected control is missing.
        final String negativeId = "android:id/button2";
        String cancel = app.getString(android.R.string.cancel);
        await(() -> {
            AccessibilityNodeInfo root = ui.getRootInActiveWindow();
            if (root == null || !systemPackage.contentEquals(root.getPackageName())) return false;
            List<AccessibilityNodeInfo> matches = root.findAccessibilityNodeInfosByViewId(negativeId);
            if (matches.size() != 1) return false;
            AccessibilityNodeInfo button = matches.get(0);
            if (!button.isVisibleToUser() || !button.isEnabled() || !button.isClickable()) return false;
            check(systemPackage.contentEquals(button.getPackageName())
                && negativeId.equals(button.getViewIdResourceName())
                && cancel.equalsIgnoreCase(String.valueOf(button.getText())));
            check(button.performAction(AccessibilityNodeInfo.ACTION_CLICK));
            return true;
        });
        onMain(() -> find(NODE) != null && find(NODE).hasWindowFocus() && find("Подключить").isEnabled());
        check(VpnService.prepare(app) != null);
        for (ActivityManager.RunningServiceInfo service :
                app.getSystemService(ActivityManager.class).getRunningServices(Integer.MAX_VALUE))
            check(!APP.equals(service.service.getPackageName()));

        stage = "delete";
        click("Удалить пул");
        click("Удалить");
        onMain(() -> find("Открыть файл") != null && !find("Подключить").isEnabled() && find(NODE) == null);
        check(!file.exists() && !keys().containsAlias(KEY));
    }
}
