"""Classify responses without inferring device support from missing fields."""
from datetime import date

# Response key aliases, not invented endpoints. Unknown fields remain in raw data.
FIELDS = {
    'heart_rate': ('avgHeartRate', 'averageHeartRate'),
    'respiration': ('averageRespirationValue',),
    'spo2': ('averageSpO2Value',),
    'sleep_stress': ('avgSleepStress',),
    'hrv': ('lastNightAvg',),
    'skin_temperature': ('skinTempData', 'skinTemperature', 'avgSkinTempDeviation',
                         'averageSkinTemperatureDeviation', 'avgSkinTempDeviationC', 'avgSkinTempDeviationF'),
    'health_status': ('healthStatus', 'healthStatusDTO'),
}


def valid_day(value):
    if not isinstance(value, str) or date.fromisoformat(value).isoformat() != value:
        raise ValueError('date must be YYYY-MM-DD (the morning the night ended)')
    return value


def has_value(value):
    if value is None or value == '':
        return False
    if isinstance(value, dict):
        return any(has_value(x) for x in value.values())
    if isinstance(value, list):
        return any(has_value(x) for x in value)
    return True  # zero and False must not be discarded


def field_status(payload, aliases):
    found = []
    def walk(value, path):
        if isinstance(value, dict):
            for key, child in value.items():
                child_path = f'{path}.{key}' if path else key
                if key in aliases:
                    found.append((child_path, child))
                else:
                    walk(child, child_path)
        elif isinstance(value, list):
            for i, child in enumerate(value):
                walk(child, f'{path}[{i}]')
    walk(payload, '')
    if not found:
        return {'status': 'unknown', 'reason': 'field_not_returned'}
    return {'status': 'available' if any(has_value(x) for _, x in found) else 'no_data',
            'paths': [path for path, _ in found]}


def classify_error(exc):
    status = getattr(exc, 'status_code', None)
    if status is None:
        status = getattr(getattr(exc, 'response', None), 'status_code', None)
    name = type(exc).__name__
    if status in (401, 403) or name in ('ApiKeyError', 'GarminConnectAuthenticationError'):
        return 'access_error'
    if status == 429 or name == 'GarminConnectTooManyRequestsError':
        return 'rate_limited'
    if status == 501:
        return 'unsupported'
    return 'error'  # 404 alone does not prove device/API non-support


def response(payload):
    return {'status': 'available' if has_value(payload) else 'no_data', 'data': payload}


def summarize(sources):
    fields = {}
    for field, aliases in FIELDS.items():
        source = sources['hrv' if field == 'hrv' else 'sleep']
        if source['status'] not in ('available', 'no_data'):
            fields[field] = {'status': source['status'], 'reason': 'source_unavailable'}
        elif source['status'] == 'no_data':
            fields[field] = {'status': 'no_data', 'reason': 'empty_source'}
        else:
            fields[field] = field_status(source['data'], aliases)
    health = sources['health_status']
    if health['status'] == 'available':
        fields['health_status'] = {'status': 'available', 'source': 'health_status'}
    elif fields['health_status']['status'] == 'unknown':
        fields['health_status'] = {k: v for k, v in health.items() if k != 'data'}
    # Health Status can carry skin temperature even if sleep omits it.
    if health['status'] == 'available':
        skin = field_status(health['data'], FIELDS['skin_temperature'])
        if skin['status'] != 'unknown':
            fields['skin_temperature'] = {**skin, 'source': 'health_status'}
    return fields
