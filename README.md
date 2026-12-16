# wp-autoload-doctor

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://github.com/aamirtechs/wp-autoload-doctor/blob/main/LICENSE) [![PRs Welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](https://github.com/aamirtechs/wp-autoload-doctor/issues)

A zero-dependency Python CLI that audits a WordPress
wp_options CSV export for the autoload bloat that slows
every single request: total autoloaded size over the 800 KB
Site Health critical threshold, single autoloaded options
over 150 KB, orphaned options whose name prefix matches no
active plugin, expired transients stored with autoload on,
autoloaded options not updated in a long time, autoloaded
options with empty values, duplicate option names ignoring
case, and bad data. It also prints a top offenders table
ranked by size and a total autoload summary, so a site
owner can see which rows are the bloat before deleting
anything.

WordPress loads every autoloaded option into memory on
every request. Site Health raises a critical warning once
autoloaded options pass 800 KB, and WordPress 6.6 stopped
autoloading new options larger than 150 KB by default.
Plugins deleted years ago leave rows behind still flagged
to autoload, and real cases run from a healthy under 1 MB
to a 38 MB autoload query on a site whose admin took nine
seconds to load. Paid plugins measure autoload size inside
WordPress, and cleaners delete live inside WordPress, so
this tool audits the options export offline, before
anything is touched, and ranks what to clean first.

## Install

Requires Python 3.9 or newer. No dependencies beyond the
standard library.

```bash
pip install wp-autoload-doctor
```

Or run it straight from the source checkout:

```bash
python3 wp_autoload_doctor.py examples/options.csv
```

## Input format

A CSV export with a header row, one row per option.
Columns used: `option_name` (or `option`, `name`),
`value_size_bytes` (or `value_size`, `size_bytes`, `size`),
`autoload` (or `autoload_flag`, `autoloaded`),
`last_updated` (or `last_updated_date`, `updated`,
`last_modified`, `modified`, `updated_date`),
`plugin_owner` (or `owner`, `plugin`), `value_preview`
(or `preview`, `value`), and `transient_expiry` (or
`expiry`, `transient_expiry_date`, `expiry_date`,
`transient_timeout`). Extra columns are ignored, so a full
wp_options export works as-is. A UTF-8 BOM header is
handled. Only `option_name` is required; the other columns
are optional, and the checks that need a missing column
are skipped.

The `autoload` column accepts yes, y, true, 1, on, auto, and
auto-on as autoloaded, and no, n, false, 0, off, auto-off,
and none as not autoloaded. An empty autoload field is treated as not
autoloaded, matching how WordPress treats a missing
autoload column.

The `transient_expiry` column holds the date a transient
expires, as an ISO 8601 date or datetime, or a common
day/month/year form. A transient is any option whose name
starts with `_transient_` or `_site_transient_`. A Unix
epoch timeout is not yet accepted, see good first issue 3.
Non-transient options ignore the expiry column entirely.

The `--active-plugins` file is a text file with one active
plugin slug per line. Blank lines and lines starting with
`#` are ignored. It is only needed for the orphaned option
check; without it, that check is skipped. See
`examples/active-plugins.txt`, which lists the five active
plugins of the sample site.

## Checks

| Rule | Severity | What it flags |
| ---- | -------- | ------------- |
| total-autoload-size | error | Total autoloaded size over `--max-total-kb` (default 800) |
| oversized-option | error | One autoloaded option over `--max-option-kb` (default 150) |
| expired-transient | error | Transient with autoload on whose expiry date has passed |
| duplicate-option | error | Option name already used, ignoring case |
| malformed-row | error | Row with the wrong number of fields, skipped |
| missing-option-name | error | Row with no option name, skipped |
| invalid-size | error | Value size that is not a non-negative whole number |
| invalid-date | error | Last updated or expiry date that cannot be read |
| invalid-autoload | error | Autoload value that is not a readable yes or no |
| orphaned-option | warning | Option prefix matches no active plugin and no known core option |
| stale-option | warning | Autoloaded option not updated in more than `--stale-days` (default 365) |
| empty-autoloaded-option | warning | Autoloaded option with a value size of 0 bytes |
| transient-expiry-unknown | warning | Transient with autoload on and no expiry recorded |

## Example: sample audit

```bash
python3 wp_autoload_doctor.py examples/options.csv \
  --active-plugins examples/active-plugins.txt --as-of 2026-12-04
```

