// SPDX-License-Identifier: GPL-3.0-only
// Build-only helper, never part of the app.
import com.android.tools.r8.CompilationMode;
import com.android.tools.r8.D8;
import com.android.tools.r8.D8Command;
import com.android.tools.r8.OutputMode;
import java.nio.file.Paths;

/**
 * D8 knows since which version of Android a method exists. In this mode it moves every call that is newer than --min-api
 * into a class of its own, where check.py finds it.
 */
public final class Levels {
    public static void main(String[] args) throws Exception {
        D8.run(D8Command.builder().setMode(CompilationMode.RELEASE).setMinApiLevel(29).addLibraryFiles(Paths.get(args[0]))
            .addProgramFiles(Paths.get(args[1])).setEnableExperimentalMissingLibraryApiModeling(true)
            .setOutput(Paths.get(args[2]), OutputMode.DexIndexed).build());
    }
}
