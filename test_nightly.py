import asyncio
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
import extended_server as server
from nightly import classify_error, field_status, response, valid_day

class StatusTests(unittest.TestCase):
    def test_zero_and_empty(self):
        self.assertEqual(field_status({'skinTempData': {'deviation': 0}}, ('skinTempData',))['status'], 'available')
        for value in [None, {}, [], {'deviation': None}]:
            self.assertEqual(field_status({'skinTempData': value}, ('skinTempData',))['status'], 'no_data')
            self.assertEqual(response(value)['status'], 'no_data')
        self.assertEqual(response(0)['status'], 'available')

    def test_absence_is_unknown(self):
        self.assertEqual(field_status({}, ('skinTempData',)), {'status': 'unknown', 'reason': 'field_not_returned'})

    def test_errors(self):
        for code, expected in [(401, 'access_error'), (403, 'access_error'), (429, 'rate_limited'), (404, 'error'), (500, 'error'), (501, 'unsupported')]:
            exc = RuntimeError('sensitive body')
            exc.status_code = code
            self.assertEqual(classify_error(exc), expected)
        self.assertEqual(classify_error(TimeoutError('private host')), 'error')

    def test_dates(self):
        for value in ['2026-12-11', '2024-02-29']:
            self.assertEqual(valid_day(value), value)
        for value in ['20261211', '2026-02-30', 'not-a-date', None]:
            with self.assertRaises(ValueError): valid_day(value)

