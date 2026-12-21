import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from uuid import uuid4

import requests

from company_lookup import LookupFailure, lookup, main


@patch("company_lookup.request")
class LookupTests(unittest.TestCase):
    def test_name_search_escapes_registry_text(self, request):
        query = uuid4().hex
        request.return_value.json.return_value = {"items": [{"title": "<b>&" + query}]}
        result = lookup("Company name", f" {query} ", "key")
        request.assert_called_once_with("/search/companies", "key", {"q": query, "items_per_page": 10})
        self.assertIn("&lt;b&gt;&amp;" + query, result)

    def test_number_lookup_writes_profile_and_officers_to_summary(self, request):
        name = uuid4().hex
        request.return_value.json.side_effect = [
            {"company_name": name, "registered_office_address": {"postal_code": "AB1"}},
            {"items": [{"officer_role": "director"}]},
        ]
        with TemporaryDirectory() as directory:
            summary = Path(directory) / "summary"
            with patch.dict(os.environ, SEARCH_BY="Company number", COMPANY_QUERY="123",
                            COMPANIES_HOUSE_API_KEY="key", GITHUB_STEP_SUMMARY=str(summary)):
                main()
            result = summary.read_text()
        self.assertEqual([call.args[0] for call in request.call_args_list],
                         ["/company/00000123", "/company/00000123/officers"])
        for value in (name, "AB1", "director"):
            self.assertIn(value, result)

    def test_invalid_input_never_calls_registry(self, request):
        for mode, query in [("Company name", "  "), ("Company number", "../")]:
            with self.assertRaises(LookupFailure):
                lookup(mode, query, "key")
        request.assert_not_called()

    def test_no_matches_and_service_errors_are_distinct(self, request):
        request.return_value.json.return_value = {"items": []}
        self.assertIn("No companies", lookup("Company name", uuid4().hex, "key"))
        request.return_value.status_code = 404
        self.assertIn("No company", lookup("Company number", "sc000001", "key"))
        request.assert_called_with("/company/SC000001", "key", {})
        for status in (401, 429):
            request.return_value.status_code = status
            with self.assertRaises(LookupFailure):
                lookup("Company number", "123", "key")
        request.side_effect = requests.Timeout()
        with self.assertRaises(LookupFailure):
            lookup("Company number", "123", "key")
