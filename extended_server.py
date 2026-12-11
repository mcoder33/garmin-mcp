"""Personal Garmin MCP plus additional, explicitly allowlisted reads."""
import asyncio
import inspect
import os
from pathlib import Path
import threading

from garmin_personal_mcp.server import mcp, fetch, parse_range, READS_GARMIN
from garmin_personal_mcp.garmin_api import in_windows
from garmin_personal_mcp import garmin_client, sleep, hrv
from nightly import valid_day, classify_error, response, summarize
from datetime import date as Date
from mcp.server.mcpserver.exceptions import ToolError

# These are data reads, not arbitrary method dispatch or an arbitrary URL proxy.
READ_METHODS = frozenset("""
get_steps_data get_daily_movement get_floors get_all_day_events
get_all_day_stress get_stress_data get_body_battery get_body_battery_events
get_respiration_data get_spo2_data get_heart_rates get_hrv_data get_hrv_data_range
get_sleep_data get_daily_sleep get_sleep_daily get_naps
get_health_status get_health_status_range get_sleep_scores_daily get_sleep_scores_weekly
get_body_battery_message get_jetlag_status
get_health_snapshots get_health_snapshots_range get_health_snapshot get_health_snapshot_epochs
get_ecg get_ecg_daily get_ecg_list
get_training_readiness get_training_readiness_range get_morning_training_readiness get_training_status
get_training_load_activities get_max_metrics_latest get_max_metrics_range
get_functional_threshold_power_range get_running_economy get_stamina_curve_change
get_exercise_stats get_one_rep_max get_one_rep_max_history get_power_curve
get_power_zones get_power_zones_for_sport
get_daily_training_status get_weekly_training_status get_training_four_week_load_balance
get_endurance_score get_running_tolerance get_running_economy_range
get_current_biometrics get_cycling_ability get_cycling_ability_range get_cycling_ftp
get_critical_swim_speed get_critical_swim_speed_range get_stamina_curve
get_fitness_age_daily get_fitness_age_details get_fitness_age_weekly
get_acclimation_stats get_spo2_acclimation_data get_biometric_stats
get_lactate_threshold get_heat_altitude_acclimation get_heat_altitude_acclimation_range
get_heart_rate_zones get_heart_rate_zones_v2 get_fitnessage_data get_manual_stress_levels
get_lifestyle_logging_data get_daily_intensity_minutes_stats get_hourly_intensity_minutes
get_intensity_minutes_data get_daily_stats get_daily_steps get_daily_stress_stats
get_daily_summaries get_daily_respiration_stats get_daily_body_battery_stats
get_daily_floors_stats get_daily_heart_rate_stats get_rhr_daily get_rhr_day
get_calories_daily get_calorie_summary get_hydration_all_data get_hydration_data
get_daily_hydration_stats get_nutrition_daily_food_log get_nutrition_daily_meals
get_nutrition_daily_settings get_nutrition_status
get_body_composition get_blood_pressure get_blood_pressure_day get_daily_last_blood_pressure
get_sleep_stats_overall get_sleep_stats_weekly get_stats get_stats_averages
get_weekly_steps get_monthly_steps get_weekly_stress get_weekly_calories_stats
get_weekly_floors_stats get_weekly_heart_rate_stats get_weekly_hydration_stats
get_weekly_intensity_minutes get_weekly_wellness_stats get_monthly_wellness_stats
get_sync_timestamp get_usage_indicators get_user_timezone get_unit_system
get_user_profile get_personal_information get_user_statistics get_lifetime_totals
get_activities get_activity get_activity_details get_activity_splits
get_activity_split_summaries get_activity_hr_in_timezones get_activity_weather
get_activity_exercise_sets get_activity_gear get_activity_power_curve
get_activity_workouts get_adjacent_activities get_available_metrics get_fastest_splits
get_favorite_activities get_last_activity get_progress_summary_between_dates
get_weekly_activity_stats get_effective_goals get_user_goals
get_devices get_device_last_used get_device_settings get_device_alarms
get_goals get_personal_record get_race_predictions get_max_metrics get_hill_score
get_workouts get_workout_by_id get_scheduled_workouts
get_menstrual_cycle_data get_menstrual_data_for_date
""".split())

TOKENSTORE = Path(os.environ.get(
    "GARMIN_EXTENDED_TOKENSTORE", "~/.config/garmin-mcp-extended/session"
)).expanduser()
class ReadFailure(ToolError):
    def __init__(self, status):
        self.status = status
        super().__init__(f"Garmin read failed: {status}; no response details disclosed.")


