# Test my providers

In **Sources → My proxies**, save an HTTPS check profile without a query string. Note the profile ID next to its name. Keep the profile and your entries for at least two named providers in the same store. An encrypted file must be unlocked.

## Plan a comparison

1. Open **Sources → Test my providers → Plan a comparison**. Choose the session or unlocked file, the saved profile and 2–5 providers. Only stores with a saved HTTPS profile and at least two providers appear.
2. Enter the number of distinct accesses per provider, from 1 to 40. An optional limit caps the estimated total response body bytes. This estimate excludes transport overhead and does not predict the provider’s bill.
3. Choose **Preview checks**. The table shows how many accesses qualify for each provider, why others were excluded and the largest equal sample. If the requested sample is unavailable, adjust it and preview again. The app does not reduce it automatically.
4. Review the store, providers, profile ID, sample size, number of requests, byte ceiling and expiry. **Cancel preview** clears the local selection confirmation. Editing the settings or leaving Sources also clears it. No site requests have been sent yet.
5. Choose **Start comparison** and confirm the displayed plan only if you trust the selected proxies and accept any traffic charges. The server verifies the single-use preview before launching the checks. If the request times out, check **Last comparison** before starting another run.

## Stop and review

**Stop check** targets the displayed trial ID. Closing the panel leaves a running check active. Return through **Last comparison** to view progress or inspect the latest result. A stopped or interrupted run may have only some observations. A dash in the success-rate column means there were no conclusive checks.

**This comparison only** shows the recorded outcomes for this run. **Compare saved checks for the shared period** separately reads the last seven days across all open stores, for the same provider labels, profile and requested sample size. It can include earlier observations. Even a completed trial can lack a shared observation period. In that case the panel reports no comparable data.

For more detail, including per-provider rates and HTML or JSON exports, open **Compare my providers → Compare by sample size** and select **Equal samples from a shared period**. See the [trial API](provider-trial.md) and [sampling rules](provider-report.md).
