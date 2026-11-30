"""Live day/night world map for EthioWidget.

Tiny by design: no map image files, no numpy, no network.
  * land is a 240x94 1-bit mask (~1.2 KB, zlib+base64) embedded below
  * the sun position is a few lines of trig (NOAA-style approximation)
  * shading is computed on a coarse 90x35 grid and smoothly upscaled
  * one pre-built day image + one night image are blended per refresh
"""
import math, zlib, base64
from datetime import datetime, timedelta, timezone
from PIL import Image, ImageDraw

LAND_COLS, LAND_ROWS = 240, 94
LAT_TOP, LAT_BOT     = 80.0, -60.0
LAND_B64 = "eNq9lr9vFEcUx9/cmFtbgltLtJaXjvZEilgCaVzlb0hp8Q+AaGwk8I4AhSYSLZ35TxgLRU6qSwkVKw5hOq+xBJNkmZf5vW/vnCvzmp29z76ZN983780BeKuNQMQWGEr3yj9Dbz9tPD+3EBuAB+GXqz1k/0ywEYE6ewTcTpM/KJ9ZUCdaAAg7LKcBFu3sTEOFqPzrlnVF7EZ26IIo8WRmHPURwU7hYuhetB7BtD4/xSZQrt1PwRqQtXtePDxpCuzsxxXK65jNx2rtt670y9b4qYfYxSc3dgkDgKYidL0Oz5kutN0o+04YmlGYuZEH3Md4QSlC8FWlZI5WlL5uodZuIMvf4Yaj52Teahe4Kr1v58W/1vTxwo7d/i6zQ10YRyfjeaYatFMV3PgFOrpdvOmV8IEAc4Ed+QT9UBAlIKTMbeq9p/tHdDshZVXU3OaSwO8x+Z6a+26RS6j30HrB929K/afeN679hVIT6YWJOf1AqQ9Q/PW6EZG+kYT6sVBn8zIcHFMQXxN2/su+k82LMSa0CxRu1oGarUR5T0dzEX1/TbXAMr1m8pYnd1Kl+Hx51UzImLUNnWguIYEyiflUJipSCdV4+kekx7lEf+xptuxqkwS7KQBEsUBLA3speBOz0NMrkXJPT8PJyDYysJ4FrzuvbO8Lh9BmKtBNoQNlnl7d8uv7+kCGJ7gb/dxHYuuKSr5HBvCpUaRhVd36n4nOOkBmgGCu+2Mw03DIkFIQMq971tgqr6WkU8vsi+BpQyj3wYWDbTsW3JObhDL+NWrlErIDN9l9Sr9hLhRlq/buiPrCPSc7i/qPbZc4oDT0skjXYDreHFK35VtlzM7LCQxpl3Lonj9vD2gVqoHHs3twuEapyNSLumM+Dqk/K9xdLK6/Pz5WQ6oD9RJuP1ZmSE3Qw9MJKPFsQP3U8WTb4i3f0ZgHlNsbR8klWsequP223KNqBBnqdKG9gukmpWZA4QmJuYjUXQIhp/Mh7SKNzXNOThbLdB6ouJCMQd8dIn0uYykrGEHfHSItegqE6nDFB+oEX1umWKQdtiNK1QLVg5lDqGacaHcJ7bLulOKQLvjGHlzpy2l4KduhsokGpzKmqND1ZTQqVCihaRYUDM2usfnftGhDiwtULlCuIJcaM7Bs+W8S75ZY4672QceitgfTFRQgdyXeLEOWt8FbWGEF8R0tUa5W+fJjuYKyZpUvaPhf7V8lXoCy"

_land_cache = None
def _land_mask():
    global _land_cache
    if _land_cache is None:
        raw = zlib.decompress(base64.b64decode(LAND_B64))
        bits = []
        for byte in raw:
            for i in range(7, -1, -1):
                bits.append(255 if (byte >> i) & 1 else 0)
        im = Image.new("L", (LAND_COLS, LAND_ROWS))
        im.putdata(bits[:LAND_COLS * LAND_ROWS])
        _land_cache = im
    return _land_cache

# ── solar maths ────────────────────────────────────────────────────────────
def sun_position(ts):
    """(declination rad, sub-solar longitude deg, equation of time min) at unix time ts."""
    n = ts / 86400.0 + 2440587.5 - 2451545.0
    L = (280.460 + 0.9856474 * n) % 360
    g = math.radians((357.528 + 0.9856003 * n) % 360)
    lam = math.radians(L + 1.915 * math.sin(g) + 0.020 * math.sin(2 * g))
    eps = math.radians(23.439 - 4e-7 * n)
    dec = math.asin(math.sin(eps) * math.sin(lam))
    ra  = math.degrees(math.atan2(math.cos(eps) * math.sin(lam), math.cos(lam))) % 360
    gmst = (280.46061837 + 360.98564736629 * n) % 360
    sublon = (ra - gmst + 180) % 360 - 180
    eot = ((L - ra + 180) % 360 - 180) * 4.0
    return dec, sublon, eot

