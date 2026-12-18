"""Tests for wp_autoload_doctor."""

import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout, redirect_stderr
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))

import wp_autoload_doctor as wad

AS_OF = datetime(2026, 12, 4, tzinfo=timezone.utc)

HEADER = ("option_name,value_size_bytes,autoload,last_updated,"
          "plugin_owner,value_preview,transient_expiry\n")

SAMPLE_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "examples", "options.csv")
CLEAN_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "examples", "clean.csv")
WARNINGS_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "examples", "warnings-only.csv")
PLUGINS_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "examples", "active-plugins.txt")


def make_row(name="woocommerce_settings", size="4096",
             autoload="yes", updated="2026-11-15", owner="WooCommerce",
             preview="{}", expiry=""):
    """Build one CSV data row."""
    return ",".join((name, size, autoload, updated, owner,
                     preview, expiry)) + "\n"


def parse_text(text, as_of=AS_OF):
    """Parse CSV text and return (options, findings)."""
    return wad.parse_csv(io.StringIO(text), as_of)


def audit_text(text, as_of=AS_OF, **kwargs):
    """Parse and audit CSV text, returning (options, findings)."""
    options, findings = parse_text(text, as_of)
    audit_findings, total = wad.audit(options, as_of, **kwargs)
    findings.extend(audit_findings)
    return options, findings, total


def findings_by_rule(findings, rule):
    """Return the findings with the given rule name."""
    return [item for item in findings if item.rule == rule]


class TestParseDate(unittest.TestCase):
    """Date parsing accepts the export formats and rejects junk."""

    def test_iso_date(self):
        self.assertEqual(wad.parse_date("2026-11-15"),
                         datetime(2026, 11, 15, tzinfo=timezone.utc))

    def test_iso_datetime(self):
        self.assertEqual(
            wad.parse_date("2026-11-15 10:30:00"),
            datetime(2026, 11, 15, 10, 30, tzinfo=timezone.utc))

    def test_iso_with_z(self):
        self.assertEqual(
            wad.parse_date("2026-11-15T10:30:00Z"),
            datetime(2026, 11, 15, 10, 30, tzinfo=timezone.utc))

    def test_iso_with_offset(self):
        parsed = wad.parse_date("2026-11-15T10:30:00+02:00")
        self.assertEqual(parsed.hour, 10)
        self.assertIsNotNone(parsed.tzinfo)

    def test_day_month_year(self):
        self.assertEqual(wad.parse_date("15/11/2026"),
                         datetime(2026, 11, 15, tzinfo=timezone.utc))

    def test_empty_returns_none(self):
        self.assertIsNone(wad.parse_date(""))
        self.assertIsNone(wad.parse_date("   "))
        self.assertIsNone(wad.parse_date(None))

    def test_invalid_returns_none(self):
        self.assertIsNone(wad.parse_date("not-a-date"))
        self.assertIsNone(wad.parse_date("2026-13-40"))
        self.assertIsNone(wad.parse_date("yesterday"))


class TestParseSize(unittest.TestCase):
    """Size parsing accepts whole bytes and rejects bad values."""

    def test_plain_number(self):
        self.assertEqual(wad.parse_size("4096"), (4096, True))

    def test_with_commas(self):
        self.assertEqual(wad.parse_size("1,048,576"),
                         (1048576, True))

    def test_zero(self):
        self.assertEqual(wad.parse_size("0"), (0, True))

    def test_empty_is_valid_none(self):
        self.assertEqual(wad.parse_size(""), (None, True))
        self.assertEqual(wad.parse_size(None), (None, True))

    def test_text_is_invalid(self):
        self.assertEqual(wad.parse_size("not-a-number"),
                         (None, False))

    def test_float_is_invalid(self):
        self.assertEqual(wad.parse_size("4096.5"), (None, False))

    def test_negative_is_invalid(self):
        self.assertEqual(wad.parse_size("-100"), (None, False))


class TestParseAutoload(unittest.TestCase):
    """Autoload flag parsing accepts the common spellings."""

    def test_yes_values(self):
        for text in ("yes", "Yes", "YES", "y", "true", "True",
                     "1", "on", "ON"):
            self.assertEqual(wad.parse_autoload(text), (True, True))

    def test_no_values(self):
        for text in ("no", "No", "n", "false", "False", "0",
                     "off", "none"):
            self.assertEqual(wad.parse_autoload(text), (False, True))

    def test_empty_is_valid_false(self):
        self.assertEqual(wad.parse_autoload(""), (False, True))
        self.assertEqual(wad.parse_autoload(None), (False, True))

    def test_other_values_invalid(self):
        self.assertEqual(wad.parse_autoload("maybe"),
                         (False, False))
        self.assertEqual(wad.parse_autoload("sometimes"),
                         (False, False))


