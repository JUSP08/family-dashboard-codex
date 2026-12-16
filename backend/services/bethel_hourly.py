"""Bethel, CT. Select local hours, never the midnight-to-midnight extreme."""
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo
import re
import requests

LOCAL = ZoneInfo("America/New_York")
POINT = "https://api.weather.gov/points/41.3712,-73.414"
GRID = "https://api.weather.gov/gridpoints/OKX/49,75/forecast/hourly"
SOURCE = dict(source="National Weather Service",
              source_url="https://forecast.weather.gov/MapClick.php?lat=41.3712&lon=-73.414&FcstType=digital")

def fetch(url):
    response = requests.get(url, headers={"User-Agent": "BethelFamilyDashboard/1.0 (Connecticut family morning briefing)",
                                          "Accept": "application/geo+json"}, timeout=(3, 5))
    response.raise_for_status()
    return response.json()["properties"]

def parse_time(s):
    t = datetime.fromisoformat(s.replace("Z", "+00:00"))
    if t.tzinfo is None:
        raise ValueError("Timezone missing")
    return t.astimezone(LOCAL)

def school_weather(hours):
    """Turn hourly conditions into departure, afternoon and clothing cues."""
    school = {h: v for h, v in hours.items() if h <= 16}
    focus = school or hours
    first = next((h for h in (8, 7, 9, 6) if h in focus), min(focus))
    low = min(v[0] for v in focus.values())
    high = max(v[0] for v in focus.values())
    temp = focus[first][0]
    feel = ('freezing' if temp <= 32 else 'chilly' if temp <= 50 else 'cool' if temp <= 64
            else 'pleasant' if temp <= 75 else 'warm' if temp <= 85 else 'hot')
    when = 'this morning' if first < 12 else 'this afternoon' if first < 17 else 'this evening'
    lines = [f"It'll be {feel} {when}."]
    for pattern, label in [(r'thunder', 'Thunderstorms'), (r'freezing rain|ice pellets|sleet', 'Icy showers'),
                           (r'snow|flurr', 'Snow showers'), (r'rain|drizzle|showers', 'Rain showers'),
                           (r'fog', 'Fog')]:
        hits = [h for h, v in focus.items() if re.search(pattern, v[1])]
        if hits:
            peak = max(hits, key=lambda h: focus[h][2] or 0)
            timing = ('early this morning' if peak < 9 else 'later this morning' if peak < 12
                      else 'around lunchtime' if peak < 14 else 'this afternoon' if peak < 17 else 'this evening')
            verb = 'is' if label == 'Fog' else 'are'
            certainty = 'likely' if label != 'Fog' and (focus[peak][2] or 0) >= 60 else 'possible'
            lines.append(f"{label} {verb} {certainty} {timing}.")
            break
    windy = any((v[3] or 0) >= 18 for h, v in focus.items() if 14 <= h <= 16)
    if windy:
        lines.append("Expect a windy trip home from school.")
    elif high-temp >= 15 and first < 12:
        lines.append("It'll warm up quite a bit later, so dress in layers.")
    elif any(h >= 14 and v[0] <= temp-10 for h, v in focus.items()) and first < 12:
        lines.append("It'll be colder on the way home.")
    wet = any(re.search(r'rain|drizzle|showers|thunder|snow|flurr|sleet', v[1]) for v in focus.values())
    if low <= 32:
        gear = 'Bundle up in a winter coat, a hat and gloves.'
        if wet:
            gear += ' Wear waterproof boots, too.'
    elif wet and low <= 50:
        gear = 'Grab a warm raincoat with a hood and wear shoes that will keep your feet dry.'
    elif wet:
        gear = 'Pack a light rain jacket and wear shoes that can get wet.'
    elif low <= 45:
        gear = 'Grab a warm jacket before you head out.'
    elif low <= 60 or windy:
        gear = 'Bring a light jacket you can take off later.'
    elif high >= 80:
        gear = 'Wear light clothes and bring your water bottle.'
    else:
        gear = 'A T-shirt and a light layer should work well today.'
    lines.append(gear)
    if school and 19 in hours and hours[19][0] <= 35 and low >= hours[19][0]+3:
        lines.append("It'll be even colder tonight, so take a winter coat if you head back out.")
    if first < 12 and len(lines)>1 and lines[1].endswith("later this morning."):
        lines[:2]=[f"It's a {feel} start to the day, with {lines[1][0].lower()+lines[1][1:].replace(' are ', ' ').replace(' is ', ' ')}"]
    return ' '.join(lines)

