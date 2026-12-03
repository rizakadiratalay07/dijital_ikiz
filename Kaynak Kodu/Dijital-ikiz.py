import calendar
import json
import math
import os
import tkinter as tk
from datetime import datetime, timedelta
from tkinter import ttk, messagebox, font as tkfont

import pytz
import libephemeris as swe

ZODIAC_SIGNS = ["♈", "♉", "♊", "♋", "♌", "♍", "♎", "♏", "♐", "♑", "♒", "♓"]
ZODIAC_NAMES = ["Koç", "Boğa", "İkizler", "Yengeç", "Aslan", "Başak",
                "Terazi", "Akrep", "Yay", "Oğlak", "Kova", "Balık"]
SIGN_KEYS = ["koc", "boga", "ikizler", "yengec", "aslan", "basak",
             "terazi", "akrep", "yay", "oglak", "kova", "balik"]
MONTHS_SHORT = ["Oca", "Şub", "Mar", "Nis", "May", "Haz",
                "Tem", "Ağu", "Eyl", "Eki", "Kas", "Ara"]

PLANETS = [
    (swe.SUN, "☉", "Güneş"), (swe.MOON, "☽", "Ay"), (swe.MERCURY, "☿", "Merkür"),
    (swe.VENUS, "♀", "Venüs"), (swe.MARS, "♂", "Mars"), (swe.JUPITER, "♃", "Jüpiter"),
    (swe.SATURN, "♄", "Satürn"), (swe.URANUS, "♅", "Uranüs"),
    (swe.NEPTUNE, "♆", "Neptün"), (swe.PLUTO, "♇", "Plüton"),
    (swe.TRUE_NODE, "☊", "Kuzey Düğüm"),
]
NODE_NAMES = ("Kuzey Düğüm", "Güney Düğüm")
SPEED_FLAG = getattr(swe, "FLG_SPEED", getattr(swe, "SEFLG_SPEED", 0))

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
LOCATIONS_FILE = os.path.join(BASE_DIR, "konumlar.json")
PEOPLE_FILE = os.path.join(BASE_DIR, "kisiler.json")
COMMENTS_FILE = os.path.join(BASE_DIR, "yorumlar.json")

try:
    with open(LOCATIONS_FILE, "r", encoding="utf-8") as _f:
        LOCATIONS = json.load(_f)
except FileNotFoundError:
    raise SystemExit(f"Konum dosyası bulunamadı: {LOCATIONS_FILE}")

DEFAULT_TRANSIT_LOC = ("Türkiye", "Antalya")

ASPECTS = {
    "Kavuşum":    {"angle": 0,   "orb": 8, "color": "#2E86C1", "width": 1},
    "Karşıt":     {"angle": 180, "orb": 8, "color": "#E03A3E", "width": 2},
    "Üçgen":      {"angle": 120, "orb": 6, "color": "#2FA35B", "width": 2},
    "Kare":       {"angle": 90,  "orb": 5, "color": "#E03A3E", "width": 2},
    "Altmışlık":  {"angle": 60,  "orb": 4, "color": "#2FA35B", "width": 1},
    "Yüzellilik": {"angle": 150, "orb": 3, "color": "#2E86C1", "width": 1},
}

STEPS = [("+1 saat", ("hour", 1)), ("+1 gün", ("day", 1)),
         ("+1 hafta", ("day", 7)), ("+1 ay", ("month", 1))]

C = {
    "navy": "#0E1B3D", "navy_dark": "#070F26", "navy_text": "#9FB0D3",
    "accent": "#35A7FF", "accent_dark": "#1769C9", "axis": "#1E88E5",
    "bg": "#FFFFFF", "panel": "#F1F3F7", "line": "#D8DCE5", "seg": "#E1E5EE",
    "text": "#111827", "muted": "#6B7280",
    "natal": "#111827", "transit": "#C026D3",
    "ring_zodiac": "#EEF1F7", "ring_transit": "#FCF3FE",
    "ring_natal": "#FFFFFF", "ring_house": "#F6F7FA",
    "house_line": "#CBD1DC", "danger": "#E03A3E",
}
ELEMENT_COLORS = ["#E5484D", "#2F9E62", "#E8920C", "#2B7FE0"]

FONT_UI = FONT_SYM = "TkDefaultFont"

def to_jd(dt_naive, tz):
    aware = tz.localize(dt_naive)
    u = aware.astimezone(pytz.utc)
    return swe.julday(u.year, u.month, u.day,
                      u.hour + u.minute / 60 + u.second / 3600), aware

def gmt_text(aware):
    s = aware.strftime("%z")
    return f"GMT{s[:3]}.{s[3:]}"

def dms(lon):
    sign, rest = divmod(lon % 360, 30)
    deg = int(rest)
    return int(sign) % 12, deg, int((rest - deg) * 60)

def pos_text(lon, retro=False):
    s, d, m = dms(lon)
    return f"{d}°{m:02d}' {ZODIAC_NAMES[s]}" + (" ℞" if retro else "")

def sign_line(lon):
    s, d, m = dms(lon)
    return f"{ZODIAC_SIGNS[s]} {ZODIAC_NAMES[s]} {d:02d}° {m:02d}'", ELEMENT_COLORS[s % 4]

def dot_date(iso):
    try:
        return datetime.strptime(iso, "%Y-%m-%d").strftime("%d.%m.%Y")
    except ValueError:
        return iso

def is_retro(jd, pid, speed):
    if speed:
        return speed < 0
    try:
        a = swe.calc_ut(jd - 0.25, pid, 0)[0][0]
        b = swe.calc_ut(jd + 0.25, pid, 0)[0][0]
        return ((b - a + 180) % 360 - 180) < 0
    except Exception:
        return False

def calc_planets(jd):
    out = []
    for pid, sym, name in PLANETS:
        res = None
        for flag in (SPEED_FLAG, 0):
            try:
                res, _ = swe.calc_ut(jd, pid, flag)
                break
            except Exception:
                continue
        if res is None:
            continue
        lon = res[0] % 360
        retro = pid != swe.TRUE_NODE and is_retro(jd, pid, res[3] if len(res) > 3 else 0)
        out.append({"lon": lon, "sym": sym, "name": name, "retro": retro})
        if pid == swe.TRUE_NODE:
            out.append({"lon": (lon + 180) % 360, "sym": "☋",
                        "name": "Güney Düğüm", "retro": False})
    return out

