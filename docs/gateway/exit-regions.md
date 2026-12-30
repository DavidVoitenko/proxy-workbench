# Exit country, time zone and language

Open **Results** and select a measurement. The exit region uses the saved exit
country or a lookup of the recorded exit IP in the local country database.
The proxy's entry country can be different. No network request is made to
fill these fields. The display is a geographic estimate, not a reading from
a device. Workbench never changes system or browser settings.

A Dutch entry with a German exit shows `Europe/Berlin` and `de-DE`.
A saved exit in Los Angeles, US uses `America/Los_Angeles`. A German entry
without an exit country has no inferred time zone or language.

## Exports

**Source checkout.** The [observation history](../automation/api.md#recorded-exit-geography)
keeps the result of the check-time country lookup separately from the
proxy entry. Replacing the GeoIP database does not relabel past observation
columns. The region shown in a new export can still be calculated from
the current country database.

The desktop **Fresh results file** in CSV and JSON, and the published
`ranked.csv` and `ranked.json` files, include the following fields.

| Field | Meaning |
| --- | --- |
| `exit_country` | Country of the measured exit, when known |
| `exit_timezone` | A representative IANA time zone for this country |
| `exit_language` | Likely language and region tag derived from CLDR |
| `exit_timezone_basis` | `city` for an exact time-zone location name in that country or `country` for the country default |

A country can span several zones or use multiple languages. The country
default is only a fallback. When a measurement carries `exit_city`, the
name must correspond to one unambiguous location in that country's IANA
list. No nearest-city inference is attempted. Invalid or unsupported codes
produce empty fields in CSV and null values in JSON. The compact download
does not include the city name. TXT files keep their original format.

Existing local clients calling `POST /api/results/fresh-download` can
add the boolean `exit_region` set to true to request the extended fields.
Leaving it out preserves the original six columns.

## Offline reference

The bundled table covers 244 countries and territories. Its first line
identifies the IANA tzdb and CLDR versions used to generate it.
To rebuild it, run `python packaging/generate_exit_regions.py` from the
repository with the pinned Python tzdata package and a Node installation
with full ICU. The generator uses the local tzdb zone table and ICU
likely-subtag data. It requires no location, address or provider data.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
