# Spec 0003. Selector config

Status: draft, M0

One YAML file per adapter describes how to turn a page into records. The
extractor interprets it. The repair agent edits it. Neither runs generated code.

## Shape

```yaml
config_version: 1
source_id: fixture_site
extract:
  match:
    match_id: {select: "h1.match-title", attr: data-match-id}
    date: {select: "span.match-date", text: true, transform: date_iso}
    competition: {select: "span.competition", text: true}
    venue: {select: "span.venue", text: true}
    teams: {select: "span.team-name", text: true, many: true}
  innings:
    root: "section.innings"
    team: {select: "h2.innings-team", text: true}
    runs: {select: "span.innings-runs", text: true, transform: int}
    wickets: {select: "span.innings-wickets", text: true, transform: int}
    overs: {select: "span.innings-overs", text: true, transform: overs_to_balls}
  batting:
    rows: "table.batting tbody tr"
    cells:
      player: "td.player"
      runs: "td.runs"
      balls: "td.balls"
      fours: "td.fours"
      sixes: "td.sixes"
      dismissal: "td.dismissal"
  bowling:
    rows: "table.bowling tbody tr"
    cells:
      player: "td.player"
      overs: "td.overs"
      maidens: "td.maidens"
      runs: "td.runs"
      wickets: "td.wickets"
```

## Selector grammar

The loader parses each selector and rejects anything outside this list:

| Allowed | Example |
|---|---|
| Type | `table`, `tr` |
| Class | `tr.batting-row` |
| Id | `#scorecard` |
| Attribute presence | `[data-player]` |
| Attribute equality | `[data-player="V Kohli"]` |
| Attribute prefix, suffix, contains | `[class^=bat]`, `[href$=.html]`, `[class*=row]` |
| Descendant | `section.innings table` |
| Child | `table > tbody` |
| `nth-of-type` | `tr:nth-of-type(2)` |

Rejected: `:has()`, `:contains()`, sibling combinators, pseudo elements,
universal selector `*`, and anything that does not compile with `soupsieve`.
Rejection happens at load time and names the offending selector.

## Field spec

| Key | Meaning |
|---|---|
| `select` | Selector applied to the current scope |
| `attr` | Read this attribute instead of text |
| `text` | Read the trimmed text node |
| `many` | Return every match as a list |
| `transform` | Named pure function applied to the raw string |

Transforms: `trim`, `int`, `float`, `date_iso`, `overs_to_balls`,
`dismissal_kind`, `squash_ws`. The registry is closed. An unknown name fails
validation.

## Rules

1. Every field the `cricket-core` model marks required must appear in the config.
2. A `rows` selector that matches zero elements is `structure_changed`.
3. A `cells` column missing from any row is `missing_fields` and names the column.
4. `many` fields preserve document order.
5. Unknown keys fail validation. Silent typos cause silent bad data.
6. `selector_config_version` is the first 12 characters of the SHA-256 of the
   canonicalised YAML, so an unchanged file keeps its version.

## Versioning

Every stored record cites the config version that produced it. A repair writes a
new file, so versions move forward and never get edited in place.

## Acceptance criteria

- Loading a config with `:has()` raises `ConfigError` and names the selector.
- Removing `cells.runs` fails validation before any page is parsed.
- A row set with a missing cell yields `missing_fields` naming `runs`.
- Reformatting the YAML without changing values keeps the same version.
- Swapping `td.runs` for `td.total` changes the version.
