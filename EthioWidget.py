import os, sys, json, math, winreg, threading, time
import tkinter as tk
from tkinter import colorchooser
import tkinter.font as tkfont
from datetime import datetime
from PIL import Image, ImageTk, ImageDraw, ImageFont, ImageFilter, ImageGrab, ImageEnhance

from datetime import timedelta, timezone
try:
    from zoneinfo import ZoneInfo
except ImportError:
    ZoneInfo = None
import daynight as DN

try:
    import pystray
    from pystray import MenuItem as TrayItem
    TRAY_OK = True
except ImportError:
    TRAY_OK = False

# ═══════════════════════════════════════════════════════════════════════════
# PATHS & CONSTANTS
# ═══════════════════════════════════════════════════════════════════════════
APPDATA_DIR   = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "EthioWidget")
SETTINGS_FILE = os.path.join(APPDATA_DIR, "settings.json")

if getattr(sys, "frozen", False):
    ASSET_BASE = os.path.join(sys._MEIPASS, "Assets")
    ICON_PATH  = os.path.join(sys._MEIPASS, "app.ico")
else:
    _HERE      = os.path.dirname(os.path.abspath(__file__))
    ASSET_BASE = os.path.join(_HERE, "Assets")
    ICON_PATH  = os.path.join(_HERE, "app.ico")

IMG_PATH  = os.path.join(ASSET_BASE, "Images")
FONT_PATH = os.path.join(ASSET_BASE, "Fonts")
os.makedirs(APPDATA_DIR, exist_ok=True)

TRANS_KEY = "#ff00ff"
BASE_W, BASE_H = 250, 100
PT_TO_PX = 96 / 72

# ═══════════════════════════════════════════════════════════════════════════
# ETHIOPIAN DATE ENGINE & HOLIDAY CALCULATOR
# ═══════════════════════════════════════════════════════════════════════════
class EthiopianDateEngine:
    EPOCH_JDN = 1_724_221
    MONTH_AM  = ["መስከረም","ጥቅምት","ኅዳር","ታኅስ","ጥር","የካቲት","መጋቢት","ሚያዝያ","ግንቦት","ሰኔ","ሐምሌ","ነሐሴ","ጳጉሜ"]
    DOW_AM    = ["እሑድ","ሰኞ","ማክሰኞ","ረቡዕ","ሐሙስ","ዓርብ","ቅዳሜ"]
    FIXED_HOLIDAYS = {(1,1):"ዕንቁጣጣሽ",(1,17):"መስቀል",(5,11):"ጥምቀት"}

    @staticmethod
    def _g2jdn(y, m, d):
        a=(14-m)//12; yy=y+4800-a; mm=m+12*a-3
        return d+(153*mm+2)//5+365*yy+yy//4-yy//100+yy//400-32045

    @classmethod
    def from_gregorian(cls, gy, gm, gd):
        jdn=cls._g2jdn(gy,gm,gd); r=jdn-cls.EPOCH_JDN
        cyc=r//1461; rem=r%1461
        yi=3 if rem>=1096 else 2 if rem>=730 else 1 if rem>=365 else 0
        doy=rem-[0,365,730,1096][yi]; ey=cyc*4+yi+1
        em=doy//30+1; ed=doy%30+1
        if em>13: em=13; ed=doy-360+1
        return dict(year=ey,month=em,day=ed,dow=(jdn+1)%7,month_name=cls.MONTH_AM[em-1])

    @classmethod
    def to_gregorian(cls, ey, em, ed):
        jdn=cls.EPOCH_JDN+(ey-1)*365+ey//4+(em-1)*30+(ed-1)
        a=jdn+32044; b=(4*a+3)//146097; c=a-146097*b//4
        d=(4*c+3)//1461; e=c-1461*d//4; m=(5*e+2)//153
        return 100*b+d-4800+m//10, m+3-12*(m//10), e-(153*m+2)//5+1

    @classmethod
    def days_in_month(cls, ey, em):
        return (6 if ey%4==3 else 5) if em==13 else 30

    @classmethod
    def month_start_dow(cls, ey, em):
        jdn=cls.EPOCH_JDN+(ey-1)*365+ey//4+(em-1)*30
        return (jdn+1)%7

    @classmethod
    def get_all_holidays_for_year(cls, ey):
        holidays=dict(cls.FIXED_HOLIDAYS)
        holidays[(4,28 if (ey+1)%4==0 else 29)]="ገና"
        holidays[(6,23)]="አድዋ"
        holidays.update(cls._calc_moveable_holidays(ey))
        return holidays

    @classmethod
    def _calc_moveable_holidays(cls, ey):
        tinsae_table={
            2016:(8,8),2017:(8,16),2018:(8,4),2019:(8,24),2020:(8,12),2021:(8,1),
            2022:(8,21),2023:(8,10),2024:(8,29),2025:(8,18),2026:(8,7),2027:(8,27),
            2028:(8,15),2029:(8,4),2030:(8,24),2031:(8,13),2032:(8,1),2033:(8,21),
            2034:(8,10),2035:(8,30),2036:(8,18),2037:(8,7),2038:(8,27),2039:(8,16),
            2040:(8,4),2041:(8,24),2042:(8,13),2043:(8,2),2044:(8,22),2045:(8,11),
            2046:(8,31),2047:(8,20),2048:(8,8),2049:(8,28),2050:(8,17)
        }
        t_m,t_d=tinsae_table.get(ey,(8,20))
        tinsae_date=(t_m,t_d)
        jdn_s=cls.EPOCH_JDN+(ey-1)*365+ey//4+(t_m-1)*30+(t_d-1)-2
        r_s=jdn_s-cls.EPOCH_JDN; cyc_s=r_s//1461; rem_s=r_s%1461
        yi_s=3 if rem_s>=1096 else 2 if rem_s>=730 else 1 if rem_s>=365 else 0
        doy_s=rem_s-[0,365,730,1096][yi_s]
        em_s=doy_s//30+1; ed_s=doy_s%30+1
        if em_s>13: em_s=13; ed_s=doy_s-360+1
        return {(em_s,ed_s):"ስቅለት",tinsae_date:"ትንሳኤ"}

# World clock dots shown on the day/night map: (name, lat, lon, tz, fallback UTC offset)
MAP_CITIES = [
    ("London",    51.51,   -0.13, "Europe/London",       0),
    ("New York",  40.71,  -74.01, "America/New_York",   -5),
    ("São Paulo", -23.55, -46.63, "America/Sao_Paulo",  -3),
    ("Dubai",     25.20,   55.27, "Asia/Dubai",          4),
    ("Tokyo",     35.68,  139.69, "Asia/Tokyo",          9),
    ("Sydney",    -33.87, 151.21, "Australia/Sydney",   11),
]
def _city_now(tz, off):
    try:
        if ZoneInfo: return datetime.now(ZoneInfo(tz))
    except Exception:
        pass
    return datetime.now(timezone(timedelta(hours=off)))
def _fmt_t(dt): return dt.strftime("%I:%M %p").lstrip("0")

# ═══════════════════════════════════════════════════════════════════════════
# THEMES & LAYOUT
# ═══════════════════════════════════════════════════════════════════════════
THEMES = {
    "Dark Blue": {
        "file":"Dark blue - design.png","bg":(28,37,55),
        "fg_primary":(228,207,183),"fg_secondary":(190,180,165),
        "cal_bg":"#1C2537","cal_fg":"#E4CFB7","cal_accent":"#5078B4",
        "cal_sunday":"#FF9999","cal_holiday":"#2C3D55","cal_header":"#8899AA",
        "circle_fill":(255,255,255,30),"circle_outline":(255,255,255,70),
    },
    "Black": {
        "file":"Black - design.png","bg":(18,18,18),
        "fg_primary":(228,207,183),"fg_secondary":(190,180,165),
        "cal_bg":"#121212","cal_fg":"#E4CFB7","cal_accent":"#555555",
        "cal_sunday":"#FF8888","cal_holiday":"#2A2A1A","cal_header":"#888888",
        "circle_fill":(255,255,255,25),"circle_outline":(255,255,255,60),
    },
    "Light": {
        "file":"light color - design.png","bg":(235,235,235),
        "fg_primary":(35,35,35),"fg_secondary":(80,80,80),
        "cal_bg":"#EBEBEB","cal_fg":"#222222","cal_accent":"#888888",
        "cal_sunday":"#CC3333","cal_holiday":"#FFEECC","cal_header":"#555555",
        "circle_fill":(0,0,0,20),"circle_outline":(0,0,0,50),
    },
}

DEFAULT_PT = {"day_num": 40, "day_name": 22, "month": 25, "year": 10}
LAYOUT = {
    "day_num":  {"x":49,  "y":53,"font":"GeezFutura-Book.ttf"},
    "day_name": {"x":134, "y":32,"font":"Selam.otf"},
    "month":    {"x":134, "y":59,"font":"GeezFutura-Book.ttf"},
    "year":     {"x":133, "y":76,"font":"GeezFutura-Book.ttf"},
}

def _rgb_to_hex(rgb): return "#{:02X}{:02X}{:02X}".format(*rgb)
def _hex_to_rgb(h):
    h=h.lstrip("#"); return tuple(int(h[i:i+2],16) for i in (0,2,4))

# ═══════════════════════════════════════════════════════════════════════════
# SETTINGS I/O
# ═══════════════════════════════════════════════════════════════════════════
def _default_settings():
    return {
        "theme":         "Dark Blue",
        "scale":         0.7,
        "crop_left":     0,
        "crop_right":    8,
        "crop_top":      0,
        "crop_bottom":   0,
        "crop_radius":   60,
        "position_x":    1733,
        "position_y":    940,
        "locked":        True,
        "home_name":     "Addis Ababa",
        "home_lat":      9.03,
        "home_lon":      38.74,
        "home_tz":       "Africa/Addis_Ababa",
        "glass_enabled": True,
        "glass_blur":    2,
        "glass_opacity": 89,
        "font_pt": {"day_num": 29, "day_name": 22, "month": 25, "year": 11},
        "font_colors": {
            "day_num": "#beb4a5",
            "day_name": "#beb4a5",
            "month":    "#857e73",
            "year":     "#857e73"
        },
        "recent_colors": ["#beb4a5", "#857e73", "#209b51", "#2bd56f", "#3a5f4f",
                          "#2b3c2d", "#988870", "#ffffff", "#ff0000", "#00ff00"],
    }

def load_settings():
    if os.path.exists(SETTINGS_FILE):
        try:
            d=json.load(open(SETTINGS_FILE,encoding="utf-8"))
            base=_default_settings()
            for k,v in base.items(): d.setdefault(k,v)
            if d.get("theme") not in THEMES: d["theme"]="Dark Blue"
            if "font_pt" not in d: d["font_pt"]=dict(DEFAULT_PT)
            else:
                for k,v in DEFAULT_PT.items(): d["font_pt"].setdefault(k,v)
            if "font_colors" not in d:
                d["font_colors"]={"day_num":None,"day_name":None,"month":None,"year":None}
            else:
                for k in ["day_num","day_name","month","year"]: d["font_colors"].setdefault(k,None)
            if "recent_colors" not in d: d["recent_colors"]=base["recent_colors"]
            d.setdefault("glass_enabled", True)
            d.setdefault("glass_blur",    3)
            d.setdefault("glass_opacity", 100)
            for _k in ("glass_circle","circle_style","circle_color1","circle_color2","circle_alpha"):
                d.pop(_k, None)
            return d
        except: pass
    return _default_settings()

def save_settings(cfg):
    try: json.dump(cfg,open(SETTINGS_FILE,"w",encoding="utf-8"),indent=2,ensure_ascii=False)
    except Exception as e: print("Save error:",e)