class NightlyTests(unittest.TestCase):
    def call(self, source='personal', availability_only=False):
        return asyncio.run(server.garmin_get_nightly_metrics('2026-12-01', source, availability_only))

    def test_preservation(self):
        sleep = {'dailySleepDTO': {'avgHeartRate': 60}, 'skinTempData': {'deviation': 0}, 'newField': [1, 2]}
        with patch.object(server.garmin_client, 'call', side_effect=[sleep, {'hrvSummary': {'lastNightAvg': 42}}]):
            result = self.call()
        self.assertEqual(result['sources']['sleep']['data'], sleep)
        self.assertEqual(result['fields']['skin_temperature']['status'], 'available')
        self.assertEqual(result['fields']['hrv']['status'], 'available')
        self.assertEqual(result['fields']['health_status']['status'], 'unsupported')

    def test_embedded_health(self):
        with patch.object(server.garmin_client, 'call', side_effect=[{'healthStatus': {'status': 'synthetic'}}, {}]): result = self.call()
        self.assertEqual(result['fields']['health_status']['status'], 'available')

    def test_availability_privacy(self):
        with patch.object(server.garmin_client, 'call', side_effect=[{'skinTempData': 'PRIVATE_MARKER'}, {'lastNightAvg': 12345}]): result = self.call(availability_only=True)
        self.assertNotIn('PRIVATE_MARKER', json.dumps(result))
        self.assertNotIn('12345', json.dumps(result))
        self.assertTrue(all('data' not in x for x in result['sources'].values()))

    def test_partial_access_error_sanitized(self):
        exc = RuntimeError('secret token and health payload'); exc.status_code = 403
        with patch.object(server.garmin_client, 'call', side_effect=[exc, {'lastNightAvg': 45}]): result = self.call()
        self.assertEqual(result['fields']['skin_temperature']['status'], 'access_error')
        self.assertEqual(result['fields']['hrv']['status'], 'available')
        self.assertNotIn('secret', json.dumps(result))

    def test_no_fallback(self):
        with patch.object(server.garmin_client, 'call', return_value=None), patch.object(server, 'invoke_extended') as connect: result = self.call()
        connect.assert_not_called()
        self.assertEqual(result['fields']['skin_temperature']['status'], 'no_data')

    def test_missing_methods(self):
        with patch.object(server, 'available_methods', return_value={}): result = self.call('connect')
        self.assertTrue(all(x['status'] == 'unsupported' for x in result['sources'].values()))

    def test_connect_health(self):
        class Fake:
            def get_daily_sleep(self, cdate): pass
            def get_hrv_data(self, cdate): pass
            def get_health_status(self, cdate): pass
        with patch.object(server, 'garmin_class', return_value=Fake), patch.object(server, 'invoke_extended', side_effect=[{'skinTempData': {'deviation': 0}}, {}, {'status': 'synthetic'}]) as invoke: result = self.call('connect')
        self.assertEqual(invoke.call_args_list[-1].args, ('get_health_status', {'cdate': '2026-12-01'}))
        self.assertEqual(result['fields']['health_status']['status'], 'available')

    def test_changed_signature(self):
        class Fake:
            def get_health_status(self, account_id, day): pass
        with patch.object(server, 'garmin_class', return_value=Fake), patch.object(server, 'invoke_extended') as invoke: result = self.call('connect')
        invoke.assert_not_called()
        self.assertEqual(result['sources']['health_status']['reason'], 'unverified_method_signature')

    def test_invalid_source_before_network(self):
        with patch.object(server.garmin_client, 'call') as call:
            with self.assertRaises(server.ToolError): self.call('arbitrary')
        call.assert_not_called()


    def test_health_temperature_source(self):
        class Fake:
            def get_daily_sleep(self, cdate): pass
            def get_hrv_data(self, cdate): pass
            def get_health_status(self, cdate): pass
        with patch.object(server, 'garmin_class', return_value=Fake), patch.object(server, 'invoke_extended', side_effect=[{'avgHeartRate': 60}, {}, {'avgSkinTempDeviationC': 0}]):
            result = self.call('connect')
        self.assertEqual(result['fields']['skin_temperature']['status'], 'available')
        self.assertEqual(result['fields']['skin_temperature']['source'], 'health_status')

    def test_installed_health_signatures(self):
        import inspect
        from garminconnect import Garmin
        inspect.signature(Garmin.get_health_status).bind(None, cdate='2026-12-01')
        inspect.signature(Garmin.get_health_status_range).bind(None, start='2026-12-01', end='2026-12-02')

    def test_compatibility_health_tools(self):
        class Fake:
            def get_health_status(self, cdate=None): return {'avgSkinTempDeviationC': 0, 'futureField': [1, 2]}
            def get_health_status_range(self, start, end): return []
        with patch.object(server, 'garmin_class', return_value=Fake), patch.object(server, '_client', Fake()):
            result = asyncio.run(server.garmin_get_health_status('2026-12-01'))
            history = asyncio.run(server.garmin_get_health_status_range('2026-01-01', '2026-02-03'))
        self.assertEqual(result['data']['futureField'], [1, 2])
        self.assertEqual(len(history['chunks']), 2)
        self.assertTrue(all(x['status'] == 'no_data' for x in history['chunks']))

class StdioTests(unittest.IsolatedAsyncioTestCase):
    async def test_stdio_synthetic(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client
        code = '''import asyncio
import extended_server as s
s.garmin_client.call = lambda op: {'skinTempData': {'deviation': 0}, 'lastNightAvg': 42}
asyncio.run(s.prepare_tools())
s.mcp.run()
'''
        params = StdioServerParameters(command=sys.executable, args=['-c', code], cwd=Path(__file__).parent)
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write, read_timeout_seconds=15) as session:
                await session.initialize()
                listing = await session.list_tools()
                self.assertIn('garmin_get_nightly_metrics', {x.name for x in listing.tools})
                result = await session.call_tool('garmin_get_nightly_metrics', {'date': '2026-12-01', 'availability_only': True})
                self.assertFalse(result.is_error)
                payload = json.loads(result.content[0].text)
                self.assertEqual(payload['fields']['skin_temperature']['status'], 'available')
                self.assertNotIn('data', payload['sources']['sleep'])

if __name__ == '__main__': unittest.main()