class TestParseCsv(unittest.TestCase):
    """CSV parsing handles headers, aliases, and bad rows."""

    def test_minimal_header(self):
        options, findings = parse_text("option_name\nsiteurl\n")
        self.assertEqual(len(options), 1)
        self.assertEqual(options[0]["name"], "siteurl")
        self.assertEqual(findings, [])

    def test_alias_columns(self):
        text = ("name,size,autoload_flag,updated,owner,preview,"
                "expiry\n"
                "siteurl,45,yes,2026-11-20,WordPress core,"
                "https://example.com,\n")
        options, findings = parse_text(text)
        self.assertEqual(len(options), 1)
        self.assertEqual(options[0]["size_bytes"], 45)
        self.assertTrue(options[0]["autoload"])
        self.assertEqual(options[0]["plugin_owner"],
                         "WordPress core")
        self.assertEqual(findings, [])

    def test_bom_header(self):
        text = "\ufeff" + HEADER + make_row()
        options, findings = parse_text(text)
        self.assertEqual(len(options), 1)
        self.assertEqual(findings, [])

    def test_extra_columns_ignored(self):
        text = (HEADER.rstrip("\n") + ",extra_column\n"
                + make_row().rstrip("\n") + ",ignored\n")
        options, findings = parse_text(text)
        self.assertEqual(len(options), 1)
        self.assertEqual(findings, [])

    def test_blank_lines_skipped(self):
        text = HEADER + "\n" + make_row() + "\n"
        options, findings = parse_text(text)
        self.assertEqual(len(options), 1)
        self.assertEqual(findings, [])

    def test_malformed_row_skipped_and_reported(self):
        text = HEADER + make_row() + "short_row,1024,yes\n"
        options, findings = parse_text(text)
        self.assertEqual(len(options), 1)
        malformed = findings_by_rule(findings, "malformed-row")
        self.assertEqual(len(malformed), 1)
        self.assertEqual(malformed[0].severity, "error")
        self.assertIn("3 fields", malformed[0].message)

    def test_missing_name_row_skipped(self):
        text = HEADER + make_row() + make_row(name="")
        options, findings = parse_text(text)
        self.assertEqual(len(options), 1)
        missing = findings_by_rule(findings,
                                   "missing-option-name")
        self.assertEqual(len(missing), 1)

    def test_invalid_size_reported_row_kept(self):
        text = HEADER + make_row(size="not-a-number")
        options, findings = parse_text(text)
        self.assertEqual(len(options), 1)
        self.assertIsNone(options[0]["size_bytes"])
        invalid = findings_by_rule(findings, "invalid-size")
        self.assertEqual(len(invalid), 1)
        self.assertEqual(invalid[0].severity, "error")

    def test_invalid_date_reported_row_kept(self):
        text = HEADER + make_row(updated="not-a-date")
        options, findings = parse_text(text)
        self.assertEqual(len(options), 1)
        self.assertIsNone(options[0]["last_updated"])
        invalid = findings_by_rule(findings, "invalid-date")
        self.assertEqual(len(invalid), 1)

    def test_invalid_autoload_reported_row_kept(self):
        text = HEADER + make_row(autoload="maybe")
        options, findings = parse_text(text)
        self.assertEqual(len(options), 1)
        self.assertFalse(options[0]["autoload"])
        invalid = findings_by_rule(findings, "invalid-autoload")
        self.assertEqual(len(invalid), 1)

    def test_empty_input_raises(self):
        with self.assertRaises(ValueError):
            parse_text("")

    def test_missing_name_column_raises(self):
        with self.assertRaises(ValueError):
            parse_text("size_bytes,autoload\n4096,yes\n")

    def test_expiry_date_parsed(self):
        text = HEADER + make_row(
            name="_transient_test", expiry="2026-11-20")
        options, findings = parse_text(text)
        self.assertEqual(options[0]["transient_expiry"],
                         datetime(2026, 11, 20, tzinfo=timezone.utc))
        self.assertEqual(findings, [])


