import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from app import db, intelligence, scrapingdog
from app.main import app


class FakeResp:
    status_code = 200

    def __init__(self, payload):
        self._payload = payload

    def json(self):
        return self._payload


class InfluencerEvaluatorTests(unittest.TestCase):
    def setUp(self):
        scrapingdog.clear_cache()
        self.tempdir = tempfile.TemporaryDirectory()
        self.db_patch = patch.object(db, "DB_PATH", str(Path(self.tempdir.name) / "inf.sqlite3"))
        self.db_patch.start()
        self.client_ctx = TestClient(app)
        self.client = self.client_ctx.__enter__()

    def tearDown(self):
        self.client_ctx.__exit__(None, None, None)
        self.db_patch.stop()
        self.tempdir.cleanup()

    @patch.dict(os.environ, {"SCRAPINGDOG_API_KEY": "test-key"})
    @patch("app.scrapingdog.httpx.get")
    def test_youtube_channel_and_instagram_adapters(self, get):
        get.return_value = FakeResp({
            "about": {
                "subscribers_extracted": 1670000,
                "subscribers": "1.67M subscribers",
                "views": "526,869,650 views",
                "description": "Gaming PC & laptop reviews in India",
            },
            "channel": {
                "id": "UC123",
                "title": "Venom's Tech",
                "handle": "@venomstech",
            },
        })
        endpoint, params, credits, _, status, res = scrapingdog.search("youtube_channel", "VenomsTech", "in", "en")
        self.assertEqual((endpoint, credits, status), ("/youtube/channel", 5, 200))
        self.assertEqual(params["channel_id"], "@VenomsTech")
        self.assertEqual(res[0]["subscribers_exact"], 1670000)

        get.return_value = FakeResp({
            "username": "venomstech",
            "full_name": "Venom's Tech",
            "followers_count": 179780,
            "bio": "Tech Creator India",
            "owner_to_timeline_media": {"media": [{"caption": "New GPU test"}]},
        })
        ep2, p2, cr2, _, st2, ig = scrapingdog.search("instagram_profile", "@venomstech", "in", "en")
        self.assertEqual((ep2, cr2, st2), ("/instagram/profile", 5, 200))
        self.assertEqual(p2["username"], "venomstech")
        self.assertEqual(ig[0]["followers_count"], 179780)

    def test_evaluate_influencers_ranks_high_value_above_low_reach(self):
        business = {
            "product": "Gaming Earbuds",
            "price": "₹2,999",
            "target_audience": "18-30 Indian gamers tech buyers",
            "goal": "sales",
            "budget": 500000,
            "platform": "youtube",
        }
        candidates = [
            {
                "handle": "@MegaLifestyle",
                "display_name": "Mega Lifestyle",
                "platform": "youtube",
                "live_followers": 1_000_000,
                "recent_video_views": [50_000, 60_000, 55_000],
                "supplied_audience_match_pct": 25,
                "fee": 300_000,
            },
            {
                "handle": "@VenomsTech",
                "display_name": "Venom's Tech",
                "platform": "youtube",
                "live_followers": 1_670_000,
                "recent_video_views": [931706, 360179, 221889, 610624, 1481134],
                "supplied_audience_match_pct": 80,
                "fee": 250_000,
            },
        ]
        report = intelligence.evaluate_influencers(business, candidates)
        ranked = report["ranked_influencers"]
        self.assertEqual(ranked[0]["handle"], "@VenomsTech")
        self.assertEqual(ranked[0]["avg_views"], 610624)
        self.assertEqual(ranked[0]["verdict"], "High Value")
        self.assertAlmostEqual(ranked[0]["view_to_follower_ratio"], 36.6, places=1)
        self.assertEqual(ranked[1]["verdict"], "Low Reach, High Risk")
        self.assertGreater(ranked[1]["cost_per_relevant_view"], ranked[0]["cost_per_relevant_view"])

    def test_evaluate_influencers_route(self):
        prof = self.client.post(
            "/api/v1/profiles",
            json={"profile_type": "business", "label": "Audio Brand", "country": "in"},
        ).json()

        def fake_search(adapter, query, country, lang, watch=None):
            if adapter == "youtube_search":
                return ("/youtube/search", {}, 5, "mock", 200, [
                    {"title": "Earbuds Review", "link": "https://yt.example/1", "views": "931,706 views"},
                    {"title": "Gaming Setup", "link": "https://yt.example/2", "views": "610,624 views"},
                    {"title": "Budget Mic", "link": "https://yt.example/3", "views": "360,179 views"},
                    {"channel_match": True, "subscribers_raw": "1.67M", "thumbnail": "https://img.example/a.jpg"},
                ])
            if adapter == "youtube_channel":
                return ("/youtube/channel", {}, 5, "mock", 200, [{
                    "channel_id": "UC123",
                    "channel_name": "Venom's Tech",
                    "subscribers_exact": 1670000,
                    "description": "Indian gaming & hardware reviews",
                }])
            return ("/google_search", {}, 5, "mock", 200, [])

        with patch("app.main.search", side_effect=fake_search):
            res = self.client.post("/api/v1/influencers/evaluate", json={
                "profile_id": prof["id"],
                "product": "Gaming Earbuds",
                "price": "₹2,999",
                "target_audience": "18-30 Indian gamers hardware buyers",
                "goal": "sales",
                "budget": 500000,
                "platform": "youtube",
                "candidates": [{
                    "handle": "@VenomsTech",
                    "platform": "youtube",
                    "fee": 250000,
                    "supplied_audience_match_pct": 80,
                }],
            })
        self.assertEqual(res.status_code, 200)
        body = res.json()
        top = body["ranked_influencers"][0]
        self.assertEqual(top["display_name"], "Venom's Tech")
        self.assertEqual(top["followers"], 1670000)
        self.assertEqual(top["avg_views"], 610624)
        self.assertEqual(top["verdict"], "High Value")


    def test_creator_audit_route_and_profile_lens_switch(self):
        signup = self.client.post(
            "/api/v1/auth/signup",
            json={"email": "creator_audit@botherhub.in", "password": "secretpassword123", "country": "in"},
        ).json()
        prof = signup["profile"]
        token = signup["token"]

        # Switch profile lens from business -> individual via PATCH
        patched = self.client.patch(
            f"/api/v1/profiles/{prof['id']}",
            json={"profile_type": "individual", "objective": "news"},
        )
        self.assertEqual(patched.status_code, 200)
        self.assertEqual(patched.json()["profile_type"], "individual")

        def fake_search(adapter, query, country, lang, watch=None):
            if adapter == "youtube_search":
                return ("/youtube/search", {}, 5, "mock", 200, [
                    {"title": "Laptop Review", "link": "https://yt.example/1", "views": "610,000 views"},
                    {"title": "Gaming Mouse", "link": "https://yt.example/2", "views": "800,000 views"},
                    {"title": "Desk Tour", "link": "https://yt.example/3", "views": "400,000 views"},
                ])
            if adapter == "youtube_channel":
                return ("/youtube/channel", {}, 5, "mock", 200, [{
                    "channel_id": "UC123",
                    "channel_name": "Venom's Tech",
                    "subscribers_exact": 1670000,
                    "description": "Tech and gaming hardware creator India",
                }])
            if adapter == "google_search":
                return ("/google", {}, 5, "mock", 200, [
                    {"title": "Logitech Creator Program", "link": "https://logitech.com/creators", "snippet": "Partner with Logitech"},
                ])
            return ("/google", {}, 5, "mock", 200, [])

        # Unauthenticated request must fail closed with 401
        unauth = self.client.post("/api/v1/creators/audit", json={
            "profile_id": prof["id"],
            "handle": "@VenomsTech",
            "platform": "youtube",
            "niche": "Tech & Gaming",
        })
        self.assertEqual(unauth.status_code, 401)

        with patch("app.main.search", side_effect=fake_search):
            res = self.client.post(
                "/api/v1/creators/audit",
                headers={"Authorization": f"Bearer {token}"},
                json={
                    "profile_id": prof["id"],
                    "handle": "@VenomsTech",
                    "platform": "youtube",
                    "niche": "Tech & Gaming",
                    "peer_handles": ["@GyanTherapy"],
                    "retention_pct": 52,
                    "core_audience_pct": 80,
                },
            )

        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertEqual(body["creator"]["followers"], 1670000)
        self.assertEqual(body["creator"]["avg_views"], 610000)
        self.assertEqual(body["creator"]["health_tier"], "Viral / Algorithmic Momentum")
        self.assertIsNotNone(body["rate_card"])
        self.assertEqual(body["rate_card"]["niche_category"], "tech")
        self.assertGreater(body["rate_card"]["dedicated_video_mid"], 0)
        self.assertEqual(len(body["peer_benchmarks"]), 1)
        self.assertEqual(body["sponsor_leads"][0]["domain"], "logitech.com")

    def test_discover_top_10_category_creators_and_evaluate_best(self):
        prof = self.client.post(
            "/api/v1/profiles",
            json={"label": "Brand Buyer", "profile_type": "business", "objective": "business"},
        ).json()

        def fake_search(adapter, query, *args, **kwargs):
            if adapter == "youtube_search":
                return ("/youtube/search", {}, 5, "mock", 200, [
                    {
                        "title": f"Review for {query}",
                        "link": "https://yt.example/v1",
                        "views": "450,000 views",
                        "channel": {"name": "Venom's Tech", "link": "https://www.youtube.com/@VenomsTech", "subscribers": "1.6M subscribers"},
                    },
                ])
            if adapter == "youtube_channel":
                return ("/youtube/channel", {}, 5, "mock", 200, [{
                    "channel_id": "UC123",
                    "channel_name": query,
                    "subscribers_exact": 1000000,
                    "description": "Indian tech & gaming reviews",
                }])
            return ("/google", {}, 5, "mock", 200, [])

        with patch("app.main.search", side_effect=fake_search):
            disc_res = self.client.post("/api/v1/influencers/discover", json={
                "profile_id": prof["id"],
                "category": "tech",
                "platform": "youtube",
                "limit": 10,
            })
            self.assertEqual(disc_res.status_code, 200)
            disc_body = disc_res.json()
            self.assertEqual(disc_body["total_found"], 10)
            self.assertEqual(len(disc_body["creators"]), 10)

            eval_res = self.client.post("/api/v1/influencers/evaluate", json={
                "profile_id": prof["id"],
                "product": disc_body["default_product"],
                "target_audience": disc_body["default_audience"],
                "goal": "sales",
                "budget": 500000,
                "platform": "youtube",
                "candidates": [
                    {
                        "handle": c["handle"],
                        "platform": c["platform"],
                        "display_name": c["display_name"],
                        "fee": c["estimated_fee"],
                    }
                    for c in disc_body["creators"]
                ],
            })
            self.assertEqual(eval_res.status_code, 200)
            eval_body = eval_res.json()
            self.assertEqual(len(eval_body["ranked_influencers"]), 10)
            self.assertIsNotNone(eval_body["recommendation"]["top_pick"])

    def test_email_password_signup_and_login(self):
        signup = self.client.post("/api/v1/auth/signup", json={
            "email": "founder@botherhub.in",
            "password": "secretpassword123",
            "country": "in",
            "language": "en",
        })
        self.assertEqual(signup.status_code, 201)
        signup_body = signup.json()
        self.assertEqual(signup_body["user"]["email"], "founder@botherhub.in")
        self.assertEqual(signup_body["profile"]["label"], "founder")

        # Duplicate signup must return 409
        dup = self.client.post("/api/v1/auth/signup", json={
            "email": "founder@botherhub.in",
            "password": "secretpassword123",
        })
        self.assertEqual(dup.status_code, 409)

        # Wrong password must return 401
        bad_login = self.client.post("/api/v1/auth/login", json={
            "email": "founder@botherhub.in",
            "password": "wrongpassword",
        })
        self.assertEqual(bad_login.status_code, 401)

        # Valid login returns same linked profile
        ok_login = self.client.post("/api/v1/auth/login", json={
            "email": "founder@botherhub.in",
            "password": "secretpassword123",
        })
        self.assertEqual(ok_login.status_code, 200)
        self.assertEqual(ok_login.json()["profile"]["id"], signup_body["profile"]["id"])

    def test_truth_engagement_route_organic_vs_spam(self):
        prof = self.client.post(
            "/api/v1/profiles",
            json={"label": "Truth Tester", "profile_type": "business", "objective": "business"},
        ).json()

        def fake_search(adapter, query, *args, **kwargs):
            if adapter == "youtube_video":
                return ("/youtube/video", {}, 5, "mock", 200, [{
                    "title": "Honest Gaming Earbuds Review",
                    "link": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
                    "views": 100000,
                    "likes": 4500,
                    "comment_count": 420,
                }])
            if adapter == "youtube_comments":
                return ("/youtube/comments", {}, 5, "mock", 200, [
                    {"author": "Rohan", "text": "What is the price of these earbuds and where is the Amazon link?"},
                    {"author": "Ananya", "text": "Is the mic quality worth it for BGMI and calls?"},
                    {"author": "Vikram", "text": "Bought this after your last review, battery life is solid!"},
                    {"author": "Bot1", "text": "first"},
                ])
            return ("/google", {}, 5, "mock", 200, [])

        with patch("app.main.search", side_effect=fake_search):
            res = self.client.post("/api/v1/creators/truth-engagement", json={
                "profile_id": prof["id"],
                "handle": "@VenomsTech",
                "video_url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
            })
        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertGreaterEqual(body["truth_score"], 75)
        self.assertEqual(body["verdict"], "Verified Organic Engagement")
        self.assertEqual(body["metrics"]["engagement_rate_pct"], 4.92)
        self.assertGreater(body["comment_audit"]["buyer_intent_pct"], 50.0)
        self.assertEqual(len(body["comment_audit"]["top_buyer_intent_comments"]), 3)

