# Sonnenauf-/-untergang (Almanac-Algorithmus, Genauigkeit ~1-2 min)
import math

_R = math.pi / 180
_CUM = (0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334)


def _doy(y, m, d):
    n = _CUM[m - 1] + d
    if m > 2 and y % 4 == 0 and (y % 100 != 0 or y % 400 == 0):
        n += 1
    return n


def _calc(doy, lat, lon, rising, zenith=90.833):
    lng_hour = lon / 15
    t = doy + ((6 if rising else 18) - lng_hour) / 24
    m = 0.9856 * t - 3.289
    l = (m + 1.916 * math.sin(m * _R) + 0.020 * math.sin(2 * m * _R) + 282.634) % 360
    ra = (math.atan(0.91764 * math.tan(l * _R)) / _R) % 360
    ra += (math.floor(l / 90) - math.floor(ra / 90)) * 90
    ra /= 15
    sin_dec = 0.39782 * math.sin(l * _R)
    cos_dec = math.cos(math.asin(sin_dec))
    cos_h = (math.cos(zenith * _R) - sin_dec * math.sin(lat * _R)) / (cos_dec * math.cos(lat * _R))
    if cos_h > 1 or cos_h < -1:
        return None  # Polartag/-nacht
    h = math.acos(cos_h) / _R
    if rising:
        h = 360 - h
    h /= 15
    ut = (h + ra - 0.06571 * t - 6.622 - lng_hour) % 24
    return int(ut * 60 + 0.5)


def times_utc(y, m, d, lat, lon):
    """(aufgang, untergang) in Minuten nach 00:00 UTC, oder None"""
    doy = _doy(y, m, d)
    return _calc(doy, lat, lon, True), _calc(doy, lat, lon, False)
