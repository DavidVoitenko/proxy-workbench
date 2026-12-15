# Network overlap in the private list

This report compares the network prefixes and autonomous systems represented in your loaded private proxy list. It can help identify shared infrastructure when planning redundancy. It uses saved checks and the optional local ASN database. Opening the report makes no connections, downloads or DNS requests.

## How to read the counts

Each distinct IPv4 /24 and IPv6 /64 counts once per provider. The overall counts combine the prefixes across all providers, so the column totals can exceed the overall count. Repeated ports, protocols and logins on the same address do not add prefixes. IPv4-mapped IPv6 addresses count with IPv4.

A **shared network** appears under two or more different provider labels. Three providers using the same prefix produce three pair comparisons and one shared network in the overall total. A pair with a shared ASN and zero shared prefixes has addresses in the same autonomous system. Neither count establishes that two providers have the same owner or will experience the same outages.

The organization list uses the local database's AS numbers. Each number is accompanied by its organization name where available and the number of prefixes where that ASN occurred. One prefix can include addresses mapped to different ASNs.

## Weekly success

The denominator is the number of **distinct prefixes with at least one definite access check** in the [seven-day private history](personal-history.md). The numerator counts those prefixes where any access had at least one successful check. If two of three measured prefixes have a success, the rate is 2/3, even if a fourth prefix has never been measured. With no measured prefixes, the rate is unavailable.

An isolated success does not establish that every address in that network works today. A current status alone cannot supply historical evidence. Site-specific refusals, rate limits and inconclusive checks cannot by themselves turn a prefix into a measured failure.

When an entry or its history specifies a `revision`, both must have the same positive integer revision. Missing, invalid or mismatched revisions leave that entry unmeasured. An unversioned entry and history are still accepted together. Other logins on the same host can independently supply evidence for that prefix.

## Coverage and privacy

Only the endpoint IP in the saved address identifies its prefix. A rotating service may use different exit addresses. Hostnames and malformed addresses count as unknown family. Missing ASN mappings count separately among numeric endpoints. Missing or unsafe provider labels still contribute to inventory totals but never establish an overlap between named providers. The report returns aggregate counts, provider labels and ASN information. It omits endpoints, prefix values, logins, site names and raw checks.

The report flags missing information and partial history. Counts of unknown family, missing ASN, missing organization and incomplete history refer to individual list entries. The count of unmeasured networks refers to distinct prefixes.

One analysis processes up to 10,000 rows and 64 named providers in input order. It checks a one-second time budget between rows. A local lookup already in progress and the bounded final aggregation can finish after that point. On reaching an input limit, the result covers only the processed rows. The display includes up to 20 ASNs per provider and 200 overlapping pairs, ordered by largest overlap. These display limits preserve the aggregate counts for all processed rows.
