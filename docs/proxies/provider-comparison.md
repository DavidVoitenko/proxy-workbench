# Compare my providers

Open **Sources → Compare my providers → Load history**. The panel reads saved
[personal proxy checks](personal.md) from the last seven days. It makes no
requests to providers or test sites. Use **Refresh** for a new snapshot.

1. Choose a check profile. The site and profile ID distinguish checks with
   different paths, query strings or response requirements on the same host.
   Only profiles with observations for at least two named providers appear.
   If a provider is missing, check its **Provider** field in **My proxies** and
   whether its store is open.
2. Select two to five providers. The table updates as you select them.
   Switching profiles clears the selection and any rates entered.
3. Optionally enter each provider’s price in USD per decimal GB.
4. Choose **Save HTML** and confirm the warning. The file includes the selected
   names, the site's scheme, host and optional port, the profile ID, the time
   the history was loaded, measurements and any rates entered. Review it before
   sharing. Open the file offline or use your browser’s print dialog to save a PDF.

## Read the table

- **Proxy entries** counts distinct personal entries checked for this profile.
  Entries with the same provider name across open stores contribute to one column.
  This count does not measure unique exit IP addresses.
- **Passed / checks** gives the exact numerator and denominator for the success
  rate. Inconclusive observations, such as a DNS failure or a rate limit, appear
  separately. A dash means no usable measurement. A provider marked with an
  asterisk has incomplete history. Check sample sizes before comparing percentages.
- **Mean latency** uses successful checks with recorded timings. **Exit countries**
  lists measured country codes. The report does not infer IP type or reputation.
- **Response bodies** counts recorded response bytes for the profile, including
  failed checks where bytes were recorded. Headers, connection overhead and
  normal gateway traffic are outside this figure.

For example, 300,000 recorded bytes at 3 USD per GB and six successes give
`300000 × 3 / 1000000000 / 6 = 0.00015 USD` per success. A missing rate, no
recorded bytes or no successes leaves the estimate blank (—). The estimate
cannot predict an invoice with minimum charges or different billing rules.

The comparison panel keeps the selection and rates in memory until you close
or refresh it, change profiles, or leave **Sources**. Saving a report creates
a separate, unencrypted copy on your computer.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
