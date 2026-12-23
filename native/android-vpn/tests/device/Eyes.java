// SPDX-License-Identifier: GPL-3.0-only
import android.app.UiAutomation;
import android.graphics.Rect;
import android.os.HandlerThread;
import android.os.Looper;
import android.os.SystemClock;
import android.view.InputDevice;
import android.view.MotionEvent;
import android.view.accessibility.AccessibilityNodeInfo;
import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.io.PrintStream;
import java.lang.reflect.Constructor;

/**
 * Reads the window and taps on it for walk.py, started by the shell with app_process. "uiautomator dump" waits until
 * nothing moves for a second, and a page with a floating picture never stands still.
 */
public final class Eyes {
    private static UiAutomation eyes;

    public static void main(String[] args) throws Exception {
        Looper.prepareMainLooper(); // Android 15 looks for it, although nothing here waits on it
        HandlerThread thread = new HandlerThread("eyes");
        thread.start();
        Constructor<?> connection = Class.forName("android.app.UiAutomationConnection").getDeclaredConstructor();
        connection.setAccessible(true);
        Constructor<UiAutomation> open = UiAutomation.class.getDeclaredConstructor(Looper.class,
            Class.forName("android.app.IUiAutomationConnection"));
        open.setAccessible(true);
        eyes = open.newInstance(thread.getLooper(), connection.newInstance());
        java.lang.reflect.Method connect = UiAutomation.class.getDeclaredMethod("connect");
        connect.setAccessible(true);
        connect.invoke(eyes);
        PrintStream out = new PrintStream(System.out, true, "UTF-8");
        out.println("ready");
        BufferedReader in = new BufferedReader(new InputStreamReader(System.in, "UTF-8"));
        for (String line; (line = in.readLine()) != null; ) {
            String[] words = line.trim().split(" ");
            try {
                if (words[0].equals("tap")) {
                    tap(Float.parseFloat(words[1]), Float.parseFloat(words[2]));
                    out.println("done");
                } else if (words[0].equals("quit")) {
                    break;
                } else {
                    forget();
                    StringBuilder text = new StringBuilder("<hierarchy>");
                    AccessibilityNodeInfo root = eyes.getRootInActiveWindow();
                    if (root != null) write(root, text, 0);
                    out.println(text.append("</hierarchy>"));
                }
            } catch (Throwable broken) {
                out.println("broken " + broken);
            }
        }
        System.exit(0);
    }

    /** Nodes of the page before must not come from the cache. */
    private static void forget() {
        try {
            UiAutomation.class.getMethod("clearCache").invoke(eyes);
        } catch (ReflectiveOperationException old) {
            try {
                Class<?> client = Class.forName("android.view.accessibility.AccessibilityInteractionClient");
                client.getMethod("clearCache").invoke(client.getMethod("getInstance").invoke(null));
            } catch (ReflectiveOperationException unknown) { }
        }
    }

    private static void tap(float x, float y) {
        long now = SystemClock.uptimeMillis();
        for (int action : new int[]{MotionEvent.ACTION_DOWN, MotionEvent.ACTION_UP}) {
            MotionEvent event = MotionEvent.obtain(now, action == MotionEvent.ACTION_DOWN ? now : now + 60, action, x, y, 0);
            event.setSource(InputDevice.SOURCE_TOUCHSCREEN);
            eyes.injectInputEvent(event, true);
            event.recycle();
            if (action == MotionEvent.ACTION_DOWN) SystemClock.sleep(60);
        }
    }

    private static void write(AccessibilityNodeInfo node, StringBuilder out, int depth) {
        if (depth > 60) return;
        Rect box = new Rect();
        node.getBoundsInScreen(box);
        out.append("<node");
        put(out, "text", node.getText());
        put(out, "content-desc", node.getContentDescription());
        put(out, "class", node.getClassName());
        put(out, "package", node.getPackageName());
        put(out, "clickable", String.valueOf(node.isClickable()));
        put(out, "scrollable", String.valueOf(node.isScrollable()));
        put(out, "enabled", String.valueOf(node.isEnabled()));
        put(out, "checked", String.valueOf(node.isChecked()));
        put(out, "visible", String.valueOf(node.isVisibleToUser()));
        put(out, "bounds", "[" + box.left + "," + box.top + "][" + box.right + "," + box.bottom + "]");
        out.append('>');
        for (int i = 0; i < node.getChildCount(); i++) {
            AccessibilityNodeInfo child = node.getChild(i);
            if (child != null && child.isVisibleToUser()) write(child, out, depth + 1);
        }
        out.append("</node>");
    }

    private static void put(StringBuilder out, String name, CharSequence value) {
        out.append(' ').append(name).append("=\"");
        for (int i = 0; value != null && i < value.length(); i++) {
            char c = value.charAt(i);
            if (c == '&') out.append("&amp;");
            else if (c == '<') out.append("&lt;");
            else if (c == '"') out.append("&quot;");
            else if (c == '\n') out.append("&#10;");
            else if (c >= ' ' && c != 0xFFFE && c != 0xFFFF) out.append(c);
        }
        out.append('"');
    }
}
