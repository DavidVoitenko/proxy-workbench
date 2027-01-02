package androidx.test.platform.app;

import android.app.Instrumentation;
import android.os.Bundle;

/** Only AndroidTestEnvironment's registration hook. No AndroidX test clients run here. */
public final class InstrumentationRegistry {
    private InstrumentationRegistry() {}
    public static void registerInstance(Instrumentation instrumentation, Bundle arguments) {}
}