class TestTotalAutoload(unittest.TestCase):
    """Total autoload size check counts autoloaded rows only."""

    def test_total_over_threshold_is_error(self):
        text = HEADER + make_row(size="819200") + make_row(
            name="woocommerce_other", size="1024")
        options, findings, total = audit_text(text)
        over = findings_by_rule(findings, "total-autoload-size")
        self.assertEqual(len(over), 1)
        self.assertEqual(over[0].severity, "error")
        self.assertEqual(total, 820224)

    def test_total_exactly_at_threshold_passes(self):
        text = HEADER + make_row(size=str(800 * 1024))
        options, findings, total = audit_text(text)
        self.assertEqual(total, 800 * 1024)
        self.assertEqual(findings_by_rule(
            findings, "total-autoload-size"), [])

    def test_total_one_byte_over_fails(self):
        text = HEADER + make_row(size=str(800 * 1024 + 1))
        options, findings, total = audit_text(text)
        self.assertEqual(len(findings_by_rule(
            findings, "total-autoload-size")), 1)

    def test_non_autoloaded_size_not_counted(self):
        text = HEADER + make_row(size="1048576", autoload="no")
        options, findings, total = audit_text(text)
        self.assertEqual(total, 0)
        self.assertEqual(findings_by_rule(
            findings, "total-autoload-size"), [])

    def test_invalid_size_not_counted(self):
        text = HEADER + make_row(size="not-a-number")
        options, findings, total = audit_text(text)
        self.assertEqual(total, 0)

    def test_custom_threshold(self):
        text = HEADER + make_row(size="102400")
        options, findings, total = audit_text(
            text, max_total_kb=50)
        self.assertEqual(len(findings_by_rule(
            findings, "total-autoload-size")), 1)
        options, findings, total = audit_text(
            text, max_total_kb=200)
        self.assertEqual(findings_by_rule(
            findings, "total-autoload-size"), [])


class TestOversizedOption(unittest.TestCase):
    """Single autoloaded option size check."""

    def test_over_limit_is_error(self):
        text = HEADER + make_row(size="153601")
        options, findings, total = audit_text(text)
        over = findings_by_rule(findings, "oversized-option")
        self.assertEqual(len(over), 1)
        self.assertEqual(over[0].severity, "error")
        self.assertIn("150.0 KB", over[0].message)

    def test_exactly_at_limit_passes(self):
        text = HEADER + make_row(size=str(150 * 1024))
        options, findings, total = audit_text(text)
        self.assertEqual(findings_by_rule(
            findings, "oversized-option"), [])

    def test_one_byte_over_fails(self):
        text = HEADER + make_row(size=str(150 * 1024 + 1))
        options, findings, total = audit_text(text)
        self.assertEqual(len(findings_by_rule(
            findings, "oversized-option")), 1)

    def test_non_autoloaded_not_flagged(self):
        text = HEADER + make_row(size="1048576", autoload="no")
        options, findings, total = audit_text(text)
        self.assertEqual(findings_by_rule(
            findings, "oversized-option"), [])

    def test_custom_limit(self):
        text = HEADER + make_row(size="204800")
        options, findings, total = audit_text(
            text, max_option_kb=100)
        self.assertEqual(len(findings_by_rule(
            findings, "oversized-option")), 1)
        options, findings, total = audit_text(
            text, max_option_kb=250)
        self.assertEqual(findings_by_rule(
            findings, "oversized-option"), [])


class TestStaleOption(unittest.TestCase):
    """Stale autoloaded option check."""

    def test_stale_is_warning(self):
        text = HEADER + make_row(updated="2024-06-01")
        options, findings, total = audit_text(text)
        stale = findings_by_rule(findings, "stale-option")
        self.assertEqual(len(stale), 1)
        self.assertEqual(stale[0].severity, "warning")

    def test_exactly_at_threshold_passes(self):
        text = HEADER + make_row(updated="2025-12-04")
        options, findings, total = audit_text(text)
        self.assertEqual(findings_by_rule(
            findings, "stale-option"), [])

    def test_one_day_over_fails(self):
        text = HEADER + make_row(updated="2025-12-03")
        options, findings, total = audit_text(text)
        self.assertEqual(len(findings_by_rule(
            findings, "stale-option")), 1)

    def test_recent_passes(self):
        text = HEADER + make_row(updated="2026-11-15")
        options, findings, total = audit_text(text)
        self.assertEqual(findings_by_rule(
            findings, "stale-option"), [])

    def test_non_autoloaded_not_flagged(self):
        text = HEADER + make_row(updated="2024-06-01",
                                 autoload="no")
        options, findings, total = audit_text(text)
        self.assertEqual(findings_by_rule(
            findings, "stale-option"), [])

    def test_missing_date_not_flagged(self):
        text = HEADER + make_row(updated="")
        options, findings, total = audit_text(text)
        self.assertEqual(findings_by_rule(
            findings, "stale-option"), [])

    def test_custom_stale_days(self):
        text = HEADER + make_row(updated="2026-06-01")
        options, findings, total = audit_text(
            text, stale_days=100)
        self.assertEqual(len(findings_by_rule(
            findings, "stale-option")), 1)
        options, findings, total = audit_text(
            text, stale_days=365)
        self.assertEqual(findings_by_rule(
            findings, "stale-option"), [])