_client = None
_lock = threading.Lock()


def garmin_class():
    try:
        from garminconnect import Garmin
    except ImportError:
        raise ToolError("Install dependencies with launch.command first.") from None
    return Garmin


def available_methods():
    cls = garmin_class()
    return {name: getattr(cls, name) for name in sorted(READ_METHODS)
            if callable(getattr(cls, name, None))}


def invoke_extended(method, parameters):
    global _client
    if method not in READ_METHODS:
        raise ToolError("Method is not an allowed data read. Use garmin_extended_catalog.")
    methods = available_methods()
    if method not in methods:
        raise ToolError("Method is unavailable in this installed version. Check the catalog.")
    try:
        inspect.signature(methods[method]).bind(None, **parameters)
    except TypeError as exc:
        raise ToolError(f"Invalid parameters: {exc}") from None
    with _lock:
        if _client is None:
            if not (TOKENSTORE / "garmin_tokens.json").is_file():
                raise ReadFailure("access_error")
            client = garmin_class()()
            try:
                client.login(str(TOKENSTORE))
            except Exception as exc:
                raise ReadFailure(classify_error(exc)) from None
            _client = client
        try:
            return getattr(_client, method)(**parameters)
        except Exception as exc:
            # Do not return HTTP bodies, auth state, or credentials in MCP errors.
            raise ReadFailure(classify_error(exc)) from None


@mcp.tool(title="List extended Garmin data", annotations=READS_GARMIN)
async def garmin_extended_catalog(search: str = "") -> dict:
    """Discover supported extra reads and their exact parameters before calling
    garmin_extended_read. Covers intraday steps/movement/stress, ECG waveforms,
    health snapshot epochs, respiration, training, activities, devices and more.
    search: optional substring in a method name or documentation, e.g. steps or ecg.
    listed means the installed library supports the method, NOT that this account
    has measurements. Dates and device support must be checked with a real call.
    """
    methods = available_methods()
    entries = []
    for name, fn in methods.items():
        doc = inspect.getdoc(fn) or ""
        if search.casefold() not in (name + " " + doc).casefold():
            continue
        sig = inspect.signature(fn)
        sig = sig.replace(parameters=[p for p in sig.parameters.values() if p.name != "self"])
        entries.append({"method": name, "parameters": str(sig), "description": doc})
    return {"methods": entries, "available_count": len(methods),
            "session_saved": (TOKENSTORE / "garmin_tokens.json").is_file(),
            "missing_in_installed_version": sorted(READ_METHODS - methods.keys())}


@mcp.tool(title="Read extended Garmin data", annotations=READS_GARMIN)
async def garmin_extended_read(method: str, parameters: dict | None = None) -> dict:
    """Read extra Garmin Connect data using a method and exact keyword arguments
    from garmin_extended_catalog. Examples: get_steps_data {cdate: YYYY-MM-DD},
    get_daily_movement {cdate: YYYY-MM-DD}, get_stress_data {cdate: YYYY-MM-DD},
    get_ecg_list {start: YYYY-MM-DD, end: YYYY-MM-DD}, get_ecg {ecg_id: ID}.
    Returns full data without dropping sample arrays. Prefer one day for detailed
    readings, page lists using their documented parameters, and correlate movement
    with pulse in the same timezone before interpreting a pulse increase.
    Read-only allowlist: no editing, deleting, uploading or arbitrary API requests.
    """
    result = await asyncio.to_thread(invoke_extended, method, parameters or {})
    return {"method": method, "data": result}


@mcp.tool(title="Get Garmin Health Status", annotations=READS_GARMIN)
async def garmin_get_health_status(date: str | None = None) -> dict:
    """Full Health Status for one day: personal baselines, deviations and skin
    temperature when Garmin supplies them. An empty response is not a measurement.
    Date YYYY-MM-DD (default today as resolved by Garmin Connect)."""
    return await garmin_extended_read("get_health_status", {"cdate": date})