```
ERROR [invalid-size] bad_size_option: value_size_bytes 'not-a-number' is not a valid non-negative whole number, so the size checks were skipped for this option
ERROR [invalid-date] bad_date_option: last_updated 'not-a-date' is not a readable date
ERROR [malformed-row] row 22: row has 3 fields but the header has 7, so the row was skipped
ERROR [missing-option-name] row 23: row has no option name, so it was skipped
ERROR [invalid-autoload] weird_autoload_flag: autoload 'maybe' is not a readable yes or no value, so the option was treated as not autoloaded
ERROR [oversized-option] woocommerce_settings: autoloaded option is 240.0 KB, over the 150 KB single option limit, so it is loaded in full on every request
ERROR [oversized-option] wpseo_options: autoloaded option is 176.0 KB, over the 150 KB single option limit, so it is loaded in full on every request
ERROR [expired-transient] _transient_wc_cart_9f2a: transient expired 2026-11-20 but is still stored with autoload on, so a dead value is loaded on every request
WARNING [stale-option] _transient_timeout_old_plugin: autoloaded option last updated 2025-01-10, 693.0 days ago, more than the 365 day stale threshold, so it may belong to a plugin that is long gone
ERROR [expired-transient] _transient_timeout_old_plugin: transient expired 2025-02-01 but is still stored with autoload on, so a dead value is loaded on every request
WARNING [stale-option] old_plugin_settings: autoloaded option last updated 2023-05-01, 1313.0 days ago, more than the 365 day stale threshold, so it may belong to a plugin that is long gone
WARNING [orphaned-option] old_plugin_settings: option prefix 'old' matches no active plugin and no known WordPress core option, so it may be left over from a deleted plugin
WARNING [stale-option] deleted_plugin_data: autoloaded option last updated 2024-02-14, 1024.0 days ago, more than the 365 day stale threshold, so it may belong to a plugin that is long gone
WARNING [orphaned-option] deleted_plugin_data: option prefix 'deleted' matches no active plugin and no known WordPress core option, so it may be left over from a deleted plugin
WARNING [empty-autoloaded-option] my_custom_option: autoloaded option has a value size of 0 bytes, so it is loaded on every request for nothing
WARNING [orphaned-option] my_custom_option: option prefix 'my' matches no active plugin and no known WordPress core option, so it may be left over from a deleted plugin
WARNING [orphaned-option] transients_cleanup_log: option prefix 'transients' matches no active plugin and no known WordPress core option, so it may be left over from a deleted plugin
WARNING [orphaned-option] big_noautoload_blob: option prefix 'big' matches no active plugin and no known WordPress core option, so it may be left over from a deleted plugin
WARNING [stale-option] woocommerce_stale_small: autoloaded option last updated 2024-06-01, 916.0 days ago, more than the 365 day stale threshold, so it may belong to a plugin that is long gone
WARNING [transient-expiry-unknown] _transient_no_expiry_recorded: transient is stored with autoload on but no expiry is recorded, so its lifetime cannot be confirmed
WARNING [orphaned-option] bad_size_option: option prefix 'bad' matches no active plugin and no known WordPress core option, so it may be left over from a deleted plugin
WARNING [orphaned-option] bad_date_option: option prefix 'bad' matches no active plugin and no known WordPress core option, so it may be left over from a deleted plugin
WARNING [orphaned-option] weird_autoload_flag: option prefix 'weird' matches no active plugin and no known WordPress core option, so it may be left over from a deleted plugin
ERROR [oversized-option] jetpack_options: autoloaded option is 196.0 KB, over the 150 KB single option limit, so it is loaded in full on every request
WARNING [orphaned-option] jetpack_options: option prefix 'jetpack' matches no active plugin and no known WordPress core option, so it may be left over from a deleted plugin
WARNING [orphaned-option] updraftplus_settings: option prefix 'updraftplus' matches no active plugin and no known WordPress core option, so it may be left over from a deleted plugin
WARNING [orphaned-option] wc_admin_notes: option prefix 'wc' matches no active plugin and no known WordPress core option, so it may be left over from a deleted plugin
ERROR [total-autoload-size] total: total autoloaded size is 1213.1 KB, over the 800 KB Site Health critical threshold, so every request loads this much into memory
ERROR [duplicate-option] WOOCommerce_Settings: option name 'WOOCommerce_Settings' is already used by option woocommerce_settings, so the two rows are the same option recorded twice

Options: 28, findings: 29, errors: 12, warnings: 17
Autoloaded: 24, not autoloaded: 4, total autoload: 1213.1 KB of 800 KB limit
Not autoloaded total: 1025.5 KB, oversized options: 3, expired transients: 2, orphaned options: 11, stale options: 4, empty autoloaded: 1, duplicate options: 1

Top offenders:
option                              size KB last updated findings
woocommerce_settings                  240.0   2026-11-01        1
jetpack_options                       196.0   2026-10-20        2
wpseo_options                         176.0   2026-10-15        1
woocommerce_boundary_size             150.0   2026-11-20        0
deleted_plugin_data                   128.0   2024-02-14        2
elementor_global_css                  100.0   2026-11-10        0
wordfence_options                      96.0   2026-11-18        0
old_plugin_settings                    64.0   2023-05-01        2
updraftplus_settings                   40.0   2026-11-15        1
contact_form_7_settings                 8.0   2026-11-05        0
```