def render(data, day, now):
    issued = parse_time(data["updateTime"])
    if not -timedelta(minutes=15) <= now-issued <= timedelta(hours=24):
        raise ValueError("Stale forecast")
    hours = {}
    for p in data["periods"]:
        t = parse_time(p["startTime"])
        if t.date()!=day or not 6 <= t.hour <= 21 or t+timedelta(hours=1)<=now:
            continue
        temp=p.get("temperature")
        if type(temp) not in (int,float) or p.get("temperatureUnit")!="F" or not -80<=temp<=140:
            continue
        condition=(p.get("shortForecast") or "").strip().lower()
        if not condition:
            continue
        chance=(p.get("probabilityOfPrecipitation") or {}).get("value")
        if type(chance) not in (int,float) or not 0<=chance<=100:
            chance=None
        wind=re.fullmatch(r"(\d+) mph",p.get("windSpeed") or "")
        hours[t.hour]=(round(temp),condition,chance,int(wind[1]) if wind else None)
    if not hours:
        raise ValueError("No local hours")
    def describe(hour):
        temp,condition,prob,wind=hours[hour]
        clock=f"{hour%12 or 12} {'AM' if hour<12 else 'PM'}"
        simple=re.fullmatch(r"(?:(?:slight )?chance |likely )?(rain showers|showers|snow showers|rain|snow|drizzle|thunderstorms|freezing rain)(?: likely)?",condition)
        if simple and prob is not None and 0<prob<100:
            detail=f"a {round(prob)} percent chance of {simple[1]}"
        elif condition.startswith(('chance ','slight chance ')):
            detail='a '+condition.replace('chance ', 'chance of ',1)
        else:
            detail=condition+(' skies' if condition in ('mostly clear','clear','partly cloudy','mostly cloudy','cloudy','sunny','partly sunny') else '')
        if hour==8:
            line=f"At 8 AM in Bethel, expect {temp} degrees and {detail}"
        elif hour==15:
            line=f"By 3 PM, it'll be around {temp} degrees with {detail}"
        elif hour==19:
            line=f"At 7 PM, expect {detail} and a temperature of {temp} degrees"
        else:
            line=f"At {clock}, expect {temp} degrees and {detail}"
        if wind and wind>=20:
            line+=f". Winds will be around {wind} miles per hour"
        return line+"."
    lines=[]
    for window in ((8,7,9,6),(15,14,16),(19,18,20,21)):
        pick=next((h for h in window if h in hours),None)
        if pick is not None:
            lines.append(describe(pick))
    wet=[h for h in range(10,14) if h in hours and (hours[h][2] or 0)>=60]
    if wet:
        peak=max(wet,key=lambda h: hours[h][2])
        mid=describe(peak)
        if ' percent chance of ' in mid:
            mid="By "+mid[3:].split(',')[0]+", there's "+mid.split(' degrees and ',1)[1]
        lines.insert(1 if any(h<=9 for h in hours) else 0,mid)
    if not lines:
        lines=[describe(min(hours))]
    probs=[v[2] for v in hours.values() if v[2] is not None]
    temps=[v[0] for v in hours.values()]
    return dict(SOURCE,spoken=school_weather(hours),available=True,issued=issued.isoformat(),high_f=max(temps),low_f=min(temps),
                precipitation_percent=max(probs,default=None),window="remaining 6 AM to 9 PM Eastern",
                summary=("" if 8 in hours else "Here's the forecast for Bethel. ")+" ".join(lines))

def weather_for(day):
    try:
        url=fetch(POINT)["forecastHourly"]
        if urlsplit(url).netloc!="api.weather.gov" or not url.startswith("https://") or not url.endswith("/forecast/hourly"):
            url=GRID
    except (requests.RequestException,LookupError,ValueError,TypeError,AttributeError):
        url=GRID
    try:
        return render(fetch(url),day,datetime.now(timezone.utc))
    except (requests.RequestException,LookupError,ValueError,TypeError,AttributeError):
        return dict(SOURCE,available=False,summary="The hourly forecast for Bethel is unavailable. Please check the weather before leaving.")
