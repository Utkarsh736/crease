# Source research

Crease only fetches sources that allow automated collection. This file records
what we checked, what we found and what we decided.

Checked on 2026-12-14. Re-check before adding a source.

## Method

Two questions per source:

1. Does a licence or terms page grant permission for automated collection?
2. Does the site let a plain HTTP client read `robots.txt` at all?

The second question matters because a wall at the edge tells you how the site
treats non-browser traffic, which is what Crease is. The probe was a plain
`GET` with no browser headers:

```sh
for host in www.espncricinfo.com www.cricbuzz.com; do
  printf '%s ' "$host"
  curl -sS -o /dev/null -w '%{http_code}\n' "https://$host/robots.txt"
done
```

## Findings

| Source | Access | Permission | Verdict |
|---|---|---|---|
| Cricsheet | Bulk archive download (JSON, XML, CSV) | JSON and CSV under ODbL 1.0, XML under CC BY 4.0, attribution required | Allowed, bulk import adapter |
| ESPNcricinfo | HTML scorecards | `robots.txt` returns 403 to a plain client, terms not reviewed | Not a target |
| Cricbuzz | HTML scorecards | `robots.txt` returns 403 to a plain client, terms forbid data mining | Not a target |
| Cricket Database | JSON API, free key | 50 calls per day, 10 per minute, last 30 days | Optional cross-check later, not a scrape target |

### Cricsheet

Cricsheet publishes downloads per competition, format and gender. The licensing
page states that most data sits under the Open Data Commons Attribution License
and the XML match data alone under CC BY 4.0. Both require attribution.
Crease treats Cricsheet as a bulk import source, not a page to scrape: one
conditional GET of an archive, checksum it, parse offline.

### ESPNcricinfo and Cricbuzz

Both returned HTTP 403 for `/robots.txt` on a plain GET. Crease does not
impersonate a browser, rotate user agents or swap IPs, so neither site is
reachable by design. Cricbuzz terms also prohibit automated extraction. We
record them here so nobody proposes them again, and because "this source is
blocked" is a valid outcome of research.

`robots.txt` is a crawling convention, not a licence. Permission comes from
terms, a licence or a person who says yes in writing. A site that serves
`robots.txt` and omits a rule still gets the terms check.

## Adding a source

Open a PR that fills in `policies/<source_id>.yaml` and answers these:

1. Which pages or archives do we need? Name the path patterns. A host alone is
   too broad.
2. What do the terms say about automated access? Quote the sentence and link it.
3. Which licence covers the data, and what attribution does it require?
4. What request rate does the site tolerate, and what does `robots.txt` say?
5. Is the data server-rendered, embedded JSON or behind JavaScript?
6. What breaks if the site changes its layout?

Leave `robots_verdict: unknown` and the fetcher will refuse the source. A source
without a reviewed policy is not a source.

## Decision for v1

Two adapters with different shapes:

- `fixture_site`: a generated static site served over HTTP from this repo. Real
  requests, real rate limits, no third party.
- `cricsheet`: bulk archive import.

A third source waits until the harness survives the mutation suite. Any
candidate needs a policy file that passes review first.
