"""Behavioral tests for the deterministic offline recall ranker."""

import copy
import math
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pyramid.recall import rank  # noqa: E402


def record(
    identifier,
    text,
    *,
    scope="work",
    date="2026-01-01",
    pinned=None,
    confirmations=None,
):
    item = {
        "id": identifier,
        "text": text,
        "source": "fixture",
        "scope": scope,
        "date": date,
    }
    if pinned is not None:
        item["pinned"] = pinned
    if confirmations is not None:
        item["confirmations"] = confirmations
    return item


class RecallRankingTests(unittest.TestCase):
    def test_ranks_by_score_and_returns_fresh_float_copies(self):
        records = [
            record("one", "alpha only", date="2026-01-01"),
            record("both", "Alpha beta", date="2026-01-01"),
            record("none", "gamma", date="2026-01-01"),
        ]
        original = copy.deepcopy(records)

        result = rank(records, "alpha beta", "2026-01-01", "work")

        self.assertEqual([item["id"] for item in result], ["both", "one"])
        self.assertEqual(result[0]["score"], 1.0)
        self.assertEqual(result[1]["score"], 0.5)
        self.assertEqual(records, original)
        for item in result:
            self.assertIsInstance(item["score"], float)
            self.assertIsInstance(item["retention"], float)
        self.assertEqual(result[0]["source"], "fixture")
        self.assertIsNot(result[0], records[1])
        self.assertNotIn("score", records[0])

    def test_normalization_and_whole_word_latin_matching(self):
        records = [
            record("upper", "ＡＬＰＨＡ report"),
            record("substring", "alphabetical only"),
        ]

        result = rank(records, "alpha", "2026-01-01", "work")

        self.assertEqual([item["id"] for item in result], ["upper"])
        self.assertEqual(result[0]["score"], 1.0)

    def test_chinese_phrase_and_mixed_language_matching(self):
        records = [
            record("full", "城市地图设计记录"),
            record("partial", "城市花园记录"),
            record("mixed", "SVG格式说明"),
            record("unrelated", "纸张规格"),
        ]

        chinese = rank(records, "城市 地图", "2026-01-01", "work")
        self.assertEqual([item["id"] for item in chinese], ["full", "partial"])
        self.assertEqual(chinese[0]["score"], 1.0)
        self.assertEqual(chinese[1]["score"], 0.5)

        mixed = rank(records, "svg 格式", "2026-01-01", "work")
        self.assertEqual([item["id"] for item in mixed], ["mixed"])
        self.assertEqual(mixed[0]["score"], 1.0)

    def test_repeated_query_terms_do_not_change_relevance(self):
        records = [record("one", "alpha beta")]

        once = rank(records, "alpha beta", "2026-01-01", "work")
        repeated = rank(records, "alpha alpha beta", "2026-01-01", "work")

        self.assertEqual(once[0]["score"], repeated[0]["score"])
        self.assertEqual(once[0]["score"], 1.0)

    def test_empty_query_matches_nothing_even_when_pinned(self):
        records = [record("pinned", "alpha", pinned=True)]
        self.assertEqual(rank(records, "", "2026-01-01", "work"), [])
        self.assertEqual(rank(records, "  ---  ", "2026-01-01", "work"), [])

    def test_scope_is_exact_and_case_sensitive(self):
        records = [
            record("exact", "alpha", scope="team"),
            record("caps", "alpha", scope="Team"),
            record("child", "alpha", scope="team/private"),
            record("spaced", "alpha", scope="team "),
            record("pinned_other", "alpha", scope="other", pinned=True),
        ]

        result = rank(records, "alpha", "2026-01-01", "team")

        self.assertEqual([item["id"] for item in result], ["exact"])

    def test_out_of_scope_records_are_not_validated_or_parsed(self):
        records = [
            record("bad_other", "alpha", scope="other", date="not-a-date"),
            record("good", "alpha", scope="team"),
        ]

        result = rank(records, "alpha", "2026-01-01", "team")

        self.assertEqual([item["id"] for item in result], ["good"])

    def test_thirty_day_half_life(self):
        records = [
            record("fresh", "alpha", date="2026-01-01"),
            record("half", "alpha", date="2025-12-02"),
            record("quarter", "alpha", date="2025-11-02"),
        ]

        result = rank(records, "alpha", "2026-01-01", "work")
        by_id = {item["id"]: item for item in result}

        self.assertEqual([item["id"] for item in result], ["fresh", "half", "quarter"])
        self.assertEqual(by_id["fresh"]["retention"], 1.0)
        self.assertAlmostEqual(by_id["half"]["retention"], 0.5)
        self.assertAlmostEqual(by_id["quarter"]["retention"], 0.25)
        self.assertAlmostEqual(by_id["half"]["score"], 0.5)
        self.assertAlmostEqual(by_id["quarter"]["score"], 0.25)

    def test_confirmations_double_half_life_and_cap_at_240_days(self):
        as_of = "2026-01-01"
        records = [
            # All records share the same latest activity date: 2025-11-02.
            record("zero", "alpha", date="2025-11-02"),
            record(
                "one",
                "alpha",
                date="2025-11-02",
                confirmations=["2025-11-02"],
            ),
            record(
                "two",
                "alpha",
                date="2025-10-01",
                confirmations=["2025-10-15", "2025-11-02"],
            ),
            record(
                "three",
                "alpha",
                date="2025-10-01",
                confirmations=["2025-10-10", "2025-10-20", "2025-11-02"],
            ),
            record(
                "many",
                "alpha",
                date="2025-10-01",
                confirmations=[
                    "2025-10-10",
                    "2025-10-20",
                    "2025-10-25",
                    "2025-10-28",
                    "2025-11-02",
                ],
            ),
        ]

        result = rank(records, "alpha", as_of, "work")
        by_id = {item["id"]: item for item in result}

        # Latest activity is 60 days before as_of; half-lives: 30, 60, 120, 240.
        self.assertAlmostEqual(by_id["zero"]["retention"], 0.5 ** (60 / 30))
        self.assertAlmostEqual(by_id["one"]["retention"], 0.5 ** (60 / 60))
        self.assertAlmostEqual(by_id["two"]["retention"], 0.5 ** (60 / 120))
        self.assertAlmostEqual(by_id["three"]["retention"], 0.5 ** (60 / 240))
        self.assertAlmostEqual(by_id["many"]["retention"], by_id["three"]["retention"])
        self.assertLess(by_id["zero"]["retention"], by_id["one"]["retention"])
        self.assertLess(by_id["one"]["retention"], by_id["two"]["retention"])
        self.assertLess(by_id["two"]["retention"], by_id["three"]["retention"])

    def test_age_is_measured_from_latest_valid_confirmation(self):
        records = [
            record(
                "confirmed",
                "alpha",
                date="2026-01-01",
                confirmations=["2026-02-01", "2026-03-01"],
            ),
        ]

        result = rank(records, "alpha", "2026-04-01", "work")

        self.assertEqual([item["id"] for item in result], ["confirmed"])
        # Latest confirmation is 2026-03-01: age 31 days, two confirmations.
        self.assertAlmostEqual(result[0]["retention"], 0.5 ** (31 / 120))
        self.assertEqual(
            result[0]["confirmations"],
            ["2026-02-01", "2026-03-01"],
        )

    def test_duplicate_confirmation_dates_count_once_and_are_deduplicated(self):
        records = [
            record(
                "duplicates",
                "alpha",
                date="2026-01-01",
                confirmations=[
                    "2026-01-15",
                    "2026-01-15",
                    "2026-01-15",
                    "2026-01-15",
                ],
            ),
            record(
                "single",
                "alpha",
                date="2026-01-01",
                confirmations=["2026-01-15"],
            ),
        ]

        result = rank(records, "alpha", "2026-02-14", "work")
        by_id = {item["id"]: item for item in result}

        self.assertEqual(by_id["duplicates"]["retention"], by_id["single"]["retention"])
        self.assertAlmostEqual(by_id["duplicates"]["retention"], 0.5 ** (30 / 60))
        self.assertEqual(by_id["duplicates"]["confirmations"], ["2026-01-15"])

    def test_confirmation_resets_age_but_future_confirmations_are_filtered(self):
        records = [
            record(
                "a",
                "alpha",
                scope="atlas",
                date="2026-01-01",
                confirmations=["2026-04-02", "2026-04-09"],
            )
        ]
        original = copy.deepcopy(records)

        april_first = rank(records, "alpha", "2026-04-01", "atlas")
        self.assertEqual(april_first, [])

        april_second = rank(records, "alpha", "2026-04-02", "atlas")
        self.assertEqual([item["id"] for item in april_second], ["a"])
        self.assertEqual(april_second[0]["retention"], 1.0)
        self.assertEqual(april_second[0]["confirmations"], ["2026-04-02"])

        april_third = rank(records, "alpha", "2026-04-03", "atlas")
        self.assertEqual([item["id"] for item in april_third], ["a"])
        # Age is one day since the April 2 confirmation; one doubling.
        self.assertAlmostEqual(april_third[0]["retention"], 0.5 ** (1 / 60))
        self.assertEqual(april_third[0]["confirmations"], ["2026-04-02"])
        self.assertEqual(records, original)

    def test_future_confirmations_do_not_affect_ranking(self):
        records = [
            record("none", "alpha", date="2026-01-01"),
            record(
                "future_only",
                "alpha",
                date="2026-01-01",
                confirmations=["2026-03-03"],
            ),
            record(
                "past_and_future",
                "alpha",
                date="2026-01-01",
                confirmations=["2026-01-15", "2026-03-03", "2026-03-04"],
            ),
            record(
                "through_as_of",
                "alpha",
                date="2026-01-01",
                confirmations=["2026-01-15", "2026-03-02"],
            ),
        ]

        at_march_2 = rank(records, "alpha", "2026-03-02", "work")
        by_id = {item["id"]: item for item in at_march_2}
        self.assertEqual(
            [item["id"] for item in at_march_2],
            ["through_as_of", "past_and_future", "none", "future_only"],
        )
        self.assertEqual(by_id["future_only"]["retention"], by_id["none"]["retention"])
        self.assertEqual(
            by_id["future_only"]["confirmations"],
            [],
        )
        self.assertEqual(
            by_id["past_and_future"]["confirmations"],
            ["2026-01-15"],
        )
        self.assertEqual(by_id["future_only"]["retention"], 0.5 ** (60 / 30))

        # Moving as_of forward activates another confirmation without mutating records.
        at_march_3 = rank(records, "alpha", "2026-03-03", "work")
        march_by_id = {item["id"]: item for item in at_march_3}
        self.assertEqual(march_by_id["future_only"]["retention"], 1.0)
        self.assertEqual(march_by_id["future_only"]["confirmations"], ["2026-03-03"])
        self.assertEqual(march_by_id["past_and_future"]["retention"], 1.0)
        self.assertEqual(
            march_by_id["past_and_future"]["confirmations"],
            ["2026-01-15", "2026-03-03"],
        )
        self.assertEqual(by_id["future_only"]["confirmations"], [])

    def test_dormancy_threshold_is_strictly_below_015(self):
        records = [
            record("above", "alpha", date="2025-10-11"),  # 82 days old
            record("below", "alpha", date="2025-10-10"),  # 83 days old
        ]
        as_of = "2026-01-01"

        above_retention = 0.5 ** (82 / 30)
        below_retention = 0.5 ** (83 / 30)
        self.assertGreaterEqual(above_retention, 0.15)
        self.assertLess(below_retention, 0.15)

        result = rank(records, "alpha", as_of, "work")
        self.assertEqual([item["id"] for item in result], ["above"])
        self.assertAlmostEqual(result[0]["retention"], above_retention)

    def test_low_score_survives_when_retention_is_above_threshold(self):
        records = [record("weak", "alpha", date="2025-12-02")]
        query = "alpha beta gamma delta epsilon zeta eta theta iota kappa"

        result = rank(records, query, "2026-01-01", "work")

        self.assertEqual([item["id"] for item in result], ["weak"])
        self.assertEqual(result[0]["retention"], 0.5)
        self.assertAlmostEqual(result[0]["score"], 0.05)
        self.assertLess(result[0]["score"], 0.15)

    def test_high_score_goes_dormant_when_retention_is_below_threshold(self):
        records = [record("old", "alpha", date="2025-10-10")]

        result = rank(records, "alpha", "2026-01-01", "work")

        self.assertEqual(result, [])

    def test_pinned_matching_records_never_decay_or_go_dormant(self):
        records = [
            record("old_pin", "alpha", date="2024-01-01", pinned=True),
            record("fresh", "alpha", date="2026-01-01"),
        ]

        result = rank(records, "alpha", "2026-01-01", "work")

        self.assertEqual([item["id"] for item in result], ["old_pin", "fresh"])
        self.assertEqual(result[0]["retention"], 1.0)
        self.assertEqual(result[0]["score"], 1.0)
        self.assertEqual(result[0]["pinned"], True)

    def test_pinned_protection_does_not_bypass_lexical_match(self):
        records = [record("unmatched", "gamma", pinned=True)]
        self.assertEqual(rank(records, "alpha", "2026-01-01", "work"), [])

    def test_pinned_must_be_a_boolean_when_present(self):
        for bad_value in (None, 0, 1, "true", [], {}):
            with self.subTest(pinned=bad_value):
                bad = record("bad", "alpha")
                bad["pinned"] = bad_value
                with self.assertRaises(ValueError):
                    rank(
                        [bad],
                        "alpha",
                        "2026-01-01",
                        "work",
                    )

    def test_pinned_record_still_filters_and_deduplicates_confirmations(self):
        records = [
            record(
                "pin",
                "alpha",
                date="2026-01-01",
                pinned=True,
                confirmations=["2026-01-10", "2026-01-10", "2026-02-01"],
            )
        ]

        result = rank(records, "alpha", "2026-01-20", "work")

        self.assertEqual([item["id"] for item in result], ["pin"])
        self.assertEqual(result[0]["retention"], 1.0)
        self.assertEqual(result[0]["confirmations"], ["2026-01-10"])
        self.assertEqual(
            records[0]["confirmations"],
            ["2026-01-10", "2026-01-10", "2026-02-01"],
        )

    def test_pinned_weak_match_survives_low_lexical_score(self):
        records = [record("weak", "alpha", pinned=True)]
        query = "alpha beta gamma delta epsilon zeta eta theta iota kappa"

        result = rank(records, query, "2026-01-01", "work")

        self.assertEqual([item["id"] for item in result], ["weak"])
        self.assertAlmostEqual(result[0]["score"], 0.1)
        self.assertEqual(result[0]["retention"], 1.0)

    def test_future_records_are_skipped_even_when_pinned(self):
        records = [
            record("future", "alpha", date="2026-01-02"),
            record("future_pin", "alpha", date="2026-01-02", pinned=True),
            record("today", "alpha", date="2026-01-01"),
        ]

        result = rank(records, "alpha", "2026-01-01", "work")

        self.assertEqual([item["id"] for item in result], ["today"])

    def test_sort_is_deterministic_and_ties_preserve_input_order(self):
        records = [
            record("tie_first", "alpha", date="2026-01-01"),
            record("stronger", "alpha beta", date="2026-01-01"),
            record("tie_second", "alpha", date="2026-01-01"),
            record("older", "alpha", date="2025-12-02"),
        ]

        first = rank(records, "alpha beta", "2026-01-01", "work")
        second = rank(records, "alpha beta", "2026-01-01", "work")

        self.assertEqual(first, second)
        self.assertEqual(
            [item["id"] for item in first],
            ["stronger", "tie_first", "tie_second", "older"],
        )
        self.assertEqual(
            [item["score"] for item in first],
            sorted((item["score"] for item in first), reverse=True),
        )

    def test_scores_are_finite_nonnegative_and_do_not_exceed_one(self):
        records = [
            record("pinned", "alpha beta", date="2020-01-01", pinned=True),
            record("confirmed", "alpha", date="2025-10-01", confirmations=["2025-10-15"]),
        ]

        result = rank(records, "alpha beta", "2026-01-01", "work")

        self.assertEqual(len(result), 2)
        for item in result:
            self.assertTrue(math.isfinite(item["score"]))
            self.assertTrue(math.isfinite(item["retention"]))
            self.assertGreaterEqual(item["score"], 0.0)
            self.assertLessEqual(item["score"], 1.0)
            self.assertGreater(item["retention"], 0.0)
            self.assertLessEqual(item["retention"], 1.0)

    def test_invalid_dates_and_inputs_raise_value_error(self):
        good = [record("good", "alpha")]

        with self.assertRaises(ValueError):
            rank(good, "alpha", "2026-13-01", "work")
        with self.assertRaises(ValueError):
            rank([record("bad", "alpha", date="2026-02-30")], "alpha", "2026-03-01", "work")
        with self.assertRaises(ValueError):
            rank(
                [record("bad_conf", "alpha", confirmations=["not-a-date"])],
                "alpha",
                "2026-03-01",
                "work",
            )
        with self.assertRaises(ValueError):
            rank(
                [
                    record(
                        "conf_before_creation",
                        "alpha",
                        date="2026-02-01",
                        confirmations=["2026-01-31"],
                    )
                ],
                "alpha",
                "2026-03-01",
                "work",
            )
        with self.assertRaises(ValueError):
            rank(
                [
                    record(
                        "pinned_conf_before_creation",
                        "alpha",
                        date="2026-02-01",
                        pinned=True,
                        confirmations=["2026-01-31"],
                    )
                ],
                "alpha",
                "2026-03-01",
                "work",
            )
        with self.assertRaises(TypeError):
            rank(good, None, "2026-03-01", "work")
        with self.assertRaises(ValueError):
            rank(
                [record("bad_confirmations_type", "alpha", confirmations="2026-01-01")],
                "alpha",
                "2026-03-01",
                "work",
            )
        with self.assertRaises(ValueError):
            bad_confirmations = record("bad_confirmations_none", "alpha")
            bad_confirmations["confirmations"] = None
            rank(
                [bad_confirmations],
                "alpha",
                "2026-03-01",
                "work",
            )


if __name__ == "__main__":
    unittest.main()
