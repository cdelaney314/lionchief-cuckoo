"""Berkeley Building weather beacon, driven by the National Weather Service.

The real beacon on top of the Berkeley Building (old John Hancock building)
follows the rhyme:

    Steady blue, clear view.
    Flashing blue, clouds due.
    Steady red, rain ahead.
    Flashing red, snow instead.

This looks at the NWS hourly forecast for the next few hours and picks one of
those four. Uses only the Python standard library.

    python weather.py           # print the current beacon and why
"""

import json
import urllib.request

# NWS forecast grid for Back Bay, Boston (from api.weather.gov/points/42.3497,-71.0727)
HOURLY_URL = "https://api.weather.gov/gridpoints/BOX/71,100/forecast/hourly"
# NWS asks API clients to identify themselves. Generic name by default; you can
# add your own contact (e.g. an email) here if you like.
USER_AGENT = "village-lights/1.0"

LOOKAHEAD_HOURS = 12      # how far ahead the beacon "forecasts"
PRECIP_CHANCE = 40        # % chance of precipitation that counts as "ahead"
CLOUDY_SHARE = 0.5        # share of hours mostly cloudy or worse that counts as "clouds due"

SNOW_WORDS = ("snow", "flurries", "sleet", "wintry", "ice pellets", "freezing")
RAIN_WORDS = ("rain", "showers", "drizzle", "thunderstorm", "t-storm")
CLOUD_WORDS = ("mostly cloudy", "cloudy", "overcast", "fog")  # "partly cloudy" doesn't count

BLUE = (0, 0, 255)
RED = (255, 0, 0)

# The four beacon looks: (name, rgb, effect)
CLEAR = ("steady blue, clear view", BLUE, "steady")
CLOUDS = ("flashing blue, clouds due", BLUE, "flash")
RAIN = ("steady red, rain ahead", RED, "steady")
SNOW = ("flashing red, snow instead", RED, "flash")


def fetch_hourly(url: str = HOURLY_URL, timeout: float = 20) -> list:
    req = urllib.request.Request(url, headers={
        "User-Agent": USER_AGENT,
        "Accept": "application/geo+json",
    })
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.load(resp)["properties"]["periods"]


def is_cloudy(text: str) -> bool:
    t = text.lower()
    return "partly" not in t and any(w in t for w in CLOUD_WORDS)


def decide(periods: list, hours: int = LOOKAHEAD_HOURS):
    """Return (look, reason) for the next `hours` hourly periods."""
    window = periods[:hours]
    snow_hours, rain_hours, cloudy_hours = [], [], 0
    for p in window:
        text = p["shortForecast"]
        t = text.lower()
        chance = (p.get("probabilityOfPrecipitation") or {}).get("value") or 0
        when = p["startTime"][11:16]
        if chance >= PRECIP_CHANCE and any(w in t for w in SNOW_WORDS):
            snow_hours.append(f"{when} {text} ({chance}%)")
        elif chance >= PRECIP_CHANCE and any(w in t for w in RAIN_WORDS):
            rain_hours.append(f"{when} {text} ({chance}%)")
        if is_cloudy(text) or any(w in t for w in RAIN_WORDS + SNOW_WORDS):
            cloudy_hours += 1

    if snow_hours:
        return SNOW, f"snow in the next {hours}h: first at {snow_hours[0]}"
    if rain_hours:
        return RAIN, f"rain in the next {hours}h: first at {rain_hours[0]}"
    if window and cloudy_hours / len(window) >= CLOUDY_SHARE:
        return CLOUDS, f"{cloudy_hours} of the next {len(window)} hours cloudy"
    return CLEAR, f"only {cloudy_hours} of the next {len(window)} hours cloudy, no rain or snow"


def beacon_now():
    """Fetch the forecast and return (look, reason)."""
    return decide(fetch_hourly())


if __name__ == "__main__":
    periods = fetch_hourly()
    (name, rgb, fx), reason = decide(periods)
    print(f"Beacon: {name.upper()}  (rgb={rgb}, {fx})")
    print(f"Why:    {reason}")
    print(f"\nNext {LOOKAHEAD_HOURS} hours:")
    for p in periods[:LOOKAHEAD_HOURS]:
        chance = (p.get("probabilityOfPrecipitation") or {}).get("value") or 0
        print(f"  {p['startTime'][11:16]}  {chance:3d}%  {p['shortForecast']}")
