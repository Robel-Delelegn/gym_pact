"""Pure challenge rules; all dates are interpreted in Asia/Dubai."""
from datetime import datetime, timedelta, date
from zoneinfo import ZoneInfo
from math import radians, sin, cos, asin, sqrt, isfinite

TZ = ZoneInfo('Asia/Dubai')

def local_day(timestamp):
    return datetime.fromtimestamp(timestamp, TZ).date()

def week_start(day):
    return day - timedelta(days=(day.weekday() + 1) % 7)

def progress(days, target, today, start):
    end = start + timedelta(days=6)
    completed = len({d for d in days if start <= d <= end})
    remaining = sum(1 for i in range(7) if (d := start + timedelta(days=i)) >= today and d not in days)
    needed = max(0, target - completed)
    return dict(completed=completed, remaining=remaining, needed=needed,
                rest=max(0, remaining-needed), eliminated=completed+remaining < target,
                success=completed >= target)

def outcome(a, b, target, final_week=False):
    if a >= target and b >= target:
        return 'completed' if final_week else 'continue'
    if a >= target: return 'a_wins'
    if b >= target: return 'b_wins'
    return 'both_failed'

def distance(lat1, lon1, lat2, lon2):
    a,b,c,d = map(radians, (lat1,lon1,lat2,lon2))
    h=sin((c-a)/2)**2+cos(a)*cos(c)*sin((d-b)/2)**2
    return 6371000*2*asin(sqrt(min(1,h)))

def location_check(payload, gym):
    try:
        lat,lon,accuracy = (float(payload[k]) for k in ('lat','lon','accuracy'))
        if not all(isfinite(v) for v in (lat,lon,accuracy)): raise ValueError()
        if not -90 <= lat <= 90 or not -180 <= lon <= 180 or accuracy < 0: raise ValueError()
    except (KeyError, TypeError, ValueError):
        raise ValueError('A valid, fresh GPS reading is required.')
    meters=distance(lat,lon,gym['lat'],gym['lon'])
    good=accuracy <= gym['radius'] and meters+accuracy <= gym['radius']
    return good, meters, lat, lon, accuracy