def calc_sky(dt, lat, lon, tz):
    jd, aware = to_jd(dt, tz)
    cusps, ascmc = swe.houses(jd, lat, lon, ord("P"))
    return {"planets": calc_planets(jd), "cusps": list(cusps)[-12:],
            "asc": ascmc[0] % 360, "mc": ascmc[1] % 360,
            "gmt": gmt_text(aware), "lat": lat, "lon": lon}

def calc_natal(p):
    lat, lon, tz = LOCATIONS[p["country"]][p["city"]]
    dt = datetime.strptime(f"{p['date']} {p['time']}", "%Y-%m-%d %H:%M")
    return calc_sky(dt, lat, lon, pytz.timezone(tz))

def house_of(lon, cusps):
    for i in range(12):
        c1, c2 = cusps[i], cusps[(i + 1) % 12]
        if (c1 <= lon < c2) if c1 < c2 else (lon >= c1 or lon < c2):
            return i + 1
    return 1

def find_aspects(list_a, list_b, enabled, same=False):
    found = []
    for i, pa in enumerate(list_a):
        for j, pb in enumerate(list_b):
            if same and (j <= i or (pa["name"] in NODE_NAMES and pb["name"] in NODE_NAMES)):
                continue
            diff = abs(pa["lon"] - pb["lon"])
            diff = min(diff, 360 - diff)
            for name, cfg in ASPECTS.items():
                orb = abs(diff - cfg["angle"])
                if enabled.get(name) and orb <= cfg["orb"]:
                    found.append({"a": pa, "b": pb, "name": name, "orb": orb,
                                  "color": cfg["color"], "width": cfg["width"]})
                    break
    return found

def spread(lons, min_gap):
    n = len(lons)
    if n < 2:
        return list(lons)
    order = sorted(range(n), key=lambda i: lons[i])
    pos = [lons[i] for i in order]
    for _ in range(300):
        moved = False
        for k in range(n):
            j = (k + 1) % n
            diff = (pos[j] - pos[k]) % 360
            if diff < min_gap:
                push = (min_gap - diff) / 2 + 0.01
                pos[k] -= push
                pos[j] += push
                moved = True
        if not moved:
            break
    res = [0.0] * n
    for k, i in enumerate(order):
        res[i] = pos[k] % 360
    return res

def label(parent, text="", size=10, bold=False, sym=False, bg=C["bg"], fg=C["text"], **kw):
    font = (FONT_SYM if sym else FONT_UI, size) + (("bold",) if bold else ())
    return tk.Label(parent, text=text, bg=bg, fg=fg, font=font, **kw)

def flat_button(parent, text, command, bg, fg="white", padx=16, pady=8):
    b = label(parent, text, 11, True, bg=bg, fg=fg, padx=padx, pady=pady, cursor="hand2")
    b.bind("<Button-1>", lambda e: command())
    return b

class RoundButton(tk.Canvas):
    def __init__(self, master, text, command, size=42, bg=None, fg="white"):
        super().__init__(master, width=size, height=size, bg=master["bg"],
                         highlightthickness=0, cursor="hand2")
        self.create_oval(2, 2, size - 2, size - 2, fill=bg or C["navy"], outline="")
        self._t = self.create_text(size / 2, size / 2, text=text, fill=fg,
                                   font=(FONT_SYM, 14))
        self.bind("<Button-1>", lambda e: command())

    def set_text(self, text):
        self.itemconfigure(self._t, text=text)

