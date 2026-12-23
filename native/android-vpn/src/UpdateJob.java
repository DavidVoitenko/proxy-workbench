// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import android.app.job.JobParameters;
import android.app.job.JobService;
import org.proxyworkbench.vpn.update.AutoUpdate;

/** Android wakes the app once a day for AutoUpdate, and once more when nobody uses the phone. */
public final class UpdateJob extends JobService {
    @Override public boolean onStartJob(JobParameters job) {
        AutoUpdate.job(this, job.getJobId(), () -> jobFinished(job, false));
        return true;
    }

    /** The network is gone. The next day comes. */
    @Override public boolean onStopJob(JobParameters job) {
        AutoUpdate.stop();
        return false;
    }
}