class TestEmptyAutoloaded(unittest.TestCase):
    """Empty autoloaded option check."""

    def test_zero_size_autoloaded_is_warning(self):
        text = HEADER + make_row(size="0")
        options, findings, total = audit_text(text)
        empty = findings_by_rule(
            findings, "empty-autoloaded-option")
        self.assertEqual(len(empty), 1)
        self.assertEqual(empty[0].severity, "warning")

    def test_zero_size_not_autoloaded_passes(self):
        text = HEADER + make_row(size="0", autoload="no")
        options, findings, total = audit_text(text)
        self.assertEqual(findings_by_rule(
            findings, "empty-autoloaded-option"), [])

    def test_one_byte_passes(self):
        text = HEADER + make_row(size="1")
        options, findings, total = audit_text(text)
        self.assertEqual(findings_by_rule(
            findings, "empty-autoloaded-option"), [])

    def test_missing_size_passes(self):
        text = HEADER + make_row(size="")
        options, findings, total = audit_text(text)
        self.assertEqual(findings_by_rule(
            findings, "empty-autoloaded-option"), [])


class TestDuplicates(unittest.TestCase):
    """Duplicate option name detection ignores case."""

    def test_exact_duplicate(self):
        text = HEADER + make_row() + make_row()
        options, findings, total = audit_text(text)
        dupes = findings_by_rule(findings, "duplicate-option")
        self.assertEqual(len(dupes), 1)
        self.assertEqual(dupes[0].severity, "error")

    def test_case_insensitive_duplicate(self):
        text = HEADER + make_row() + make_row(
            name="WOOCommerce_Settings")
        options, findings, total = audit_text(text)
        self.assertEqual(len(findings_by_rule(
            findings, "duplicate-option")), 1)

    def test_whitespace_duplicate(self):
        text = HEADER + make_row() + make_row(
            name="  woocommerce_settings  ")
        options, findings, total = audit_text(text)
        self.assertEqual(len(findings_by_rule(
            findings, "duplicate-option")), 1)

    def test_three_copies_flagged_twice(self):
        text = HEADER + make_row() + make_row() + make_row()
        options, findings, total = audit_text(text)
        self.assertEqual(len(findings_by_rule(
            findings, "duplicate-option")), 2)

    def test_different_names_pass(self):
        text = HEADER + make_row() + make_row(
            name="woocommerce_other")
        options, findings, total = audit_text(text)
        self.assertEqual(findings_by_rule(
            findings, "duplicate-option"), [])


