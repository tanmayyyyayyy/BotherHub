import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from app import db, intelligence, scrapingdog
from app.main import app


class FakeHttpResp:
    def __init__(self, status_code, payload):
        self.status_code = status_code
        self._payload = payload
        self.text = str(payload)

    def json(self):
        return self._payload


class IntelligenceSuiteTests(unittest.TestCase):
    def setUp(self):
        scrapingdog.clear_cache()
        self.tempdir = tempfile.TemporaryDirectory()
        self.db_patch = patch.object(db, "DB_PATH", str(Path(self.tempdir.name) / "suite.sqlite3"))
        self.db_patch.start()
        self.client_ctx = TestClient(app)
        self.client = self.client_ctx.__enter__()

    def tearDown(self):
        self.client_ctx.__exit__(None, None, None)
        self.db_patch.stop()
        self.tempdir.cleanup()

    def test_convergence_needs_three_dimensions_and_domains_for_non_low_tier(self):
        result = intelligence.compute_signal_convergence(
            "Example Co",
            [{"name": f"Dimension {i}", "active": True} for i in range(6)],
            [{"url": f"https://source{i}.com/story"} for i in range(2)],
        )
        self.assertFalse(result["evidence_floor_met"])
        self.assertEqual(result["priority_tier"], "Low")
        self.assertLess(result["bother_score"], 42)

        corroborated = intelligence.compute_signal_convergence(
            "Example Co",
            [{"name": f"Dimension {i}", "active": i < 3} for i in range(6)],
            [{"url": f"https://source{i}.{suffix}/story"} for i, suffix in enumerate(("com", "net", "org"))],
        )
        self.assertTrue(corroborated["evidence_floor_met"])

    def test_region_edge_header_and_no_raw_ip(self):
        res = self.client.get("/api/v1/region", headers={"cf-ipcountry": "US", "x-forwarded-for": "8.8.8.8"})
        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertEqual(body["country_code"], "US")
        self.assertEqual(body["source"], "edge")
        self.assertFalse(body["ip_stored"])
        self.assertNotIn("8.8.8.8", res.text)

    @patch("app.intelligence.httpx.get", side_effect=RuntimeError("network down"))
    def test_region_gracefully_returns_unknown_when_lookup_fails(self, _get):
        with intelligence._GEO_CACHE_LOCK:
            intelligence._GEO_CACHE.clear()
        res = self.client.get("/api/v1/region?refresh=true")
        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertEqual(body["country_code"], "UNKNOWN")
        self.assertEqual(body["source"], "unavailable")

    def test_personalization_changes_feed_ranking_between_users(self):
        user_a = self.client.post("/api/v1/profiles", json={
            "label": "member-3210", "profile_type": "business", "objective": "business",
            "country": "in", "language": "en", "interests": ["AI", "Startups", "Technology"], "entities": [],
        }).json()
        user_b = self.client.post("/api/v1/profiles", json={
            "label": "user-b", "profile_type": "business", "objective": "business",
            "country": "us", "language": "en", "interests": ["Finance", "SaaS"], "entities": [],
        }).json()

        watch = self.client.post("/api/v1/watches", json={
            "profile_id": user_a["id"], "label": "OpenAI", "objective": "business",
            "anchor_type": "company", "anchor": "OpenAI", "topic": "market", "country": "in", "language": "en",
        }).json()

        with patch("app.main.search") as mock_search:
            mock_search.return_value = ("/google", {}, 5, 10, 200, [
                {"title": "OpenAI Startups AI Technology launch", "link": "https://a.example.in/1", "snippet": "AI startups in India"},
                {"title": "OpenAI SaaS Finance enterprise tier", "link": "https://b.example.com/2", "snippet": "SaaS finance pricing"},
            ])
            scan = self.client.post("/api/v1/scans", json={
                "profile_id": user_a["id"], "watch_ids": [watch["id"]], "mode": "live",
            }).json()
            self.assertEqual(self.client.get(f"/api/v1/scans/{scan['scan_id']}").json()["status"], "complete")

        feed_a = self.client.get(f"/api/v1/feed?profile_id={user_a['id']}").json()["items"]
        feed_b = self.client.get(f"/api/v1/feed?profile_id={user_b['id']}").json()["items"]
        self.assertIn("Startups", feed_a[0]["title"])
        self.assertIn("SaaS", feed_b[0]["title"])

    @patch("app.main.search")
    def test_seo_competitor_extraction_and_overlap(self, mock_search):
        prof = self.client.post("/api/v1/profiles", json={
            "label": "SEO User", "profile_type": "business", "objective": "business",
            "country": "us", "language": "en", "interests": ["SaaS"], "entities": [],
        }).json()
        mock_search.return_value = ("/google", {"country": "us"}, 5, 25, 200, [
            {"position": 1, "title": "Best AI Automation Platform by Zapier", "link": "https://zapier.com/ai-automation", "snippet": "AI automation platform for enterprise workflows"},
            {"position": 2, "title": "Zapier Workflow Guide", "link": "https://zapier.com/workflows", "snippet": "Automation platform"},
            {"position": 3, "title": "Make AI Automation Platform", "link": "https://www.make.com/en/ai", "snippet": "Best AI automation platform alternative"},
        ])
        res = self.client.post("/api/v1/research", json={
            "profile_id": prof["id"], "query": "best AI automation platform", "mode": "seo",
        })
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertEqual(data["engines"][0]["adapter"], "google_search")
        seo = data["synthesis"]["seo"]
        self.assertEqual(seo["target_country"], "US")
        self.assertEqual(seo["competitors"][0]["domain"], "zapier.com")
        self.assertEqual(seo["competitors"][0]["serp_presence"], "High")
        self.assertGreater(seo["competitors"][0]["keyword_overlap"], 50)

    @patch("app.main.search")
    def test_local_maps_intelligence_and_unified_signal(self, mock_search):
        prof = self.client.post("/api/v1/profiles", json={
            "label": "Local User", "profile_type": "individual", "objective": "news",
            "country": "in", "language": "en", "interests": [], "entities": [],
        }).json()
        mock_search.return_value = ("/google_maps", {"query": "cafes in Jaipur"}, 5, 20, 200, [
            {"title": "Cafesa", "address": "Shyam Nagar, Jaipur", "rating": 4.7, "reviews": 1513, "type": "Cafe", "link": "https://www.google.com/maps/place/Cafesa", "place_id": "p1"},
        ])
        res = self.client.post("/api/v1/research", json={
            "profile_id": prof["id"], "query": "cafes in Jaipur", "mode": "local",
        })
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertEqual(data["engines"][0]["adapter"], "google_maps")
        self.assertEqual(data["sources"][0]["rating"], 4.7)
        self.assertEqual(data["signals"][0]["entity_type"], "local_place")
        self.assertEqual(data["signals"][0]["confidence"], "heuristic")

    @patch("app.main.search")
    def test_price_two_observations_computes_real_change(self, mock_search):
        prof = self.client.post("/api/v1/profiles", json={
            "label": "Buyer", "profile_type": "individual", "objective": "product",
            "country": "in", "language": "en", "interests": ["Pricing"], "entities": [],
        }).json()
        watch = self.client.post("/api/v1/watches", json={
            "profile_id": prof["id"], "label": "iPhone 17", "objective": "product",
            "anchor_type": "product", "anchor": "B0FWD623D1", "country": "in", "language": "en",
            "sources": ["amazon_product"],
        }).json()
        mock_search.side_effect = [
            ("/amazon/product", {}, 1, 15, 200, [{"title": "iPhone 17", "price": "₹79,900.00", "availability_status": "In Stock"}]),
            ("/amazon/product", {}, 1, 15, 200, [{"title": "iPhone 17", "price": "₹77,999.00", "availability_status": "In Stock"}]),
        ]
        for _ in range(2):
            s = self.client.post("/api/v1/scans", json={"profile_id": prof["id"], "watch_ids": [watch["id"]], "mode": "live"}).json()
            self.assertEqual(self.client.get(f"/api/v1/scans/{s['scan_id']}").json()["status"], "complete")
        feed = self.client.get(f"/api/v1/feed?profile_id={prof['id']}").json()["items"]
        changed = next(item for item in feed if item["event_kind"] == "changed")
        self.assertIn("79,900.00", changed["what_changed"])
        self.assertIn("77,999.00", changed["what_changed"])
        rewind = self.client.get(f"/api/v1/stories/{changed['id']}/rewind").json()
        self.assertTrue(rewind["available"])
        self.assertEqual(len(rewind["snapshots"]), 2)

    @patch.dict(os.environ, {"SCRAPINGDOG_API_KEY": "secret-test-key-xyz"})
    @patch("app.scrapingdog.httpx.get")
    def test_scrapingdog_cache_and_key_redaction_and_auth_error(self, mock_get):
        mock_get.return_value = FakeHttpResp(200, {"organic_results": [{"title": "Res 1", "link": "https://example.com/1"}]})
        r1 = scrapingdog.search_with_meta("google_search", "test cache", "in", "en")
        r2 = scrapingdog.search_with_meta("google_search", "test cache", "in", "en")
        self.assertEqual(r1[6], "LIVE")
        self.assertEqual(r2[6], "CACHED")
        self.assertEqual(mock_get.call_count, 1)
        self.assertNotIn("secret-test-key-xyz", str(r1))

        scrapingdog.clear_cache()
        mock_get.return_value = FakeHttpResp(401, {"message": "Unauthorized"})
        with self.assertRaisesRegex(scrapingdog.ProviderError, "authentication failed"):
            scrapingdog.search_with_meta("google_search", "bad auth", "in", "en")

    @patch("app.main.search")
    def test_trends_fallback_uses_news_and_honest_label(self, mock_search):
        prof = self.client.post("/api/v1/profiles", json={
            "label": "Trend User", "profile_type": "business", "objective": "business",
            "country": "in", "language": "en", "interests": ["AI"], "entities": [],
        }).json()

        def fake_search(adapter, query, country, lang, watch=None):
            if adapter == "google_trends":
                raise scrapingdog.ProviderError("Scrapingdog returned HTTP 400", 400)
            if adapter == "google_news":
                return ("/google_news/v2", {}, 5, 10, 200, [{"title": "AI adoption surges in India", "link": "https://news.example.in/ai", "date": "1 hour ago"}])
            return ("/google", {}, 5, 10, 200, [{"title": "AI market report", "link": "https://report.example.com/ai", "snippet": "Latest AI trends"}])

        mock_search.side_effect = fake_search
        res = self.client.post("/api/v1/research", json={"profile_id": prof["id"], "query": "AI agents", "mode": "trends"})
        self.assertEqual(res.status_code, 200)
        data = res.json()
        adapters = [e["adapter"] for e in data["engines"]]
        self.assertIn("google_news", adapters)
        ts = data["synthesis"]["trend_summary"]
        self.assertFalse(ts["has_timeseries"])
        self.assertEqual(ts["observed_trend"], "Trend series unavailable; score based on live search/news signals.")

    @patch("app.main.search")
    def test_amazon_discovery_and_shopping_fallback(self, mock_search):
        prof = self.client.post("/api/v1/profiles", json={
            "label": "Buyer", "profile_type": "individual", "objective": "product",
            "country": "in", "language": "en", "interests": [], "entities": [],
        }).json()

        def fake_product_search(adapter, query, country, lang, watch=None):
            if adapter == "amazon_search":
                return ("/amazon/search", {}, 1, 10, 200, [{"title": "iPhone 17", "asin": "B0FQF9TJ65", "price_string": "₹79,900", "url": "https://www.amazon.in/dp/B0FQF9TJ65", "rating": "4.7", "reviews": "862", "seller": "Amazon"}])
            if adapter == "amazon_product":
                return ("/amazon/product", {}, 1, 12, 200, [{"title": "Apple iPhone 17", "asin": "B0FQF9TJ65", "price": "₹79,900.00", "availability_status": "In stock", "seller": "Apple Store", "link": "https://www.amazon.in/dp/B0FQF9TJ65"}])
            return ("/google_shopping", {}, 10, 15, 200, [{"title": "Apple iPhone 17", "price": "₹82,900", "source": "Apple India", "product_link": "https://www.google.com/search?q=iphone+17", "product_id": "gp123"}])

        mock_search.side_effect = fake_product_search
        res = self.client.post("/api/v1/research", json={"profile_id": prof["id"], "query": "iPhone 17", "mode": "products"})
        self.assertEqual(res.status_code, 200)
        data = res.json()
        adapters = [e["adapter"] for e in data["engines"]]
        self.assertEqual(set(adapters), {"amazon_search", "amazon_product", "google_shopping"})
        amz_item = next(s for s in data["sources"] if "amazon_product" in s["engines"])
        self.assertEqual(amz_item["provider_label"], "Amazon observation")
        self.assertEqual(amz_item["availability"], "In stock")
        gshop_item = next(s for s in data["sources"] if "google_shopping" in s["engines"])
        self.assertEqual(gshop_item["provider_label"], "Google Shopping observation")

        # Direct failed ASIN falls back cleanly to Google Shopping.
        def fake_asin_fallback(adapter, query, country, lang, watch=None):
            if adapter == "amazon_product":
                raise scrapingdog.ProviderError("Scrapingdog returned HTTP 404", 404)
            return ("/google_shopping", {}, 10, 15, 200, [{"title": "Fallback Product", "price": "$799", "source": "Best Buy", "product_link": "https://www.google.com/search?q=fb", "product_id": "fb1"}])

        mock_search.side_effect = fake_asin_fallback
        fb = self.client.post("/api/v1/research", json={"profile_id": prof["id"], "query": "B000000001", "mode": "products"})
        self.assertEqual(fb.status_code, 200)
        self.assertIn("google_shopping", [e["adapter"] for e in fb.json()["engines"]])

    @patch("app.main.search")
    def test_business_mode_routes_search_news_jobs(self, mock_search):
        prof = self.client.post("/api/v1/profiles", json={
            "label": "Biz", "profile_type": "business", "objective": "business",
            "country": "us", "language": "en", "interests": ["AI"], "entities": [],
        }).json()
        mock_search.side_effect = lambda adapter, q, c, l, w=None: (
            scrapingdog.PROVIDERS[adapter]["endpoint"], {}, 5, 10, 200,
            [{"title": f"{adapter} OpenAI signal", "link": f"https://example.com/{adapter}", "company_name": "OpenAI" if adapter == "google_jobs" else None}]
        )
        res = self.client.post("/api/v1/research", json={"profile_id": prof["id"], "query": "OpenAI", "mode": "business"})
        self.assertEqual(res.status_code, 200)
        adapters = [e["adapter"] for e in res.json()["engines"]]
        self.assertEqual(adapters, ["google_search", "google_news", "google_jobs"])
        self.assertEqual(res.json()["intent"], "business")

    @patch("app.main.search")
    def test_dedicated_news_desk_and_ripple_trace(self, mock_search):
        prof = self.client.post("/api/v1/profiles", json={
            "label": "NewsReader", "profile_type": "business", "objective": "business",
            "country": "in", "language": "en", "interests": ["AI", "Pricing"], "entities": ["OpenAI"],
        }).json()
        mock_search.return_value = ("/google_news/v2", {}, 5, 15, 200, [
            {"title": "OpenAI cuts API price by 25% in India", "link": "https://news.example.in/openai-price", "source": "Tech News", "date": "2 hours ago", "snippet": "Lower inference pricing for enterprise developers."}
        ])
        news_res = self.client.post("/api/v1/news", json={"profile_id": prof["id"], "query": "OpenAI"})
        self.assertEqual(news_res.status_code, 200)
        data = news_res.json()
        self.assertEqual(data["engine"]["adapter"], "google_news")
        self.assertEqual(len(data["stories"]), 1)
        ripple = data["stories"][0]["ripple"]
        self.assertEqual(ripple["confidence"], "heuristic")
        self.assertTrue(ripple["followup_query"])

        mock_search.return_value = ("/google", {}, 5, 12, 200, [
            {"title": "Competitors respond to OpenAI price drop", "link": "https://comp.example.com/price", "snippet": "Market response"}
        ])
        trace_res = self.client.post("/api/v1/news/ripple/trace", json={"profile_id": prof["id"], "followup_query": ripple["followup_query"]})
        self.assertEqual(trace_res.status_code, 200)
        self.assertEqual(len(trace_res.json()["results"]), 1)

    @patch("app.main.search")
    def test_keyword_rank_checker_top_20_match(self, mock_search):
        def fake_serp(adapter, query, country, lang, watch=None):
            page = (watch or {}).get("page", 0)
            if page == 0:
                return ("/google", {}, 5, 10, 200, [
                    {"title": f"Result {i}", "link": f"https://other{i}.com/p"} for i in range(1, 11)
                ])
            return ("/google", {}, 5, 10, 200, [
                {"title": "Scrapingdog Official", "link": "https://www.scrapingdog.com/serp-api", "snippet": "Best SERP API"}
            ])

        mock_search.side_effect = fake_serp
        res = self.client.post("/api/v1/keyword-rank", json={"keyword": "scraping api", "domain": "https://scrapingdog.com", "country": "us"})
        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertTrue(body["found"])
        self.assertEqual(body["position"], 11)
        self.assertEqual(body["target_domain"], "scrapingdog.com")
        self.assertEqual(body["matched_url"], "https://www.scrapingdog.com/serp-api")

    @patch("app.main.search")
    def test_intelligence_convergence_and_news_categories(self, mock_search):
        prof = self.client.post("/api/v1/profiles", json={
            "label": "ConvUser", "profile_type": "business", "objective": "business",
            "country": "in", "language": "en", "interests": ["AI"], "entities": [],
        }).json()

        def fake_multi(adapter, q, c, l, w=None):
            if adapter == "google_search":
                return ("/google", {}, 5, 10, 200, [{"position": 1, "title": "Zapier AI", "link": "https://zapier.com/ai", "_ai_overview": {"text_blocks": [{"snippet": "Make leads AI automation."}], "references": [{"link": "https://make.com/ai", "title": "Make"}]}}])
            if adapter == "google_ai_mode":
                return ("/google/ai_mode", {}, 10, 12, 200, [{"title": "AI Mode", "link": "https://www.google.com/search?udm=50", "ai_mode": True, "ai_answer_text": "Make leads automation.", "references": [{"link": "https://make.com/ai", "title": "Make"}]}])
            if adapter == "google_news":
                return ("/google_news/v2", {}, 5, 10, 200, [{"title": "OpenAI raises funding round", "link": "https://news.example/funding", "thumbnail": "https://cdn.example/img.jpg", "source": "Reuters"}])
            if adapter == "google_ads_transparency":
                return ("/google/ads_transparency", {}, 5, 10, 200, [{"title": "Monday Ad", "link": "https://ads.example/1", "total_ads": 40}])
            if adapter == "linkedin_company":
                return ("/profile", {}, 5, 10, 200, [{"company_name": "OpenAI", "industry": "Software", "followers": "5M"}])
            if adapter == "linkedin_jobs":
                return ("/linkedinjobs", {}, 5, 10, 200, [{"job_position": "Agentic AI Engineer", "company_name": "OpenAI", "job_location": "India", "job_link": "https://linkedin.com/jobs/1"}])
            if adapter == "google_patents":
                return ("/google_patents", {}, 5, 10, 200, [{"patent_id": "US123", "title": "Neural routing", "link": "https://patents.google.com/patent/US123"}])
            return (scrapingdog.PROVIDERS[adapter]["endpoint"], {}, 5, 10, 200, [])

        mock_search.side_effect = fake_multi
        news_res = self.client.post("/api/v1/news", json={"profile_id": prof["id"], "query": "OpenAI"}).json()
        self.assertEqual(news_res["stories"][0]["thumbnail"], "https://cdn.example/img.jpg")
        self.assertEqual(news_res["stories"][0]["category"], "Business & Markets")

        conv = self.client.post("/api/v1/intelligence/converge", json={"profile_id": prof["id"], "entity": "OpenAI", "domain": "monday.com"}).json()
        self.assertGreaterEqual(conv["convergence"]["convergence_count"], 5)
        self.assertIn("zapier.com", conv["ai_search"]["serp_only_domains"])
        self.assertEqual(conv["linkedin"]["total_jobs_observed"], 1)


if __name__ == "__main__":
    unittest.main()

