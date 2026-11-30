import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from app import db
from app.main import app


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

    def test_provider_health_does_not_return_credentials(self):
        response = self.client.get("/api/v1/providers/health")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual({item["id"] for item in data["providers"]}, {
            "google_search", "google_news", "google_trends", "google_shopping", "google_jobs", "amazon_product",
        })
        self.assertNotIn("api_key", response.text.lower())
        self.assertNotIn("SCRAPINGDOG_API_KEY", response.text)

    @patch("app.main.search")
    def test_product_mode_uses_localized_shopping_api(self, search):
        search.return_value = ("/google_shopping", {"query": "protein powder", "country": "in", "domain": "google.co.in"}, 10, 30, 200, [
            {"title": "Protein powder", "product_link": "https://shop.example/protein", "price": "₹1,299", "source": "Example Store"}
        ])
        result = self.client.post("/api/v1/research", json={
            "profile_id": self.profile_id, "query": "protein powder", "mode": "products",
        })
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json()["engines"][0]["adapter"], "google_shopping")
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


if __name__ == "__main__":
    unittest.main()