class TestTransients(unittest.TestCase):
    """Expired transient detection uses the expiry column."""

    def test_epoch_seconds_and_invalid_expiry(self):
        text = (HEADER
                + make_row(name="_transient_old", expiry="1765324800")
                + make_row(name="_transient_next", expiry="1798761600")
                + make_row(name="_transient_bad", expiry="bad"))
        options, findings, total = audit_text(text)
        for option, seconds in zip(options, (1765324800, 1798761600)):
            self.assertEqual(option["transient_expiry"],
                             datetime.fromtimestamp(seconds, timezone.utc))
        self.assertEqual(len(findings_by_rule(
            findings, "expired-transient")), 1)
        self.assertEqual(len(findings_by_rule(
            findings, "invalid-date")), 1)

    def test_expired_transient_is_error(self):
        text = HEADER + make_row(
            name="_transient_wc_cart", expiry="2026-11-20")
        options, findings, total = audit_text(text)
        expired = findings_by_rule(
            findings, "expired-transient")
        self.assertEqual(len(expired), 1)
        self.assertEqual(expired[0].severity, "error")

    def test_site_transient_also_checked(self):
        text = HEADER + make_row(
            name="_site_transient_update_plugins",
            expiry="2026-01-01")
        options, findings, total = audit_text(text)
        self.assertEqual(len(findings_by_rule(
            findings, "expired-transient")), 1)

    def test_future_expiry_passes(self):
        text = HEADER + make_row(
            name="_transient_wc_cart", expiry="2027-01-01")
        options, findings, total = audit_text(text)
        self.assertEqual(findings_by_rule(
            findings, "expired-transient"), [])

    def test_expiry_exactly_as_of_passes(self):
        text = HEADER + make_row(
            name="_transient_wc_cart", expiry="2026-12-04")
        options, findings, total = audit_text(text)
        self.assertEqual(findings_by_rule(
            findings, "expired-transient"), [])

    def test_expiry_day_before_as_of_fails(self):
        text = HEADER + make_row(
            name="_transient_wc_cart", expiry="2026-12-03")
        options, findings, total = audit_text(text)
        self.assertEqual(len(findings_by_rule(
            findings, "expired-transient")), 1)

    def test_no_expiry_is_warning(self):
        text = HEADER + make_row(name="_transient_wc_cart")
        options, findings, total = audit_text(text)
        unknown = findings_by_rule(
            findings, "transient-expiry-unknown")
        self.assertEqual(len(unknown), 1)
        self.assertEqual(unknown[0].severity, "warning")
        self.assertEqual(findings_by_rule(
            findings, "expired-transient"), [])

    def test_non_autoloaded_transient_not_flagged(self):
        text = HEADER + make_row(
            name="_transient_wc_cart", autoload="no",
            expiry="2026-01-01")
        options, findings, total = audit_text(text)
        self.assertEqual(findings_by_rule(
            findings, "expired-transient"), [])
        self.assertEqual(findings_by_rule(
            findings, "transient-expiry-unknown"), [])

    def test_non_transient_ignores_expiry(self):
        text = HEADER + make_row(expiry="2020-01-01")
        options, findings, total = audit_text(text)
        self.assertEqual(findings_by_rule(
            findings, "expired-transient"), [])
        self.assertEqual(findings_by_rule(
            findings, "transient-expiry-unknown"), [])

    def test_transient_name_case_insensitive(self):
        text = HEADER + make_row(
            name="_TRANSIENT_WC_CART", expiry="2026-01-01")
        options, findings, total = audit_text(text)
        self.assertEqual(len(findings_by_rule(
            findings, "expired-transient")), 1)


class TestOrphans(unittest.TestCase):
    """Orphaned option detection via the active plugins file."""

    def test_no_plugins_file_skips_check(self):
        text = HEADER + make_row(name="old_plugin_settings")
        options, findings, total = audit_text(text)
        self.assertEqual(findings_by_rule(
            findings, "orphaned-option"), [])

    def test_matching_prefix_passes(self):
        text = HEADER + make_row(name="woocommerce_settings")
        plugins = {"woocommerce"}
        options, findings, total = audit_text(
            text, active_plugins=plugins)
        self.assertEqual(findings_by_rule(
            findings, "orphaned-option"), [])

    def test_first_segment_matches_multiword_slug(self):
        text = HEADER + make_row(name="contact_form_7_settings")
        plugins = {"contact-form-7"}
        options, findings, total = audit_text(
            text, active_plugins=plugins)
        self.assertEqual(findings_by_rule(
            findings, "orphaned-option"), [])

    def test_unknown_prefix_is_warning(self):
        text = HEADER + make_row(name="old_plugin_settings")
        plugins = {"woocommerce"}
        options, findings, total = audit_text(
            text, active_plugins=plugins)
        orphan = findings_by_rule(findings, "orphaned-option")
        self.assertEqual(len(orphan), 1)
        self.assertEqual(orphan[0].severity, "warning")
        self.assertIn("'old'", orphan[0].message)

    def test_core_option_never_orphaned(self):
        text = HEADER + make_row(name="siteurl")
        plugins = {"woocommerce"}
        options, findings, total = audit_text(
            text, active_plugins=plugins)
        self.assertEqual(findings_by_rule(
            findings, "orphaned-option"), [])

    def test_transient_never_orphaned(self):
        text = HEADER + make_row(
            name="_transient_wc_cart", expiry="2027-01-01")
        plugins = {"woocommerce"}
        options, findings, total = audit_text(
            text, active_plugins=plugins)
        self.assertEqual(findings_by_rule(
            findings, "orphaned-option"), [])

    def test_short_prefix_does_not_match_long_slug(self):
        text = HEADER + make_row(name="wc_admin_notes")
        plugins = {"woocommerce"}
        options, findings, total = audit_text(
            text, active_plugins=plugins)
        self.assertEqual(len(findings_by_rule(
            findings, "orphaned-option")), 1)

    def test_dash_underscore_equivalence(self):
        text = HEADER + make_row(name="contact-form-7-settings")
        plugins = {"contact_form_7"}
        options, findings, total = audit_text(
            text, active_plugins=plugins)
        self.assertEqual(findings_by_rule(
            findings, "orphaned-option"), [])

    def test_orphan_applies_to_non_autoloaded_too(self):
        text = HEADER + make_row(name="old_plugin_settings",
                                 autoload="no")
        plugins = {"woocommerce"}
        options, findings, total = audit_text(
            text, active_plugins=plugins)
        self.assertEqual(len(findings_by_rule(
            findings, "orphaned-option")), 1)


