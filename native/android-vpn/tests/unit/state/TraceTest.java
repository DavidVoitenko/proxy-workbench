// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.state;

/** The text of a crash tells where it was, and never what somebody has typed. */
public final class TraceTest {
    private static void expect(boolean ok, String what) { if (!ok) throw new AssertionError(what); }

    private static Throwable at(Throwable error, String... lines) {
        StackTraceElement[] stack = new StackTraceElement[lines.length];
        for (int i = 0; i < lines.length; i++) stack[i] = new StackTraceElement(lines[i].substring(0, lines[i].lastIndexOf('.')), lines[i].substring(lines[i].lastIndexOf('.') + 1), "X.java", i + 1);
        error.setStackTrace(stack);
        return error;
    }

    public static void main(String[] args) {
        String missing = "No virtual method setImportantForContentCapture(I)V in class Landroid/widget/EditText; or its super classes";
        String text = Trace.of(at(new NoSuchMethodError(missing), "org.proxyworkbench.vpn.Ui.guard", "org.proxyworkbench.vpn.CountriesScreen.build", "android.view.View.performClick",
            "android.view.View.access", "android.os.Handler.a", "android.os.Handler.b", "android.os.Handler.c", "org.proxyworkbench.vpn.MainActivity.show"), "main");
        expect(text.equals("thread main\njava.lang.NoSuchMethodError: " + missing + "\n  Ui.guard:1\n  CountriesScreen.build:2\n  android.view.View.performClick:3\n"
            + "  android.view.View.access:4\n  android.os.Handler.a:5\n  android.os.Handler.b:6\n  MainActivity.show:8\n"), text);

        String[] secrets = {"vless://b831381d@my.host.example:443?sni=x", "bob:pass1234@1.2.3.4:80", "1.2.3.4", "2001:db8::1", "my.host.example", "p@ss", "https://sub.example/list?token=abc", "Пароль"};
        for (String secret : secrets) {
            for (Throwable error : new Throwable[]{new IllegalStateException("Cannot open " + secret + " now"), new NumberFormatException("For input string: \"" + secret + "\""),
                    new RuntimeException("Failed", new IllegalArgumentException(secret)), new NullPointerException("Attempt on " + (secret.contains("://") || secret.contains("1.2.3.4") ? secret : "null"))})
                expect(!Trace.of(error, "main").contains(secret), "A secret stays in the text: " + secret);
            expect(!Trace.core(2, "panic: dial " + secret + ": refused\n\ngoroutine 1 [running]:\nmain.run({0x1, \"" + secret + "\"})\n").contains(secret), "The core tells " + secret);
        }
        expect(!Trace.of(new NumberFormatException("For input string: \"secret\""), "main").contains("secret"), "A quoted word");
        for (Throwable error : new Throwable[]{new NullPointerException("host.example"), new ClassCastException("2001:db8::1"),
                new IndexOutOfBoundsException("pin=12345"), new LinkageError("HTTPS://sub.example/private")})
            expect(!Trace.of(error, "main").contains(error.getMessage()), "System exceptions can carry private values too");
        expect(Trace.of(new RuntimeException(), "public-lists").startsWith("thread public-lists\n") && Trace.of(new RuntimeException(), "GET https://my.host.example").startsWith("thread \u2026\n"), "The name of the thread");
        expect(Trace.message("Can't toast on a thread that has not called Looper.prepare()").startsWith("\u2026 toast on a thread that has not called"), Trace.message("Can't toast on a thread that has not called Looper.prepare()"));
        expect(Trace.of(new RuntimeException("a", new RuntimeException("b", new RuntimeException("c", new RuntimeException("d", new RuntimeException("e"))))), "x").split("caused by").length == 4, "Four causes");

        String go = "panic: runtime error: index out of range [3] with length 2 [recovered]\n\ngoroutine 17 [running]:\nworkbench.local/personal-vpn.(*session).run(0xc000012, {0x40, 0x1})\n"
            + "\t/private/tmp/build/engine/session.go:149 +0x1c4\ncreated by main.main in goroutine 1\n\t/build/engine/main.go:192 +0x20\n\ngoroutine 1 [chan receive]:\nmain.main()\n\t/build/engine/main.go:200\n";
        text = Trace.core(2, go);
        expect(text.equals("core, exit 2\npanic: runtime error: index out of range [3] with length 2 [recovered]\n  workbench.local/personal-vpn.(*session).run\n    session.go:149\n  main.main\n    main.go:192\n"), text);
        expect(Trace.core(137, "").isEmpty() && Trace.core(1, "something else\n").isEmpty(), "A core that was ended says nothing");
        String stood = "----- pid 1 -----\nsub=x host=my.host.example\n\n\"Signal\" tid=4\n  at a.b.C(D.java:1)\n\n\"main\" prio=5 tid=1 Native\n  | group=\"main\" arg=my.host.example\n"
            + "  native: #00 pc 0009 /apex/libc.so (poll)\n  at org.proxyworkbench.vpn.Parts$Backdrop.paint(Parts.java:1070)\n  - locked <0x1> (a X)\n  at android.os.Looper.loop(Looper.java:288)\n  at java.lang.Object.wait(Native method)\n\n\"other\"\n  at x.Y(Z.java:2)\n";
        text = Trace.ended(true, 0, stood);
        expect(text.equals("the app did not answer\n  Parts$Backdrop.paint:1070\n  android.os.Looper.loop:288\n  java.lang.Object.wait\n"), text);
        text = Trace.ended(false, 11, "\u0001\u0012my.host.example\u0002libhwui.so\u0003libhwui.so\u0004android::uirenderer::RenderNode::draw\u0005bob:pass1234\u0006_ZN7android6Canvas4drawEv\n");
        expect(text.equals("crash below Java, signal 11\n  libhwui.so\n  android::uirenderer::RenderNode::draw\n  _ZN7android6Canvas4drawEv\n"), text);
        // Names in code may have many of these signs. Each of them once doubled the time of the next one.
        long began = System.nanoTime();
        String lambda = "java.util." + "$".repeat(60);
        expect(Trace.message("Lost " + lambda + "\u00e9 here").equals("Lost \u2026 here") && Trace.message("Lost " + lambda + "x; here").contains(lambda + "x;"), "A long name");
        expect(System.nanoTime() - began < 2_000_000_000L, "A name of 60 signs takes seconds");
        System.out.println("Trace OK");
    }
}
