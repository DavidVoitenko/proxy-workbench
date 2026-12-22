// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.privatelab;

import android.accessibilityservice.AccessibilityServiceInfo;
import android.app.Activity;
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
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.security.Key;
import java.security.KeyStore;
import java.util.Arrays;
import java.util.List;
import java.util.UUID;
import java.util.concurrent.FutureTask;
import java.util.function.BooleanSupplier;
import javax.crypto.Cipher;
import javax.crypto.spec.GCMParameterSpec;

/** Private network lab only. This runner accepts VPN consent in disposable ReDroid. */
public final class TunnelCheck extends Instrumentation {
    private static final String APP = "org.proxyworkbench.vpn.test";
    private static final String KEY = "owned-pool-v1";
    private static final String DNS = "93.184.216.38";
    private static final long TIMEOUT = 23000;
    private String controller;
    private String stage = "initialization";
    private UiAutomation ui;

    @Override public void onCreate(Bundle args) {
        super.onCreate(args);
        controller = args.getString("controller", "");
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

    private void importFile(String text) throws Exception {
        ContentResolver resolver = getTargetContext().getContentResolver();
        ContentValues metadata = new ContentValues();
        metadata.put(MediaStore.MediaColumns.DISPLAY_NAME, "acceptance-" + UUID.randomUUID() + ".txt");
        metadata.put(MediaStore.MediaColumns.MIME_TYPE, "text/plain");
        metadata.put(MediaStore.MediaColumns.IS_PENDING, 1);
        Uri document = resolver.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, metadata);
        check(document != null);
        try {
            try (OutputStream out = resolver.openOutputStream(document)) {
                out.write(text.getBytes(StandardCharsets.US_ASCII));
            }
            // Substitute only the system file chooser. The app still opens the content URI.
            IntentFilter filter = new IntentFilter(Intent.ACTION_OPEN_DOCUMENT, "*/*");
            filter.addCategory(Intent.CATEGORY_OPENABLE);
            ActivityMonitor chooser = addMonitor(filter,
                new ActivityResult(Activity.RESULT_OK, new Intent().setData(document)), true);
            try {
                click("Открыть файл");
                onMain(() -> find("Подтверждаю") != null && find(null) != null);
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

    private android.net.LocalSocket channel;
    private java.io.BufferedReader reply;
    private String call(String label) throws Exception {
        stage = label;
        channel.getOutputStream().write((label + "\n").getBytes(StandardCharsets.US_ASCII));
        String line = reply.readLine();
        check(line != null);
        return line;
    }
    private void event(String label) throws Exception {
        check("OK".equals(call(label)));
    }
    private boolean systemButton(String pkg, String id, String expected) {
        AccessibilityNodeInfo root=ui.getRootInActiveWindow();
        if (root==null || !pkg.contentEquals(root.getPackageName())) return false;
        List<AccessibilityNodeInfo> matches=root.findAccessibilityNodeInfosByViewId(id);
        if (matches.size()!=1) return false;
        AccessibilityNodeInfo button=matches.get(0);
        if (!button.isVisibleToUser() || !button.isEnabled() || !button.isClickable()) return false;
        check(pkg.contentEquals(button.getPackageName()) && id.equals(button.getViewIdResourceName()));
        if (expected!=null) check(expected.equalsIgnoreCase(String.valueOf(button.getText())));
        return button.performAction(AccessibilityNodeInfo.ACTION_CLICK);
    }
    private static boolean contains(View v, String snippet) {
        if (v==null || !v.isShown()) return false;
        if (v instanceof TextView && ((TextView)v).getText().toString().contains(snippet)) return true;
        if (v instanceof ViewGroup) {
            ViewGroup g=(ViewGroup)v;
            for (int i=0;i<g.getChildCount();i++) if (contains(g.getChildAt(i),snippet)) return true;
        }
        return false;
    }
    private static TextView reportRow(View view, String prefix) {
        if (!view.isShown()) return null;
        if (view instanceof CompoundButton && ((TextView) view).getText().toString().startsWith(prefix))
            return (TextView) view;
        if (view instanceof ViewGroup) {
            ViewGroup group = (ViewGroup) view;
            for (int i = 0; i < group.getChildCount(); i++) {
                TextView found = reportRow(group.getChildAt(i), prefix);
                if (found != null) return found;
            }
        }
        return null;
    }

    private static TextView reportRow(String prefix) {
        for (View root : WindowInspector.getGlobalWindowViews()) {
            TextView found = reportRow(root, prefix);
            if (found != null) return found;
        }
        return null;
    }

    private void shown(String snippet) {
        onMain(() -> {
            for (View v : WindowInspector.getGlobalWindowViews()) if (contains(v,snippet)) return true;
            return false;
        });
    }
    private void active(int n) {
        stage="active-"+n;
        shown("Сервер "+n+" · ");
        shown("DNS через туннель работает");
    }
    private void select(int n) {
        String label=n+". "+(n==3?"wrong.invalid":"gateway.invalid")+"  ·  93.184.216.34:"+(18442+n);
        onMain(()->{
            CompoundButton item=(CompoundButton)find(label);
            if (item==null || !item.isEnabled()) return false;
            if (!item.isChecked()) item.performClick();
            return item.isChecked();
        });
    }
    private void change(int n) {
        stage="select-"+n;
        select(n);
        click("Переключить сервер");
        stage="review-"+n;
        click("Перейти на №"+n);
        if (n==3) {
            stage="bad-sni";
            shown("DNS не подтверждён. Трафик заблокирован");
        } else {
            active(n);
        }
    }
    private void stopVPN() {
        stage="stop";
        click("Отключить");
        onMain(() -> find("Отключить")==null && find("Подключить")!=null && find("Подключить").isEnabled());
    }
    private void exercise() throws Exception {
        check(controller.matches("vpn-lab-[a-f0-9]{32}"));
        check("redroid".equals(android.os.Build.MANUFACTURER));
        check("redroid13_arm64_only".equals(android.os.Build.MODEL));
        Context app=getTargetContext();
        check(APP.equals(app.getPackageName()));
        check((app.getApplicationInfo().flags & ApplicationInfo.FLAG_TEST_ONLY) != 0);
        File file=new File(app.getNoBackupFilesDir(), "pool-v1");
        check(!file.exists() && !keys().containsAlias(KEY));
        ui=getUiAutomation();
        AccessibilityServiceInfo info=ui.getServiceInfo();
        info.flags |= AccessibilityServiceInfo.FLAG_REPORT_VIEW_IDS;
        ui.setServiceInfo(info);
        channel=new android.net.LocalSocket();
        channel.connect(new android.net.LocalSocketAddress(controller,android.net.LocalSocketAddress.Namespace.ABSTRACT));
        check(channel.getPeerCredentials().getUid()==0);
        channel.setSoTimeout(90000);
        reply=new java.io.BufferedReader(new java.io.InputStreamReader(channel.getInputStream(),StandardCharsets.US_ASCII));
        String[] secrets=call("credentials").split(" ");
        check(secrets.length==3);
        startActivitySync(new Intent().setClassName(APP, "org.proxyworkbench.vpn.MainActivity").addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
        stage="local-import";
        StringBuilder links=new StringBuilder();
        for(int i=0;i<3;i++) links.append("trojan://").append(secrets[i]).append("@93.184.216.34:").append(18443+i)
            .append("?sni=").append(i==2?"wrong.invalid":"gateway.invalid").append("\n");
        String pool=links.toString();
        openPool();
        importFile(pool);
        runOnMainSync(() -> find(null).setText(DNS));
        click("Подтверждаю");
        shown("1. gateway.invalid  ·  93.184.216.34:18443");
        verifySaved(file,keys().getKey(KEY,null),pool);
        check(VpnService.prepare(app)!=null);
        event("saved");
        stage="pool-check";
        click("Проверить пул без VPN");
        click("Проверить все");
        shown("Закрыть");
        shown("№1  ·  DNS работает");
        shown("№2  ·  DNS работает");
        shown("№3  ·  DNS не подтверждён");
        stage="pool-choice";
        onMain(() -> {
            TextView first = reportRow("№1  ·  DNS работает");
            TextView second = reportRow("№2  ·  DNS работает");
            TextView failed = reportRow("№3  ·  DNS не подтверждён");
            check(first.isEnabled() && second.isEnabled() && !failed.isEnabled());
            check(!find("Выбрать").isEnabled() && second.getFilterTouchesWhenObscured());
            check(second.getText().toString().matches("№2  ·  DNS работает  ·  [0-9]+ мс\n"
                + "gateway[.]invalid  ·  93[.]184[.]216[.]34:18444"));
            second.performClick();
            return true;
        });
        String rowA = "1. gateway.invalid  ·  93.184.216.34:18443";
        String rowB = "2. gateway.invalid  ·  93.184.216.34:18444";
        onMain(() -> ((CompoundButton) find(rowA)).isChecked() && find("Выбрать №2").isEnabled());
        click("Выбрать №2");
        onMain(() -> find("Закрыть") == null && ((CompoundButton) find(rowB)).isChecked());
        verifySaved(file,keys().getKey(KEY,null),pool);
        check(VpnService.prepare(app)!=null);
        event("checked");
        click(rowA);

        stage="connect";
        Intent consent=VpnService.prepare(app);
        String system=consent.getComponent().getPackageName();
        check("com.android.vpndialogs".equals(system));
        click("Подключить");
        stage="vpn-positive";
        await(() -> systemButton(system,"android:id/button1",app.getString(android.R.string.ok)));
        await(() -> VpnService.prepare(app)==null);
        event("approved");
        stage="notifications";
        await(() -> systemButton("com.android.permissioncontroller","com.android.permissioncontroller:id/permission_allow_button",null)
            || app.checkSelfPermission("android.permission.POST_NOTIFICATIONS")==0);
        event("notification-handled");
        stage="await-vpn";
        onMain(() -> find("Отключить")!=null && find("Отключить").hasWindowFocus());
        event("tun-established");
        active(1);
        event("dns-success");
        event("network-down");
        stage="link-lost";
        shown("Ожидание сети. Трафик заблокирован");
        event("lost");
        event("network-up");
        active(1);
        check(VpnService.prepare(app)==null);
        event("restored");
        stage="switch-review";
        select(2);
        click("Переключить сервер");
        click("Отмена");
        onMain(() -> find("Перейти на №2")==null && find("Переключить сервер").hasWindowFocus());
        event("review-cancel");
        change(2);
        event("switch-b");
        change(3);
        event("refused");
        change(1);
        event("recovered");
        stopVPN();
        event("stopped");
        stage="backup";
        select(3);
        String backup="Если проверка DNS не пройдёт, разрешаю пробовать другие серверы этого пула по порядку";
        click(backup);
        onMain(()->((CompoundButton)find(backup)).isChecked()
            && ((CompoundButton)find("3. wrong.invalid  ·  93.184.216.34:18445")).isChecked());
        event("fallback-start");
        click("Подключить");
        active(1);
        event("fallback-ok");
        stopVPN();
        event("fallback-stopped");
        stage="split";
        String split="Только выбранные приложения на этот сеанс";
        select(1);
        click(split);
        onMain(()->find(null)!=null);
        runOnMainSync(()->find(null).setText("org.example.route.one"));
        click("Подключить");
        shown("Подключить выбранные");
        click("Отмена");
        onMain(() -> find("Подключить выбранные")==null && find("Подключить").hasWindowFocus());
        waitForIdleSync();
        event("cancelled-review");
        click("Подключить");
        click("Подключить выбранные");
        active(1);
        event("split-a");
        change(2);
        event("split-b");
        stopVPN();
        event("split-stopped");
        onMain(()->!((CompoundButton)find(split)).isChecked() && find(null)==null);
        stage="mobile-pause";
        String mobile="Только на мобильной сети до отключения VPN. На любом Wi-Fi и других сетях "
            + "трафик приложений под VPN блокируется без выхода напрямую. Когда мобильный интернет станет основным, "
            + "VPN автоматически проверит DNS и продолжит работу. Возможна плата за трафик.";
        select(1);
        click(mobile);
        click(split);
        onMain(()->find(null)!=null);
        runOnMainSync(()->find(null).setText("org.example.route.one"));
        click("Подключить");
        click("Подключить выбранные");
        shown("Пауза до появления мобильного интернета. Трафик заблокирован");
        event("split-paused");
        stopVPN();
        onMain(()->!((CompoundButton)find(mobile)).isChecked()
            && !((CompoundButton)find(split)).isChecked() && find(null)==null);
        event("mobile-stopped");
        verifySaved(file,keys().getKey(KEY,null),pool);
        stage="delete";
        click("Удалить пул");
        click("Удалить");
        onMain(() -> find("Открыть файл") != null && !find("Подключить").isEnabled());
        check(!file.exists() && !keys().containsAlias(KEY));
        event("removed");
        channel.close();
    }
}