The sample file holds 30 rows. Two are skipped (row 22 is
malformed, row 23 has no option name), so 28 options are
audited: 24 autoloaded and 4 not. The headline cases are
woocommerce_settings at 240.0 KB, jetpack_options at
196.0 KB from a plugin that is not active, and the
1,024.0 KB big_noautoload_blob, which is not counted in
the autoload total because autoload is off. The two
boundary rows pass on purpose: woocommerce_boundary_size
is exactly 150 KB, and woocommerce_boundary_stale was
updated exactly 365 days before the audit date.

Without the `--active-plugins` file the orphan check is
skipped, and the same file reports fewer findings:

```bash
python3 wp_autoload_doctor.py examples/options.csv --as-of 2026-12-04
```

```
Options: 28, findings: 18, errors: 12, warnings: 6
Autoloaded: 24, not autoloaded: 4, total autoload: 1213.1 KB of 800 KB limit
Not autoloaded total: 1025.5 KB, oversized options: 3, expired transients: 2, orphaned options: 0, stale options: 4, empty autoloaded: 1, duplicate options: 1
```

## Example: clean run

`examples/clean.csv` holds six healthy options, all
autoloaded, all updated within the last month, with a
total autoload of 18.1 KB. It passes at the default
"now" on 2026-12-04 as well as with the pinned date.

```bash
python3 wp_autoload_doctor.py examples/clean.csv --as-of 2026-12-04
```

```

Options: 6, findings: 0, errors: 0, warnings: 0
Autoloaded: 6, not autoloaded: 0, total autoload: 18.1 KB of 800 KB limit
Not autoloaded total: 0.0 KB, oversized options: 0, expired transients: 0, orphaned options: 0, stale options: 0, empty autoloaded: 0, duplicate options: 0

Top offenders:
option                              size KB last updated findings
wpseo_options                           8.0   2026-11-10        0
_site_transient_update_plugins          4.0   2026-11-30        0
woocommerce_settings                    4.0   2026-11-15        0
elementor_global_css                    2.0   2026-11-18        0
siteurl                                 0.0   2026-11-20        0
blogname                                0.0   2026-11-20        0

All options clean.
```

## Example: warnings only

`examples/warnings-only.csv` holds one stale option, one
empty autoloaded option, and one transient with no expiry
recorded: 3 findings, 0 errors, 3 warnings. It passes
`--check` and fails `--check --strict`.

```bash
python3 wp_autoload_doctor.py examples/warnings-only.csv --as-of 2026-12-04 --check
```

```
WARNING [stale-option] woocommerce_stale_small: autoloaded option last updated 2024-06-01, 916.0 days ago, more than the 365 day stale threshold, so it may belong to a plugin that is long gone
WARNING [empty-autoloaded-option] my_custom_option: autoloaded option has a value size of 0 bytes, so it is loaded on every request for nothing
WARNING [transient-expiry-unknown] _transient_no_expiry_recorded: transient is stored with autoload on but no expiry is recorded, so its lifetime cannot be confirmed

Options: 4, findings: 3, errors: 0, warnings: 3
Autoloaded: 4, not autoloaded: 0, total autoload: 2.0 KB of 800 KB limit
Not autoloaded total: 0.0 KB, oversized options: 0, expired transients: 0, orphaned options: 0, stale options: 1, empty autoloaded: 1, duplicate options: 0

Top offenders:
option                              size KB last updated findings
_transient_no_expiry_recorded           1.0   2026-11-28        1
woocommerce_stale_small                 1.0   2024-06-01        1
siteurl                                 0.0   2026-11-20        0
my_custom_option                        0.0   2026-11-28        1
```

Exit code 0 with `--check`, exit code 1 with
`--check --strict`.

## Example: flag variations

Raising the total limit clears only the total-size error:

```bash
python3 wp_autoload_doctor.py examples/options.csv \
  --active-plugins examples/active-plugins.txt --as-of 2026-12-04 \
  --max-total-kb 2000
```

```
Options: 28, findings: 28, errors: 11, warnings: 17
Autoloaded: 24, not autoloaded: 4, total autoload: 1213.1 KB of 2000 KB limit
Not autoloaded total: 1025.5 KB, oversized options: 3, expired transients: 2, orphaned options: 11, stale options: 4, empty autoloaded: 1, duplicate options: 1
```

Raising the single-option limit clears all three oversized
errors:

```bash
python3 wp_autoload_doctor.py examples/options.csv \
  --active-plugins examples/active-plugins.txt --as-of 2026-12-04 \
  --max-option-kb 250
```