# ═══════════════════════════════════════════════════════════════════════════
# GLASS HELPERS
# ═══════════════════════════════════════════════════════════════════════════
def _grab_desktop_behind(wx, wy, fW, fH):
    """
    Memory-optimized capture of desktop background from widget position area.
    Only grabs the necessary screen region, not the full desktop.
    """
    try:
        # OPTIMIZED: Only capture the area we actually need (widget area + margin)
        # instead of the entire screen. This saves massive memory on large monitors.
        margin = max(fW, fH)  # margin around widget for bright-area search
        grab_x1 = max(0, wx - margin)
        grab_y1 = max(0, wy - margin)
        grab_x2 = min(wx + fW + margin, 7680)  # cap at 8K width
        grab_y2 = min(wy + fH + margin, 4320)  # cap at 8K height

        full = ImageGrab.grab(bbox=(grab_x1, grab_y1, grab_x2, grab_y2)).convert("RGB")
        w, h = full.size

        # Search area centered on widget position (relative to grab)
        rel_wx, rel_wy = wx - grab_x1, wy - grab_y1
        zoom_fW, zoom_fH = fW * 2, fH * 2

        search_x1 = max(0, rel_wx + fW//2 - zoom_fW//2)
        search_y1 = max(0, rel_wy + fH//2 - zoom_fH//2)
        search_x2 = min(w, search_x1 + zoom_fW)
        search_y2 = min(h, search_y1 + zoom_fH)

        if search_x2 - search_x1 < zoom_fW:
            search_x1 = max(0, search_x2 - zoom_fW)
        if search_y2 - search_y1 < zoom_fH:
            search_y1 = max(0, search_y2 - zoom_fH)

        focus = full.crop((search_x1, search_y1, search_x2, search_y2))
        fw, fh = focus.size

        try:
            import numpy as np
            arr = np.array(focus)
            lum = 0.299 * arr[:,:,0] + 0.587 * arr[:,:,1] + 0.114 * arr[:,:,2]
            white_mask = (arr[:,:,0] > 240) & (arr[:,:,1] > 240) & (arr[:,:,2] > 240)

            # Free large array early
            del arr

            step_x = max(fW, fw // 4)
            step_y = max(fH, fh // 4)

            best_score = -1.0
            best_x, best_y = 0, 0
            found_any = False

            for y in range(0, fh - fH + 1, step_y):
                for x in range(0, fw - fW + 1, step_x):
                    region_white = white_mask[y:y+fH, x:x+fW]
                    white_ratio = np.mean(region_white)
                    if white_ratio > 0.25:
                        continue
                    region = lum[y:y+fH, x:x+fW]
                    score = np.mean(region)
                    if score > best_score:
                        best_score = score
                        best_x, best_y = x, y
                        found_any = True

            if found_any:
                fine_r = step_x
                fine_step_x = max(1, fW // 2)
                fine_step_y = max(1, fH // 2)
                for y in range(max(0, best_y - fine_r), min(fh - fH + 1, best_y + fine_r + 1), fine_step_y):
                    for x in range(max(0, best_x - fine_r), min(fw - fW + 1, best_x + fine_r + 1), fine_step_x):
                        region_white = white_mask[y:y+fH, x:x+fW]
                        white_ratio = np.mean(region_white)
                        if white_ratio > 0.25:
                            continue
                        region = lum[y:y+fH, x:x+fW]
                        score = np.mean(region)
                        if score > best_score:
                            best_score = score
                            best_x, best_y = x, y

                # Free numpy arrays before PIL operations
                del lum, white_mask

                final_x = grab_x1 + search_x1 + best_x
                final_y = grab_y1 + search_y1 + best_y
                shot = ImageGrab.grab(bbox=(final_x, final_y, final_x + fW, final_y + fH)).convert("RGB")
                result = shot.resize((fW, fH), Image.LANCZOS).convert("RGBA")
                shot.close()
                full.close()
                focus.close()
                return result

            gray_arr = np.where(white_mask, 0, lum)
            best_py, best_px = np.unravel_index(np.argmax(gray_arr), gray_arr.shape)

            # Free numpy arrays
            del lum, white_mask, gray_arr

            cx = grab_x1 + search_x1 + max(0, min(best_px - fW // 2, fw - fW))
            cy = grab_y1 + search_y1 + max(0, min(best_py - fH // 2, fh - fH))
            shot = ImageGrab.grab(bbox=(cx, cy, cx + fW, cy + fH)).convert("RGB")
            result = shot.resize((fW, fH), Image.LANCZOS).convert("RGBA")
            shot.close()
            full.close()
            focus.close()
            return result

        except ImportError:
            pass

        # PIL fallback - memory efficient
        thumb_w = max(40, fw // 6)
        thumb_h = max(40, fh // 6)
        thumb = focus.resize((thumb_w, thumb_h), Image.LANCZOS)

        try:
            import numpy as np
            thumb_arr = np.array(thumb)
            thumb_lum = 0.299 * thumb_arr[:,:,0] + 0.587 * thumb_arr[:,:,1] + 0.114 * thumb_arr[:,:,2]
            thumb_white = (thumb_arr[:,:,0] > 240) & (thumb_arr[:,:,1] > 240) & (thumb_arr[:,:,2] > 240)
            thumb_lum = np.where(thumb_white, 0, thumb_lum)
            best_ty, best_tx = np.unravel_index(np.argmax(thumb_lum), thumb_lum.shape)
            del thumb_arr, thumb_lum, thumb_white
        except ImportError:
            gray_thumb = thumb.convert("L")
            best_val = 0
            best_tx, best_ty = 0, 0
            px = thumb.load()
            for ty in range(0, thumb_h, 4):
                for tx in range(0, thumb_w, 4):
                    r, g, b = px[tx, ty]
                    if r > 240 and g > 240 and b > 240:
                        continue
                    val = gray_thumb.getpixel((tx, ty))
                    if val > best_val:
                        best_val = val
                        best_tx, best_ty = tx, ty
            del gray_thumb

        best_x = grab_x1 + search_x1 + int(best_tx * fw / thumb_w) - fW // 2
        best_y = grab_y1 + search_y1 + int(best_ty * fh / thumb_h) - fH // 2
        best_x = max(grab_x1, min(best_x, grab_x1 + w - fW))
        best_y = max(grab_y1, min(best_y, grab_y1 + h - fH))

        shot = ImageGrab.grab(bbox=(best_x, best_y, best_x + fW, best_y + fH)).convert("RGB")
        result = shot.resize((fW, fH), Image.LANCZOS).convert("RGBA")

        # Explicit cleanup
        shot.close()
        thumb.close()
        focus.close()
        full.close()

        return result

    except Exception as e:
        print("_grab_desktop_behind error:", e)
        return None

def _glass_composite(canvas, fW, fH, palette, settings, screenshot):
    if screenshot is not None:
        liquid = screenshot.convert("RGBA")
    else:
        liquid = Image.new("RGBA", (fW, fH), (20, 25, 35, 255))

    try:
        import numpy as np
        arr = np.array(liquid)
        h, w = arr.shape[:2]
        cy, cx = h / 2, w / 2
        y, x = np.mgrid[0:h, 0:w]
        nx = (x - cx) / cx
        ny = (y - cy) / cy
        dist = np.sqrt(nx**2 + ny**2)
        bend = 0.07 
        factor = 1.0 - (bend * (dist**1.2))
        src_x = np.clip(cx + (x - cx) * factor, 0, w - 1).astype(np.int32)
        src_y = np.clip(cy + (y - cy) * factor, 0, h - 1).astype(np.int32)
        liquid = Image.fromarray(arr[src_y, src_x], "RGBA")
        del arr  # free numpy array
    except ImportError:
        liquid = liquid.filter(ImageFilter.GaussianBlur(radius=2))

    liquid = ImageEnhance.Brightness(liquid).enhance(1.18)
    liquid = ImageEnhance.Contrast(liquid).enhance(1.05)

    blur_r = settings.get("glass_blur", 3)
    if blur_r > 0:
        liquid = liquid.filter(ImageFilter.GaussianBlur(radius=blur_r))

    canvas.alpha_composite(liquid)
    liquid.close()  # free liquid image

    surface = Image.new("RGBA", (fW, fH), (0, 0, 0, 0))
    s_draw = ImageDraw.Draw(surface)

    for i in range(1, 5):
        alpha = int(25 / i)
        s_draw.rounded_rectangle([i, i, fW-i-1, fH-i-1], radius=settings.get("crop_radius", 14), 
                                 outline=(255, 255, 255, alpha), width=1)

    for i in range(1, 3):
        s_draw.line([(fW-i, i), (fW-i, fH-i)], fill=(0, 0, 0, 15), width=1)
        s_draw.line([(i, fH-i), (fW-i, fH-i)], fill=(0, 0, 0, 15), width=1)

    canvas.alpha_composite(surface)
    surface.close()  # free surface image

    fpath = os.path.join(IMG_PATH, palette["file"])
    if os.path.exists(fpath):
        png = Image.open(fpath).convert("RGBA").resize((fW, fH), Image.LANCZOS)
        opacity = settings.get("glass_opacity", 100) / 255.0
        r, g, b, a = png.split()
        a = a.point(lambda v: int(v * opacity))
        png = Image.merge("RGBA", (r, g, b, a))
        canvas.alpha_composite(png)
        png.close()  # free png overlay

    return canvas

# ═══════════════════════════════════════════════════════════════════════════
# MODERN UI KIT  (anti-aliased shapes, icons, frosted-glass panels)
# ═══════════════════════════════════════════════════════════════════════════
APP_VERSION = "1.3"
UI_FONT     = "Segoe UI"
GEEZ_FONT   = "Geez Futura"
SELAM_FONT  = "SELAM"
SS          = 4            # super-sampling factor for smooth edges
_IMG_CACHE  = {}

def _register_fonts():
    """Make the bundled Ethiopic fonts available to Tk (Windows, per-process)."""
    global GEEZ_FONT, SELAM_FONT
    if os.name != "nt":
        return
    try:
        import ctypes
        for fn in os.listdir(FONT_PATH):
            if fn.lower().endswith((".ttf", ".otf")):
                ctypes.windll.gdi32.AddFontResourceExW(os.path.join(FONT_PATH, fn), 0x10, 0)
    except Exception:
        GEEZ_FONT = SELAM_FONT = UI_FONT
_register_fonts()

def _f(size, bold=False, family=None):
    fam = family or UI_FONT
    return (fam, size, "bold") if bold else (fam, size)

def _rgba(c, a=255):
    if isinstance(c, str):
        c = _hex_to_rgb(c); return (*c, a)
    return (*c, a) if len(c) == 3 else tuple(c)

def _mix(c1, c2, t):
    a, b = _hex_to_rgb(c1), _hex_to_rgb(c2)
    return _rgb_to_hex(tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(3)))

def _lum(c):
    r, g, b = _hex_to_rgb(c); return 0.299 * r + 0.587 * g + 0.114 * b

def _make_transparent(win):
    """Transparent window background so rounded corners show the desktop."""
    try:
        win.config(bg=TRANS_KEY)
        win.attributes("-transparentcolor", TRANS_KEY)
    except tk.TclError:
        pass

def rr_img(w, h, fill=None, outline=None, r=None, ow=1):
    """Anti-aliased rounded rectangle (pill / circle when r is None)."""
    w, h = int(round(w)), int(round(h))
    r = h / 2 if r is None else r
    key = ("rr", w, h, fill, outline, r, ow)
    if key not in _IMG_CACHE:
        im = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
        ImageDraw.Draw(im).rounded_rectangle(
            [0, 0, w * SS - 1, h * SS - 1], radius=r * SS,
            fill=_rgba(fill) if fill else None,
            outline=_rgba(outline) if outline else None,
            width=ow * SS if outline else 0)
        _IMG_CACHE[key] = ImageTk.PhotoImage(im.resize((w, h), Image.LANCZOS))
    return _IMG_CACHE[key]

def blank_img(w, h):
    """Invisible (but clickable) image used as a hit-area."""
    return rr_img(w, h, fill=(0, 0, 0, 0), r=0)

def icon_img(name, size, color):
    key = ("icon", name, size, color)
    if key in _IMG_CACHE:
        return _IMG_CACHE[key]
    import math
    S = size * SS
    im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    col = _rgba(color)
    lw = max(2, round(size * 0.10)) * SS

    def P(x, y): return (x * S, y * S)
    def line(pts, w=lw):
        d.line([P(*p) for p in pts], fill=col, width=int(w), joint="curve")
        for p in (pts[0], pts[-1]):
            x, y = P(*p); d.ellipse([x - w / 2, y - w / 2, x + w / 2, y + w / 2], fill=col)

    if name == "chev_l":   line([(.60, .22), (.36, .50), (.60, .78)])
    elif name == "chev_r": line([(.40, .22), (.64, .50), (.40, .78)])
    elif name == "close":
        line([(.30, .30), (.70, .70)]); line([(.70, .30), (.30, .70)])
    elif name == "check":  line([(.26, .52), (.43, .69), (.74, .33)])
    elif name == "plus":
        line([(.50, .24), (.50, .76)], lw * 1.2); line([(.24, .50), (.76, .50)], lw * 1.2)
    elif name == "eyedrop":
        line([(.24, .76), (.58, .42)], lw * 1.7)
        x, y = P(.70, .30); r = .17 * S
        d.ellipse([x - r, y - r, x + r, y + r], fill=col)
        line([(.17, .83), (.23, .77)], lw * 0.8)
    elif name == "refresh":
        d.arc([.20 * S, .20 * S, .80 * S, .80 * S], start=-40, end=250, fill=col, width=int(lw))
        th = math.radians(250); ex, ey = .5 + .3 * math.cos(th), .5 + .3 * math.sin(th)
        tx, ty, nx, ny = -math.sin(th), math.cos(th), math.cos(th), math.sin(th)
        d.polygon([P(ex + tx * .17, ey + ty * .17), P(ex + nx * .14, ey + ny * .14),
                   P(ex - nx * .14, ey - ny * .14)], fill=col)
    elif name == "gear":
        for k in range(8):
            th = math.radians(k * 45)
            line([(.5 + .30 * math.cos(th), .5 + .30 * math.sin(th)),
                  (.5 + .43 * math.cos(th), .5 + .43 * math.sin(th))], lw * 1.3)
        d.ellipse([.22 * S, .22 * S, .78 * S, .78 * S], outline=col, width=int(lw * 1.2))
    elif name.startswith("pos_"):
        d.rounded_rectangle([.08 * S, .18 * S, .92 * S, .82 * S], radius=.12 * S,
                            outline=col, width=int(S * .07))
        v, h = name[4:].split("_")
        x0 = .18 * S if h == "l" else .56 * S
        y0 = .28 * S if v == "t" else .55 * S
        d.rounded_rectangle([x0, y0, x0 + .26 * S, y0 + .17 * S], radius=.04 * S, fill=col)
    _IMG_CACHE[key] = ImageTk.PhotoImage(im.resize((size, size), Image.LANCZOS))
    return _IMG_CACHE[key]

def panel_image(w, h, radius, fill, border, backdrop=None, tint_alpha=215):
    """Rounded panel (solid or frosted glass) painted on the transparent key colour."""
    base = Image.new("RGBA", (w, h), _rgba(fill))
    if backdrop is not None:
        bd = backdrop.convert("RGBA").resize((w, h))
        bd.alpha_composite(Image.new("RGBA", (w, h), _rgba(fill, tint_alpha)))
        base = bd
    sheen = Image.new("RGBA", (w, h), (0, 0, 0, 0)); sd = ImageDraw.Draw(sheen)
    sh = min(140, h // 3)
    for y in range(sh):
        sd.line([(0, y), (w, y)], fill=(255, 255, 255, int(14 * (1 - y / sh))))
    base.alpha_composite(sheen)
    ring = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    ImageDraw.Draw(ring).rounded_rectangle([0, 0, w * SS - 1, h * SS - 1], radius=radius * SS,
                                           outline=_rgba(border), width=SS)
    base.alpha_composite(ring.resize((w, h), Image.LANCZOS))
    mask = Image.new("L", (w * SS, h * SS), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, w * SS - 1, h * SS - 1], radius=radius * SS, fill=255)
    mask = mask.resize((w, h), Image.LANCZOS).point(lambda v: 255 if v > 127 else 0)
    out = Image.new("RGB", (w, h), _hex_to_rgb(TRANS_KEY))
    out.paste(base.convert("RGB"), (0, 0), mask)
    return ImageTk.PhotoImage(out)

def grab_backdrop(x, y, w, h, blur=14):
    """Blurred screenshot of the desktop region behind a (hidden) window."""
    try:
        m = blur * 2 + 4
        gx, gy = max(0, x - m), max(0, y - m)
        shot = ImageGrab.grab(bbox=(gx, gy, x + w + m, y + h + m)).convert("RGBA")
        shot = shot.filter(ImageFilter.GaussianBlur(radius=blur))
        return shot.crop((x - gx, y - gy, x - gx + w, y - gy + h))
    except Exception:
        return None

def theme_thumb(name, w, h, r=8):
    key = ("thumb", name, w, h)
    if key not in _IMG_CACHE:
        pal = THEMES[name]
        fp = os.path.join(IMG_PATH, pal["file"])
        if os.path.exists(fp):
            from PIL import ImageOps
            im = ImageOps.fit(Image.open(fp).convert("RGBA"), (w * 2, h * 2), Image.LANCZOS)
            flat = Image.new("RGBA", im.size, (*pal["bg"], 255)); flat.alpha_composite(im); im = flat
        else:
            im = Image.new("RGBA", (w * 2, h * 2), (*pal["bg"], 255))
        mask = Image.new("L", (w * 2 * 2, h * 2 * 2), 0)
        ImageDraw.Draw(mask).rounded_rectangle([0, 0, w * 4 - 1, h * 4 - 1], radius=r * 4, fill=255)
        im.putalpha(mask.resize(im.size, Image.LANCZOS))
        _IMG_CACHE[key] = ImageTk.PhotoImage(im.resize((w, h), Image.LANCZOS))
    return _IMG_CACHE[key]

def _startup_cmd():
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}"'
    exe = sys.executable
    if exe.lower().endswith("python.exe"):
        exe = exe[:-10] + "pythonw.exe"
    return f'"{exe}" "{os.path.abspath(__file__)}"'

_RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"

def startup_enabled():
    try:
        k = winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_KEY, 0, winreg.KEY_READ)
        winreg.QueryValueEx(k, "EthioWidget"); winreg.CloseKey(k); return True
    except Exception:
        return False

def set_startup(on):
    try:
        k = winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_KEY, 0, winreg.KEY_SET_VALUE)
        if on: winreg.SetValueEx(k, "EthioWidget", 0, winreg.REG_SZ, _startup_cmd())
        else:
            try: winreg.DeleteValue(k, "EthioWidget")
            except FileNotFoundError: pass
        winreg.CloseKey(k)
    except Exception as e:
        print("Startup error:", e)

# ═══════════════════════════════════════════════════════════════════════════
# ADVANCED EYEDROPPER
# ═══════════════════════════════════════════════════════════════════════════
class EyeDropper(tk.Toplevel):
    def __init__(self, parent, callback):
        super().__init__(parent)
        self.callback=callback
        self.overrideredirect(True)
        self.attributes("-topmost",True)
        self.attributes("-alpha",0.3)
        self.config(bg="black")
        self.geometry(f"{self.winfo_screenwidth()}x{self.winfo_screenheight()}+0+0")
        self.mag=tk.Toplevel(self); self.mag.overrideredirect(True)
        self.mag.attributes("-topmost",True)
        self.mag_size=150
        self.mag.geometry(f"{self.mag_size}x{self.mag_size}")
        self.mag_canvas=tk.Canvas(self.mag,width=self.mag_size,height=self.mag_size,
                                   highlightthickness=0)
        self.mag_canvas.pack()
        self.info_lbl=tk.Label(self.mag,text=" ",bg="white",fg="black",font=("Consolas",8))
        self.info_lbl.place(relx=0.5,rely=0.9,anchor="center")
        self.bind("<Motion>",self.on_motion)
        self.bind("<Button-1>",self.on_click)
        self.bind("<Escape>",lambda e:self.close())
        self.mag.bind("<Button-1>",self.on_click)
        self.config(cursor="cross")

    def on_motion(self,event):
        x,y=event.x_root,event.y_root
        mx,my=x+15,y+15
        if mx+self.mag_size>self.winfo_screenwidth():  mx=x-self.mag_size-15
        if my+self.mag_size>self.winfo_screenheight(): my=y-self.mag_size-15
        self.mag.geometry(f"+{mx}+{my}")
        try:
            px=ImageGrab.grab(bbox=(x,y,x+1,y+1)); r,g,b=px.getpixel((0,0))
            hc="#{:02x}{:02x}{:02x}".format(r,g,b)
            bs=self.mag_size//6; hb=bs//2
            img=ImageGrab.grab(bbox=(max(0,x-hb),max(0,y-hb),
                                      max(0,x-hb)+bs,max(0,y-hb)+bs))
            img=img.resize((self.mag_size,self.mag_size),Image.NEAREST)
            self.tk_img=ImageTk.PhotoImage(img)
            self.mag_canvas.delete("all")
            self.mag_canvas.create_image(0,0,image=self.tk_img,anchor="nw")
            self.mag_canvas.create_line(self.mag_size//2,0,self.mag_size//2,
                                         self.mag_size,fill="red",width=1)
            self.mag_canvas.create_line(0,self.mag_size//2,self.mag_size,
                                         self.mag_size//2,fill="red",width=1)
            self.info_lbl.config(text=hc.upper(),
                                  fg="black" if (r+g+b)/3>128 else "white",bg=hc)
        except: pass

    def on_click(self,event):
        x,y=event.x_root,event.y_root
        try:
            px=ImageGrab.grab(bbox=(x,y,x+1,y+1)); r,g,b=px.getpixel((0,0))
            self.callback("#{:02x}{:02x}{:02x}".format(r,g,b))
        except: pass
        self.close()

    def close(self):
        self.destroy()
        if hasattr(self,"mag") and self.mag.winfo_exists(): self.mag.destroy()

# ═══════════════════════════════════════════════════════════════════════════
# CALENDAR POPUP
# ═══════════════════════════════════════════════════════════════════════════
TASKS_FILE = os.path.join(APPDATA_DIR, "tasks.json")

class TaskStore:
    """Per-day to-do lists, keyed by Ethiopian date, saved to %APPDATA%\\EthioWidget\\tasks.json."""
    def __init__(self):
        self.data = {}
        try:
            with open(TASKS_FILE, encoding="utf-8") as fh:
                d = json.load(fh)
            if isinstance(d, dict): self.data = d
        except Exception:
            pass

    @staticmethod
    def key(y, m, d): return f"{y}-{m}-{d}"
    def get(self, k):  return self.data.get(k, [])

    def _save(self):
        try:
            tmp = TASKS_FILE + ".tmp"
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump(self.data, fh, ensure_ascii=False, indent=1)
            os.replace(tmp, TASKS_FILE)
        except Exception as e:
            print("Task save error:", e)

    def add(self, k, text):
        self.data.setdefault(k, []).append({"t": text, "d": False}); self._save()
    def toggle(self, k, i):
        try: self.data[k][i]["d"] = not self.data[k][i]["d"]; self._save()
        except (KeyError, IndexError): pass
    def remove(self, k, i):
        try:
            del self.data[k][i]
            if not self.data[k]: del self.data[k]
            self._save()
        except (KeyError, IndexError): pass

def _ellipsize(fnt, text, maxw):
    if fnt.measure(text) <= maxw: return text
    while text and fnt.measure(text + "…") > maxw: text = text[:-1]
    return text.rstrip() + "…"

class CalendarPopup(tk.Toplevel):
    W, H   = 316, 606
    MAP_Y  = 450             # top of the day/night map
    PAD    = 18
    CW, CH = 40, 36          # day-cell size
    GY     = 108             # y of first grid row (top)

    def __init__(self, parent, eth_today, palette, settings, wx, wy, ww, day_color):
        super().__init__(parent)
        self.withdraw()
        self.overrideredirect(True)
        self.attributes("-topmost", True)
        _make_transparent(self)
        self.eth_today  = eth_today
        self.view_year  = eth_today["year"]
        self.view_month = eth_today["month"]
        self.p, self.settings = palette, settings
        self._drag_xy = None
        self._keep = []

        bg, fg = palette["cal_bg"], palette["cal_fg"]
        light = _lum(bg) > 150
        self.c = dict(
            bg=bg, fg=fg, dim=_mix(fg, bg, .42), faint=_mix(fg, bg, .78),
            line=_mix(bg, fg, .14), hover=_mix(bg, fg, .12),
            sunday=palette["cal_sunday"], today=day_color,
            gold="#B7791F" if light else "#E9B949",
            accent=palette["cal_accent"])

        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        px, py = wx, wy - self.H - 8
        if py < 0: py = wy + 110
        if px + self.W > sw: px = sw - self.W - 10
        py = max(0, min(py, sh - self.H - 40))
        self.geometry(f"{self.W}x{self.H}+{px}+{py}")
        self.update_idletasks()

        backdrop = None
        if settings.get("glass_enabled", False):
            backdrop = grab_backdrop(px, py, self.W, self.H, blur=16)
        self._tick_job = None
        self.tasks   = TaskStore()
        self._sheet  = None          # (ey, em, day) while the task sheet is open
        self._entry  = None
        self._rc_day = False
        self._build(backdrop)
        self._render()
        self._build_map()
        self._tick()

        self.deiconify(); self.lift()
        try: self.focus_force()
        except tk.TclError: pass
        self.bind("<Escape>",     self._on_escape)
        self.bind("<Left>",       lambda e: None if self._typing() else self._prev())
        self.bind("<Right>",      lambda e: None if self._typing() else self._next())
        self.bind("<MouseWheel>", self._on_wheel)
        self.bind("<Button-3>",   self._on_bg_rclick)

    # ── static chrome ──────────────────────────────────────────────────────
    def _build(self, backdrop):
        c, W = self.c, self.W
        cv = self.cv = tk.Canvas(self, width=W, height=self.H, bg=TRANS_KEY,
                                 highlightthickness=0, bd=0)
        cv.pack()
        self._bg = panel_image(W, self.H, 18, c["bg"], _rgba(c["fg"], 38), backdrop, 205)
        cv.create_image(0, 0, image=self._bg, anchor="nw", tags="bg")
        cv.tag_bind("bg", "<ButtonPress-1>", self._on_press)
        cv.tag_bind("bg", "<B1-Motion>",     self._on_drag)

        # round prev / next buttons
        for tag, cx, icon, cmd in (("prev", self.PAD + 17, "chev_l", self._prev),
                                   ("next", W - self.PAD - 17, "chev_r", self._next)):
            n = rr_img(34, 34, fill=_mix(c["bg"], c["fg"], .07))
            h = rr_img(34, 34, fill=_mix(c["bg"], c["fg"], .18))
            it = cv.create_image(cx, 36, image=n, tags=tag)
            cv.create_image(cx, 36, image=icon_img(icon, 20, c["fg"]), tags=tag)
            cv.tag_bind(tag, "<Enter>",    lambda e, i=it, h=h: (cv.itemconfigure(i, image=h), cv.config(cursor="hand2")))
            cv.tag_bind(tag, "<Leave>",    lambda e, i=it, n=n: (cv.itemconfigure(i, image=n), cv.config(cursor="")))
            cv.tag_bind(tag, "<Button-1>", lambda e, f=cmd: f())

        # weekday header (Mon … Sun)
        x0 = (W - 7 * self.CW) / 2
        for col, di in enumerate([1, 2, 3, 4, 5, 6, 0]):
            cv.create_text(x0 + col * self.CW + self.CW / 2, 92,
                           text=EthiopianDateEngine.DOW_AM[di][:2],
                           font=_f(11, family=SELAM_FONT),
                           fill=c["sunday"] if col == 6 else c["dim"])

        # footer
        cv.create_line(self.PAD, 322, W - self.PAD, 322, fill=c["line"])
        cv.create_text(self.PAD, 340, text="HOLIDAYS", anchor="w",
                       font=_f(7, True), fill=c["dim"])

        # reusable cell images
        d = 30
        self._i_blank = blank_img(self.CW, self.CH)
        self._i_none  = rr_img(d, d, fill=(0, 0, 0, 0))
        self._i_hover = rr_img(d, d, fill=c["hover"])
        self._i_today = rr_img(d, d, fill=c["today"])
        self._i_ring  = rr_img(d, d, outline=_rgba(c["gold"], 150), ow=1)

    # ── live day / night map ───────────────────────────────────────────────
    def _build_map(self):
        cv, c, W, P = self.cv, self.c, self.W, self.PAD
        s = self.settings
        self._home = (s.get("home_name", "Addis Ababa"), float(s.get("home_lat", 9.03)),
                      float(s.get("home_lon", 38.74)))
        mw = W - 2 * P
        self._home_tz = s.get("home_tz", "Africa/Addis_Ababa")
        self._dn = DN.DayNightMap(mw, c["bg"], radius=10)
        my = self.MAP_Y
        cv.create_line(P, 424, W - P, 424, fill=c["line"])
        cv.create_text(P, 440, text="DAY & NIGHT", anchor="w", font=_f(7, True), fill=c["dim"])
        self._hdr = cv.create_text(W - P, 440, text="", anchor="e", font=_f(8, True), fill=c["fg"])
        self._photo = ImageTk.PhotoImage(self._dn.render(time.time())[0])
        cv.create_image(P, my, image=self._photo, anchor="nw")
        # sun marker (glow + core)
        self._sun_glow = cv.create_oval(0, 0, 0, 0, fill="#FFD66B", outline="", stipple="gray50")
        self._sun_core = cv.create_oval(0, 0, 0, 0, fill="#FFE9A8", outline="#FFB300", width=1)
        # city dots
        self._dots = []   # (item, name, lat, lon, tz, off)
        pts = [("home", *self._home[1:], None, 0)] + [(n, la, lo, tz, off) for n, la, lo, tz, off in MAP_CITIES]
        for name, la, lo, tz, off in pts:
            x, y = self._dn.xy(la, lo); x += P; y += my
            r = 4.5 if name == "home" else 3
            it = cv.create_oval(x - r, y - r, x + r, y + r, fill="#FF7A59", outline="#FFFFFF",
                                width=2 if name == "home" else 1, tags="cityd")
            self._dots.append((it, self._home[0] if name == "home" else name, la, lo, tz, off))
            cv.tag_bind(it, "<Enter>", lambda e, nm=name, la=la, lo=lo, tz=tz, off=off: self._hover_city(nm, la, lo, tz, off))
            cv.tag_bind(it, "<Leave>", lambda e: self._show_home())
        # sunrise / sunset row
        ry = my + self._dn.h + 20
        self._sr = cv.create_text(P, ry, text="", anchor="w", font=_f(9), fill=c["fg"])
        self._dl = cv.create_text(W / 2, ry, text="", font=_f(8), fill=c["dim"])
        self._ss = cv.create_text(W - P, ry, text="", anchor="e", font=_f(9), fill=c["fg"])

    def _hover_city(self, name, lat, lon, tz, off):
        if tz is not None: tz_now = _city_now(tz, off)
        else: tz_now = _city_now(self._home_tz, 3)
        dec, sublon, _ = DN.sun_position(time.time())
        ph = DN.phase(DN.altitude(lat, lon, dec, sublon))
        label = self._home[0] if name == "home" else name
        icon = {"Day": "☀", "Twilight": "◐", "Night": "☾"}[ph]
        self.cv.itemconfigure(self._hdr, text=f"{icon} {label}  {_fmt_t(tz_now)} · {ph}")

    def _show_home(self):
        name, lat, lon = self._home
        self._hover_city("home", lat, lon, None, 0)

    def _tick(self):
        """Refresh map + status (once a minute while the popup is open)."""
        if not self.winfo_exists(): return
        ts = time.time()
        img, dec, sublon = self._dn.render(ts)
        self._photo.paste(img)
        P, my = self.PAD, self.MAP_Y
        sx, sy = self._dn.xy(math.degrees(dec), sublon); sx += P; sy += my
        self.cv.coords(self._sun_glow, sx - 8, sy - 8, sx + 8, sy + 8)
        self.cv.coords(self._sun_core, sx - 4, sy - 4, sx + 4, sy + 4)
        self.cv.tag_raise(self._sun_glow); self.cv.tag_raise(self._sun_core); self.cv.tag_raise("cityd")
        self.cv.tag_raise("sheet")
        for it, name, la, lo, tz, off in self._dots:
            ph = DN.phase(DN.altitude(la, lo, dec, sublon))
            self.cv.itemconfigure(it, fill={"Day": "#FF7A59", "Twilight": "#C77DFF", "Night": "#7C93FF"}[ph])
        self._show_home()
        name, lat, lon = self._home
        rise, sset, st = DN.sun_times(lat, lon, ts)
        if st:
            self.cv.itemconfigure(self._sr, text="☀ Polar day" if st == "polar_day" else "☾ Polar night")
            self.cv.itemconfigure(self._ss, text=""); self.cv.itemconfigure(self._dl, text="")
        else:
            tzi = _city_now(self._home_tz, 3).tzinfo
            rise, sset = rise.astimezone(tzi), sset.astimezone(tzi)
            mins = int((sset - rise).total_seconds() // 60)
            self.cv.itemconfigure(self._sr, text=f"↑ {_fmt_t(rise)}")
            self.cv.itemconfigure(self._ss, text=f"↓ {_fmt_t(sset)}")
            self.cv.itemconfigure(self._dl, text=f"{mins // 60}h {mins % 60:02d}m of daylight")
        self._tick_job = self.after(max(1000, int((60 - ts % 60) * 1000)), self._tick)

    def destroy(self):
        if getattr(self, "_tick_job", None):
            try: self.after_cancel(self._tick_job)
            except Exception: pass
        super().destroy()

    # ── dragging ───────────────────────────────────────────────────────────
    def _on_press(self, e):
        self._drag_xy = (e.x_root - self.winfo_x(), e.y_root - self.winfo_y())
    def _on_drag(self, e):
        if self._drag_xy:
            self.geometry(f"+{e.x_root - self._drag_xy[0]}+{e.y_root - self._drag_xy[1]}")

    # ── month view ─────────────────────────────────────────────────────────
    def _render(self):
        self._render_month()
        self.cv.tag_raise("sheet")          # keep the task sheet above freshly drawn items

    def _render_month(self):
        cv, c, W = self.cv, self.c, self.W
        cv.delete("dyn")
        E = EthiopianDateEngine
        ey, em = self.view_year, self.view_month
        t = self.eth_today

        title = cv.create_text(W / 2, 29, text=E.MONTH_AM[em - 1], font=_f(17, family=GEEZ_FONT),
                               fill=c["fg"], tags="dyn")
        cv.create_text(W / 2, 53, text=str(ey), font=_f(9, True), fill=c["dim"], tags="dyn")
        for it in (title,):
            cv.tag_bind(it, "<Button-1>", lambda e: self._today())

        holidays = E.get_all_holidays_for_year(ey)
        x0 = (W - 7 * self.CW) / 2
        col = (E.month_start_dow(ey, em) - 1) % 7
        row, listed = 0, []
        greg = cv.create_text(W - self.PAD, 340, text="", anchor="e",
                              font=_f(8), fill=c["dim"], tags="dyn")

        for day in range(1, E.days_in_month(ey, em) + 1):
            cx = x0 + col * self.CW + self.CW / 2
            cy = self.GY + row * self.CH + self.CH / 2
            is_today = (ey, em, day) == (t["year"], t["month"], t["day"])
            hol = holidays.get((em, day))
            if hol: listed.append((day, hol))
            tl = self.tasks.get(TaskStore.key(ey, em, day))
            is_sel = self._sheet == (ey, em, day)

            under = cv.create_image(cx, cy, tags="dyn",
                                    image=self._i_today if is_today else (
                                        rr_img(30, 30, outline=c["today"], ow=2) if is_sel else
                                        (self._i_ring if hol else self._i_none)))
            fg = c["bg"] if is_today else (c["sunday"] if col == 6 else c["fg"])
            ny = cy - (4 if (tl and hol) else 3 if tl else 2 if hol else 0)
            cv.create_text(cx, ny, text=str(day), fill=fg, tags="dyn",
                           font=_f(10, bold=is_today))
            if tl:   # a line under the number when the day has tasks (dimmed once all are done)
                lc = c["bg"] if is_today else (c["dim"] if all(t["d"] for t in tl) else c["today"])
                ly = cy + (7 if hol else 8)
                cv.create_line(cx - 7, ly, cx + 7, ly, width=2, fill=lc, capstyle="round", tags="dyn")
            if hol:
                cv.create_image(cx, cy + (12.5 if tl else 10), tags="dyn",
                                image=rr_img(4, 4, fill=c["bg"] if is_today else c["gold"]))
            hit = cv.create_image(cx, cy, image=self._i_blank, tags="dyn")
            cv.tag_bind(hit, "<Button-3>", lambda e, d=day: self._on_day_rclick(d))

            def enter(e, u=under, d=day, today=is_today, hol=bool(hol), tl=tl):
                if not today and self._sheet != (ey, em, d): cv.itemconfigure(u, image=self._i_hover)
                gy, gm, gd = E.to_gregorian(ey, em, d)
                nt = len(tl)
                cv.itemconfigure(greg, text=datetime(gy, gm, gd).strftime("%a, %d %b %Y")
                                 + (f" · {nt} task{'s' if nt != 1 else ''}" if nt else ""))
            def leave(e, u=under, d=day, today=is_today, hol=bool(hol)):
                if not today and self._sheet != (ey, em, d):
                    cv.itemconfigure(u, image=self._i_ring if hol else self._i_none)
                cv.itemconfigure(greg, text="")
            cv.tag_bind(hit, "<Enter>", enter)
            cv.tag_bind(hit, "<Leave>", leave)
            col += 1
            if col > 6: col = 0; row += 1

        # "Today" pill when browsing another month
        if (ey, em) != (t["year"], t["month"]):
            pw, ph = 56, 22
            n = rr_img(pw, ph, fill=_mix(c["bg"], c["fg"], .10))
            h = rr_img(pw, ph, fill=_mix(c["bg"], c["fg"], .22))
            px = W - self.PAD - pw / 2
            it = cv.create_image(px, 340, image=n, tags=("dyn", "tb"))
            cv.create_text(px, 340, text="Today", font=_f(8, True), fill=c["fg"], tags=("dyn", "tb"))
            cv.tag_bind("tb", "<Enter>",    lambda e: (cv.itemconfigure(it, image=h), cv.config(cursor="hand2")))
            cv.tag_bind("tb", "<Leave>",    lambda e: (cv.itemconfigure(it, image=n), cv.config(cursor="")))
            cv.tag_bind("tb", "<Button-1>", lambda e: self._today())
            cv.coords(greg, W - self.PAD - pw - 10, 340)

        # holiday chips
        if not listed:
            cv.create_text(self.PAD, 372, text="No holidays this month", anchor="w",
                           font=_f(9), fill=c["dim"], tags="dyn")
            return
        fnt = tkfont.Font(family=GEEZ_FONT, size=9)
        x, y = self.PAD, 352
        for day, name in listed:
            label = f"{day} · {name}"
            w = fnt.measure(label) + 34
            if x + w > W - self.PAD and x > self.PAD:
                x, y = self.PAD, y + 32
            if y > 384: break
            cv.create_image(x, y, anchor="nw", tags="dyn",
                            image=rr_img(w, 26, fill=_rgba(c["gold"], 36), outline=_rgba(c["gold"], 90)))
            cv.create_image(x + 13, y + 13, image=rr_img(6, 6, fill=c["gold"]), tags="dyn")
            cv.create_text(x + 24, y + 13, text=label, anchor="w", font=(GEEZ_FONT, 9),
                           fill=c["fg"], tags="dyn")
            x += w + 8

    # ── per-day task sheet (right-click a day) ─────────────────────────────
    SHEET_TOP, ROW_H, ROWS = 328, 31, 5

    def _typing(self):
        try: return self._entry is not None and self.focus_get() is self._entry
        except Exception: return False

    def _on_escape(self, e=None):
        if self._sheet: self._close_sheet()
        else: self.destroy()

    def _on_wheel(self, e):
        if self._sheet and e.y >= self.SHEET_TOP:
            self._scroll += -1 if e.delta > 0 else 1
            self._draw_tasks()
        elif e.delta > 0: self._prev()
        else: self._next()

    def _on_bg_rclick(self, e):
        if self._rc_day: self._rc_day = False; return
        if self._sheet and e.y >= self.SHEET_TOP: self._close_sheet()
        else: self.destroy()

    def _on_day_rclick(self, day):
        self._rc_day = True
        self._open_sheet(day)
        return "break"

    def _open_sheet(self, day):
        self._close_sheet(refresh=False)
        self._sheet  = (self.view_year, self.view_month, day)
        self._skey   = TaskStore.key(*self._sheet)
        self._scroll = 0
        self._build_sheet()
        self._render()
        self._draw_tasks()

    def _close_sheet(self, refresh=True):
        if self._entry is not None:
            try: self._entry.destroy()
            except Exception: pass
            self._entry = None
        self.cv.delete("sheet")
        was, self._sheet = self._sheet, None
        if was and refresh:
            self._render()
            try: self.focus_force()
            except tk.TclError: pass

    def _build_sheet(self):
        cv, c, W, H = self.cv, self.c, self.W, self.H
        E = EthiopianDateEngine
        ey, em, day = self._sheet
        x1, y1, x2, y2 = 10, self.SHEET_TOP, W - 10, H - 8
        cv.create_image(x1, y1, anchor="nw", tags="sheet",
                        image=rr_img(x2 - x1, y2 - y1, fill=_mix(c["bg"], c["fg"], .06),
                                     outline=c["line"], r=14))
        cv.create_text(26, y1 + 22, text=f"{E.MONTH_AM[em - 1]} {day}", anchor="w",
                       font=_f(14, family=GEEZ_FONT), fill=c["fg"], tags="sheet")
        self._sub = cv.create_text(26, y1 + 42, text="", anchor="w", font=_f(8),
                                   fill=c["dim"], tags="sheet")
        # close button
        cx, cy = x2 - 28, y1 + 26
        n = rr_img(26, 26, fill=_mix(c["bg"], c["fg"], .10))
        h = rr_img(26, 26, fill=_mix(c["bg"], c["fg"], .22))
        it = cv.create_image(cx, cy, image=n, tags=("sheet", "sx"))
        cv.create_image(cx, cy, image=icon_img("close", 14, c["fg"]), tags=("sheet", "sx"))
        cv.tag_bind("sx", "<Enter>",    lambda e: (cv.itemconfigure(it, image=h), cv.config(cursor="hand2")))
        cv.tag_bind("sx", "<Leave>",    lambda e: (cv.itemconfigure(it, image=n), cv.config(cursor="")))
        cv.tag_bind("sx", "<Button-1>", lambda e: self._close_sheet())

        # entry pill + "+" button
        ry = y1 + 72
        pill = _mix(c["bg"], c["fg"], .12)
        pi = cv.create_image(26, ry, anchor="w", image=rr_img(224, 32, fill=pill), tags="sheet")
        ph = "Add a task…"
        self._ph = True
        e = self._entry = tk.Entry(self, bd=0, relief="flat", bg=pill, fg=c["dim"],
                                   insertbackground=c["fg"], font=(UI_FONT, 10),
                                   highlightthickness=0, selectbackground=c["today"],
                                   selectforeground=c["bg"])
        e.insert(0, ph)
        def fin(_=None):
            if self._ph: e.delete(0, "end"); e.config(fg=c["fg"]); self._ph = False
        def fout(_=None):
            if not e.get(): e.insert(0, ph); e.config(fg=c["dim"]); self._ph = True
        def limit(_=None):
            if not self._ph and len(e.get()) > 120: e.delete(120, "end")
        e.bind("<FocusIn>", fin); e.bind("<FocusOut>", fout); e.bind("<KeyRelease>", limit)
        e.bind("<Return>", lambda ev: self._add_task())
        cv.create_window(38, ry, window=e, anchor="w", width=200, height=22, tags="sheet")
        cv.tag_bind(pi, "<Button-1>", lambda ev: e.focus_force())
        px = x2 - 32
        ab = rr_img(32, 32, fill=c["today"])
        abh = rr_img(32, 32, fill=_mix(c["today"], "#FFFFFF", .22))
        ai = cv.create_image(px, ry, image=ab, tags=("sheet", "sadd"))
        cv.create_image(px, ry, image=icon_img("plus", 18, c["bg"]), tags=("sheet", "sadd"))
        cv.tag_bind("sadd", "<Enter>",    lambda ev: (cv.itemconfigure(ai, image=abh), cv.config(cursor="hand2")))
        cv.tag_bind("sadd", "<Leave>",    lambda ev: (cv.itemconfigure(ai, image=ab), cv.config(cursor="")))
        cv.tag_bind("sadd", "<Button-1>", lambda ev: self._add_task())
        e.focus_force()

    def _add_task(self):
        e = self._entry
        if e is None or self._ph: return
        text = e.get().strip()
        if not text: return
        self.tasks.add(self._skey, text)
        e.delete(0, "end")
        self._scroll = 10 ** 6                      # jump to the new task
        self._draw_tasks(); self._render()
        e.focus_force()

    def _toggle_task(self, i):
        self.tasks.toggle(self._skey, i); self._draw_tasks(); self._render()

    def _delete_task(self, i):
        self.tasks.remove(self._skey, i); self._draw_tasks(); self._render()

    def _draw_tasks(self):
        if not self._sheet: return
        cv, c, W = self.cv, self.c, self.W
        cv.delete("srows")
        ey, em, day = self._sheet
        gy, gm, gd = EthiopianDateEngine.to_gregorian(ey, em, day)
        items = self.tasks.get(self._skey)
        done = sum(1 for t in items if t["d"])
        cv.itemconfigure(self._sub, text=datetime(gy, gm, gd).strftime("%A, %d %B %Y")
                         + (f"  ·  {done}/{len(items)} done" if items else ""))
        n, R, RH = len(items), self.ROWS, self.ROW_H
        self._scroll = max(0, min(self._scroll, max(0, n - R)))
        y0 = self.SHEET_TOP + 96
        tg = ("sheet", "srows")
        if not n:
            cv.create_text(W / 2, y0 + 44, text="No tasks for this day", font=_f(10),
                           fill=c["dim"], tags=tg)
            cv.create_text(W / 2, y0 + 66, text="Type above, then press Enter or +",
                           font=_f(8), fill=c["faint"], tags=tg)
            return
        fn  = tkfont.Font(family=UI_FONT, size=10)
        fnd = (UI_FONT, 10, "overstrike")
        for k, i in enumerate(range(self._scroll, min(n, self._scroll + R))):
            t, cy = items[i], y0 + k * RH + RH / 2
            if k: cv.create_line(26, y0 + k * RH, W - 28, y0 + k * RH, fill=c["line"], tags=tg)
            if t["d"]:
                cv.create_image(36, cy, image=rr_img(18, 18, fill=c["today"]), tags=tg)
                cv.create_image(36, cy, image=icon_img("check", 12, c["bg"]), tags=tg)
            else:
                cv.create_image(36, cy, image=rr_img(18, 18, outline=c["dim"], ow=2), tags=tg)
            cv.create_text(52, cy, anchor="w", text=_ellipsize(fn, t["t"], 204),
                           font=fnd if t["d"] else (UI_FONT, 10),
                           fill=c["dim"] if t["d"] else c["fg"], tags=tg)
            hit = cv.create_image(26, cy, anchor="w", image=blank_img(238, RH - 2), tags=tg)
            cv.tag_bind(hit, "<Enter>",    lambda e: cv.config(cursor="hand2"))
            cv.tag_bind(hit, "<Leave>",    lambda e: cv.config(cursor=""))
            cv.tag_bind(hit, "<Button-1>", lambda e, i=i: self._toggle_task(i))
            dx = W - 40
            dimg = icon_img("close", 12, c["dim"]); dhov = icon_img("close", 12, c["sunday"])
            di = cv.create_image(dx, cy, image=dimg, tags=tg)
            dh = cv.create_image(dx, cy, image=blank_img(24, 24), tags=tg)
            cv.tag_bind(dh, "<Enter>",    lambda e, di=di, im=dhov: (cv.itemconfigure(di, image=im), cv.config(cursor="hand2")))
            cv.tag_bind(dh, "<Leave>",    lambda e, di=di, im=dimg: (cv.itemconfigure(di, image=im), cv.config(cursor="")))
            cv.tag_bind(dh, "<Button-1>", lambda e, i=i: self._delete_task(i))
        if n > R:   # slim scroll bar
            top, bot = y0 + 6, y0 + R * RH - 6
            cv.create_line(W - 19, top, W - 19, bot, width=3, fill=c["line"], capstyle="round", tags=tg)
            th = max(14, (bot - top) * R / n)
            ty = top + (bot - top - th) * (self._scroll / (n - R))
            cv.create_line(W - 19, ty, W - 19, ty + th, width=3, fill=c["dim"], capstyle="round", tags=tg)
        cv.tag_raise("sheet")

    def _today(self):
        self.view_year, self.view_month = self.eth_today["year"], self.eth_today["month"]
        self._render()

    def _prev(self):
        self.view_month -= 1
        if self.view_month < 1: self.view_month = 13; self.view_year -= 1
        self._render()

    def _next(self):
        self.view_month += 1
        if self.view_month > 13: self.view_month = 1; self.view_year += 1
        self._render()

# ═══════════════════════════════════════════════════════════════════════════
# SETTINGS PANEL
# ═══════════════════════════════════════════════════════════════════════════
class SettingsPanel(tk.Toplevel):
    W, H = 372, 612
    PAD  = 18
    TABS = [("style", "Style"), ("layout", "Layout"), ("text", "Text"), ("general", "General")]
    C = {
        "bg": "#13151D", "card": "#1B1E2A", "card2": "#252A3A", "border": "#2A2F42",
        "accent": "#5B8DEF", "accent_hi": "#7FA6FF", "fg": "#EDF0F7",
        "dim": "#8D96AB", "muted": "#586179", "track": "#2C3248",
    }
    POSITIONS = [("Top-Left", "pos_t_l"), ("Top-Right", "pos_t_r"),
                 ("Bottom-Left", "pos_b_l"), ("Bottom-Right", "pos_b_r")]

    def __init__(self, parent, app, wx, wy, ww, wh):
        super().__init__(parent)
        self.withdraw()
        self.app = app
        self.overrideredirect(True)
        self.attributes("-topmost", True)
        _make_transparent(self)
        self._drag_xy = None
        self._preview_job = None
        self._uid = 0
        self._tab = "style"
        self._tt = None

        s = app.settings
        self.theme_var         = tk.StringVar(value=s["theme"])
        self.glass_en_var      = tk.BooleanVar(value=s.get("glass_enabled", False))
        self.glass_blur_var    = tk.IntVar(value=s.get("glass_blur", 8))
        self.glass_opacity_var = tk.IntVar(value=s.get("glass_opacity", 170))
        self.scale_var         = tk.DoubleVar(value=s.get("scale", 1.0))
        self.crop_left_var     = tk.IntVar(value=s.get("crop_left", 0))
        self.crop_right_var    = tk.IntVar(value=s.get("crop_right", 0))
        self.crop_top_var      = tk.IntVar(value=s.get("crop_top", 0))
        self.crop_bottom_var   = tk.IntVar(value=s.get("crop_bottom", 0))
        self.crop_radius_var   = tk.IntVar(value=s.get("crop_radius", 14))
        self.lock_var          = tk.BooleanVar(value=s.get("locked", False))
        self.startup_var       = tk.BooleanVar(value=startup_enabled())
        self.size_vars  = {k: tk.IntVar(value=int(s["font_pt"].get(k, DEFAULT_PT[k]))) for k in DEFAULT_PT}
        self.color_vars = {}
        tp = THEMES.get(s["theme"], THEMES["Dark Blue"])
        for k in ("day_num", "day_name", "month", "year"):
            auto = tp["fg_primary"] if k in ("day_num", "day_name") else tp["fg_secondary"]
            self.color_vars[k] = tk.StringVar(value=s["font_colors"].get(k) or _rgb_to_hex(auto))

        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        x = wx
        if x + self.W > sw: x = sw - self.W - 4
        y = wy - self.H - 8
        if y < 0: y = 0
        y = max(0, min(y, sh - self.H - 40))
        self.geometry(f"{self.W}x{self.H}+{x}+{y}")
        self.update_idletasks()

        backdrop = grab_backdrop(x, y, self.W, self.H, blur=18) if s.get("glass_enabled") else None
        self._build(backdrop)

        self.deiconify(); self.lift()
        try: self.focus_force()
        except tk.TclError: pass
        self.bind("<Escape>", lambda e: self.destroy())

    # ── dragging (grab any empty area) ─────────────────────────────────────
    def _on_press(self, e): self._drag_xy = (e.x_root - self.winfo_x(), e.y_root - self.winfo_y())
    def _on_drag(self, e):
        if self._drag_xy:
            self.geometry(f"+{e.x_root - self._drag_xy[0]}+{e.y_root - self._drag_xy[1]}")

    # ── tiny drawing helpers ───────────────────────────────────────────────
    def _tag(self):
        self._uid += 1; return f"w{self._uid}"

    def _hover(self, tag, enter, leave):
        cv = self.cv
        cv.tag_bind(tag, "<Enter>", lambda e: (cv.config(cursor="hand2"), enter()))
        cv.tag_bind(tag, "<Leave>", lambda e: (cv.config(cursor=""), leave()))

    def _section(self, tab, y, text):
        C = self.C
        t = self.cv.create_text(self.PAD + 2, y, text=text, anchor="w", font=_f(7, True),
                                fill=C["muted"], tags=("t_" + tab,))
        x2 = self.cv.bbox(t)[2] + 8
        self.cv.create_line(x2, y, self.W - self.PAD, y, fill=C["border"], tags=("t_" + tab,))

    def _card(self, tab, y, h):
        self.cv.create_image(self.PAD, y, anchor="nw", tags=("t_" + tab,),
                             image=rr_img(self.W - 2 * self.PAD, h, fill=self.C["card"],
                                          outline=self.C["border"], r=12))

    def _button(self, tab, x, y, w, h, text, cmd, primary=False, icon=None, tags=()):
        C, cv = self.C, self.cv
        n = rr_img(w, h, fill=C["accent"] if primary else C["card2"], r=h / 2 if h < 34 else 10)
        hv = rr_img(w, h, fill=C["accent_hi"] if primary else _mix(C["card2"], "#FFFFFF", .08), r=h / 2 if h < 34 else 10)
        tg = self._tag()
        all_tags = ("t_" + tab, tg) + tuple(tags)
        bg = cv.create_image(x, y, anchor="nw", image=n, tags=all_tags)
        col = "#FFFFFF" if primary else C["fg"]
        if icon:
            tw = tkfont.Font(family=UI_FONT, size=9).measure(text)
            cv.create_image(x + w / 2 - tw / 2 - 9, y + h / 2, image=icon_img(icon, 16, col), tags=all_tags)
            cv.create_text(x + w / 2 + 11, y + h / 2, text=text, fill=col, font=_f(9, True), tags=all_tags)
        else:
            cv.create_text(x + w / 2, y + h / 2, text=text, fill=col, font=_f(9, True), tags=all_tags)
        self._hover(tg, lambda: cv.itemconfigure(bg, image=hv), lambda: cv.itemconfigure(bg, image=n))
        cv.tag_bind(tg, "<Button-1>", lambda e: cmd())
        return tg

    def _toggle(self, tab, y, text, var, cmd, hint=None):
        """Row with label (+ optional hint) and an iOS-style switch. Row height 44."""
        C, cv, W = self.C, self.cv, self.W
        t, tg = "t_" + tab, self._tag()
        x0, x1 = self.PAD + 16, W - self.PAD - 16
        cv.create_text(x0, y + (15 if hint else 22), text=text, anchor="w", fill=C["fg"],
                       font=_f(9), tags=(t, tg))
        if hint:
            cv.create_text(x0, y + 31, text=hint, anchor="w", fill=C["dim"], font=_f(8), tags=(t, tg))
        on  = self._switch_img(True)
        off = self._switch_img(False)
        sw  = cv.create_image(x1, y + 22, anchor="e", image=on if var.get() else off, tags=(t, tg))
        cv.create_image(self.PAD, y, anchor="nw", image=blank_img(W - 2 * self.PAD, 44), tags=(t, tg))
        def click(_=None):
            var.set(not var.get())
            cv.itemconfigure(sw, image=on if var.get() else off)
            cmd()
        cv.tag_bind(tg, "<Button-1>", click)
        self._hover(tg, lambda: None, lambda: None)

    def _switch_img(self, on):
        C = self.C
        key = ("switch", on, C["accent"])
        if key not in _IMG_CACHE:
            w, h = 42, 24
            im = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
            d.rounded_rectangle([0, 0, w * SS - 1, h * SS - 1], radius=h * SS / 2,
                                fill=_rgba(C["accent"] if on else C["track"]))
            r = 9 * SS; cx = (w - 13) * SS if on else 13 * SS; cy = h * SS / 2
            d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(255, 255, 255, 255 if on else 215))
            _IMG_CACHE[key] = ImageTk.PhotoImage(im.resize((w, h), Image.LANCZOS))
        return _IMG_CACHE[key]

    def _slider(self, tab, y, label, var, lo, hi, step=1, fmt=lambda v: str(int(round(v))), lw=74):
        """Labelled slider with a round thumb. Row height 36."""
        C, cv, W = self.C, self.cv, self.W
        t, tg = "t_" + tab, self._tag()
        x0 = self.PAD + 16
        tx0, tx1 = x0 + lw, W - self.PAD - 16 - 52
        tw, cy = tx1 - tx0, y + 18
        cv.create_text(x0, cy, text=label, anchor="w", fill=C["dim"], font=_f(9), tags=(t,))
        val = cv.create_text(W - self.PAD - 16, cy, text=fmt(var.get()), anchor="e", fill=C["fg"],
                             font=_f(9, True), tags=(t,))
        cv.create_image(tx0, cy, anchor="w", image=rr_img(tw, 4, fill=C["track"]), tags=(t,))
        fill  = cv.create_image(tx0, cy, anchor="w", tags=(t,))
        thumb = cv.create_image(tx0, cy, tags=(t,),
                                image=rr_img(18, 18, fill="#FFFFFF", outline=C["accent"], ow=3))
        cv.create_image(tx0 - 9, cy, anchor="w", image=blank_img(tw + 18, 28), tags=(t, tg))

        def draw(*_):
            frac = (var.get() - lo) / float(hi - lo)
            frac = min(1.0, max(0.0, frac))
            cv.itemconfigure(fill, image=rr_img(max(4, round(frac * tw)), 4, fill=C["accent"]))
            cv.coords(thumb, tx0 + frac * tw, cy)
            cv.itemconfigure(val, text=fmt(var.get()))
        def setx(e):
            frac = min(1.0, max(0.0, (e.x - tx0) / tw))
            v = lo + frac * (hi - lo)
            v = round(v / step) * step
            v = round(v, 2)
            var.set(v if isinstance(var, tk.DoubleVar) else int(v))
            draw(); self._preview()
        cv.tag_bind(tg, "<ButtonPress-1>", setx)
        cv.tag_bind(tg, "<B1-Motion>", setx)
        self._hover(tg, lambda: None, lambda: None)
        draw()

    # ── window chrome ──────────────────────────────────────────────────────
    def _build(self, backdrop):
        C, W, H, PAD = self.C, self.W, self.H, self.PAD
        cv = self.cv = tk.Canvas(self, width=W, height=H, bg=TRANS_KEY, highlightthickness=0, bd=0)
        cv.pack()
        self._bg = panel_image(W, H, 18, C["bg"], C["border"], backdrop, 226)
        cv.create_image(0, 0, image=self._bg, anchor="nw", tags="bg")
        cv.tag_bind("bg", "<ButtonPress-1>", self._on_press)
        cv.tag_bind("bg", "<B1-Motion>",     self._on_drag)

        # header
        cv.create_image(PAD + 14, 34, image=rr_img(30, 30, fill=_mix(C["bg"], C["accent"], .28)), tags="hdr")
        cv.create_image(PAD + 14, 34, image=icon_img("gear", 18, C["accent_hi"]), tags="hdr")
        cv.create_text(PAD + 36, 34, text="Settings", anchor="w", fill=C["fg"], font=_f(13, True), tags="hdr")
        cl_n, cl_h = rr_img(30, 30, fill=C["card"]), rr_img(30, 30, fill=C["card2"])
        cl = cv.create_image(W - PAD - 15, 34, image=cl_n, tags="close")
        cv.create_image(W - PAD - 15, 34, image=icon_img("close", 16, C["dim"]), tags="close")
        self._hover("close", lambda: cv.itemconfigure(cl, image=cl_h), lambda: cv.itemconfigure(cl, image=cl_n))
        cv.tag_bind("close", "<Button-1>", lambda e: self.destroy())

        # segmented tab bar
        tw = (W - 2 * PAD) / len(self.TABS)
        cv.create_image(PAD, 66, anchor="nw", image=rr_img(W - 2 * PAD, 36, fill=C["card"], outline=C["border"]))
        self._tab_bg = {}
        act = rr_img(tw - 6, 30, fill=C["accent"])
        for i, (key, label) in enumerate(self.TABS):
            cx = PAD + tw * i + tw / 2
            tg = f"tab_{key}"
            self._tab_bg[key] = cv.create_image(cx, 84, image=act, state="hidden", tags=(tg,))
            txt = cv.create_text(cx, 84, text=label, font=_f(9, True), fill=C["dim"], tags=(tg,))
            cv.create_image(cx, 84, image=blank_img(int(tw - 6), 30), tags=(tg,))
            cv.tag_bind(tg, "<Button-1>", lambda e, k=key: self._show_tab(k))
            self._hover(tg, lambda: None, lambda: None)
            setattr(self, f"_txt_{key}", txt)

        self._build_style(); self._build_layout(); self._build_text(); self._build_general()

        # footer
        cv.create_line(PAD, H - 64, W - PAD, H - 64, fill=C["border"])
        self._button("all", PAD, H - 52, 150, 36, "Refresh glass", self._do_preview, icon="refresh")
        self._button("all", W - PAD - 110, H - 52, 110, 36, "Done", self.destroy, primary=True)
        self._show_tab("style")

    def _show_tab(self, name):
        cv, C = self.cv, self.C
        self._tab = name
        for key, _ in self.TABS:
            cv.itemconfigure(f"t_{key}", state="normal" if key == name else "hidden")
            cv.itemconfigure(self._tab_bg[key], state="normal" if key == name else "hidden")
            cv.itemconfigure(getattr(self, f"_txt_{key}"), fill="#FFFFFF" if key == name else C["dim"])
        cv.tag_raise("tab_" + name)

    # ── STYLE tab ──────────────────────────────────────────────────────────
    def _build_style(self):
        C, cv, W, PAD = self.C, self.cv, self.W, self.PAD
        T = "style"
        self._section(T, 122, "THEME")
        gap = 10; cw = (W - 2 * PAD - 2 * gap) / 3; ch = 88
        self._theme_cards = {}
        for i, name in enumerate(THEMES):
            x, y = PAD + i * (cw + gap), 138
            tg = self._tag()
            card = cv.create_image(x, y, anchor="nw", tags=("t_" + T, tg),
                                   image=self._theme_card_img(cw, ch, name == self.theme_var.get()))
            cv.create_image(x + 7, y + 7, anchor="nw", image=theme_thumb(name, int(cw - 14), 46), tags=("t_" + T, tg))
            cv.create_text(x + cw / 2, y + 68, text=name, fill=C["fg"], font=_f(9, True), tags=("t_" + T, tg))
            self._theme_cards[name] = (card, cw, ch)
            cv.tag_bind(tg, "<Button-1>", lambda e, n=name: self._pick_theme(n))
            self._hover(tg, lambda: None, lambda: None)

        self._section(T, 250, "GLASS EFFECT")
        self._card(T, 266, 142)
        self._toggle(T, 272, "Frosted glass", self.glass_en_var, self._preview, hint="Blur the desktop behind the widget")
        self._slider(T, 320, "Blur", self.glass_blur_var, 0, 20)
        self._slider(T, 358, "Opacity", self.glass_opacity_var, 0, 255)

    def _theme_card_img(self, w, h, selected):
        C = self.C
        return rr_img(w, h, fill=_mix(C["card"], C["accent"], .12) if selected else C["card"],
                      outline=C["accent"] if selected else C["border"], r=12, ow=2 if selected else 1)

    def _pick_theme(self, name):
        self.theme_var.set(name)
        for n, (item, w, h) in self._theme_cards.items():
            self.cv.itemconfigure(item, image=self._theme_card_img(w, h, n == name))
        self._preview()

    # ── LAYOUT tab ─────────────────────────────────────────────────────────
    def _build_layout(self):
        C, W, PAD = self.C, self.W, self.PAD
        T = "layout"
        self._section(T, 122, "SCREEN POSITION")
        bw = (W - 2 * PAD - 10) / 2
        for i, (label, icon) in enumerate(self.POSITIONS):
            x = PAD + (i % 2) * (bw + 10); y = 138 + (i // 2) * 44
            self._button(T, x, y, int(bw), 36, label, lambda pp=label: self._set_pos(pp), icon=icon)

        self._section(T, 238, "SIZE")
        self._card(T, 254, 52)
        self._slider(T, 262, "Scale", self.scale_var, 0.5, 2.0, 0.1, fmt=lambda v: f"{v:.1f}×")

        self._section(T, 326, "CROP & CORNERS")
        self._card(T, 342, 5 * 36 + 16)
        for i, (name, var, hi) in enumerate([("Left", self.crop_left_var, 80), ("Right", self.crop_right_var, 80),
                                             ("Top", self.crop_top_var, 80), ("Bottom", self.crop_bottom_var, 80),
                                             ("Radius", self.crop_radius_var, 60)]):
            self._slider(T, 350 + i * 36, name, var, 0, hi)

    # ── TEXT tab ───────────────────────────────────────────────────────────
    def _build_text(self):
        T = "text"
        self._section(T, 122, "FONT SIZES")
        self._card(T, 138, 8 + 4 * 36 + 8)
        for i, (key, label) in enumerate([("day_num", "Day number"), ("day_name", "Day name"),
                                          ("month", "Month"), ("year", "Year")]):
            self._slider(T, 146 + i * 36, label, self.size_vars[key], 6, 72, fmt=lambda v: f"{int(round(v))} pt", lw=92)
        self._section(T, 324, "FONT COLOURS")
        self._card(T, 340, 8 + 4 * 44 + 4)
        self._build_color_rows()

    def _build_color_rows(self):
        C, cv, W, PAD = self.C, self.cv, self.W, self.PAD
        T = ("t_text", "crow")
        for i, (key, label) in enumerate([("day_num", "Day"), ("day_name", "Name"),
                                          ("month", "Month"), ("year", "Year")]):
            cy = 340 + 8 + i * 44 + 22
            x0 = PAD + 16
            cv.create_text(x0, cy, text=label, anchor="w", fill=C["dim"], font=_f(9), tags=T)
            cur = self.color_vars[key].get()
            # big swatch → system colour dialog
            tg = self._tag()
            cv.create_image(x0 + 66, cy, image=rr_img(26, 26, fill=cur, outline=_rgba("#FFFFFF", 70), ow=2), tags=T + (tg,))
            self._hover(tg, lambda: None, lambda: None)
            cv.tag_bind(tg, "<Button-1>", lambda e, k=key, c=cur, l=label: self._open_dialog(k, c, l))
            # eyedropper
            tg2 = self._tag(); n, h = rr_img(28, 28, fill=C["card2"]), rr_img(28, 28, fill=_mix(C["card2"], "#FFFFFF", .1))
            bg = cv.create_image(x0 + 102, cy, image=n, tags=T + (tg2,))
            cv.create_image(x0 + 102, cy, image=icon_img("eyedrop", 16, C["fg"]), tags=T + (tg2,))
            self._hover(tg2, lambda b=bg, h=h: cv.itemconfigure(b, image=h), lambda b=bg, n=n: cv.itemconfigure(b, image=n))
            cv.tag_bind(tg2, "<Button-1>", lambda e, k=key: EyeDropper(self, lambda c, k=k: self._apply_color(k, c)))
            # recent colours
            for j, hc in enumerate(self.app.settings.get("recent_colors", [])[:7]):
                tg3 = self._tag()
                cv.create_image(x0 + 140 + j * 22, cy, image=rr_img(16, 16, fill=hc, outline=_rgba("#FFFFFF", 45)), tags=T + (tg3,))
                self._hover(tg3, lambda: None, self._hide_tooltip)
                cv.tag_bind(tg3, "<Enter>", lambda e, h=hc: (cv.config(cursor="hand2"), self._show_tooltip(e, h)))
                cv.tag_bind(tg3, "<Button-1>", lambda e, h=hc, k=key: (self._hide_tooltip(), self._apply_color(k, h)))

    def _open_dialog(self, key, cur, label):
        ct = colorchooser.askcolor(initialcolor=cur, title=f"Choose {label} colour", parent=self)
        if ct and ct[1]: self._apply_color(key, ct[1])

    def _show_tooltip(self, event, text):
        self._hide_tooltip()
        self._tt = tk.Toplevel(self); self._tt.overrideredirect(True)
        self._tt.attributes("-topmost", True)
        tk.Label(self._tt, text=text.upper(), bg="#0B0C11", fg="#EDF0F7", font=("Consolas", 8),
                 padx=6, pady=2).pack()
        self._tt.geometry(f"+{event.x_root + 10}+{event.y_root - 28}")

    def _hide_tooltip(self, event=None):
        if self._tt is not None:
            try: self._tt.destroy()
            except tk.TclError: pass
            self._tt = None

    def _apply_color(self, key, hex_color):
        self.color_vars[key].set(hex_color)
        self.app.settings["font_colors"][key] = hex_color
        recent = self.app.settings.get("recent_colors", [])
        if hex_color in recent: recent.remove(hex_color)
        recent.insert(0, hex_color)
        self.app.settings["recent_colors"] = recent[:10]
        self.cv.delete("crow")
        self._build_color_rows()
        self._show_tab(self._tab)
        self._preview()

    # ── GENERAL tab ────────────────────────────────────────────────────────
    def _build_general(self):
        C, cv, W, PAD = self.C, self.cv, self.W, self.PAD
        T = "general"
        self._section(T, 122, "BEHAVIOUR")
        self._card(T, 138, 100)
        self._toggle(T, 144, "Lock position", self.lock_var, self._preview, hint="Prevent the widget from being dragged")
        cv.create_line(PAD + 16, 188, W - PAD - 16, 188, fill=C["border"], tags=("t_general",))
        self._toggle(T, 188, "Launch at Windows startup", self.startup_var,
                     lambda: set_startup(self.startup_var.get()), hint="Start EthioWidget when you sign in")

        self._section(T, 262, "TIPS")
        self._card(T, 278, 128)
        tips = [("Double-click", "open Settings"), ("Right-click", "open the Calendar"),
                ("← → / Scroll", "change month in Calendar"), ("Tray icon", "quick access & Quit")]
        for i, (k, v) in enumerate(tips):
            y = 296 + i * 26
            cv.create_text(PAD + 16, y, text=k, anchor="w", fill=C["fg"], font=_f(9, True), tags=("t_general",))
            cv.create_text(PAD + 118, y, text=v, anchor="w", fill=C["dim"], font=_f(9), tags=("t_general",))
        cv.create_text(W / 2, 438, text=f"EthioWidget  ·  v{APP_VERSION}", fill=C["muted"], font=_f(8),
                       tags=("t_general",))

    # ── actions (same behaviour as before) ─────────────────────────────────
    def _set_pos(self, pos):
        W, H = self.app._widget_dims()
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight(); m = 20
        pts = {"Top-Left": (m, m), "Top-Right": (sw - W - m, m),
               "Bottom-Left": (m, sh - H - m - 50), "Bottom-Right": (sw - W - m, sh - H - m - 50)}
        x, y = pts[pos]
        self.app.settings["position_x"] = x; self.app.settings["position_y"] = y
        self._preview()

    def _preview(self):
        if self._preview_job:
            try: self.after_cancel(self._preview_job)
            except Exception: pass
        self._preview_job = self.after(70, self._do_preview)

    def _do_preview(self):
        self._preview_job = None
        s = self.app.settings
        s["theme"]         = self.theme_var.get()
        s["locked"]        = self.lock_var.get()
        s["scale"]         = round(self.scale_var.get(), 1)
        s["crop_left"]     = self.crop_left_var.get()
        s["crop_right"]    = self.crop_right_var.get()
        s["crop_top"]      = self.crop_top_var.get()
        s["crop_bottom"]   = self.crop_bottom_var.get()
        s["crop_radius"]   = self.crop_radius_var.get()
        s["glass_enabled"] = self.glass_en_var.get()
        s["glass_blur"]    = self.glass_blur_var.get()
        s["glass_opacity"] = self.glass_opacity_var.get()
        for k, v in self.size_vars.items(): s["font_pt"][k] = v.get()
        for k, v in self.color_vars.items(): s["font_colors"][k] = v.get() if v.get() else None

        if s.get("glass_enabled"):
            sc = s.get("scale", 1.0)
            fW = round(BASE_W * sc); fH = round(BASE_H * sc)
            pos_x, pos_y = s.get("position_x", -1), s.get("position_y", -1)
            if pos_x < 0:
                pos_x = self.winfo_screenwidth() - fW - 20
                pos_y = self.winfo_screenheight() - fH - 60
            # hide widget to capture a clean desktop, then show it again
            self.app.root.withdraw()
            self.app.root.update_idletasks()
            screenshot = _grab_desktop_behind(pos_x, pos_y, fW, fH)
            self.app.root.deiconify()
            self.app.root.lower()
            self.app.render_widget(_screenshot=screenshot)
        else:
            self.app.render_widget()
        save_settings(s)

    def destroy(self):
        if self._preview_job:
            try: self.after_cancel(self._preview_job)
            except Exception: pass
            self._preview_job = None
            try: self._do_preview()
            except Exception: pass
        self._hide_tooltip()
        super().destroy()

# ═══════════════════════════════════════════════════════════════════════════
# MAIN APPLICATION
# ═══════════════════════════════════════════════════════════════════════════
class EthioWidget:
    def __init__(self):
        self.settings    = load_settings()
        self._font_cache = {}
        self._cal_win    = None
        self._set_win    = None
        self._drag_xy    = None
        self._tray       = None
        self._tk_img     = None

        self.root = tk.Tk()
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", 0)
        self.root.wm_attributes("-toolwindow", True)
        self.root.config(bg=TRANS_KEY)
        self.root.attributes("-transparentcolor", TRANS_KEY)

        self.label = tk.Label(self.root, bd=0, bg=TRANS_KEY)
        self.label.pack()
        self.label.bind("<ButtonPress-1>",  self._lpress)
        self.label.bind("<B1-Motion>",       self._ldrag)
        self.label.bind("<Double-Button-1>", self._open_settings)
        self.label.bind("<Button-3>",        self._open_calendar)

        self.root.lower()
        self.root.bind("<FocusIn>", lambda e: self.root.lower())
        self.root.bind("<Map>",     lambda e: self.root.lower())

        self.render_widget()
        self._sched_midnight()
        if TRAY_OK: threading.Thread(target=self._tray_run, daemon=True).start()
        self.root.mainloop()

    def _widget_dims(self):
        s=self.settings; sc=s.get("scale",1.0)
        cl,cr=s.get("crop_left",0),s.get("crop_right",0)
        ct,cb=s.get("crop_top",0),s.get("crop_bottom",0)
        return max(40,round(BASE_W*sc)-cl-cr), max(20,round(BASE_H*sc)-ct-cb)

    def render_widget(self, _screenshot=None):
        try:
            s=self.settings; sc=s.get("scale",1.0)
            cl,cr,ct,cb=s["crop_left"],s["crop_right"],s["crop_top"],s["crop_bottom"]
            rad=s["crop_radius"]
            fW,fH=round(BASE_W*sc),round(BASE_H*sc)
            oW,oH=max(10,fW-cl-cr),max(10,fH-ct-cb)
            palette=THEMES.get(s.get("theme"),THEMES["Dark Blue"])
            glass_on=s.get("glass_enabled",False)

            pos_x, pos_y = s.get("position_x", -1), s.get("position_y", -1)
            if pos_x < 0:
                pos_x = self.root.winfo_screenwidth() - oW - 20
                pos_y = self.root.winfo_screenheight() - oH - 60

            canvas=Image.new("RGBA",(fW,fH),(0,0,0,0))

            if glass_on:
                if _screenshot is None:
                    self.root.withdraw()
                    self.root.update_idletasks()
                    _screenshot = _grab_desktop_behind(pos_x, pos_y, fW, fH)
                    self.root.deiconify()
                    self.root.lower()
                canvas=_glass_composite(canvas,fW,fH,palette,s,_screenshot)
                if _screenshot is not None:
                    _screenshot.close()  # free screenshot after use
            else:
                fpath=os.path.join(IMG_PATH,palette["file"])
                if os.path.exists(fpath):
                    bg_img=Image.open(fpath).convert("RGBA").resize((fW,fH),Image.LANCZOS)
                    canvas.alpha_composite(bg_img)
                    bg_img.close()  # free bg image
                else:
                    ImageDraw.Draw(canvas).rounded_rectangle(
                        [0,0,fW-1,fH-1],radius=14*sc,fill=(*palette["bg"],255))

            draw = ImageDraw.Draw(canvas)
            data = self._date_data()
            for k, l in LAYOUT.items():
                pt  = s["font_pt"].get(k, DEFAULT_PT[k])
                px  = max(6, round(pt * PT_TO_PX * sc))
                clr = _hex_to_rgb(s["font_colors"][k]) if s["font_colors"].get(k) else                       (palette["fg_primary"] if k in ("day_num","day_name") else palette["fg_secondary"])
                draw.text((round(l["x"]*sc), round(l["y"]*sc)), data[k],
                          font=self._font(l["font"], px), fill=clr, anchor="mm")

            if cl or cr or ct or cb:
                cropped = canvas.crop((cl,ct,fW-cr,fH-cb))
                canvas.close()
                canvas = cropped

            mask=Image.new("L",(oW,oH),0)
            ImageDraw.Draw(mask).rounded_rectangle([0,0,oW-1,oH-1],radius=rad,fill=255)
            canvas.putalpha(mask)
            mask.close()  # free mask

            final=Image.new("RGB",(oW,oH),_hex_to_rgb(TRANS_KEY))
            final.paste(canvas,(0,0),canvas)
            canvas.close()  # free canvas

            self._tk_img=ImageTk.PhotoImage(final)
            self.label.config(image=self._tk_img)

            self.root.geometry(f"{oW}x{oH}+{pos_x}+{pos_y}")

        except Exception as e: print("Render Error:",e)

    def _font(self,family,size):
        key=(family,size)
        if key not in self._font_cache:
            if len(self._font_cache)>30:
                self._font_cache.pop(next(iter(self._font_cache)))
            path=os.path.join(FONT_PATH,family)
            try:    self._font_cache[key]=ImageFont.truetype(path,size)
            except: self._font_cache[key]=ImageFont.load_default()
        return self._font_cache[key]

    def _date_data(self):
        now=datetime.now()
        e=EthiopianDateEngine.from_gregorian(now.year,now.month,now.day)
        return {"day_num":str(e["day"]),
                "day_name":EthiopianDateEngine.DOW_AM[e["dow"]],
                "month":e["month_name"],
                "year":str(e["year"])}

    def _sched_midnight(self):
        now=datetime.now()
        secs=(86400-(now.hour*3600+now.minute*60+now.second))+1
        self.root.after(secs*1000,self._midnight)

    def _midnight(self):
        self.render_widget(); self._sched_midnight()

    def _lpress(self,e):
        if not self.settings.get("locked"): self._drag_xy=(e.x,e.y)

    def _ldrag(self,e):
        if self._drag_xy and not self.settings.get("locked"):
            x=self.root.winfo_x()+e.x-self._drag_xy[0]
            y=self.root.winfo_y()+e.y-self._drag_xy[1]
            self.root.geometry(f"+{x}+{y}")
            self.settings["position_x"],self.settings["position_y"]=x,y

    def _open_settings(self,event=None):
        if self._set_win and self._set_win.winfo_exists():
            self._set_win.lift(); return
        W,H=self._widget_dims()
        self._set_win=SettingsPanel(self.root,self,
                                    self.root.winfo_x(),self.root.winfo_y(),W,H)

    def _open_calendar(self,event=None):
        if self._cal_win and self._cal_win.winfo_exists():
            self._cal_win.destroy(); self._cal_win=None; return
        now=datetime.now()
        eth=EthiopianDateEngine.from_gregorian(now.year,now.month,now.day)
        palette=THEMES.get(self.settings["theme"],THEMES["Dark Blue"])
        day_color_hex=self.settings["font_colors"].get("day_num")
        if not day_color_hex:
            day_color_hex=_rgb_to_hex(palette["fg_primary"])
        W,H=self._widget_dims()
        self._cal_win=CalendarPopup(
            self.root, eth, palette, self.settings,
            self.root.winfo_x(), self.root.winfo_y(), W, day_color_hex)

    def _tray_run(self):
        try:
            icon_img=(Image.open(ICON_PATH).convert("RGBA")
                      if os.path.exists(ICON_PATH) else self._tray_icon())
            menu=pystray.Menu(
                TrayItem("Settings",lambda:self.root.after(0,self._open_settings)),
                TrayItem("Calendar",lambda:self.root.after(0,self._open_calendar)),
                TrayItem("Lock",self._toggle_lock,checked=lambda i:self.settings.get("locked")),
                pystray.Menu.SEPARATOR,
                TrayItem("Quit",lambda:self.root.after(0,self._quit)),
            )
            self._tray=pystray.Icon("EthioWidget",icon_img,"EthioWidget",menu)
            self._tray.run()
        except: pass

    def _tray_icon(self):
        img=Image.new("RGBA",(64,64),(28,37,55,255))
        ImageDraw.Draw(img).ellipse([8,8,56,56],fill=(228,207,183,255))
        return img

    def _toggle_lock(self,icon=None,item=None):
        self.settings["locked"]=not self.settings.get("locked",False)
        save_settings(self.settings)

    def _quit(self):
        save_settings(self.settings)
        if self._tray: self._tray.stop()
        self.root.destroy(); sys.exit(0)


if __name__ == "__main__":
    EthioWidget()