class TestActivePluginsFile(unittest.TestCase):
    """Active plugins file loading."""

    def test_loads_slugs(self):
        plugins = wad.load_active_plugins(PLUGINS_PATH)
        self.assertIn("woocommerce", plugins)
        self.assertIn("wpseo", plugins)
        self.assertIn("contact-form-7", plugins)
        self.assertEqual(len(plugins), 5)

    def test_missing_file_raises(self):
        with self.assertRaises(ValueError):
            wad.load_active_plugins("/no/such/file.txt")

    def test_comments_and_blanks_ignored(self):
        with tempfile.NamedTemporaryFile(
                "w", suffix=".txt", delete=False) as handle:
            handle.write("# comment\n\nWooCommerce\n\n# another\n")
            path = handle.name
        try:
            plugins = wad.load_active_plugins(path)
        finally:
            os.unlink(path)
        self.assertEqual(plugins, {"woocommerce"})


class TestHelpers(unittest.TestCase):
    """Small helpers behave as documented."""

    def test_option_prefix(self):
        self.assertEqual(wad.option_prefix("woocommerce_settings"),
                         "woocommerce")
        self.assertEqual(wad.option_prefix("contact-form-7-x"),
                         "contact")
        self.assertEqual(wad.option_prefix("_transient_x"), "")
        self.assertEqual(wad.option_prefix("SITEURL"), "siteurl")

    def test_is_transient(self):
        self.assertTrue(wad.is_transient("_transient_foo"))
        self.assertTrue(wad.is_transient("_site_transient_bar"))
        self.assertFalse(wad.is_transient("transient_foo"))
        self.assertFalse(wad.is_transient("siteurl"))

    def test_prefix_matches_active(self):
        self.assertTrue(wad.prefix_matches_active(
            "woocommerce", {"woocommerce"}))
        self.assertTrue(wad.prefix_matches_active(
            "contact", {"contact-form-7"}))
        self.assertFalse(wad.prefix_matches_active(
            "wc", {"woocommerce"}))
        self.assertFalse(wad.prefix_matches_active(
            "jetpack", {"woocommerce"}))

    def test_fmt_kb(self):
        self.assertEqual(wad.fmt_kb(1024), "1.0")
        self.assertEqual(wad.fmt_kb(1536), "1.5")


class TestSummaryAndRender(unittest.TestCase):
    """Summary counts and report rendering."""

    def test_summary_counts(self):
        text = HEADER + make_row(size="204800") + make_row(
            name="woocommerce_other", size="1024",
            updated="2024-06-01")
        options, findings, total = audit_text(text)
        summary = wad.summarize(options, findings, AS_OF, total,
                                800)
        self.assertEqual(summary["options"], 2)
        self.assertEqual(summary["autoloaded"], 2)
        self.assertEqual(summary["oversized_options"], 1)
        self.assertEqual(summary["stale_options"], 1)
        self.assertAlmostEqual(summary["total_autoload_kb"],
                              201.0)
        self.assertEqual(len(summary["top_offenders"]), 2)
        self.assertEqual(summary["top_offenders"][0]["option"],
                         "woocommerce_settings")

    def test_top_offenders_limited_to_ten(self):
        rows = "".join(
            make_row(name="woocommerce_opt_%02d" % i,
                     size=str(1024 * (i + 1)))
            for i in range(12))
        options, findings, total = audit_text(HEADER + rows)
        summary = wad.summarize(options, findings, AS_OF, total,
                                800)
        self.assertEqual(len(summary["top_offenders"]), 10)
        self.assertEqual(summary["top_offenders"][0]["option"],
                         "woocommerce_opt_11")

    def test_top_offenders_excludes_non_autoloaded(self):
        text = HEADER + make_row(size="1024") + make_row(
            name="big_blob", size="1048576", autoload="no")
        options, findings, total = audit_text(text)
        summary = wad.summarize(options, findings, AS_OF, total,
                                800)
        self.assertEqual(len(summary["top_offenders"]), 1)

    def test_json_render_round_trips(self):
        text = HEADER + make_row(size="204800")
        options, findings, total = audit_text(text)
        summary = wad.summarize(options, findings, AS_OF, total,
                                800)
        report = json.loads(wad.render_json(
            options, findings, summary))
        self.assertEqual(report["options"], 1)
        self.assertEqual(report["errors"], 1)
        self.assertEqual(report["findings"][0]["rule"],
                         "oversized-option")
        self.assertEqual(report["top_offenders"][0]["size_kb"],
                         200.0)

    def test_text_render_clean_message(self):
        options, findings, total = audit_text(HEADER + make_row())
        summary = wad.summarize(options, findings, AS_OF, total,
                                800)
        rendered = wad.render_text(options, findings, summary)
        self.assertIn("All options clean.", rendered)

    def test_finding_str(self):
        finding = wad.Finding("siteurl", "stale-option",
                              "warning", "old")
        self.assertEqual(str(finding),
                         "WARNING [stale-option] siteurl: old")
        self.assertEqual(finding.as_dict(), {
            "option": "siteurl", "rule": "stale-option",
            "severity": "warning", "message": "old"})


