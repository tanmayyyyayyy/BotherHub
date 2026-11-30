import os
import unittest
from unittest.mock import patch

from app import scrapingdog


class FakeResponse:
    status_code = 200

    def __init__(self, payload):
        self.payload = payload

    def json(self):
        return self.payload


class ScrapingdogAdapterTests(unittest.TestCase):
    @patch.dict(os.environ, {"SCRAPINGDOG_API_KEY": "test-key"})
    @patch("app.scrapingdog.httpx.get")
    def test_google_shopping_uses_india_domain_and_credits(self, get):
        get.return_value = FakeResponse({"shopping_results": [{"title": "Headphones", "product_link": "https://shop.example/item", "price": "₹2,499", "source": "Shop"}]})
        endpoint, safe, credits, _, status, results = scrapingdog.search("google_shopping", "wireless headphones", "in", "en")
        self.assertEqual((endpoint, credits, status), ("/google_shopping", 10, 200))
        self.assertEqual(safe["domain"], "google.co.in")
        self.assertNotIn("api_key", safe)
        self.assertEqual(results[0]["product_link"], "https://shop.example/item")
        self.assertEqual(get.call_args.kwargs["params"]["api_key"], "test-key")

    @patch.dict(os.environ, {"SCRAPINGDOG_API_KEY": "test-key"})
    @patch("app.scrapingdog.httpx.get")
    def test_trends_normalizes_relative_series(self, get):
        get.return_value = FakeResponse({"interest_over_time": {"timeline_data": [
            {"date": "Week 1", "values": [{"query": "AI agents", "value": 25}]},
            {"date": "Week 2", "values": [{"query": "AI agents", "value": 41}]},
        ]}})
        endpoint, safe, credits, _, _, results = scrapingdog.search("google_trends", "AI agents", "in", "en")
        self.assertEqual((endpoint, credits), ("/google_trends", 5))
        self.assertEqual(safe["geo"], "IN")
        self.assertEqual(results[0]["metric_change"], 16)
        self.assertIn("trends.google.com", results[0]["link"])
        self.assertEqual(len(results[0]["trend_series"]), 2)

    @patch.dict(os.environ, {"SCRAPINGDOG_API_KEY": "test-key"})
    @patch("app.scrapingdog.httpx.get")
    def test_jobs_results_have_a_traceable_fallback_link(self, get):
        get.return_value = FakeResponse({"jobs_results": [{"title": "AI Engineer", "company_name": "Example Co", "location": "Jaipur"}]})
        _, params, credits, _, _, results = scrapingdog.search("google_jobs", "AI Engineer Example Co India", "in", "en")
        self.assertEqual(credits, 5)
        self.assertEqual(params["country"], "in")
        self.assertEqual(params["language"], "en_in")
        self.assertIn("google.com/search?", results[0]["link"])

    @patch.dict(os.environ, {"SCRAPINGDOG_API_KEY": "test-key"})
    @patch("app.scrapingdog.httpx.get")
    def test_amazon_product_costs_one_credit_and_uses_marketplace_domain(self, get):
        get.return_value = FakeResponse({"title": "Sample phone", "price": "₹20,000", "availability_status": "In Stock"})
        endpoint, params, credits, _, _, results = scrapingdog.search("amazon_product", "Sample phone", "in", "en", {"anchor": "B0FWD623D1"})
        self.assertEqual((endpoint, credits), ("/amazon/product", 1))
        self.assertEqual(params["domain"], "in")
        self.assertEqual(results[0]["availability_status"], "In Stock")

    @patch.dict(os.environ, {}, clear=False)
    def test_missing_api_key_fails_closed(self):
        with patch.dict(os.environ, {"SCRAPINGDOG_API_KEY": ""}):
            with self.assertRaisesRegex(scrapingdog.ProviderError, "not configured"):
                scrapingdog.search("google_search", "AI market India")


if __name__ == "__main__":
    unittest.main()
