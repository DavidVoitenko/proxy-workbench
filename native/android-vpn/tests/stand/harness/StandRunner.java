package stand;

import android.app.Instrumentation;
import android.os.Bundle;
import javax.inject.Named;
import org.junit.runners.model.InitializationError;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.android.internal.AndroidTestEnvironment;
import org.robolectric.internal.AndroidSandbox.TestEnvironmentSpec;
import org.robolectric.internal.ShadowProvider;
import org.robolectric.pluginapi.Sdk;
import org.robolectric.pluginapi.TestEnvironmentLifecyclePlugin;

/** No AndroidX Test or Espresso. ActivityController drives the real Android lifecycle. */
public final class StandRunner extends RobolectricTestRunner {
    public StandRunner(Class<?> test) throws InitializationError {
        super(test, defaultInjector()
            .bind(TestEnvironmentSpec.class, new TestEnvironmentSpec(Environment.class))
            .build());
    }

    /** ONLY=name of a test, for one case at a time. */
    @Override protected java.util.List<org.junit.runners.model.FrameworkMethod> getChildren() {
        java.util.List<org.junit.runners.model.FrameworkMethod> all = new java.util.ArrayList<>(super.getChildren());
        String only = System.getenv("ONLY");
        if (only != null) all.removeIf(method -> !method.getName().contains(only));
        return all;
    }

    public static final class Environment extends AndroidTestEnvironment {
        public Environment(@Named("runtimeSdk") Sdk sdk, ShadowProvider[] shadows,
                           TestEnvironmentLifecyclePlugin[] plugins) {
            // The app and its resources are both compiled for the running API (35).
            super(sdk, sdk, shadows, plugins);
        }

        @Override protected Instrumentation pickInstrumentation() {
            return new Instrumentation() {
                // In PAUSED mode the runner is already on Android's main thread.
                @Override public void runOnMainSync(Runnable work) { work.run(); }
                @Override public void finish(int result, Bundle data) { }
            };
        }
    }
}