def altitude(lat, lon, dec, sublon):
    """Sun altitude in degrees at (lat, lon)."""
    la = math.radians(lat)
    h  = math.radians(lon - sublon)
    s  = math.sin(la) * math.sin(dec) + math.cos(la) * math.cos(dec) * math.cos(h)
    return math.degrees(math.asin(max(-1.0, min(1.0, s))))

def phase(alt):
    return "Day" if alt > -0.83 else ("Twilight" if alt > -12 else "Night")

def sun_times(lat, lon, ts):
    """(sunrise, sunset, status) as local datetimes for the solar day at lon.
    status is None normally, 'polar_day' or 'polar_night' near the poles."""
    local_solar = datetime.fromtimestamp(ts, timezone.utc) + timedelta(hours=lon / 15.0)
    midnight = datetime(local_solar.year, local_solar.month, local_solar.day, tzinfo=timezone.utc)
    noon_ts = midnight.timestamp() + 43200 - lon * 240
    dec, _, eot = sun_position(noon_ts)
    la = math.radians(lat)
    c = (math.cos(math.radians(90.833)) - math.sin(la) * math.sin(dec)) / (math.cos(la) * math.cos(dec))
    if c >= 1:  return None, None, "polar_night"
    if c <= -1: return None, None, "polar_day"
    ha = math.degrees(math.acos(c))
    noon_min = 720 - 4 * lon - eot
    rise = midnight + timedelta(minutes=noon_min - 4 * ha)
    sset = midnight + timedelta(minutes=noon_min + 4 * ha)
    return rise.astimezone(), sset.astimezone(), None

# ── the map ────────────────────────────────────────────────────────────────
def _hex(h): h = h.lstrip("#"); return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))

class DayNightMap:
    GW, GH = 90, 35           # coarse shading grid (4 deg cells)

    def __init__(self, w, panel_bg, radius=10):
        self.w = w
        self.h = round(w * (LAT_TOP - LAT_BOT) / 360.0)
        self.day   = self._build(("#5FA3E8", "#2F6DB8"), "#E4F1FF")
        self.night = self._build(("#0F1A3A", "#070D20"), "#27385F")
        self._grid_lat = [LAT_TOP - (j + .5) / self.GH * (LAT_TOP - LAT_BOT) for j in range(self.GH)]
        self._grid_lon = [-180 + (i + .5) / self.GW * 360 for i in range(self.GW)]
        # rounded-corner mask + panel colour behind it
        S = 3
        m = Image.new("L", (self.w * S, self.h * S), 0)
        ImageDraw.Draw(m).rounded_rectangle([0, 0, self.w * S - 1, self.h * S - 1], radius=radius * S, fill=255)
        self._mask = m.resize((self.w, self.h), Image.LANCZOS)
        self._bg = Image.new("RGB", (self.w, self.h), _hex(panel_bg))

    def _build(self, ocean, land):
        w, h = self.w, self.h
        top, bot = _hex(ocean[0]), _hex(ocean[1])
        im = Image.new("RGB", (w, h))
        d = ImageDraw.Draw(im)
        for y in range(h):
            t = y / max(1, h - 1)
            d.line([(0, y), (w, y)], fill=tuple(round(top[i] + (bot[i] - top[i]) * t) for i in range(3)))
        mask = _land_mask().resize((w * 2, h * 2), Image.BICUBIC).resize((w, h), Image.LANCZOS)
        im.paste(Image.new("RGB", (w, h), _hex(land)), (0, 0), mask)
        # faint equator + tropics
        ov = ImageDraw.Draw(im, "RGBA")
        for lat in (0, 23.44, -23.44):
            y = self.xy(lat, 0)[1]
            ov.line([(0, y), (w, y)], fill=(255, 255, 255, 22))
        return im

    def xy(self, lat, lon):
        return ((lon + 180) / 360.0 * self.w,
                (LAT_TOP - lat) / (LAT_TOP - LAT_BOT) * self.h)

    def render(self, ts):
        """RGB image of the world lit as at unix time ts. Returns (image, dec, sublon)."""
        dec, sublon, _ = sun_position(ts)
        data = []
        for lat in self._grid_lat:
            for lon in self._grid_lon:
                a = altitude(lat, lon, dec, sublon)
                t = (a + 12.0) / 14.0            # night at <= -12 deg, full day at >= +2 deg
                t = 0.0 if t < 0 else 1.0 if t > 1 else t
                data.append(round(255 * t * t * (3 - 2 * t)))
        g = Image.new("L", (self.GW, self.GH)); g.putdata(data)
        daymask = g.resize((self.w, self.h), Image.BICUBIC)
        out = Image.composite(self.day, self.night, daymask)
        res = self._bg.copy(); res.paste(out, (0, 0), self._mask)
        return res, dec, sublon