class TestSampleFiles(unittest.TestCase):
    """The shipped example files produce the documented counts."""

    def test_sample_counts(self):
        with open(SAMPLE_PATH, newline="",
                  encoding="utf-8-sig") as handle:
            options, findings = wad.parse_csv(handle, AS_OF)
        audit_findings, total = wad.audit(
            options, AS_OF,
            active_plugins=wad.load_active_plugins(PLUGINS_PATH))
        findings.extend(audit_findings)
        summary = wad.summarize(options, findings, AS_OF, total,
                                800)
        self.assertEqual(summary["options"], 28)
        self.assertEqual(summary["findings"], 29)
        self.assertEqual(summary["errors"], 12)
        self.assertEqual(summary["warnings"], 17)
        self.assertEqual(summary["autoloaded"], 24)
        self.assertEqual(summary["non_autoloaded"], 4)
        self.assertAlmostEqual(summary["total_autoload_kb"],
                              1213.1, places=1)
        self.assertEqual(summary["oversized_options"], 3)
        self.assertEqual(summary["expired_transients"], 2)
        self.assertEqual(summary["orphaned_options"], 11)
        self.assertEqual(summary["stale_options"], 4)
        self.assertEqual(summary["empty_autoloaded"], 1)
        self.assertEqual(summary["duplicate_options"], 1)
        self.assertEqual(summary["top_offenders"][0]["option"],
                         "woocommerce_settings")

    def test_sample_without_plugins_file(self):
        with open(SAMPLE_PATH, newline="",
                  encoding="utf-8-sig") as handle:
            options, findings = wad.parse_csv(handle, AS_OF)
        audit_findings, total = wad.audit(options, AS_OF)
        findings.extend(audit_findings)
        summary = wad.summarize(options, findings, AS_OF, total,
                                800)
        self.assertEqual(summary["findings"], 18)
        self.assertEqual(summary["errors"], 12)
        self.assertEqual(summary["warnings"], 6)
        self.assertEqual(summary["orphaned_options"], 0)

    def test_clean_file_passes(self):
        with open(CLEAN_PATH, newline="",
                  encoding="utf-8-sig") as handle:
            options, findings = wad.parse_csv(handle, AS_OF)
        audit_findings, total = wad.audit(options, AS_OF)
        findings.extend(audit_findings)
        self.assertEqual(findings, [])
        summary = wad.summarize(options, findings, AS_OF, total,
                                800)
        self.assertAlmostEqual(summary["total_autoload_kb"],
                              18.1, places=1)

    def test_warnings_only_file(self):
        with open(WARNINGS_PATH, newline="",
                  encoding="utf-8-sig") as handle:
            options, findings = wad.parse_csv(handle, AS_OF)
        audit_findings, total = wad.audit(options, AS_OF)
        findings.extend(audit_findings)
        self.assertEqual(len(findings), 3)
        self.assertEqual(sum(1 for item in findings
                             if item.severity == "error"), 0)
        self.assertEqual(sum(1 for item in findings
                             if item.severity == "warning"), 3)


