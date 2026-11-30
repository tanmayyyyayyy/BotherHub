import unittest
from unittest.mock import patch

import httpx

from app.serpapi import search_yahoo, yahoo_params


class YahooSearchTests(unittest.TestCase):
    @patch.dict("os.environ", {"SERPAPI_API_KEY": "test-secret"})
    @patch("app.serpapi.httpx.get")
    def test_yahoo_sends_key_without_returning_it(self, get):
        get.return_value = httpx.Response(200, json={"organic_results": [{"title": "A result"}]})
        params = yahoo_params("AI battery recycling", "gb")
        endpoint, trace, _, _, _, results = search_yahoo(params)
        get.assert_called_once_with(endpoint, params={**params, "api_key": "test-secret"}, timeout=15)
        self.assertEqual(trace["vc"], "uk")
        self.assertNotIn("api_key", trace)
        self.assertEqual(results, [{"title": "A result"}])