```
Options: 28, findings: 26, errors: 9, warnings: 17
Autoloaded: 24, not autoloaded: 4, total autoload: 1213.1 KB of 800 KB limit
Not autoloaded total: 1025.5 KB, oversized options: 0, expired transients: 2, orphaned options: 11, stale options: 4, empty autoloaded: 1, duplicate options: 1
```

Lengthening the stale window clears all four stale warnings:

```bash
python3 wp_autoload_doctor.py examples/options.csv \
  --active-plugins examples/active-plugins.txt --as-of 2026-12-04 \
  --stale-days 2000
```

```
Options: 28, findings: 25, errors: 12, warnings: 13
Autoloaded: 24, not autoloaded: 4, total autoload: 1213.1 KB of 800 KB limit
Not autoloaded total: 1025.5 KB, oversized options: 3, expired transients: 2, orphaned options: 11, stale options: 0, empty autoloaded: 1, duplicate options: 1
```

## Flags

```bash
python3 wp_autoload_doctor.py options.csv [options]
cat options.csv | python3 wp_autoload_doctor.py
```

| Flag | Default | Meaning |
| ---- | ------- | ------- |
| `csv_file` | stdin | CSV file to audit, or `-` to read stdin |
| `--max-total-kb` | 800 | Total autoloaded size over this many KB is an error |
| `--max-option-kb` | 150 | One autoloaded option over this many KB is an error |
| `--stale-days` | 365 | Autoloaded option not updated in more than this many days is a warning |
| `--active-plugins` | none | Text file with one active plugin slug per line, for the orphan check |
| `--as-of` | now | Date to compare last updated and transient expiry dates against |
| `--json` | off | Emit JSON instead of text |
| `--check` | off | Exit 1 when any error is found |
| `--strict` | off | With `--check`, also exit 1 on warnings |
| `--out` | none | Write the report to a file instead of stdout |

Exit codes: 0 means the audit ran and, with `--check`,
no error was found; 1 means `--check` found an error
(or a warning with `--strict`); 2 means the input, the
`--as-of` date, or the `--active-plugins` file could not
be read.

## Judgment calls

* The total-size check counts only rows with autoload on
  and a valid size. A huge option with autoload off is not
  loaded on every request, so it is not part of the total
  and is not flagged as oversized either. The sample
  big_noautoload_blob is 1,024.0 KB with autoload off and
  contributes nothing to the 1213.1 KB total.
* Thresholds are strict: a total of exactly
  `--max-total-kb` passes, a single option of exactly
  `--max-option-kb` passes, and an option updated exactly
  `--stale-days` ago passes. A transient expiring exactly
  on the audit date passes, and one expiring the day
  before fails.
* The orphan prefix is the part of the option name before
  the first underscore or hyphen, lowercased. It matches
  an active plugin when it equals the plugin slug, or
  equals the first segment of the plugin slug, so
  contact_form_7_settings matches contact-form-7. Dashes
  and underscores are the same separator. A small built-in
  list of WordPress core option names and prefixes is
  never orphaned, and names starting with `_transient_` or
  `_site_transient_` are never orphaned. Without
  `--active-plugins` the check is skipped. A prefix that
  matches no plugin is a warning, not an error, because a
  custom option can legitimately belong to no plugin. The
  short prefix `wc` does not match `woocommerce` on
  purpose: the tool matches the first name segment
  exactly, so a plugin that stores options under a short
  prefix needs that prefix listed in the active plugins
  file, the way the sample lists `wpseo` for Yoast SEO.
* A transient is expired when its transient_expiry date is
  before the audit date. An expired transient stored with
  autoload on is an error, since the value is dead but
  still loaded on every request. A transient with autoload
  on and no expiry recorded is a warning, since its
  lifetime cannot be confirmed. A transient with autoload
  off is not flagged, and non-transient options ignore the
  expiry column entirely.
* An empty autoloaded option is one with autoload on and
  a value size of exactly 0 bytes. The value preview is
  not used for this check, because an export can hold a
  preview of a value whose size column is the authority.
* Duplicate option names are compared case-insensitively
  with surrounding whitespace stripped. Each duplicate is
  reported once, on the later row.
* Rows with a bad size or a bad date are reported as
  findings and still audited on the fields that did parse,
  so one bad row never crashes the run. A row with the
  wrong number of fields or no option name is reported and
  skipped.
* Dates are parsed defensively: ISO 8601 with or without a
  timezone, plus common day/month/year forms. A naive date
  is read as UTC.

## Tests

107 tests, covering every check, the boundary cases
(total exactly 800 KB passes and one byte over fails,
single option exactly 150 KB passes and one byte over
fails, stale exactly 365 days passes and 366 fails,
transient expiry exactly on the audit date passes and
the day before fails), malformed rows, the sample files
with their exact counts, and the CLI exit codes.

```bash
python3 -m unittest discover -s tests
python3 -m pytest tests/
```
