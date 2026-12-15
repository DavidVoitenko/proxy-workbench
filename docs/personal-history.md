# Reading private proxy history

Each login has its own check history, even when two logins use the same host and port. Changing the password starts a new revision with a clean history. Deleting the access removes its history from the private index. History and provider comparisons use saved observations and send no new requests.

## Stability

The first-seen date is when the current access was created or rotated, or its earliest recorded observation if that came first. Last success is the most recent check that satisfied the requested response rules.

The 24-hour and 7-day windows roll with the current time. Future observations are excluded. The average latency covers successful checks in the last seven days with a recorded duration, in milliseconds.

| Observation | Stability score | Site success rate |
| --- | --- | --- |
| The response met the profile requirements | Success | Success |
| Confirmed connection or authentication failure at the proxy | Failure | Failure |
| Site refusal, verification page, service error or response mismatch | Excluded | Failure |
| Rate limit, unavailable target, DNS or device network failure, ambiguous timeout, local denial or locked vault | Excluded | Excluded |

Each rate divides successes by checks with a definite outcome for that measure. Unknown observations are counted separately. Without a definite result the rate and score are unavailable.

The **score** is the rounded success percentage of up to ten most recent definite access checks within seven days. Nine successes in ten checks give 90 points. An access qualifies as **stable** at 80 points or more, with at least five such checks, a success in the last 24 hours and no outstanding failure streak.

Three confirmed proxy failures in succession set the **quarantine** flag. An excluded observation leaves the streak unchanged. A successful check clears it. Quarantine applies only to the affected access revision.

## Site results and providers

A site entry shows the origin, the latest observed outcome and the most recent success for that profile within seven days. A change to the path, query, method, accepted HTTP statuses, required text or expected SHA-256 creates a different profile ID. The history stores an origin and a 24-character hash identifier. Paths, queries, response text, credentials and exit IPs are omitted. Treat the origin and identifier as private metadata.

Provider comparisons group current access revisions by the current provider label and profile across open storage modes. Changing a label regroups its saved checks. Two logins still count as two accesses. Success rates use pooled counts. Latency uses the individual successful samples, so a provider with many checks contributes proportionally. An entry with only unknown outcomes has zero definite checks and no rate.

Traffic is the recorded number of response-body bytes from checks, excluding protocol overhead and ordinary gateway traffic. A zero can also mean that the check supplied no byte count. Country codes reflect available local observations. These records cannot establish a unique exit-IP count, a provider price or a network reputation.

## Limits

The private index keeps at most 128 observations and 16 KiB of event data per access. When older entries are discarded, it retains the last success and failure streak from that prefix. A truncated seven-day window describes only the retained sample. The `trimmed_at` timestamp identifies the most recent discarded observation in that window. It is empty once the discarded history is older than seven days.

A profile whose observations have all aged out or been discarded has no site entry. Older installations can contribute their last saved result to the access statistics but lack enough information to assign it to a site.