class TestCli(unittest.TestCase):
    """CLI exit codes, output modes, and stdin."""

    def run_cli(self, argv):
        """Run main with captured output, return (code, out)."""
        buffer = io.StringIO()
        with redirect_stdout(buffer):
            code = wad.main(argv)
        return code, buffer.getvalue()

    def test_check_fails_on_errors(self):
        code, out = self.run_cli(
            [SAMPLE_PATH, "--as-of", "2026-12-04", "--check"])
        self.assertEqual(code, 1)

    def test_check_passes_clean(self):
        code, out = self.run_cli(
            [CLEAN_PATH, "--as-of", "2026-12-04", "--check"])
        self.assertEqual(code, 0)

    def test_no_check_always_zero(self):
        code, out = self.run_cli(
            [SAMPLE_PATH, "--as-of", "2026-12-04"])
        self.assertEqual(code, 0)

    def test_strict_fails_on_warnings(self):
        code, out = self.run_cli(
            [WARNINGS_PATH, "--as-of", "2026-12-04",
             "--check", "--strict"])
        self.assertEqual(code, 1)

    def test_check_passes_warnings_only(self):
        code, out = self.run_cli(
            [WARNINGS_PATH, "--as-of", "2026-12-04", "--check"])
        self.assertEqual(code, 0)

    def test_strict_without_check_is_zero(self):
        code, out = self.run_cli(
            [WARNINGS_PATH, "--as-of", "2026-12-04", "--strict"])
        self.assertEqual(code, 0)

    def test_json_output(self):
        code, out = self.run_cli(
            [SAMPLE_PATH, "--active-plugins", PLUGINS_PATH,
             "--as-of", "2026-12-04", "--json"])
        self.assertEqual(code, 0)
        report = json.loads(out)
        self.assertEqual(report["options"], 28)
        self.assertEqual(len(report["findings"]), 29)
        self.assertEqual(report["errors"], 12)

    def test_out_writes_file(self):
        with tempfile.NamedTemporaryFile(
                "w", suffix=".txt", delete=False) as handle:
            path = handle.name
        try:
            code, out = self.run_cli(
                [CLEAN_PATH, "--as-of", "2026-12-04",
                 "--out", path])
            self.assertEqual(code, 0)
            self.assertEqual(out, "")
            with open(path, encoding="utf-8") as handle:
                self.assertIn("All options clean.",
                              handle.read())
        finally:
            os.unlink(path)

    def test_missing_file_exit_2(self):
        buffer = io.StringIO()
        with redirect_stdout(buffer), redirect_stderr(buffer):
            code = wad.main(["/no/such/file.csv"])
        self.assertEqual(code, 2)

    def test_bad_as_of_exit_2(self):
        buffer = io.StringIO()
        with redirect_stdout(buffer), redirect_stderr(buffer):
            code = wad.main([CLEAN_PATH, "--as-of", "not-a-date"])
        self.assertEqual(code, 2)

    def test_missing_plugins_file_exit_2(self):
        buffer = io.StringIO()
        with redirect_stdout(buffer), redirect_stderr(buffer):
            code = wad.main([CLEAN_PATH, "--active-plugins",
                             "/no/such/plugins.txt"])
        self.assertEqual(code, 2)

    def test_flag_variations_change_counts(self):
        code, out = self.run_cli(
            [SAMPLE_PATH, "--active-plugins", PLUGINS_PATH,
             "--as-of", "2026-12-04", "--max-total-kb", "2000"])
        self.assertIn("findings: 28, errors: 11", out)
        code, out = self.run_cli(
            [SAMPLE_PATH, "--active-plugins", PLUGINS_PATH,
             "--as-of", "2026-12-04", "--max-option-kb", "250"])
        self.assertIn("findings: 26, errors: 9", out)
        code, out = self.run_cli(
            [SAMPLE_PATH, "--active-plugins", PLUGINS_PATH,
             "--as-of", "2026-12-04", "--stale-days", "2000"])
        self.assertIn("findings: 25, errors: 12", out)

    def test_stdin_dash(self):
        saved = sys.stdin
        try:
            sys.stdin = io.StringIO(HEADER + make_row())
            buffer = io.StringIO()
            with redirect_stdout(buffer):
                code = wad.main(["-", "--as-of", "2026-12-04"])
            self.assertEqual(code, 0)
            self.assertIn("All options clean.", buffer.getvalue())
        finally:
            sys.stdin = saved

    def test_stdin_default_no_argument(self):
        saved = sys.stdin
        try:
            sys.stdin = io.StringIO(HEADER + make_row())
            buffer = io.StringIO()
            with redirect_stdout(buffer):
                code = wad.main(["--as-of", "2026-12-04"])
            self.assertEqual(code, 0)
            self.assertIn("All options clean.", buffer.getvalue())
        finally:
            sys.stdin = saved


if __name__ == "__main__":
    unittest.main()
