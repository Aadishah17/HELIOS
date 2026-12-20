"""Geometric sunlight. Astral's official rise/set times include refraction."""

from datetime import UTC, date, datetime, time, timedelta
from math import atan2, cos, degrees, radians, sin, tan

from astral import Observer
from astral.julian import julianday, julianday_to_juliancentury
from astral.sun import eq_of_time, noon, sun_declination, sunrise, sunset, zenith_and_azimuth

from .geo import Coord, get_geo
from .models import LOCAL, Profile, Sample, Sun
from .results import geo_cache, result_cache


@geo_cache(maxsize=256)
def day_times(day: date, location: Coord | None = None) -> tuple[datetime, datetime, datetime]:
    if location is None:
        location = get_geo().center
    site = Observer(latitude=location[1], longitude=location[0])
    return (
        sunrise(site, day, tzinfo=LOCAL).replace(microsecond=0),
        noon(site, day, tzinfo=LOCAL).replace(microsecond=0),
        sunset(site, day, tzinfo=LOCAL).replace(microsecond=0),
    )


@geo_cache(maxsize=16384)
def angles(when: datetime, location: Coord | None = None) -> tuple[float, float]:
    return geometric_angles(when, get_geo().center if location is None else location)


def geometric_angles(when: datetime, location: Coord) -> tuple[float, float]:
    """True azimuth clockwise from north and geometric centre elevation."""
    observer = Observer(latitude=location[1], longitude=location[0])
    zenith, azimuth = zenith_and_azimuth(observer, when, with_refraction=False)
    if zenith < 0.1:
        # Astral substitutes a cardinal bearing near overhead. Resolve the
        # short horizontal vector directly to retain valid tropical Lens matches.
        utc = when.astimezone(UTC)
        century = julianday_to_juliancentury(julianday(utc))
        declination = radians(sun_declination(century))
        latitude = radians(location[1])
        minutes = utc.hour * 60 + utc.minute + utc.second / 60
        hour = radians((minutes + eq_of_time(century) + 4 * location[0]) / 4 - 180)
        east = -cos(declination) * sin(hour)
        north = cos(latitude) * sin(declination) - sin(latitude) * cos(declination) * cos(hour)
        azimuth = degrees(atan2(east, north)) % 360
    return azimuth, 90 - zenith


def position(when: datetime, location: Coord | None = None) -> Sun:
    instant = when.astimezone(LOCAL)
    az, alt = angles(instant, location)
    a, h = radians(az), radians(alt)
    rise, mid, sets = day_times(instant.date(), location)
    return Sun(
        azimuth_deg=az,
        elevation_deg=alt,
        vector=(sin(a) * cos(h), cos(a) * cos(h), sin(h)),
        sunrise=rise,
        sunset=sets,
        solar_noon=mid,
        daylight_seconds=(sets - rise).total_seconds(),
        daylight=alt > 0,
        shadow_bearing_deg=(az + 180) % 360 if alt > 0 else None,
        length_multiplier=1 / tan(h) if alt > 0 else None,
    )


@result_cache(maxsize=16)
def day_profile(day: date) -> Profile:
    start = datetime.combine(day, time.min, tzinfo=LOCAL)
    samples = []
    for minute in range(0, 1440, 10):
        instant = start + timedelta(minutes=minute)
        az, alt = angles(instant)
        samples.append(Sample(time=instant, azimuth_deg=az, elevation_deg=alt))
    return Profile(samples=samples)
