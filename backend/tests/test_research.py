import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from app import db
from app.main import app
from app.scrapingdog import ProviderError


class ResearchRouteTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.db_path = patch.object(db, "DB_PATH", str(Path(self.tempdir.name) / "test.sqlite3"))
        self.db_path.start()
        self.client_context = TestClient(app)
        self.client = self.client_context.__enter__()
        created = self.client.post("/api/v1/profiles", json={
            "label": "Test profile", "profile_type": "business", "objective": "business",
            "country": "in", "language": "en", "interests": ["AI launches"], "entities": [],
        })
        self.profile_id = created.json()["id"]

    def tearDown(self):
        self.client_context.__exit__(None, None, None)
        self.db_path.stop()
        self.tempdir.cleanup()

    @patch("app.main.search")
    def test_trend_research_preserves_geo_series_and_evidence(self, search):
        def response(adapter, query, country, language, watch=None):
            if adapter == "google_trends":
                return "/google_trends", {"query": query, "geo": "IN"}, 5, 23, 200, [{
                    "title": "Search interest: AI agents", "link": "https://trends.google.com/trends/explore?geo=IN&q=AI+agents",
                    "snippet": "Google Trends relative interest: 42/100 (+12 index points from prior interval)",
                    "trend_series": [{"date": "Week 1", "value": 30}, {"date": "Week 2", "value": 42}],
                    "metric_value": 42, "metric_change": 12,
                    "metric_label": "Google Trends relative index (0–100)",
                }]
            return "/google", {"query": query, "country": country, "language": language}, 5, 15, 200, [
                {"title": "AI agents market", "link": "https://example.org/ai-agents", "snippet": "AI agents are expanding."}
            ]
        search.side_effect = response
        result = self.client.post("/api/v1/research", json={
            "profile_id": self.profile_id, "query": "AI agents", "mode": "trends",
        })
        self.assertEqual(result.status_code, 200)
        data = result.json()
        self.assertEqual(data["mode"], "trends")
        self.assertEqual({engine["adapter"] for engine in data["engines"]}, {"google_trends", "google_search"})
        trend = next(source for source in data["sources"] if "google_trends" in source["engines"])
        self.assertEqual(trend["metric_value"], 42)
        self.assertEqual(trend["metric_change"], 12)
        self.assertEqual(trend["trend_series"][-1]["date"], "Week 2")
        self.assertNotIn("api_key", str(data))

    @patch("app.main.search")
    def test_research_freshness_uses_shared_48_hour_half_life(self, search):
        published = (datetime.now(timezone.utc) - timedelta(hours=48)).isoformat()

        def response(adapter, query, country, language, watch=None):
            endpoint = "/google_news/v2" if adapter == "google_news" else "/google"
            result = {"title": "AI launch", "link": f"https://example.org/{adapter}", "date": published}
            key = "news_results" if adapter == "google_news" else "organic_results"
            return endpoint, {"query": query}, 5, 12, 200, [result]

        search.side_effect = response
        result = self.client.post("/api/v1/research", json={
            "profile_id": self.profile_id, "query": "AI launch", "mode": "web",
        })
        self.assertEqual(result.status_code, 200)
        self.assertTrue(result.json()["sources"])
        for source in result.json()["sources"]:
            self.assertAlmostEqual(source["ranking_factors"]["freshness"], .5, delta=.002)

    @patch("app.main.search")
    def test_news_and_research_use_separate_providers(self, search):
        def response(adapter, query, country, language, watch=None):
            return f"/{adapter}", {"query": query}, 5, 10, 200, [
                {"title": f"Result from {adapter}", "link": f"https://example.org/{adapter}", "snippet": "Relevant result"}
            ]

        search.side_effect = response
        research = self.client.post("/api/v1/research", json={
            "profile_id": self.profile_id, "query": "AI launches", "mode": "web",
        })
        news = self.client.post("/api/v1/research", json={
            "profile_id": self.profile_id, "query": "AI launches", "mode": "news",
        })

        self.assertEqual(research.status_code, 200)
        self.assertEqual(news.status_code, 200)
        self.assertEqual([engine["adapter"] for engine in research.json()["engines"]], ["google_search"])
        self.assertEqual([engine["adapter"] for engine in news.json()["engines"]], ["google_news"])
        self.assertEqual(research.json()["mode"], "web")
        self.assertEqual(news.json()["mode"], "news")

    def test_provider_health_does_not_return_credentials(self):
        response = self.client.get("/api/v1/providers/health")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        expected_core = {
            "google_search", "google_ai_mode", "google_news", "google_trends", "google_trends_autocomplete",
            "google_shopping", "google_jobs", "google_ads_transparency", "google_finance", "google_patents",
            "google_play", "amazon_search", "amazon_product", "amazon_offers", "google_maps",
            "linkedin_company", "linkedin_jobs", "x_profile", "youtube_search", "youtube_channel",
            "youtube_video", "youtube_comments", "instagram_profile",
            "bing_search", "duckduckgo_search", "yahoo_search",
        }
        self.assertEqual({item["id"] for item in data["providers"]}, expected_core)
        self.assertNotIn("api_key", response.text.lower())
        self.assertNotIn("SCRAPINGDOG_API_KEY", response.text)

    @patch("app.main.search")
    def test_product_mode_uses_localized_shopping_api(self, search):
        def fake(adapter, query, country, language, watch=None):
            if adapter == "google_shopping":
                return ("/google_shopping", {"query": query, "country": country, "domain": "google.co.in"}, 10, 30, 200, [
                    {"title": "Protein powder", "product_url": "https://shop.example/protein", "price": "₹1,299", "source": "Example Store"}
                ])
            return ("/amazon/search", {"query": query, "domain": "in", "page": "1"}, 1, 10, 200, [])

        search.side_effect = fake
        result = self.client.post("/api/v1/research", json={
            "profile_id": self.profile_id, "query": "protein powder", "mode": "products",
        })
        self.assertEqual(result.status_code, 200)
        self.assertIn("google_shopping", [e["adapter"] for e in result.json()["engines"]])
        self.assertEqual(search.call_args.args[2], "in")
        self.assertEqual(result.json()["sources"][0]["seller"], "Example Store")

    @patch("app.main.search")
    def test_jobs_mode_calls_google_jobs(self, search):
        search.return_value = ("/google_jobs", {"query": "AI engineer Jaipur India", "country": "in", "language": "en_in"}, 5, 20, 200, [
            {"title": "AI Engineer", "company_name": "Example Co", "location": "Jaipur", "link": "https://jobs.example/role"}
        ])
        result = self.client.post("/api/v1/research", json={
            "profile_id": self.profile_id, "query": "AI engineer Jaipur", "mode": "jobs",
        })
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json()["engines"][0]["adapter"], "google_jobs")
        source = result.json()["sources"][0]
        self.assertEqual((source["company"], source["location"]), ("Example Co", "Jaipur"))

    @patch("app.main.search")
    def test_asin_product_mode_uses_low_cost_amazon_product_api(self, search):
        search.return_value = ("/amazon/product", {"asin": "B0FWD623D1", "domain": "in", "country": "in"}, 1, 35, 200, [
            {"title": "Sample phone", "price": "₹20,000", "availability_status": "In Stock"}
        ])
        result = self.client.post("/api/v1/research", json={
            "profile_id": self.profile_id, "query": "B0FWD623D1", "mode": "products",
        })
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json()["engines"][0]["adapter"], "amazon_product")
        self.assertEqual(result.json()["sources"][0]["availability"], "In Stock")

    @patch("app.main.search")
    def test_product_name_ending_in_ten_letter_word_uses_shopping(self, search):
        def fake(adapter, query, country, language, watch=None):
            if adapter == "google_shopping":
                return ("/google_shopping", {"query": query}, 10, 20, 200, [
                    {"title": "Wireless headphones", "product_link": "https://shop.example/headphones", "price": "$49.99", "source": "Example Store"}
                ])
            return ("/amazon/search", {"query": query}, 1, 10, 200, [])

        search.side_effect = fake
        result = self.client.post("/api/v1/research", json={
            "profile_id": self.profile_id, "query": "wireless headphones", "mode": "products",
        })
        self.assertEqual(result.status_code, 200)
        self.assertIn("google_shopping", [e["adapter"] for e in result.json()["engines"]])
        self.assertEqual(search.call_args_list[-1].args[0], "google_shopping")
        self.assertEqual(len(result.json()["sources"]), 1)

    @patch("app.main.search")
    def test_shopping_keeps_distinct_product_ids_with_shared_search_url(self, search):
        def fake(adapter, query, country, language, watch=None):
            if adapter == "google_shopping":
                return ("/google_shopping", {"query": query}, 10, 20, 200, [
                    {"title": "Headphones A", "product_id": "item_1", "product_url": "https://www.google.com/search?q=headphones", "price": "$40", "source": "Store A"},
                    {"title": "Headphones B", "product_id": "item_2", "product_url": "https://www.google.com/search?q=headphones", "price": "$50", "source": "Store B"},
                ])
            return ("/amazon/search", {"query": query}, 1, 10, 200, [])

        search.side_effect = fake
        result = self.client.post("/api/v1/research", json={
            "profile_id": self.profile_id, "query": "headphones", "mode": "products",
        })
        self.assertEqual(result.status_code, 200)
        self.assertEqual(len(result.json()["sources"]), 2)
        self.assertEqual({source["seller"] for source in result.json()["sources"]}, {"Store A", "Store B"})

    @patch("app.main.search")
    def test_restock_alert_requires_observed_out_of_stock_then_in_stock(self, search):
        search.side_effect = [
            ("/amazon/product", {"asin": "B0FWD623D1"}, 1, 20, 200, [
                {"title": "Sample product", "price": "$20.00", "availability_status": "Out of Stock"}
            ]),
            ("/amazon/product", {"asin": "B0FWD623D1"}, 1, 20, 200, [
                {"title": "Sample product", "price": "$20.00", "availability_status": "In Stock"}
            ]),
        ]
        watch = self.client.post("/api/v1/watches", json={
            "profile_id": self.profile_id, "label": "Sample product", "objective": "product",
            "anchor_type": "product", "anchor": "B0FWD623D1", "country": "in", "language": "en",
            "sources": ["amazon_product"], "condition": {"type": "restocked"},
        })
        self.assertEqual(watch.status_code, 201)
        for _ in range(2):
            scan = self.client.post("/api/v1/scans", json={
                "profile_id": self.profile_id, "watch_ids": [watch.json()["id"]], "mode": "live",
            })
            self.assertEqual(scan.status_code, 202)
            self.assertEqual(self.client.get(f"/api/v1/scans/{scan.json()['scan_id']}").json()["status"], "complete")
        with db.transaction() as conn:
            rows = conn.execute("SELECT event_kind,what_changed FROM stories WHERE watch_id=? ORDER BY created_at", (watch.json()["id"],)).fetchall()
        self.assertEqual([row["event_kind"] for row in rows], ["discovered", "condition_triggered"])
        self.assertIn("out of stock to in stock", rows[1]["what_changed"])


    @patch("app.main.search")
    def test_ranks_deduplicates_and_explains_matches(self, search):
        def fake(adapter, *_args):
            rows = {
                "google_search": [
                    {"title": "Battery guide", "link": "https://www.example.com/guide"},
                    {"title": "AI battery tools", "link": "https://example.com/tools"},
                    {"title": "Weather report", "link": "https://example.com/weather"},
                ],
                "yahoo_search": [
                    {"title": "AI battery recycling", "link": "https://example.com/guide?ref=yahoo"},
                    {"title": "Battery recycling basics", "link": "https://example.com/basics"},
                ],
            }.get(adapter, [])
            return (f"/{adapter}", {}, 5, 11, 200, rows)

        search.side_effect = fake
        response = self.client.post("/api/v1/research", json={
            "profile_id": self.profile_id, "query": "AI battery recycling", "mode": "keywords",
        })
        self.assertEqual(response.status_code, 200)
        sources = response.json()["sources"]
        self.assertEqual([source["title"] for source in sources],
                         ["AI battery recycling", "AI battery tools", "Battery recycling basics"])
        self.assertEqual(sources[0]["engines"], ["google_search", "yahoo_search"])
        self.assertGreaterEqual(sources[0]["relevance"], 95)
        self.assertIn("Matched 3/3 keywords: ai, battery, recycling", sources[0]["why_ranked"])
        search.assert_any_call("bing_search", "AI battery recycling", "in", "en", None)

    @patch("app.main.search")
    def test_google_results_survive_yahoo_failure(self, search):
        def fake(adapter, *_args):
            if adapter == "yahoo_search":
                raise ProviderError("Yahoo unavailable")
            rows = [{"title": "EV pricing", "link": "https://example.com/ev"}] if adapter == "google_search" else []
            return (f"/{adapter}", {}, 5, 11, 200, rows)

        search.side_effect = fake
        data = self.client.post("/api/v1/research", json={
            "profile_id": self.profile_id, "query": "EV pricing", "mode": "keywords",
        }).json()
        self.assertEqual(data["sources"][0]["engines"], ["google_search"])
        yahoo_engine = next(engine for engine in data["engines"] if engine["adapter"] == "yahoo_search")
        self.assertEqual(yahoo_engine["error"], "Yahoo unavailable")

    @patch("app.main.search")
    def test_product_stock_check_detects_low_stock_and_out_of_stock(self, search):
        def fake_low(adapter, *_args):
            return ("/amazon/product", {}, 1, 10, 200, [{
                "title": "Sony WH-1000XM5",
                "asin": "B09XS7JWHH",
                "price": "₹29,990",
                "availability_status": "Only 2 left in stock - order soon.",
                "seller": "Appario Retail",
            }])

        search.side_effect = fake_low
        res_low = self.client.post("/api/v1/products/stock-check", json={
            "profile_id": self.profile_id,
            "query_or_url": "https://www.amazon.in/dp/B09XS7JWHH",
        })
        self.assertEqual(res_low.status_code, 200)
        self.assertEqual(res_low.json()["availability"], "low_stock")
        self.assertEqual(res_low.json()["asin"], "B09XS7JWHH")

        def fake_oos(adapter, *_args):
            return ("/amazon/product", {}, 1, 10, 200, [{
                "title": "Sony WH-1000XM5",
                "asin": "B09XS7JWHH",
                "availability_status": "Currently unavailable.",
            }])

        search.side_effect = fake_oos
        res_oos = self.client.post("/api/v1/products/stock-check", json={
            "profile_id": self.profile_id,
            "query_or_url": "B09XS7JWHH",
        })
        self.assertEqual(res_oos.status_code, 200)
        self.assertEqual(res_oos.json()["availability"], "out_of_stock")


if __name__ == "__main__":
    unittest.main()