class ChartCanvas(tk.Canvas):
    TICK = 7

    def __init__(self, master, mini=False, bg=None):
        super().__init__(master, bg=bg or C["bg"], highlightthickness=0)
        self.mini, self.data, self._job, self._fonts = mini, None, None, {}
        self.geo = (0, 0, 0)
        self.zoom_factor = 1.0
        self.pan_x = 0
        self.pan_y = 0
        self._drag_start = None
        self.bind("<Configure>", self._on_resize)
        if not self.mini:
            self.configure(cursor="fleur")
            self.bind("<ButtonPress-1>", self._start_pan)
            self.bind("<B1-Motion>", self._do_pan)
            self.bind("<ButtonRelease-1>", self._end_pan)

    def _start_pan(self, event):
        self._drag_start = (event.x, event.y)

    def _do_pan(self, event):
        if self._drag_start:
            dx = event.x - self._drag_start[0]
            dy = event.y - self._drag_start[1]
            self.pan_x += dx
            self.pan_y += dy
            self._drag_start = (event.x, event.y)
            self.redraw()

    def _end_pan(self, event):
        self._drag_start = None

    def _on_resize(self, _e):
        if self._job:
            self.after_cancel(self._job)
        self._job = self.after(30, self.redraw)

    def set_data(self, data):
        self.data = data
        self.redraw()

    def zoom_in(self):
        if self.zoom_factor < 1.8:
            self.zoom_factor += 0.1
            self.redraw()

    def zoom_out(self):
        if self.zoom_factor > 0.6:
            self.zoom_factor -= 0.1
            self.redraw()

    def font(self, fam, size, bold=False):
        key = (fam, size, bold)
        if key not in self._fonts:
            self._fonts[key] = tkfont.Font(family=fam, size=size,
                                           weight="bold" if bold else "normal")
        return self._fonts[key]

    def ang(self, lon):
        return math.radians(180 + lon - self.geo[2])

    def pt(self, lon, r):
        a = self.ang(lon)
        return self.geo[0] + r * math.cos(a), self.geo[1] - r * math.sin(a)

    def circle(self, r, **kw):
        cx, cy, _ = self.geo
        self.create_oval(cx - r, cy - r, cx + r, cy + r, **kw)

    def dot(self, lon, r, size, color):
        x, y = self.pt(lon, r)
        self.create_oval(x - size, y - size, x + size, y + size, fill=color, outline="")

    def line(self, lon1, r1, lon2, r2, **kw):
        (x1, y1), (x2, y2) = self.pt(lon1, r1), self.pt(lon2, r2)
        self.create_line(x1, y1, x2, y2, **kw)

    def redraw(self):
        self._job = None
        self.delete("all")
        d, mini = self.data, self.mini
        w, h = self.winfo_width(), self.winfo_height()
        if not d or w < 120 or h < 120:
            return

        R = (min(w, h) / 2 - (12 if mini else 24)) * self.zoom_factor
        self.geo = (w / 2 + self.pan_x, h / 2 + self.pan_y, d["asc"])
        transit = d["transit"]

        zone = R * (0.12 if mini else 0.13)
        rz = R - zone
        rt, rn, ra = (0.63 * R, 0.42 * R, 0.33 * R) if transit else (rz, 0.58 * R, 0.48 * R)

        self.circle(R, fill=C["ring_zodiac"], outline=C["text"], width=2)
        for r, fill, outline, on in ((rz, C["ring_natal"], "#7C8596", True),
                                     (rt, C["ring_transit"], "#9AA3B2", transit),
                                     (rn, C["ring_house"], "#9AA3B2", True),
                                     (ra, "#FFFFFF", "#7C8596", True)):
            if on:
                self.circle(r, fill=fill, outline=outline)

        tick = self.TICK - (3 if mini else 0)
        gap = zone - tick
        glyph = self.font(FONT_SYM, -max(7, int(gap * 0.65)), True)
        for i in range(12):
            self.line(i * 30, rz, i * 30, R, fill="#7C8596")
            x, y = self.pt(i * 30 + 15, rz + tick + gap / 2)
            self.create_text(x, y, text=ZODIAC_SIGNS[i], fill=ELEMENT_COLORS[i % 4], font=glyph)
        for deg in range(360):
            if deg % 30 == 0 or (mini and deg % 5):
                continue
            ln = tick if deg % 10 == 0 else (tick * 5 // 7 if deg % 5 == 0 else tick * 3 // 7)
            self.line(deg, rz, deg, rz + ln, fill="#6B7280" if deg % 5 == 0 else "#A3ABB9")

        cusps = d["cusps"]
        for i in range(12):
            self.line(cusps[i], ra, cusps[i], rz, fill=C["house_line"])
            if not mini:
                mid = cusps[i] + ((cusps[(i + 1) % 12] - cusps[i]) % 360) / 2
                x, y = self.pt(mid, (rn + ra) / 2)
                self.create_text(x, y, text=str(i + 1), fill=C["muted"],
                                 font=self.font(FONT_UI, 8, True))

        for asps, style in ((d.get("extra_aspects", []), {"fill": "#C3C9D4", "dash": (3, 3)}),
                            (d["aspects"], None)):
            for a in asps:
                kw = style or {"fill": a["color"], "width": a["width"]}
                self.line(a["a"]["lon"], ra, a["b"]["lon"], ra, **kw)

        self._planets(d["natal"], rt if transit else rn, rz, C["natal"], ra)
        if transit:
            self._planets(transit, rn, rt, C["transit"], ra)

        for lon, name in ((d["asc"], "AC"), (d["mc"], "MC")):
            self.line(lon, ra, lon, rz, fill=C["axis"], width=2,
                      arrow=tk.LAST, arrowshape=(10, 12, 4))
            if not mini:
                x, y = self.pt(lon, R + 13)
                self.create_text(x, y, text=name, fill=C["axis"],
                                 font=self.font(FONT_UI, 9, True))
        if mini:
            return

        legends = [(d.get("legend", "Natal"), C["natal"])] + ([("Transit", C["transit"])] if transit else [])
        for i, (text, col) in enumerate(legends):
            if text:
                y = 14 + i * 18
                self.create_oval(10, y - 4, 18, y + 4, fill=col, outline="")
                self.create_text(24, y, text=text, anchor="w", fill=col,
                                 font=self.font(FONT_UI, 9, True))

    def _parts(self, p, size, with_min, color):
        s, deg, mi = dms(p["lon"])
        parts = [(p["sym"], (FONT_SYM, size + 3, True), color)]
        if p["retro"]:
            parts.append(("℞", (FONT_UI, max(6, size - 1), True), C["danger"]))
        parts += [(f"{deg}°", (FONT_UI, size, True), color),
                  (ZODIAC_SIGNS[s], (FONT_SYM, size + 1, False), ELEMENT_COLORS[s % 4])]
        if with_min:
            parts.append((f"{mi:02d}'", (FONT_UI, max(6, size - 1), False), C["muted"]))
        return parts

    def _total(self, parts, gap=3):
        return sum(self.font(*spec).measure(t) for t, spec, _ in parts) + gap * (len(parts) - 1)

    def _planets(self, planets, r_in, r_out, color, ra):
        if not planets:
            return
        r_mid = (r_in + r_out) / 2
        if self.mini:
            for p, lon in zip(planets, spread([p["lon"] for p in planets], 9)):
                self.dot(p["lon"], ra, 2, color)
                x, y = self.pt(lon, r_mid)
                self.create_text(x, y, text=p["sym"], fill=color,
                                 font=self.font(FONT_SYM, 8, True))
            return

        thick = r_out - r_in
        room = thick - 10

        def fits(size, with_min):
            return max(self._total(self._parts(p, size, with_min, color)) for p in planets) <= room

        size, with_min = next(((s, m) for m, sizes in ((True, (9, 8, 7)), (False, (9, 8, 7, 6)))
                               for s in sizes if fits(s, m)), (6, False))
        min_gap = math.degrees((size + 3) * 1.45 / r_mid)

        for p, lon in zip(planets, spread([p["lon"] for p in planets], min_gap)):
            self.dot(p["lon"], r_out, 2, color)
            self.dot(p["lon"], ra, 2.5, color)
            a = self.ang(lon)
            rot = math.degrees(a) + (0 if math.cos(a) >= 0 else 180)
            parts = self._parts(p, size, with_min, color)
            cur = r_out - (thick - self._total(parts)) / 2
            for text, spec, col in parts:
                fnt = self.font(*spec)
                wd = fnt.measure(text)
                x, y = self.pt(lon, cur - wd / 2)
                self.create_text(x, y, text=text, fill=col, font=fnt, angle=rot)
                cur -= wd + 3


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        global FONT_UI, FONT_SYM
        fams = set(tkfont.families())
        pick = lambda names, default: next((f for f in names if f in fams), default)
        FONT_UI = pick(("Segoe UI", "SF Pro Text", "Helvetica Neue", "Noto Sans",
                        "DejaVu Sans", "Arial"), "TkDefaultFont")
        FONT_SYM = pick(("Segoe UI Symbol", "Noto Sans Symbols", "Symbola",
                         "DejaVu Sans", "Arial Unicode MS"), FONT_UI)

        self.title("Dijital İkiz")
        self.geometry(f"480x{min(940, self.winfo_screenheight() - 90)}+40+20")
        self.minsize(400, 640)
        self.configure(bg=C["bg"])
        self._style()

        self.tloc = DEFAULT_TRANSIT_LOC
        self.kind, self.mode = "person", "Transit"
        self.people = self.load_people()
        self.comments = self.load_comments()
        self.page = self.person = self.natal = self._job = None
        self.transit_dt = self.now_local()
        self.step_idx = 1
        self.playing = False
        self.aspect_on = {k: True for k in ASPECTS}
        self.natal_in_transit = tk.BooleanVar(value=False)
        self.show_main_menu()

    def _style(self):
        s = ttk.Style(self)
        try:
            s.theme_use("clam")
        except tk.TclError:
            pass
        s.configure("Treeview", background="white", fieldbackground="white",
                    foreground=C["text"], rowheight=30, borderwidth=0, font=(FONT_UI, 10))
        s.configure("Treeview.Heading", background=C["panel"], foreground=C["muted"],
                    font=(FONT_UI, 9, "bold"), relief="flat", padding=(6, 7))
        s.map("Treeview", background=[("selected", "#E8F1FD")],
              foreground=[("selected", C["text"])])
        s.configure("TCheckbutton", background=C["bg"], font=(FONT_UI, 10))
        s.configure("TCombobox", padding=6)

    def tloc_info(self):
        country, city = self.tloc
        lat, lon, tz = LOCATIONS[country][city]
        return lat, lon, pytz.timezone(tz), f"{city}, {country}"

    def now_local(self):
        return datetime.now(self.tloc_info()[2]).replace(tzinfo=None, second=0, microsecond=0)

    def sky_at(self, dt):
        lat, lon, tz, name = self.tloc_info()
        return {**calc_sky(dt, lat, lon, tz), "label": name}

    def self_aspects(self, n):
        return find_aspects(n["planets"], n["planets"], self.aspect_on, same=True)

    def chart_data(self, n, aspects, transit=None, extra=(), legend="Natal"):
        return {"natal": n["planets"], "transit": transit, "cusps": n["cusps"],
                "asc": n["asc"], "mc": n["mc"], "aspects": aspects,
                "extra_aspects": list(extra), "legend": legend}

    def load_people(self):
        try:
            with open(PEOPLE_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, list):
                return data
        except Exception:
            pass
        return []

    def save_people(self):
        try:
            with open(PEOPLE_FILE, "w", encoding="utf-8") as f:
                json.dump(self.people, f, ensure_ascii=False, indent=2)
        except Exception:
            pass

    def load_comments(self):
        try:
            with open(COMMENTS_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                return data
        except Exception:
            pass
        return {}

    def _new_page(self):
        self.stop_play()
        self.unbind_all("<MouseWheel>")
        if self.page is not None:
            self.page.destroy()
        self.chart = None
        self.page = tk.Frame(self, bg=C["bg"])
        self.page.pack(fill="both", expand=True)
        return self.page

    def _header(self, page, title, back):
        head = tk.Frame(page, bg=C["navy_dark"])
        head.pack(fill="x")
        b = label(head, "←", 20, bg=C["navy_dark"], fg="white", cursor="hand2", padx=16, pady=8)
        b.pack(side="left")
        b.bind("<Button-1>", lambda e: back())
        title_lbl = label(head, title, 16, True, bg=C["navy_dark"], fg="white", padx=10, pady=8)
        title_lbl.pack(side="left")
        return title_lbl

    @staticmethod
    def _norm(t):
        t = t.replace("İ", "i").replace("I", "ı").lower()
        return t.translate(str.maketrans("çğıöşü", "cgiosu"))

    def show_main_menu(self):
        page = self._new_page()
        head = tk.Frame(page, bg=C["navy"])
        head.pack(fill="x")
        label(head, "Dijital İkiz", 20, True, bg=C["navy_dark"], fg="white",
              anchor="w", padx=20, pady=14).pack(fill="x")
        body = tk.Frame(head, bg=C["navy"])
        body.pack(fill="x", padx=20, pady=(10, 20))
        left = tk.Frame(body, bg=C["navy"])
        left.pack(side="left", fill="both", expand=True)

        now = self.now_local()
        try:
            n = self.sky_at(now)
            sky = self.chart_data(n, self.self_aspects(n), legend=None)
        except Exception:
            sky = None

        nav = dict(bg=C["navy"], fg=C["navy_text"], anchor="w")
        label(left, self.tloc_info()[3], 12, **nav).pack(fill="x", pady=(14, 0))
        label(left, now.strftime("%d.%m.%Y %H:%M"), 12, **nav).pack(fill="x", pady=(2, 10))
        label(left, "Geosentrik - Tropikal\nPlasidus", 10, justify="left", **nav).pack(fill="x", pady=(0, 14))
        if sky:
            for name, lon in (("Güneş", sky["natal"][0]["lon"]), ("Ay", sky["natal"][1]["lon"]),
                              ("Yükselen", sky["asc"])):
                row = tk.Frame(left, bg=C["navy"])
                row.pack(fill="x", pady=2)
                label(row, f"{name}:", 11, bg=C["navy"], fg="white").pack(side="left")
                label(row, sign_line(lon)[0], 11, sym=True, bg=C["navy"],
                      fg="white").pack(side="left", padx=(6, 0))
            mini = ChartCanvas(body, mini=True, bg=C["navy"])
            mini.configure(width=200, height=200)
            mini.pack(side="right")
            mini.set_data(sky)

        def bind_sky(w):
            w.bind("<Button-1>", lambda e: self.open_transit_direct())
            w.configure(cursor="hand2")
            for ch in w.winfo_children():
                bind_sky(ch)
        bind_sky(body)

        grid = tk.Frame(page, bg=C["bg"])
        grid.pack(fill="x", padx=16, pady=(16, 0))
        for col, (glyph, title, mode) in enumerate((("☉", "Natal Harita", "Natal"),
                                                    ("♁", "Transit Harita", "Transit"))):
            grid.columnconfigure(col, weight=1, uniform="menu")
            self._menu_card(grid, col, glyph, title, lambda m=mode: self.open_people(m))

        foot = tk.Frame(page, bg=C["bg"])
        foot.pack(side="bottom", fill="x", padx=16, pady=14)
        flat_button(foot, "Çıkış", self.destroy, C["danger"], pady=12).pack(fill="x")

    def _menu_card(self, parent, col, glyph, title, command):
        card = tk.Frame(parent, bg=C["panel"], cursor="hand2")
        card.grid(row=0, column=col, sticky="nsew", padx=6, pady=6)
        inner = tk.Frame(card, bg=C["panel"])
        inner.pack(padx=10, pady=26)
        cv = tk.Canvas(inner, width=84, height=84, bg=C["panel"], highlightthickness=0)
        cv.create_oval(3, 3, 81, 81, outline=C["navy"], width=2)
        cv.create_oval(10, 10, 74, 74, outline="#B9C2D6", width=1)
        cv.create_text(42, 42, text=glyph, fill=C["navy"], font=(FONT_SYM, 28))
        cv.pack()
        lbl = label(inner, title, 13, True, bg=C["panel"])
        lbl.pack(pady=(12, 0))
        for w in (card, inner, cv, lbl):
            w.bind("<Button-1>", lambda e: command())

    def open_transit_direct(self):
        self.kind, self.mode = "now", "Transit"
        self.person = self.natal = None
        self.transit_dt = self.now_local()
        self.show_chart()

    def open_people(self, mode):
        self.mode = mode
        self.show_people()

    def show_people(self):
        page = self._new_page()
        self._header(page, f"{self.mode} Harita", self.show_main_menu)
        label(page, "Haritasını açmak için bir kişi seç", 10, fg=C["muted"],
              anchor="w").pack(fill="x", padx=18, pady=(12, 0))

        foot = tk.Frame(page, bg=C["bg"])
        foot.pack(side="bottom", fill="x", padx=16, pady=14)
        flat_button(foot, "Kişi ekle", self.add_person_dialog, C["accent_dark"],
                    pady=12).pack(fill="x")

        wrap = tk.Frame(page, bg=C["bg"])
        wrap.pack(fill="both", expand=True)
        cv = tk.Canvas(wrap, bg=C["bg"], highlightthickness=0)
        sb = ttk.Scrollbar(wrap, orient="vertical", command=cv.yview)
        inner = tk.Frame(cv, bg=C["bg"])
        win = cv.create_window((0, 0), window=inner, anchor="nw")
        inner.bind("<Configure>", lambda e: cv.configure(scrollregion=cv.bbox("all")))
        cv.bind("<Configure>", lambda e: cv.itemconfigure(win, width=e.width))
        cv.configure(yscrollcommand=sb.set)
        cv.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.bind_all("<MouseWheel>", lambda e: cv.yview_scroll(-1 if e.delta > 0 else 1, "units"))

        for idx, p in enumerate(self.people):
            self._person_card(inner, idx, p)

    def _person_card(self, parent, idx, p):
        bg = C["panel"]
        card = tk.Frame(parent, bg=bg, cursor="hand2")
        card.pack(fill="x", padx=16, pady=(10, 0))

        initials = "".join(w[0] for w in p["name"].split()[:2]).upper() or "?"
        av = tk.Canvas(card, width=44, height=44, bg=bg, highlightthickness=0)
        av.create_oval(2, 2, 42, 42, fill=C["navy"], outline="")
        av.create_text(22, 22, text=initials, fill="white", font=(FONT_UI, 12, "bold"))
        av.pack(side="left", padx=12, pady=12)

        box = tk.Frame(card, bg=bg)
        box.pack(side="left", fill="x", expand=True)
        label(box, p["name"], 12, True, bg=bg, anchor="w").pack(fill="x")
        for txt in (f"{dot_date(p['date'])}  {p['time']}", p["city"]):
            label(box, txt, 10, bg=bg, fg=C["muted"], anchor="w").pack(fill="x")

        x = label(card, "✕", 11, sym=True, bg=bg, fg=C["muted"], cursor="hand2", padx=14)
        x.pack(side="right")
        x.bind("<Button-1>", lambda e: self.delete_person(idx))
        for w in (card, av, box, *box.winfo_children()):
            w.bind("<Button-1>", lambda e: self.open_chart(idx))

    def add_person_dialog(self):
        dlg = tk.Toplevel(self)
        dlg.title("Yeni kişi")
        dlg.configure(bg=C["bg"], padx=22, pady=20)
        dlg.transient(self)
        dlg.resizable(False, False)
        dlg.grab_set()

        def field(text, default=""):
            label(dlg, text, 9, fg=C["muted"], anchor="w").pack(fill="x")
            e = ttk.Entry(dlg, width=34)
            e.insert(0, default)
            e.pack(fill="x", pady=(2, 12))
            return e

        name_e = field("Ad soyad")
        date_e = field("Doğum tarihi (YYYY-AA-GG)", "1990-01-01")
        time_e = field("Doğum saati (SS:DD)", "12:00")
        label(dlg, "Doğum yeri", 9, fg=C["muted"], anchor="w").pack(fill="x")
        country_combo = ttk.Combobox(dlg, values=list(LOCATIONS), state="readonly", width=32)
        country_combo.set("Türkiye")
        country_combo.pack(fill="x", pady=(2, 8))
        combo = ttk.Combobox(dlg, state="readonly", width=32)
        combo.pack(fill="x", pady=(0, 18))

        def load_cities(*_):
            cs = sorted(LOCATIONS[country_combo.get()], key=self._norm)
            combo.configure(values=cs)
            combo.set(cs[0])

        country_combo.bind("<<ComboboxSelected>>", load_cities)
        load_cities()

        def save():
            name, date, time = name_e.get().strip(), date_e.get().strip(), time_e.get().strip()
            if not name:
                messagebox.showerror("Eksik bilgi", "Lütfen bir isim girin.", parent=dlg)
                return
            try:
                datetime.strptime(date, "%Y-%m-%d")
                datetime.strptime(time, "%H:%M")
            except ValueError:
                messagebox.showerror("Hatalı biçim",
                                     "Tarih YYYY-AA-GG, saat SS:DD biçiminde olmalı.", parent=dlg)
                return
            self.people.append({"name": name, "date": date, "time": time,
                                "city": combo.get(), "country": country_combo.get()})
            self.save_people()
            dlg.destroy()
            self.show_people()

        flat_button(dlg, "Kaydet", save, C["accent_dark"], pady=10).pack(fill="x")

    def delete_person(self, idx):
        if messagebox.askyesno("Kişiyi sil", f"{self.people[idx]['name']} silinsin mi?"):
            del self.people[idx]
            self.save_people()
            self.show_people()

    def open_chart(self, idx):
        self.kind, self.person = "person", self.people[idx]
        try:
            self.natal = calc_natal(self.person)
        except Exception as e:
            messagebox.showerror("Hesaplama hatası", f"Natal harita hesaplanamadı:\n{e}")
            return
        self.transit_dt = self.now_local()
        self.show_chart()

    def show_chart(self):
        page = self._new_page()
        back = self.show_main_menu if self.kind == "now" else self.show_people
        self.title_lbl = self._header(page, "", back)

        tabs = tk.Frame(page, bg=C["navy"])
        tabs.pack(fill="x")
        self.tab_widgets = {}
        for key, txt in (("chart", "Harita"), ("tables", "Tablolar"),
                         ("comments", "Yorumlar"), ("aspects", "Açılar")):
            f = tk.Frame(tabs, bg=C["navy"], cursor="hand2")
            f.pack(side="left", padx=(14, 0))
            lbl = label(f, txt, 12, True, bg=C["navy"], fg=C["navy_text"], padx=6, pady=8)
            lbl.pack()
            ul = tk.Frame(f, height=3, bg=C["navy"])
            ul.pack(fill="x")
            for w in (f, lbl, ul):
                w.bind("<Button-1>", lambda e, k=key: self.select_tab(k))
            self.tab_widgets[key] = (lbl, ul)

        self.build_bottom(page)
        body = tk.Frame(page, bg=C["bg"])
        body.pack(fill="both", expand=True)
        self.tab_frames = {k: tk.Frame(body, bg=C["bg"]) for k in self.tab_widgets}
        self.build_chart_tab()
        self.tbl = self._tree(self.tab_frames["tables"], (
            ("g", "Gezegen", 120, "w", False), ("n", "Natal", 128, "w", True),
            ("e", "Ev", 32, "center", False), ("t", "Transit", 128, "w", True),
            ("te", "Ev", 32, "center", False)))
        self.asp_tbl = self._tree(self.tab_frames["aspects"], (
            ("a", "", 130, "w", True), ("asp", "", 110, "w", False),
            ("b", "", 130, "w", True), ("orb", "", 60, "center", False)))
        for name, cfg in ASPECTS.items():
            self.asp_tbl.tag_configure(name, foreground=cfg["color"])

        self.build_comments_tab()

        self.select_tab("chart")
        self.set_mode(self.mode)

    def select_tab(self, key):
        for k, f in self.tab_frames.items():
            f.pack_forget()
            lbl, ul = self.tab_widgets[k]
            lbl.configure(fg="white" if k == key else C["navy_text"])
            ul.configure(bg=C["accent"] if k == key else C["navy"])
        self.tab_frames[key].pack(fill="both", expand=True)
        self.unbind_all("<MouseWheel>")
        if key == "comments" and hasattr(self, "comments_canvas"):
            self.bind_all(
                "<MouseWheel>",
                lambda e: self.comments_canvas.yview_scroll(-1 if e.delta > 0 else 1, "units"))

    def build_chart_tab(self):
        f = self.tab_frames["chart"]
        info = tk.Frame(f, bg=C["bg"])
        info.pack(fill="x", padx=16, pady=(12, 2))
        if self.kind == "now":
            label(info, "Transit", 13, True, anchor="w").pack(fill="x")
            self.info_now = label(info, "", 9, justify="left", anchor="nw")
            self.info_now.pack(fill="x")
        else:
            info.columnconfigure((0, 1), weight=1, uniform="i")
            n, p = self.natal, self.person
            label(info, p["name"], 13, True, anchor="w").grid(row=0, column=0, sticky="w")
            label(info, f"{dot_date(p['date'])} {p['time']} {n['gmt']}\n"
                        f"{p['city']}, {p['country']}\n"
                        f"Enlem {n['lat']:.2f}  Boylam {n['lon']:.2f}",
                  9, justify="left", anchor="nw").grid(row=1, column=0, sticky="nw")
            self.info_tr_title = label(info, "Transit", 13, True, fg=C["transit"], anchor="w")
            self.info_tr_title.grid(row=0, column=1, sticky="w")
            self.info_tr = label(info, "", 9, fg=C["transit"], justify="left", anchor="nw")
            self.info_tr.grid(row=1, column=1, sticky="nw")
        self.chart = ChartCanvas(f)
        self.chart.pack(fill="both", expand=True)

    def build_comments_tab(self):
        f = self.tab_frames["comments"]
        wrap = tk.Frame(f, bg=C["bg"])
        wrap.pack(fill="both", expand=True)
        cv = tk.Canvas(wrap, bg=C["bg"], highlightthickness=0)
        sb = ttk.Scrollbar(wrap, orient="vertical", command=cv.yview)
        inner = tk.Frame(cv, bg=C["bg"])
        win = cv.create_window((0, 0), window=inner, anchor="nw")

        inner.bind("<Configure>", lambda e: cv.configure(scrollregion=cv.bbox("all")))

        def on_cfg(e):
            cv.itemconfigure(win, width=e.width)
            for lbl in getattr(self, "comment_labels", []):
                try:
                    lbl.configure(wraplength=max(200, e.width - 40))
                except tk.TclError:
                    pass
        cv.bind("<Configure>", on_cfg)

        cv.configure(yscrollcommand=sb.set)
        cv.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.comments_inner = inner
        self.comments_canvas = cv
        self.comment_labels = []

    @staticmethod
    def _tree(parent, specs):
        t = ttk.Treeview(parent, columns=[s[0] for s in specs], show="headings",
                         selectmode="none")
        for col, txt, width, anchor, stretch in specs:
            t.heading(col, text=txt, anchor=anchor)
            t.column(col, width=width, anchor=anchor, stretch=stretch)
        sb = ttk.Scrollbar(parent, orient="vertical", command=t.yview)
        t.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        t.pack(fill="both", expand=True, padx=(8, 0), pady=8)
        return t

    def _wheel_shift(self, event, unit):
        self.shift(unit, 1 if event.delta > 0 else -1)
        return "break"

    def build_bottom(self, page):
        bar = tk.Frame(page, bg=C["panel"])
        bar.pack(side="bottom", fill="x")
        tk.Frame(bar, height=1, bg=C["line"]).pack(fill="x")
        row = tk.Frame(bar, bg=C["panel"])
        row.pack(fill="x", padx=14, pady=(10, 8))

        zoom_frame = tk.Frame(row, bg=C["panel"])
        zoom_frame.pack(side="left")

        def zoom_in():
            if getattr(self, "chart", None):
                self.chart.zoom_in()

        def zoom_out():
            if getattr(self, "chart", None):
                self.chart.zoom_out()

        RoundButton(zoom_frame, "+", zoom_in, size=34, bg=C["navy"]).pack(side="left", padx=(0, 6))
        RoundButton(zoom_frame, "-", zoom_out, size=34, bg=C["navy"]).pack(side="left")

        RoundButton(row, "⚙", self.open_settings, bg="#5B6B8C").pack(side="right")

        self.tr_controls = tk.Frame(row, bg=C["panel"])
        self.step_lbl = label(self.tr_controls, STEPS[self.step_idx][0], 10, True, bg=C["seg"],
                              padx=10, pady=7, cursor="hand2")
        self.step_lbl.pack(side="left", padx=(0, 8))
        self.step_lbl.bind("<Button-1>", lambda e: self.cycle_step())
        RoundButton(self.tr_controls, "↺", self.go_now, bg="#5B6B8C").pack(side="left")
        self.play_btn = RoundButton(self.tr_controls, "▶", self.toggle_play)
        self.play_btn.pack(side="left", padx=(8, 0))

        self.spin_row = tk.Frame(bar, bg=C["panel"])
        self.spin_vals = {}
        for i, unit in enumerate(("year", "month", "day", "hour", "minute")):
            cell = tk.Frame(self.spin_row, bg="white", highlightthickness=1,
                            highlightbackground=C["line"])
            cell.grid(row=0, column=i, sticky="nsew", padx=2)
            self.spin_row.columnconfigure(i, weight=1, uniform="sp")
            cell.columnconfigure(0, weight=1)
            val = label(cell, "", 15, True, bg="white")
            val.grid(row=0, column=0, rowspan=2, sticky="nsew", padx=(4, 0), pady=6)
            arrows = []
            for r, (txt, d, anchor) in enumerate((("▲", 1, "s"), ("▼", -1, "n"))):
                a = label(cell, txt, 8, sym=True, bg="white", fg=C["muted"], cursor="hand2")
                a.grid(row=r, column=1, sticky=anchor, padx=5)
                a.bind("<Button-1>", lambda e, u=unit, d=d: self.shift(u, d))
                arrows.append(a)
            for w in (cell, val, *arrows):
                w.bind("<MouseWheel>", lambda e, u=unit: self._wheel_shift(e, u))
            self.spin_vals[unit] = val

    def set_mode(self, mode):
        self.mode = mode
        self.title_lbl.configure(text="Şu An" if self.kind == "now" else f"{mode} Harita")
        if mode == "Transit":
            self.tr_controls.pack(side="right", padx=(0, 8))
            self.spin_row.pack(fill="x", padx=12, pady=(0, 12))
        else:
            self.stop_play()
            self.tr_controls.pack_forget()
            self.spin_row.pack_forget()
        self.refresh()

    @staticmethod
    def _add_months(dt, n):
        y, m = divmod(dt.year * 12 + dt.month - 1 + n, 12)
        m += 1
        return dt.replace(year=y, month=m, day=min(dt.day, calendar.monthrange(y, m)[1]))

    def shift(self, unit, delta):
        dt = self.transit_dt
        try:
            if unit in ("year", "month"):
                dt = self._add_months(dt, delta * (12 if unit == "year" else 1))
            else:
                dt += timedelta(**{unit + "s": delta})
        except (ValueError, OverflowError):
            return
        if not 1900 <= dt.year <= 2100:
            self.stop_play()
            return
        self.transit_dt = dt
        self.refresh()

    def go_now(self):
        self.transit_dt = self.now_local()
        self.refresh()

    def cycle_step(self):
        self.step_idx = (self.step_idx + 1) % len(STEPS)
        self.step_lbl.configure(text=STEPS[self.step_idx][0])

    def toggle_play(self):
        self.playing = not self.playing
        self.play_btn.set_text("⏸" if self.playing else "▶")
        if self.playing:
            self._tick()

    def _tick(self):
        if self.playing:
            self.shift(*STEPS[self.step_idx][1])
            if self.playing:
                self._job = self.after(350, self._tick)

    def stop_play(self):
        self.playing = False
        if self._job is not None:
            try:
                self.after_cancel(self._job)
            except Exception:
                pass
            self._job = None
        btn = getattr(self, "play_btn", None)
        if btn is not None:
            try:
                btn.set_text("▶")
            except tk.TclError:
                pass

    def open_settings(self):
        dlg = tk.Toplevel(self)
        dlg.title("Harita ayarları")
        dlg.configure(bg=C["bg"], padx=22, pady=18)
        dlg.transient(self)
        dlg.resizable(False, False)
        dlg._vars = []

        if self.mode == "Transit":
            label(dlg, "Şehir Arayın:", 12, True, anchor="w").pack(fill="x", pady=(0, 6))
            q_var = tk.StringVar()
            dlg._vars.append(q_var)
            ttk.Entry(dlg, textvariable=q_var, width=34).pack(fill="x")
            cbox = ttk.Combobox(dlg, values=["Tüm ülkeler"] + list(LOCATIONS),
                                state="readonly", width=32)
            cbox.set(self.tloc[0])
            cbox.pack(fill="x", pady=6)
            lf = tk.Frame(dlg, bg=C["bg"])
            lf.pack(fill="x")
            lb = tk.Listbox(lf, height=7, activestyle="none", exportselection=False,
                            font=(FONT_UI, 10), relief="flat", highlightthickness=1,
                            highlightbackground=C["line"], selectbackground=C["accent_dark"])
            lsb = ttk.Scrollbar(lf, orient="vertical", command=lb.yview)
            lb.configure(yscrollcommand=lsb.set)
            lb.pack(side="left", fill="x", expand=True)
            lsb.pack(side="right", fill="y")
            cur = label(dlg, "", 10, True, fg=C["transit"], anchor="w")
            cur.pack(fill="x", pady=(6, 0))
            items = []

            def show_current():
                cur.configure(text=f"Seçili: {self.tloc[1]}, {self.tloc[0]}")

            def fill(*_):
                lb.delete(0, "end")
                items.clear()
                q, want = self._norm(q_var.get().strip()), cbox.get()
                for country, cities in LOCATIONS.items():
                    if want not in ("Tüm ülkeler", country):
                        continue
                    for city in sorted(cities, key=self._norm):
                        if q in self._norm(city):
                            items.append((country, city))
                            lb.insert("end", f"{city}  ({country})" if want == "Tüm ülkeler" else city)
                if self.tloc in items:
                    i = items.index(self.tloc)
                    lb.selection_set(i)
                    lb.see(i)

            def pick(_e=None):
                sel = lb.curselection()
                if sel:
                    self.tloc = items[sel[0]]
                    show_current()
                    self.refresh()

            q_var.trace_add("write", fill)
            cbox.bind("<<ComboboxSelected>>", fill)
            lb.bind("<<ListboxSelect>>", pick)
            show_current()
            fill()
            tk.Frame(dlg, height=1, bg=C["line"]).pack(fill="x", pady=14)

        label(dlg, "Gösterilecek açılar", 12, True, anchor="w").pack(fill="x", pady=(0, 10))
        for name, cfg in ASPECTS.items():
            var = tk.BooleanVar(value=self.aspect_on[name])
            dlg._vars.append(var)

            def toggle(n=name, v=var):
                self.aspect_on[n] = v.get()
                self.refresh()

            row = tk.Frame(dlg, bg=C["bg"])
            row.pack(fill="x", pady=2)
            tk.Frame(row, width=12, height=12, bg=cfg["color"]).pack(side="left", padx=(0, 8))
            ttk.Checkbutton(row, text=f"{name} ({cfg['angle']}°)", variable=var,
                            command=toggle).pack(side="left")
        if self.kind == "person" and self.mode == "Transit":
            ttk.Checkbutton(dlg, text="Transit modunda natal açılarını da göster",
                            variable=self.natal_in_transit,
                            command=self.refresh).pack(anchor="w", pady=(14, 0))
        flat_button(dlg, "Tamam", dlg.destroy, C["accent_dark"], pady=9).pack(fill="x", pady=(18, 0))

    def refresh(self):
        if getattr(self, "chart", None) is None or (self.kind == "person" and self.natal is None):
            return
        transit, extra, legend = None, [], "Natal"
        try:
            lat, lon, _, place = self.tloc_info()
            if self.kind == "now":
                n = self.natal = self.sky_at(self.transit_dt)
                gmt, legend = n["gmt"], None
            else:
                n = self.natal
            aspects = self.self_aspects(n)
            if self.kind == "person" and self.mode == "Transit":
                tsky = self.sky_at(self.transit_dt)
                transit, gmt = tsky["planets"], tsky["gmt"]
                if self.natal_in_transit.get():
                    extra = aspects
                aspects = find_aspects(transit, n["planets"], self.aspect_on)
        except Exception as e:
            self.stop_play()
            messagebox.showerror("Hesaplama hatası", f"Bir hata oluştu:\n{e}")
            return

        stamp = f"{self.transit_dt.strftime('%d.%m.%Y %H:%M')} {gmt}" if (
            self.kind == "now" or transit is not None) else ""
        coords = f"{stamp}\n{place}\nEnlem {lat:.2f}  Boylam {lon:.2f}"
        if self.kind == "now":
            self.info_now.configure(text=f"{coords}\nGeosentrik, Tropikal\nPlasidus")
        else:
            self.info_tr_title.configure(text="Transit" if transit else "")
            self.info_tr.configure(text=coords if transit else "")

        if stamp:
            for unit, fmt in (("year", "%Y"), ("day", "%d"), ("hour", "%H"), ("minute", "%M")):
                self.spin_vals[unit].configure(text=self.transit_dt.strftime(fmt))
            self.spin_vals["month"].configure(text=MONTHS_SHORT[self.transit_dt.month - 1])

        self.fill_tables(transit)
        self.fill_aspects(aspects, transit is not None)
        self.chart.set_data(self.chart_data(n, aspects, transit, extra, legend))
        self.fill_comments()

    def fill_tables(self, transit):
        n, t = self.natal, self.tbl
        t.delete(*t.get_children())
        t.heading("n", text="Konum" if self.kind == "now" else "Natal", anchor="w")
        t.configure(displaycolumns=("g", "n", "e", "t", "te") if transit else ("g", "n", "e"))
        t.insert("", "end", values=("AC  Yükselen", pos_text(n["asc"]), 1, "", ""))
        t.insert("", "end", values=("MC  Tepe", pos_text(n["mc"]), 10, "", ""))
        for i, p in enumerate(n["planets"]):
            tp = transit[i] if transit else None
            t.insert("", "end", values=(
                f"{p['sym']} {p['name']}", pos_text(p["lon"], p["retro"]),
                house_of(p["lon"], n["cusps"]),
                pos_text(tp["lon"], tp["retro"]) if tp else "",
                house_of(tp["lon"], n["cusps"]) if tp else ""))

    def fill_aspects(self, aspects, is_transit):
        t = self.asp_tbl
        t.delete(*t.get_children())
        first, second = ("Transit", "Natal") if is_transit else ("Gezegen", "Gezegen")
        for col, txt, anchor in (("a", first, "w"), ("asp", "Açı", "w"),
                                 ("b", second, "w"), ("orb", "Orb", "center")):
            t.heading(col, text=txt, anchor=anchor)
        if not aspects:
            t.insert("", "end", values=("Seçili açı bulunamadı", "", "", ""))
        for a in sorted(aspects, key=lambda x: x["orb"]):
            t.insert("", "end", tags=(a["name"],), values=(
                f"{a['a']['sym']} {a['a']['name']}", a["name"],
                f"{a['b']['sym']} {a['b']['name']}", f"{a['orb']:.1f}°"))

    def fill_comments(self):
        if not hasattr(self, "comments_inner"):
            return
        inner = self.comments_inner
        for w in inner.winfo_children():
            w.destroy()
        self.comment_labels = []
        n = self.natal
        if not n:
            return

        sections = [("Yükselen", "yukselen", n["asc"])]
        planet_map = {p["name"]: p for p in n["planets"]}
        for cat_key, pname in (("gunes", "Güneş"), ("ay", "Ay"),
                               ("merkur", "Merkür"), ("venus", "Venüs"),
                               ("mars", "Mars"), ("jupiter", "Jüpiter"),
                               ("saturn", "Satürn"), ("uranus", "Uranüs"),
                               ("neptune", "Neptün"), ("pluto", "Plüton")):
            if pname in planet_map:
                sections.append((pname, cat_key, planet_map[pname]["lon"]))

        width = max(280, self.comments_canvas.winfo_width() - 40)

        for title, cat_key, lon in sections:
            idx = dms(lon)[0]
            sign_name, sign_sym = ZODIAC_NAMES[idx], ZODIAC_SIGNS[idx]
            key = SIGN_KEYS[idx]

            block = tk.Frame(inner, bg=C["bg"])
            block.pack(fill="x", padx=18, pady=(14, 0))

            hdr = tk.Frame(block, bg=C["bg"])
            hdr.pack(fill="x")
            label(hdr, title, 11, True, fg=C["muted"], anchor="w").pack(fill="x")
            label(hdr, f"{sign_sym} {sign_name}", 14, True, anchor="w").pack(fill="x")
            tk.Frame(block, height=1, bg=C["line"]).pack(fill="x", pady=(6, 6))

            text = self.comments.get(cat_key, {}).get(key, "")
            if not text:
                text = "Bu konum için yorum bulunamadı."
            lbl = label(block, text, 10, justify="left", anchor="w",
                        wraplength=width)
            lbl.pack(fill="x")
            self.comment_labels.append(lbl)

if __name__ == "__main__":
    App().mainloop()