@mcp.tool(title="Get Garmin Health Status history", annotations=READS_GARMIN)
async def garmin_get_health_status_range(start: str | None = None,
                                         end: str | None = None) -> dict:
    """Health Status by day, including available baseline and temperature fields.
    Dates inclusive, default seven days. Original responses remain intact in
    bounded 31-day chunks; empty chunks remain explicitly visible."""
    from datetime import timedelta
    first, last = parse_range(start, end)
    chunks = []
    while first <= last:
        stop = min(first + timedelta(days=30), last)
        a, b = first.isoformat(), stop.isoformat()
        result = await garmin_extended_read("get_health_status_range", {"start": a, "end": b})
        data = result["data"]
        chunks.append({"start": a, "end": b, "data": data,
                       "status": "no_data" if data is None or data == {} or data == [] else "returned"})
        first = stop + timedelta(days=1)
    return {"chunks": chunks}


@mcp.tool(title="Get VO2 max history", annotations=READS_GARMIN)
async def garmin_get_vo2_max(start: str | None = None, end: str | None = None,
                            sport: list[str] | None = None) -> dict:
    """Daily VO2 max through the official Personal API. Dates inclusive YYYY-MM-DD;
    defaults to seven days. Optional Garmin sport keys. No extended login needed.
    """
    first, last = parse_range(start, end)
    return await fetch(lambda c: in_windows(first, last, 366, lambda a, b: c.get(
        f"/metrics-service/metrics/maxmet/daily/{a}/{b}",
        params={"sport": sport} if sport else None)))


@mcp.tool(title="Get full Body Battery samples", annotations=READS_GARMIN)
async def garmin_get_body_battery_samples(start: str | None = None,
                                          end: str | None = None) -> dict:
    """Every Body Battery reading, timestamps and events via the official Personal
    API, without stripping or interval aggregation. Prefer one day. Dates inclusive.
    """
    first, last = parse_range(start, end)
    return await fetch(lambda c: in_windows(first, last, 31, lambda a, b: c.get(
        "/wellness-service/wellness/bodyBattery/reports/daily",
        params={"startDate": a.isoformat(), "endDate": b.isoformat()})))



async def nightly_source(call):
    try:
        return response(await asyncio.to_thread(call))
    except ReadFailure as exc:
        return {"status": exc.status}
    except Exception as exc:
        return {"status": classify_error(exc)}


@mcp.tool(title="Read nightly Garmin metrics", annotations=READS_GARMIN)
async def garmin_get_nightly_metrics(date: str, source: str = "personal",
                                      availability_only: bool = False) -> dict:
    """Read one night, identified by its ending date YYYY-MM-DD.
    personal uses the official Personal API; connect requires a separate saved
    Garmin Connect login. No automatic fallback or extra login. Preserves full
    returned sleep/HRV data, including skin temperature and Health Status IF
    supplied. availability_only omits all measurement values and raw responses.
    unknown means a field was absent, not that the device cannot measure it.
    unsupported describes the selected API/library, never the user's device.
    No medical interpretation or reconstruction of Garmin Health Status.
    """
    valid_day(date)
    if source not in ("personal", "connect"):
        raise ToolError("source must be personal or connect")
    if source == "personal":
        day = Date.fromisoformat(date)
        sources = {
            "sleep": await nightly_source(lambda: garmin_client.call(lambda c: sleep.get_sleep(c, day))),
            "hrv": await nightly_source(lambda: garmin_client.call(lambda c: hrv.get_hrv(c, day))),
            "health_status": {"status": "unsupported", "reason": "no_documented_personal_api_endpoint"},
        }
    else:
        methods = available_methods()
        sources = {}
        for label, method in (("sleep", "get_daily_sleep"), ("hrv", "get_hrv_data"),
                              ("health_status", "get_health_status")):
            if method not in methods:
                sources[label] = {"status": "unsupported", "reason": "method_missing_in_installed_library"}
                continue
            # Only verified keyword contracts are called; library changes fail closed.
            try:
                inspect.signature(methods[method]).bind(None, cdate=date)
            except TypeError:
                sources[label] = {"status": "unsupported", "reason": "unverified_method_signature"}
                continue
            sources[label] = await nightly_source(lambda m=method: invoke_extended(m, {"cdate": date}))
    result = {"date": date, "source": source, "fields": summarize(sources), "sources": sources}
    if availability_only:
        result["sources"] = {k: {a: b for a, b in v.items() if a != "data"}
                             for k, v in sources.items()}
    return result


async def prepare_tools():
    # Preserve all original reads and the explicitly requested local FIT download.
    for tool in await mcp.list_tools():
        if not (tool.annotations and tool.annotations.read_only_hint is True) \
                and tool.name != "garmin_download_activity":
            mcp.remove_tool(tool.name)


if __name__ == "__main__":
    asyncio.run(prepare_tools())
    mcp.run()
