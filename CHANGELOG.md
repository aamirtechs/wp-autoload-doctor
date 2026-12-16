# Changelog

## Unreleased

* Recognize WordPress auto, auto-on and auto-off option flags.

## 1.0.0 - 2026-12-04

Initial release.

* WordPress wp_options autoload audit over an options CSV
  export: total autoloaded size over --max-total-kb (default
  800, the Site Health critical threshold), single
  autoloaded options over --max-option-kb (default 150),
  orphaned options whose name prefix matches no active
  plugin (via an optional --active-plugins file), expired
  transients stored with autoload on, autoloaded options
  not updated in more than --stale-days (default 365),
  autoloaded options with empty values, duplicate option
  names ignoring case, and bad data.
* A top offenders table with the ten largest autoloaded
  options ranked by size, plus a total autoload summary
  with autoloaded and non-autoloaded counts and sizes.
* Thresholds are strict: a total of exactly --max-total-kb
  passes, a single option of exactly --max-option-kb
  passes, and an option updated exactly --stale-days ago
  passes. A transient expiring exactly on the audit date
  passes, and one expiring the day before fails.
* Judgment calls: the total-size check counts only rows
  with autoload on and a valid size, so a huge option with
  autoload off is not part of the total and is not flagged
  as oversized; the orphan prefix is the part of the
  option name before the first underscore or hyphen, and
  it matches an active plugin when it equals the plugin
  slug or its first segment, so contact_form_7_settings
  matches contact-form-7, while the short prefix wc does
  not match woocommerce; a small built-in list of
  WordPress core option names and prefixes is never
  orphaned, and transient names are never orphaned; the
  orphan check applies to every row, not only autoloaded
  ones, and is a warning, not an error; an expired
  transient is one whose transient_expiry date is before
  the audit date, and a transient with autoload on and no
  expiry recorded is a warning; an empty autoloaded
  option is one with a value size of exactly 0 bytes, and
  the value preview is not used for that check.
* Data quality checks: duplicate names compared
  case-insensitively with collapsed whitespace, malformed
  rows, invalid or missing sizes, invalid autoload values,
  invalid dates, and missing option names. A row with a
  bad size or date is reported and still audited on the
  fields that did parse; a row with the wrong number of
  fields or no option name is reported and skipped.
* Transient expiry is read from a transient_expiry column
  holding a date (ISO 8601 or a common day/month/year
  form). A Unix epoch timeout is not yet accepted, see
  good first issue 3.
* Text and --json output, --out file output, --as-of,
  --max-total-kb, --max-option-kb, --stale-days, and
  --active-plugins flags, CSV input from a file argument
  or stdin, and a --check CI gate that exits 1 on errors
  (and on warnings with --strict).
* Zero dependencies, Python 3.9 or newer.
