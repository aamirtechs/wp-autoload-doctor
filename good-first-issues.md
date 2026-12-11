# Good first issues

Seeded issues for new contributors. File each one on GitHub with
the `good first issue` and `help wanted` labels.

## 1. Add a per-plugin-owner summary table

Title: Show autoload size grouped by plugin owner

Description: After the summary lines and before the top
offenders table, print a table grouped by the plugin_owner
column (owner, options, autoloaded options, total autoload
KB, findings), ranked by total autoload KB largest first,
so a site owner can see which plugin is responsible for
the bloat. Options with no owner are grouped under
`(no owner)`. Options with an invalid size are counted in
the options column but contribute 0 KB.

Difficulty: Easy

Acceptance criteria: the table appears in text output with
the correct rows for the sample file (WooCommerce: 12
options, 399.5 KB autoload; (no owner): 2 options, 192.0 KB
autoload; WordPress core: 6 options, 5.6 KB autoload);
JSON output gains a matching `by_owner` list; a test
checks the table rows.

## 2. Add a share-of-total column to the top offenders table

Title: Show each offender's share of total autoload

Description: Add a `share` column to the top offenders
table showing each option's size as a percentage of the
total autoloaded size, so a site owner can see at a glance
whether one row or many rows cause the problem. The
percentage is shown with one decimal place. When the total
autoload is 0 KB, show 0.0 percent for every row.

Difficulty: Easy

Acceptance criteria: the sample file shows
woocommerce_settings at 19.8 percent of the 1213.1 KB
total and jetpack_options at 16.2 percent; the column
appears in text output and in JSON as `share_percent`; a
test checks the percentages for a small hand-built case.

## 3. Accept Unix epoch timeouts in transient_expiry

Title: Treat an epoch integer in transient_expiry as a date

Description: WordPress stores transient timeouts as Unix
epoch seconds, and some exports put that integer in the
transient_expiry column instead of a date. When the
transient_expiry value is a plain integer, treat it as a
Unix epoch timestamp in UTC instead of reporting an
invalid date. A date string keeps working exactly as
before, and a value that is neither a date nor an integer
is still reported as an invalid date.

Difficulty: Easy

Acceptance criteria: a transient with expiry `1765324800`
(2025-12-10) is expired against --as-of 2026-12-04, and
one with expiry `1798761600` (2027-01-01) is not; the
existing date forms still pass their tests; a test covers
both epoch values and the unchanged invalid-date case.

## 4. Add a --min-size-kb filter for the top offenders table

Title: Hide tiny options from the top offenders table

Description: Add a `--min-size-kb` flag (default 0) that
hides autoloaded options smaller than the given size from
the top offenders table, so a site with hundreds of small
options can focus the table on the rows that matter. The
filter affects only the table, never the findings, the
summary counts, or the total autoload size.

Difficulty: Easy

Acceptance criteria: the sample file with
`--min-size-kb 100` shows only woocommerce_settings,
jetpack_options, wpseo_options, woocommerce_boundary_size,
deleted_plugin_data, and elementor_global_css in the top
offenders table, in that order; the findings and summary
lines are unchanged; a test checks the filtered table.
