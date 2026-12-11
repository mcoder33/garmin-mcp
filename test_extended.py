import asyncio
import unittest
from unittest.mock import patch

import extended_server as server


class FakeGarmin:
    def get_steps_data(self, cdate):
        """Intraday step samples."""
        return [{"start": cdate + "T17:30:00", "steps": 83}]

    def delete_activity(self, activity_id):
        raise AssertionError("Writes must never be called")


class ExtendedTests(unittest.TestCase):
    def test_read_returns_unmodified_samples(self):
        with patch.object(server, "garmin_class", return_value=FakeGarmin), \
             patch.object(server, "_client", FakeGarmin()):
            result = asyncio.run(server.garmin_extended_read(
                "get_steps_data", {"cdate": "2026-11-26"}))
        self.assertEqual(result["data"][0]["steps"], 83)

    def test_write_and_arbitrary_method_blocked_before_login(self):
        for name in ["delete_activity", "connectapi", "login", "__getattribute__"]:
            with self.subTest(name=name), self.assertRaises(server.ToolError):
                server.invoke_extended(name, {})

    def test_parameters_checked_before_login(self):
        with patch.object(server, "garmin_class", return_value=FakeGarmin), \
             self.assertRaisesRegex(server.ToolError, "Invalid parameters"):
            server.invoke_extended("get_steps_data", {"url": "arbitrary"})

    def test_catalog_reports_only_installed_methods(self):
        with patch.object(server, "garmin_class", return_value=FakeGarmin):
            result = asyncio.run(server.garmin_extended_catalog("steps"))
        self.assertEqual([x["method"] for x in result["methods"]], ["get_steps_data"])
        self.assertIn("cdate", result["methods"][0]["parameters"])
        self.assertIn("get_ecg", result["missing_in_installed_version"])

    def test_body_battery_keeps_raw_samples_and_splits_ranges(self):
        calls = []
        class Client:
            def get(self, path, params=None):
                calls.append((path, params))
                return [{"date": params["startDate"], "bodyBatteryValuesArray": [[1, 72]]}]
        async def fake_fetch(op):
            return {"results": op(Client())}
        with patch.object(server, "fetch", fake_fetch):
            result = asyncio.run(server.garmin_get_body_battery_samples("2026-10-01", "2026-11-27"))
        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[0][1], {"startDate": "2026-10-01", "endDate": "2026-10-31"})
        self.assertEqual(calls[1][1], {"startDate": "2026-11-01", "endDate": "2026-11-27"})
        self.assertEqual(result["results"][0]["bodyBatteryValuesArray"], [[1, 72]])

    def test_vo2_request_and_invalid_range(self):
        calls = []
        class Client:
            def get(self, path, params=None):
                calls.append((path, params))
                return [{"vo2Max": 42}]
        async def fake_fetch(op):
            return {"results": op(Client())}
        with patch.object(server, "fetch", fake_fetch):
            result = asyncio.run(server.garmin_get_vo2_max("2026-11-01", "2026-11-27", ["running"]))
        self.assertEqual(calls, [("/metrics-service/metrics/maxmet/daily/2026-11-01/2026-11-27", {"sport": ["running"]})])
        self.assertEqual(result["results"][0]["vo2Max"], 42)
        with self.assertRaises(ValueError):
            asyncio.run(server.garmin_get_vo2_max("2026-11-27", "2026-11-01"))

    def test_original_and_added_tools_registered(self):
        asyncio.run(server.prepare_tools())
        tools = asyncio.run(server.mcp.list_tools())
        names = {tool.name for tool in tools}
        self.assertTrue({"garmin_get_sleep", "garmin_get_hrv", "garmin_get_heart_rate",
                         "garmin_get_body_battery_samples", "garmin_get_vo2_max",
                         "garmin_extended_catalog", "garmin_extended_read",
                         "garmin_download_activity"} <= names)
        for tool in tools:
            if tool.name != "garmin_download_activity":
                self.assertTrue(tool.annotations.read_only_hint, tool.name)


if __name__ == "__main__":
    unittest.main()
