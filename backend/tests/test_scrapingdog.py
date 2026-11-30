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

    @patch.dict(os.environ, {"SCRAPINGDOG_API_KEY": "test-key"})
    @patch("app.scrapingdog.httpx.get")
    def test_bing_duckduckgo_yahoo_adapters_extract_correctly(self, get):
        scrapingdog.clear_cache()
        get.return_value = FakeResponse({
            "knowledge_graph": {"title": "OpenAI", "website": "https://openai.com", "description": "AI research lab"},
            "bing_data": [{"title": "OpenAI Platform", "link": "https://platform.openai.com", "displayed_link": "https://platform.openai.com", "snippet": "API docs"}],
        })
        ep, _, credits, _, _, bing_res = scrapingdog.search("bing_search", "OpenAI", "us", "en")
        self.assertEqual((ep, credits, len(bing_res)), ("/bing/search", 5, 2))
        self.assertEqual(bing_res[0]["source_engine"], "Bing")
        self.assertEqual(bing_res[1]["link"], "https://platform.openai.com")

        get.return_value = FakeResponse({"organic_results": [{"title": "DDG AI", "link": "https://ddg.example/ai", "snippet": "Privacy search"}]})
        ep, safe, _, _, _, ddg_res = scrapingdog.search("duckduckgo_search", "AI", "in", "en")
        self.assertEqual((ep, safe["kl"], ddg_res[0]["source_engine"]), ("/duckduckgo/search", "in-en", "DuckDuckGo"))

        get.return_value = FakeResponse({"organic_results": [{"title": "Yahoo AI", "link": "https://yahoo.example/ai", "source": "yahoo.example", "snippet": "Web result"}]})
        ep, _, _, _, _, y_res = scrapingdog.search("yahoo_search", "AI", "us", "en")
        self.assertEqual((ep, y_res[0]["source_engine"]), ("/yahoo/search", "Yahoo"))

        get.return_value = FakeResponse({"organic_results": [
            {"title": "Domo", "link": "https://www.google.com/url?opi=89978449&url=CAESdQHE", "displayed_link": "https://www.domo.com › learn › article › ai-automation-platforms"},
            {"title": "Zapier", "link": "https://www.google.com/url?opi=89978449&url=CAESaAHE", "displayed_link": "https://zapier.com › App picks › Best apps"},
        ]})
        _, _, _, _, _, g_res = scrapingdog.search("google_search", "AI automation", "us", "en")
        self.assertEqual(g_res[0]["link"], "https://www.domo.com/learn/article/ai-automation-platforms")
        self.assertEqual(g_res[1]["link"], "https://zapier.com")


if __name__ == "__main__":
    unittest.main()
