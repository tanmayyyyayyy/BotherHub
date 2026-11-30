import unittest
from datetime import datetime, timedelta, timezone

from app.scoring import FRESHNESS_HALF_LIFE_HOURS, freshness_score, rank_story


class RankingTests(unittest.TestCase):
    def setUp(self):
        self.profile = {"objective": "business", "preferences": {"interests": ["sports"], "entities": []}}
        self.watch = {"anchor": "Acme", "topic": "new product launch"}
        self.observation = {
            "title": "Acme announced a new product launch",
            "snippet": "",
            "domain": "acme.example",
            "source_type": "news",
            "published_at": datetime.now(timezone.utc).isoformat(),
            "source_url": "https://acme.example/news",
            "event_kind": "discovered",
        }

    def test_relevance_and_saved_interest_fit_measure_different_things(self):
        result = rank_story(self.profile, self.watch, self.observation)
        self.assertEqual(result["features"]["rel"], 1.0)
        self.assertEqual(result["features"]["user_fit"], 0.0)
        self.assertEqual(result["context_match"]["relevance_rule"], "exact_entity")

    def test_watch_terms_are_not_counted_again_as_personal_fit(self):
        profile = {"objective": "business", "preferences": {"interests": ["new product launch"], "entities": ["Acme"]}}
        result = rank_story(profile, self.watch, self.observation)
        self.assertEqual(result["features"]["rel"], 1.0)
        self.assertIsNone(result["features"]["user_fit"])
        self.assertIn("user_fit", result["missing"])

    def test_relevance_uses_blueprint_rule_levels(self):
        exact_topic = rank_story(
            self.profile,
            {"anchor": "Other Co", "topic": "pricing discount"},
            {**self.observation, "title": "Pricing discount announced by a market leader"},
        )
        self.assertEqual(exact_topic["features"]["rel"], .8)
        self.assertEqual(exact_topic["context_match"]["relevance_rule"], "exact_topic_and_objective")

        related_sector = rank_story(
            self.profile,
            {"anchor": "Acme Labs", "topic": "technology market"},
            {**self.observation, "title": "Acme launches a product update"},
        )
        self.assertEqual(related_sector["features"]["rel"], .5)
        self.assertEqual(related_sector["context_match"]["relevance_rule"], "supported_related_sector")

        loose_keyword = rank_story(
            self.profile,
            {"anchor": "Acme Labs", "topic": "pricing changes launch"},
            {**self.observation, "title": "Acme publishes a report", "domain": "other.example"},
        )
        self.assertEqual(loose_keyword["features"]["rel"], .2)
        self.assertEqual(loose_keyword["context_match"]["relevance_rule"], "loose_keyword_only")

        loose = rank_story(
            self.profile,
            {"anchor": "Acme", "topic": "new product launch"},
            {**self.observation, "title": "An unrelated story", "domain": "other.example"},
        )
        self.assertEqual(loose["features"]["rel"], 0.0)
        self.assertEqual(loose["context_match"]["relevance_rule"], "no_context_match")

    def test_source_quality_has_three_provenance_levels(self):
        scores = {
            source_type: rank_story(self.profile, self.watch, {**self.observation, "source_type": source_type})["features"]["source_quality"]
            for source_type in ("official", "news", "ugc")
        }
        self.assertEqual(scores, {"official": 1.0, "news": .7, "ugc": .3})

    def test_freshness_has_one_shared_48_hour_half_life(self):
        self.assertEqual(FRESHNESS_HALF_LIFE_HOURS, 48)
        published = (datetime.now(timezone.utc) - timedelta(hours=48)).isoformat()
        self.assertAlmostEqual(freshness_score(published), .5, delta=.002)
        result = rank_story(self.profile, self.watch, {**self.observation, "published_at": published})
        self.assertAlmostEqual(result["features"]["fresh"], .5, delta=.002)

    def test_trends_velocity_uses_series_and_reach_stays_explicitly_missing(self):
        observation = {
            **self.observation,
            "source_type": "trend_series",
            "payload": {"trend_series": [{"value": value} for value in (20, 21, 20, 22, 40)]},
        }
        result = rank_story({"objective": "trend", "preferences": {"interests": ["emerging demand"]}}, self.watch, observation)
        self.assertGreater(result["features"]["vel"], .5)
        self.assertIsNone(result["features"]["reach"])
        self.assertIn("reach", result["missing"])

        insufficient = rank_story({"objective": "trend", "preferences": {}}, self.watch, {
            **observation, "payload": {"trend_series": [{"value": value} for value in (20, 21, 22, 23)]},
        })
        self.assertIsNone(insufficient["features"]["vel"])
        self.assertIn("five index points", insufficient["missing"]["vel"])


if __name__ == "__main__":
    unittest.main()
