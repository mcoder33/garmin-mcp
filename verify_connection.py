"""Explicit one-night probe; prints availability only, never measurements."""
import asyncio
import json
import logging
import sys

logging.disable(logging.CRITICAL)
from extended_server import garmin_get_nightly_metrics

async def main():
    if len(sys.argv) not in (2, 3):
        raise SystemExit('Usage: verify_connection.py YYYY-MM-DD [personal|connect]')
    try:
        result = await garmin_get_nightly_metrics(sys.argv[1], sys.argv[2] if len(sys.argv) == 3 else 'personal', True)
    except Exception:
        print('Probe failed; check date, source and local setup. No private response logged.')
        return 1
    print(json.dumps({'source': result['source'], 'sources': result['sources'],
                      'fields': result['fields']}, indent=2))
    return int(any(x['status'] in ('access_error', 'error', 'rate_limited') for x in result['sources'].values()))

if __name__ == '__main__':
    raise SystemExit(asyncio.run(main()))
