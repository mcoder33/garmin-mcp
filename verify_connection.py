"""Live preflight without printing private measurements or secrets."""
import asyncio
from datetime import datetime
from zoneinfo import ZoneInfo
import os
from extended_server import (garmin_extended_catalog, garmin_extended_read,
                             garmin_get_vo2_max, garmin_get_body_battery_samples,
                             garmin_get_health_status, garmin_get_health_status_range)

async def main():
    catalog = await garmin_extended_catalog()
    print(f"Additional methods in installed library: {catalog['available_count']}")
    tz = os.environ.get("GARMIN_REPORT_TIMEZONE")
    now = datetime.now(ZoneInfo(tz)) if tz else datetime.now().astimezone()
    day = now.date().isoformat()
    probes = [
        ("Health Status", lambda: garmin_get_health_status(day)),
        ("Health Status history", lambda: garmin_get_health_status_range(day, day)),
        ("Detailed sleep", lambda: garmin_extended_read("get_daily_sleep", {"cdate": day})),
        ("Training readiness", lambda: garmin_extended_read("get_training_readiness", {"cdate": day})),
        ("Training status", lambda: garmin_extended_read("get_training_status", {"cdate": day})),
        ("Training load", lambda: garmin_extended_read("get_training_four_week_load_balance", {"cdate": day})),
        ("Endurance", lambda: garmin_extended_read("get_endurance_score", {"startdate": day, "enddate": day})),
        ("Intraday steps", lambda: garmin_extended_read("get_steps_data", {"cdate": day})),
        ("Intraday stress", lambda: garmin_extended_read("get_stress_data", {"cdate": day})),
        ("ECG list", lambda: garmin_extended_read("get_ecg_list", {"start": day, "end": day})),
        ("Body Battery samples", lambda: garmin_get_body_battery_samples(day, day)),
        ("VO2 max", lambda: garmin_get_vo2_max(day, day)),
    ]
    for label, call in probes:
        try:
            result = await call()
            data = result.get("data", result.get("results", result))
            empty = data is None or data == [] or data == {} or "no_data" in result
            if "chunks" in result:
                empty = all(c["status"] == "no_data" for c in result["chunks"])
            print(f"{label}: request completed" + (", empty response" if empty else ""))
        except Exception as exc:
            print(f"{label}: not confirmed ({type(exc).__name__}); continuing.")

if __name__ == "__main__":
    asyncio.run(main())
