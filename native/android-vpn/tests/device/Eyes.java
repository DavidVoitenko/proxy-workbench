// SPDX-License-Identifier: GPL-3.0-only

import android.app.UiAutomation;
import android.graphics.Rect;
import android.os.HandlerThread;
import android.os.Looper;
import android.os.SystemClock;
import android.view.accessibility.AccessibilityNodeInfo;
import java.io.PrintStream;

/**
 * Reads the window of an emulator as a screen reader does, for daily.py. "uiautomator dump" wants one whole second without any
 * change first, and the main page of a connection shows a clock. Runs as the shell: app_process /system/bin Eyes
 */
public final class Eyes {
    private static void attribute(StringBuilder out, String name, Object value) {
        out.append(' ').append(name).append("=\"");
        String text = value == null ? "" : value.toString();
        for (int i = 0; i < text.length(); i++) {
            char c = text.charAt(i);
            if (c == '&') out.append("&amp;");
            else if (c == '<') out.append("&lt;");
            else if (c == '>') out.append("&gt;");
            else if (c == '"') out.append("&quot;");
            else if (c >= ' ' && c < 0xD800 || c >= 0xE000 && c < 0xFFFE) out.append(c);
            else out.append(' ');
        }
        out.append('"');
    }

    private static void write(StringBuilder out, AccessibilityNodeInfo node, int deep) {
        if (node == null || deep > 60 || !node.isVisibleToUser()) return;
        Rect place = new Rect();
        node.getBoundsInScreen(place);
        out.append("<node");
        attribute(out, "text", node.getText());
        attribute(out, "content-desc", node.getContentDescription());
        attribute(out, "class", node.getClassName());
        attribute(out, "package", node.getPackageName());
        attribute(out, "checked", node.isChecked());
        attribute(out, "clickable", node.isClickable());
        attribute(out, "focusable", node.isFocusable());
        attribute(out, "focused", node.isFocused());
        attribute(out, "bounds", "[" + place.left + "," + place.top + "][" + place.right + "," + place.bottom + "]");
        out.append('>');
        for (int i = 0; i < node.getChildCount(); i++) write(out, node.getChild(i), deep + 1);
        out.append("</node>");
    }

    @SuppressWarnings("deprecation")
    public static void main(String[] args) throws Exception {
        Looper.prepareMainLooper(); // newer versions of Android look for it
        HandlerThread thread = new HandlerThread("eyes");
        thread.start();
        // The same two hidden classes that the program uiautomator of Android uses.
        Class<?> asks = Class.forName("android.app.IUiAutomationConnection");
        Object connection = Class.forName("android.app.UiAutomationConnection").getDeclaredConstructor().newInstance();
        java.lang.reflect.Constructor<UiAutomation> make = UiAutomation.class.getDeclaredConstructor(Looper.class, asks);
        make.setAccessible(true);
        UiAutomation eyes = make.newInstance(thread.getLooper(), connection);
        UiAutomation.class.getDeclaredMethod("connect").invoke(eyes);
        AccessibilityNodeInfo root = null;
        for (int turn = 0; turn < 50 && (root = eyes.getRootInActiveWindow()) == null; turn++) SystemClock.sleep(100);
        StringBuilder out = new StringBuilder("<hierarchy>");
        write(out, root, 0);
        new PrintStream(System.out, true, "UTF-8").println(out.append("</hierarchy>"));
        System.out.flush();
        Runtime.getRuntime().halt(0); // the thread of the connection would go on
    }
}
