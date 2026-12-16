import calendar, json, math, os, re, subprocess, sys, threading, time
from collections import deque
from datetime import datetime, timedelta
from functools import lru_cache
import pytz, libephemeris as swe
from kivy.config import Config
from kivy.utils import platform
from kivy.core.clipboard import Clipboard

MOBILE = platform in ("android", "ios")
if not MOBILE:
    for k, v in (("width","480"),("height","700"),("minimum_width","400"),
                 ("minimum_height","640"),("position","custom"),("left","40"),("top","40")):
        Config.set("graphics", k, v)
    Config.set("input", "mouse", "mouse,disable_multitouch")
Config.set("kivy", "exit_on_escape", "0")

from kivy.animation import Animation
from kivy.app import App
from kivy.clock import Clock
from kivy.core.text import Label as CoreLabel, LabelBase
from kivy.core.window import Window
from kivy.graphics import (Color, Ellipse, Line, PopMatrix, PushMatrix, Rectangle, Rotate,
                           RoundedRectangle, Translate, Triangle)
from kivy.metrics import dp, sp
from kivy.properties import BooleanProperty, NumericProperty, ObjectProperty
from kivy.uix.anchorlayout import AnchorLayout
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.recycleboxlayout import RecycleBoxLayout
from kivy.uix.recycleview import RecycleView
from kivy.uix.scrollview import ScrollView
from kivy.uix.spinner import Spinner, SpinnerOption
from kivy.uix.stencilview import StencilView
from kivy.uix.textinput import TextInput
from kivy.uix.widget import Widget
from kivy.utils import escape_markup, get_color_from_hex

ZODIAC_SIGNS = ["♈","♉","♊","♋","♌","♍","♎","♏","♐","♑","♒","♓"]
ZODIAC_NAMES = ["Koç","Boğa","İkizler","Yengeç","Aslan","Başak","Terazi","Akrep","Yay","Oğlak","Kova","Balık"]
SIGN_KEYS = ["koc","boga","ikizler","yengec","aslan","basak","terazi","akrep","yay","oglak","kova","balik"]
MONTHS_SHORT = ["Oca","Şub","Mar","Nis","May","Haz","Tem","Ağu","Eyl","Eki","Kas","Ara"]
PLANETS = [(swe.SUN,"☉","Güneş"),(swe.MOON,"☽","Ay"),(swe.MERCURY,"☿","Merkür"),
           (swe.VENUS,"♀","Venüs"),(swe.MARS,"♂","Mars"),(swe.JUPITER,"♃","Jüpiter"),
           (swe.SATURN,"♄","Satürn"),(swe.URANUS,"♅","Uranüs"),(swe.NEPTUNE,"♆","Neptün"),
           (swe.PLUTO,"♇","Plüton"),(swe.TRUE_NODE,"☊","Kuzey Düğüm")]
NODE_NAMES = ("Kuzey Düğüm","Güney Düğüm")
SPEED_FLAG = getattr(swe, "FLG_SPEED", getattr(swe, "SEFLG_SPEED", 0))
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
FONT_DIR = os.path.join(BASE_DIR, "fonts")
LOCATIONS_FILE = os.path.join(BASE_DIR, "konumlar.json")
COMMENTS_FILE = os.path.join(BASE_DIR, "yorumlar.json")
DEFAULT_TRANSIT_LOC = ("Türkiye","Antalya")
AI_MODEL_ID = "bartowski/google_gemma-4-26B-A4B-it-GGUF"
AI_MODEL_FILE = "google_gemma-4-26B-A4B-it-Q8_0.gguf"
AI_MODEL_DIR = os.path.join(BASE_DIR, "models")
AI_GGUF = os.path.join(AI_MODEL_DIR, "gemma4-26b-a4b-q8.gguf")  # yapay-zeka-calistir.py bu adı bekler
AI_GGUF_MIN = 25 * 1000**3          # tamamlanmış dosya yaklaşık 27 GB
AI_GGUF_TAHMIN = 26_860_000_000     # Hugging Face boyutu alınamazsa kullanılır
AI_INSTALL_SCRIPT = os.path.join(BASE_DIR, "yapay-zeka-indir.py")
AI_RUN_SCRIPT = os.path.join(BASE_DIR, "yapay-zeka-calistir.py")

class AIServis:
    def __init__(self): self.proc = None; self.lock = threading.Lock()
    def _baslat(self):
        env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
        log = open(os.path.join(BASE_DIR, "ai_servis.log"), "a", encoding="utf-8")
        self.proc = subprocess.Popen([sys.executable, AI_RUN_SCRIPT, "--servis"], cwd=BASE_DIR, env=env,
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log,
                                     text=True, encoding="utf-8", bufsize=1)
        while True:
            satir = self.proc.stdout.readline()
            if not satir: raise RuntimeError("Yapay zeka servisi başlatılamadı (ai_servis.log dosyasına bakın).")
            if satir.startswith("@@HAZIR@@"): return
    def sor(self, istek):
        with self.lock:
            if self.proc is None or self.proc.poll() is not None: self._baslat()
            self.proc.stdin.write(json.dumps(istek, ensure_ascii=False) + "\n")
            self.proc.stdin.flush()
            while True:
                satir = self.proc.stdout.readline()
                if not satir: self.proc = None; raise RuntimeError("Yapay zeka servisi kapandı.")
                if satir.startswith("@@YANIT@@"): return json.loads(satir[9:])["cikti"]
AI_SERVIS = AIServis()

ASPECTS = {
    "Kavuşum":   {"angle": 0,  "orb": 8, "color": "#2E86C1", "width": 1},
    "Karşıt":    {"angle": 180,"orb": 8, "color": "#E03A3E", "width": 1},
    "Üçgen":     {"angle": 120,"orb": 6, "color": "#2FA35B", "width": 1},
    "Kare":      {"angle": 90, "orb": 5, "color": "#E03A3E", "width": 1},
    "Altmışlık": {"angle": 60, "orb": 4, "color": "#2FA35B", "width": 1},
    "Yüzellilik":{"angle": 150,"orb": 3, "color": "#2E86C1", "width": 1},
}
STEPS = [("+1 saat",("hour",1)),("+1 gün",("day",1)),("+1 hafta",("day",7)),("+1 ay",("month",1))]
C = {"navy":"#0E1B3D","navy_dark":"#070F26","navy_text":"#9FB0D3","accent":"#35A7FF",
     "accent_dark":"#1769C9","axis":"#1E88E5","bg":"#FFFFFF","panel":"#F1F3F7",
     "line":"#D8DCE5","seg":"#E1E5EE","text":"#111827","muted":"#6B7280",
     "natal":"#111827","transit":"#C026D3","ring_zodiac":"#EEF1F7","ring_transit":"#FCF3FE",
     "ring_natal":"#FFFFFF","ring_house":"#F6F7FA","house_line":"#CBD1DC",
     "danger":"#E03A3E","selected":"#E8F1FD","green":"#1F9D55","green_dark":"#157A42"}
ELEMENT_COLORS = ["#E5484D","#2F9E62","#E8920C","#2B7FE0"]


def load_json(path, kind):
    try:
        with open(path, "r", encoding="utf-8") as f: data = json.load(f)
        return data if isinstance(data, kind) else kind()
    except Exception: return kind()


LOCATIONS = load_json(LOCATIONS_FILE, dict)
COMMENTS = load_json(COMMENTS_FILE, dict)


def ai_dl_dir():
    return os.path.join(AI_MODEL_DIR, ".cache", "huggingface", "download")


def ai_downloaded_bytes():
    """İndirilen bayt: bitmiş GGUF + yarım (.incomplete) dosyalar. Diskte gerçekten yazılan alanı sayar."""
    paths = [AI_GGUF, os.path.join(AI_MODEL_DIR, AI_MODEL_FILE)]
    d = ai_dl_dir()
    try:
        if os.path.isdir(d):
            paths += [os.path.join(d, n) for n in os.listdir(d) if n.endswith(".incomplete")]
    except OSError:
        pass
    total = 0
    for p in paths:
        try:
            st = os.stat(p)
            total += min(st.st_size, getattr(st, "st_blocks", st.st_size // 512) * 512)
        except OSError:
            pass
    return total


def ai_model_installed():
    """Model gerçekten tam inmiş mi? (Yarım kalmış indirmeler 'kurulu' sayılmaz.)"""
    try:
        # Tam dosya ancak indirme bitince oluşur (.incomplete -> yeniden adlandırma), bu yüzden
        # boyut yeterliyse model tamamdır; eski/artık .incomplete dosyaları durumu etkilememeli.
        return os.path.isfile(AI_GGUF) and os.path.getsize(AI_GGUF) >= AI_GGUF_MIN
    except Exception:
        return False


def dir_size(path):
    total = 0
    for root, _, files in os.walk(path):
        for name in files:
            try: total += os.path.getsize(os.path.join(root, name))
            except OSError: pass
    return total


def fmt_bytes(n):
    n = float(max(n, 0))
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024


def fmt_eta(sec):
    sec = int(sec)
    if sec >= 3600: return f"{sec // 3600} sa {(sec % 3600) // 60} dk"
    if sec >= 60: return f"{sec // 60} dk {sec % 60} sn"
    return f"{sec} sn"


def find_file(paths):
    return next((p for p in paths if p and os.path.exists(p)), None)


def setup_fonts():
    regular = find_file([os.path.join(BASE_DIR,"DejaVuSans.ttf"), os.path.join(FONT_DIR,"DejaVuSans.ttf"),
                         "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/dejavu/DejaVuSans.ttf",
                         "/usr/share/fonts/TTF/DejaVuSans.ttf", "C:/Windows/Fonts/seguisym.ttf", "C:/Windows/Fonts/segoeui.ttf"])
    if not regular: return "Roboto"
    bold = find_file([os.path.join(BASE_DIR,"DejaVuSans-Bold.ttf"), os.path.join(FONT_DIR,"DejaVuSans-Bold.ttf"),
                      "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf",
                      "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf", "C:/Windows/Fonts/segoeuib.ttf"])
    LabelBase.register(name="UI", fn_regular=regular, fn_bold=bold or regular)
    return "UI"


FONT = setup_fonts()

# --- Emoji desteği: uygulama klasöründeki (veya fonts/ içindeki) Noto Emoji fontunu kullanır ---
EMOJI_FONT_FILES = ("NotoEmoji-Regular.ttf", "NotoEmoji-VariableFont_wght.ttf", "NotoEmoji[wght].ttf", "NotoEmoji.ttf")


def setup_emoji_font():
    path = find_file([os.path.join(d, n) for d in (BASE_DIR, FONT_DIR) for n in EMOJI_FONT_FILES])
    if not path: return None
    try:
        LabelBase.register(name="EMOJI", fn_regular=path, fn_bold=path)
        return "EMOJI"
    except Exception:
        return None


EMOJI_FONT = setup_emoji_font()
# Burç/gezegen sembolleri (♈-♓, ☉ ☽ ☿ ♀ ♂ ...) ve oklar DejaVu'da kalır; sadece gerçek emojiler emoji fontuna gider.
_EMOJI_RE = re.compile("[\U0001F000-\U0001FAFF\u231A\u231B\u23E9-\u23FA\u2600-\u2604\u260E\u2611\u2614\u2615\u2618\u261D\u2620"
                       "\u2622\u2623\u2626\u262A\u262E\u262F\u2638-\u263A\u2660\u2663\u2665\u2666\u2668\u267B\u267E\u267F"
                       "\u2692-\u2697\u2699\u269B\u269C\u26A0\u26A1\u26A7\u26AA\u26AB\u26B0\u26B1\u26BD\u26BE\u26C4\u26C5"
                       "\u26C8\u26CE\u26CF\u26D1\u26D3\u26D4\u26E9\u26EA\u26F0-\u26F5\u26F7-\u26FA\u26FD\u2702\u2705"
                       "\u2708-\u270D\u270F\u2712\u2714\u2716\u271D\u2721\u2728\u2733\u2734\u2744\u2747\u274C\u274E"
                       "\u2753-\u2755\u2757\u2763\u2764\u2795-\u2797\u27A1\u27B0\u27BF\u2934\u2935\u2B05-\u2B07\u2B1B\u2B1C"
                       "\u2B50\u2B55\u3030\u303D\u3297\u3299]+")
_EMOJI_JUNK = dict.fromkeys(map(ord, "\ufe0e\ufe0f\u200d\u20e3"))  # varyasyon seçici, ZWJ, keycap


# Noto Emoji tek renkli (siyah-beyaz) bir yazı tipidir ve Kivy renkli emoji yazı tiplerini çizemez.
# Bu yüzden her emojiyi anlamına uygun bir renge boyuyoruz; listede olmayanlar metin rengini alır.
EMOJI_RENKLERI = {
    "🌟": "#F5B301", "⭐": "#F5B301", "✨": "#F1C40F", "💫": "#F1C40F", "🌠": "#F1C40F",
    "🏠": "#C0733A", "🏡": "#C0733A", "💰": "#2E9E4F", "💼": "#8B5A2B", "❤": "#E0245E",
    "💕": "#E0245E", "💖": "#E0245E", "💔": "#D6336C", "🔮": "#8E44AD", "⚠": "#F39C12",
    "🌌": "#3F51B5", "💭": "#5DADE2", "🔥": "#E8590C", "🌙": "#7F8FA6", "☀": "#F59F00",
    "🌱": "#43A047", "🌿": "#43A047", "🌊": "#1E88E5", "💡": "#F9A825", "🎯": "#D32F2F",
    "🔑": "#B8860B", "📈": "#2E9E4F", "📉": "#D32F2F", "✅": "#2E9E4F", "❌": "#D32F2F",
    "🤝": "#795548", "👥": "#5C6BC0", "🧠": "#EC407A", "🪐": "#B07A3A", "🌍": "#2E7D32",
}


def emoji_markup(text):
    """Metindeki emoji gruplarını [font=EMOJI] ile sarar. (metin, markup_gerekli_mi) döndürür."""
    if not EMOJI_FONT or not text: return text, False
    clean = text.translate(_EMOJI_JUNK)
    if not _EMOJI_RE.search(clean): return text, False
    out, pos = [], 0
    for m in _EMOJI_RE.finditer(clean):
        out.append(escape_markup(clean[pos:m.start()]))
        parca = "".join(f"[color={EMOJI_RENKLERI[ch]}]{ch}[/color]" if ch in EMOJI_RENKLERI else ch
                        for ch in m.group())
        out.append(f"[font={EMOJI_FONT}]{parca}[/font]")
        pos = m.end()
    out.append(escape_markup(clean[pos:]))
    return "".join(out), True


@lru_cache(maxsize=None)
def rgba(h, a=1.0):
    c = get_color_from_hex(h); return (c[0], c[1], c[2], a)


def fs(size): return sp(size * 1.3)


def norm(t):
    t = t.replace("İ","i").replace("I","ı").lower()
    return t.translate(str.maketrans("çğıöşü","cgiosu"))


def to_jd(dt_naive, tz):
    aware = tz.localize(dt_naive); u = aware.astimezone(pytz.utc)
    return swe.julday(u.year, u.month, u.day, u.hour + u.minute/60 + u.second/3600), aware


def gmt_text(aware):
    s = aware.strftime("%z"); return f"GMT{s[:3]}.{s[3:]}"


def dms(lon):
    sign, rest = divmod(lon % 360, 30); deg = int(rest)
    return int(sign) % 12, deg, int((rest - deg) * 60)


def pos_text(lon, retro=False):
    s, d, m = dms(lon)
    return f"{d}°{m:02d}' {ZODIAC_NAMES[s]}" + (" ℞" if retro else "")


def sign_line(lon):
    s, d, m = dms(lon)
    return f"{ZODIAC_SIGNS[s]} {ZODIAC_NAMES[s]} {d:02d}° {m:02d}'", ELEMENT_COLORS[s % 4]


def dot_date(iso):
    try: return datetime.strptime(iso, "%Y-%m-%d").strftime("%d.%m.%Y")
    except ValueError: return iso


def is_retro(jd, pid, speed):
    if speed: return speed < 0
    try:
        a = swe.calc_ut(jd - 0.25, pid, 0)[0][0]; b = swe.calc_ut(jd + 0.25, pid, 0)[0][0]
        return ((b - a + 180) % 360 - 180) < 0
    except Exception: return False


def calc_planets(jd):
    out = []
    for pid, sym, name in PLANETS:
        res = None
        for flag in (SPEED_FLAG, 0):
            try:
                res, _ = swe.calc_ut(jd, pid, flag); break
            except Exception: continue
        if res is None: continue
        lon = res[0] % 360
        retro = pid != swe.TRUE_NODE and is_retro(jd, pid, res[3] if len(res) > 3 else 0)
        out.append({"lon": lon, "sym": sym, "name": name, "retro": retro})
        if pid == swe.TRUE_NODE:
            out.append({"lon": (lon + 180) % 360, "sym": "☋", "name": "Güney Düğüm", "retro": False})
    return out


def calc_sky(dt, lat, lon, tz):
    jd, aware = to_jd(dt, tz)
    cusps, ascmc = swe.houses(jd, lat, lon, ord("P"))
    return {"planets": calc_planets(jd), "cusps": list(cusps)[-12:],
            "asc": ascmc[0] % 360, "mc": ascmc[1] % 360, "gmt": gmt_text(aware),
            "lat": lat, "lon": lon}


def calc_natal(p):
    lat, lon, tz = LOCATIONS[p["country"]][p["city"]]
    dt = datetime.strptime(f"{p['date']} {p['time']}", "%Y-%m-%d %H:%M")
    return calc_sky(dt, lat, lon, pytz.timezone(tz))


def calc_progressed(person, target_dt):
    natal_dt = datetime.strptime(f"{person['date']} {person['time']}", "%Y-%m-%d %H:%M")
    age_days = (target_dt - natal_dt).total_seconds() / 86400.0
    age_years = age_days / 365.2422
    prog_dt = natal_dt + timedelta(days=age_years)
    lat, lon, tz = LOCATIONS[person["country"]][person["city"]]
    return calc_sky(prog_dt, lat, lon, pytz.timezone(tz))


def house_of(lon, cusps):
    for i in range(12):
        c1, c2 = cusps[i], cusps[(i + 1) % 12]
        if (c1 <= lon < c2) if c1 < c2 else (lon >= c1 or lon < c2): return i + 1
    return 1


def find_aspects(list_a, list_b, enabled, same=False):
    found = []
    for i, pa in enumerate(list_a):
        for j, pb in enumerate(list_b):
            if same and (j <= i or (pa["name"] in NODE_NAMES and pb["name"] in NODE_NAMES)): continue
            diff = abs(pa["lon"] - pb["lon"]); diff = min(diff, 360 - diff)
            for name, cfg in ASPECTS.items():
                orb = abs(diff - cfg["angle"])
                if enabled.get(name) and orb <= cfg["orb"]:
                    found.append({"a": pa, "b": pb, "name": name, "orb": orb,
                                  "color": cfg["color"], "width": cfg["width"]})
                    break
    return found


def spread(lons, min_gap):
    n = len(lons)
    if n < 2: return list(lons)
    order = sorted(range(n), key=lambda i: lons[i]); pos = [lons[i] for i in order]
    for _ in range(300):
        moved = False
        for k in range(n):
            j = (k + 1) % n; diff = (pos[j] - pos[k]) % 360
            if diff < min_gap:
                push = (min_gap - diff) / 2 + 0.01
                pos[k] -= push; pos[j] += push; moved = True
        if not moved: break
    res = [0.0] * n
    for k, i in enumerate(order): res[i] = pos[k] % 360
    return res


class Bg:
    _bd = None
    def init_bg(self, color, radius=0, border=None):
        with self.canvas.before:
            self._bg_color = Color(*(rgba(color) if color else (0, 0, 0, 0)))
            self._bg_rect = RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(radius)])
        if border:
            with self.canvas.after:
                Color(*rgba(border))
                self._bd = Line(rectangle=(self.x, self.y, self.width, self.height), width=1)
        self.bind(pos=self._sync_bg, size=self._sync_bg)
    def _sync_bg(self, *_):
        self._bg_rect.pos = self.pos; self._bg_rect.size = self.size
        if self._bd is not None: self._bd.rectangle = (self.x, self.y, self.width, self.height)
    def set_bg(self, color): self._bg_color.rgba = rgba(color)


class Panel(Bg, BoxLayout):
    def __init__(self, bg=None, radius=0, border=None, **kw):
        super().__init__(**kw); self.init_bg(bg, radius, border)


class VStack(Panel):
    def __init__(self, **kw):
        kw.setdefault("orientation", "vertical"); kw.setdefault("size_hint_y", None)
        super().__init__(**kw); self.bind(minimum_height=self.setter("height"))


class Txt(Label):
    def __init__(self, text="", fz=10, bold=False, color=None, halign="left", fit=False, pad=(0, 0), emoji=False, **kw):
        markup = False
        if emoji: text, markup = emoji_markup(text)
        super().__init__(text=text, font_name=FONT, font_size=fs(fz), bold=bold, markup=markup,
                         color=rgba(color or C["text"]), halign=halign, valign="middle", **kw)
        self.padx, self.pady = dp(pad[0]), dp(pad[1]); self.size_hint_y = None
        if fit:
            self.size_hint_x = None
            self.bind(texture_size=self._fit); self._fit()
        else:
            self.bind(width=self._wrap, texture_size=self._fit_h); self._wrap(); self._fit_h()
    def _wrap(self, *_): self.text_size = (max(1, self.width - 2 * self.padx), None)
    def _fit_h(self, *_): self.height = self.texture_size[1] + 2 * self.pady
    def _fit(self, *_):
        self.width = self.texture_size[0] + 2 * self.padx
        self.height = self.texture_size[1] + 2 * self.pady


class Cell(Label):
    def __init__(self, text="", fz=10, bold=False, color=None, halign="left", pad=0, shorten=True, **kw):
        super().__init__(text=text, font_name=FONT, font_size=fs(fz), bold=bold,
                         color=rgba(color or C["text"]), halign=halign, valign="middle",
                         shorten=shorten, shorten_from="right", **kw)
        self.pad = dp(pad); self.bind(size=self._ts)
    def _ts(self, *_): self.text_size = (max(1, self.width - 2 * self.pad), self.height)


class FlatButton(Bg, ButtonBehavior, Label):
    def __init__(self, text, command, bg, fg="#FFFFFF", fz=11, height=46, **kw):
        super().__init__(text=text, font_name=FONT, font_size=fs(fz), bold=True,
                         color=rgba(fg), size_hint_y=None, height=dp(height), **kw)
        self.command = command; self.init_bg(bg, 6); self.bind(state=self._pressed)
    def _pressed(self, *_): self._bg_color.a = 0.8 if self.state == "down" else 1.0
    def on_release(self): self.command()


class GlyphButton(ButtonBehavior, Label):
    def __init__(self, text, command, fz=11, color="#FFFFFF", **kw):
        super().__init__(text=text, font_name=FONT, font_size=fs(fz), color=rgba(color), **kw)
        self.command = command
    def on_release(self): self.command()


class Tap(ButtonBehavior, Panel):
    def __init__(self, command, **kw):
        super().__init__(**kw); self.command = command
    def on_release(self): self.command()


class RoundBtn(ButtonBehavior, Label):
    def __init__(self, text, command, size=42, bg=None, fg="#FFFFFF", fz=14, **kw):
        super().__init__(text=text, font_name=FONT, font_size=fs(fz), color=rgba(fg),
                         size_hint=(None, None), size=(dp(size), dp(size)), **kw)
        self.command = command
        with self.canvas.before:
            self._col = Color(*rgba(bg or C["navy"]))
            self._oval = Ellipse(pos=self.pos, size=self.size)
        self.bind(pos=self._sync, size=self._sync, state=self._pressed)
    def _sync(self, *_):
        self._oval.pos = (self.x + dp(2), self.y + dp(2))
        self._oval.size = (self.width - dp(4), self.height - dp(4))
    def _pressed(self, *_): self._col.a = 0.8 if self.state == "down" else 1.0
    def on_release(self): self.command()
    def set_text(self, text): self.text = text


class Mark(Label):
    active = BooleanProperty(False)
    def __init__(self, active=False, **kw):
        super().__init__(font_name=FONT, font_size=fs(12), bold=True, color=rgba("#FFFFFF"),
                         size_hint=(None, None), size=(dp(26), dp(26)), **kw)
        with self.canvas.before:
            self._fill = Color(*rgba(C["bg"]))
            self._rect = Rectangle(pos=self.pos, size=self.size)
            Color(*rgba("#7C8596"))
            self._edge = Line(rectangle=(self.x, self.y, self.width, self.height), width=1.2)
        self.bind(pos=self._sync, size=self._sync, active=self._show)
        self.active = active; self._show()
    def _sync(self, *_):
        self._rect.pos = self.pos; self._rect.size = self.size
        self._edge.rectangle = (self.x, self.y, self.width, self.height)
    def _show(self, *_):
        self.text = "✓" if self.active else ""
        self._fill.rgba = rgba(C["accent_dark"] if self.active else C["bg"])


class ToggleRow(ButtonBehavior, Panel):
    def __init__(self, text, active, on_change, chip=None, **kw):
        super().__init__(orientation="horizontal", size_hint_y=None, height=dp(44),
                         spacing=dp(10), padding=[dp(2), 0], **kw)
        self.on_change = on_change
        if chip:
            self.add_widget(Panel(bg=chip, size_hint=(None, None), size=(dp(14), dp(14)),
                                  pos_hint={"center_y": 0.5}))
        self.mark = Mark(active=active, pos_hint={"center_y": 0.5})
        self.add_widget(self.mark); self.add_widget(Cell(text, 10, shorten=False))
    def on_release(self):
        self.mark.active = not self.mark.active
        self.on_change(self.mark.active)


class TabButton(ButtonBehavior, Panel):
    def __init__(self, text, command, **kw):
        super().__init__(orientation="vertical", **kw)
        self.command = command
        self.lbl = Cell(text, 11, True, C["navy_text"], halign="center", shorten=False)
        self.ul = Panel(bg=C["navy"], size_hint_y=None, height=dp(3))
        self.add_widget(self.lbl); self.add_widget(self.ul)
    def on_release(self): self.command()
    def set_active(self, on):
        self.lbl.color = rgba("#FFFFFF" if on else C["navy_text"])
        self.ul.set_bg(C["accent"] if on else C["navy"])


class RingIcon(Widget):
    def __init__(self, glyph, **kw):
        super().__init__(size_hint=(None, None), size=(dp(84), dp(84)), **kw)
        with self.canvas.before:
            Color(*rgba(C["navy"]))
            self._outer = Line(circle=(0, 0, 1), width=dp(2))
            Color(*rgba("#B9C2D6"))
            self._inner = Line(circle=(0, 0, 1), width=1)
        self.lbl = Label(text=glyph, font_name=FONT, font_size=sp(36), color=rgba(C["navy"]))
        self.add_widget(self.lbl); self.bind(pos=self._sync, size=self._sync); self._sync()
    def _sync(self, *_):
        cx, cy = self.center
        self._outer.circle = (cx, cy, self.width / 2 - dp(3))
        self._inner.circle = (cx, cy, self.width / 2 - dp(10))
        self.lbl.pos = self.pos; self.lbl.size = self.size


class Avatar(Widget):
    def __init__(self, initials, **kw):
        super().__init__(size_hint=(None, None), size=(dp(44), dp(44)), **kw)
        with self.canvas.before:
            Color(*rgba(C["navy"]))
            self._oval = Ellipse(pos=self.pos, size=self.size)
        self.lbl = Label(text=initials, font_name=FONT, font_size=fs(12), bold=True, color=rgba("#FFFFFF"))
        self.add_widget(self.lbl); self.bind(pos=self._sync, size=self._sync); self._sync()
    def _sync(self, *_):
        self._oval.pos = self.pos; self._oval.size = self.size
        self.lbl.pos = self.pos; self.lbl.size = self.size


class MenuCard(ButtonBehavior, Panel):
    def __init__(self, glyph, title, command, **kw):
        super().__init__(bg=C["panel"], radius=8, orientation="vertical", size_hint_y=None,
                         height=dp(176), padding=[dp(10), dp(22), dp(10), dp(10)], spacing=dp(12), **kw)
        self.command = command
        holder = AnchorLayout(anchor_x="center", anchor_y="center")
        holder.add_widget(RingIcon(glyph)); self.add_widget(holder)
        self.add_widget(Cell(title, 13, True, halign="center", size_hint_y=None, height=dp(28)))
    def on_release(self): self.command()


class PersonCard(ButtonBehavior, Panel):
    def __init__(self, person, on_open, on_delete, **kw):
        super().__init__(bg=C["panel"], radius=8, orientation="horizontal", size_hint_y=None,
                         height=dp(80), padding=[dp(12), dp(10)], spacing=dp(12), **kw)
        self.on_open = on_open
        initials = "".join(w[0] for w in person["name"].split()[:2]).upper() or "?"
        self.add_widget(Avatar(initials, pos_hint={"center_y": 0.5}))
        box = Panel(orientation="vertical")
        box.add_widget(Cell(person["name"], 12, True))
        box.add_widget(Cell(f"{dot_date(person['date'])}  {person['time']}", 10, color=C["muted"]))
        box.add_widget(Cell(person["city"], 10, color=C["muted"]))
        self.add_widget(box)
        self.add_widget(GlyphButton("✕", on_delete, fz=12, color=C["muted"], size_hint_x=None, width=dp(44)))
    def on_release(self): self.on_open()


class SpinCell(Panel):
    def __init__(self, unit, on_shift, **kw):
        super().__init__(bg="#FFFFFF", border=C["line"], orientation="horizontal",
                         size_hint_y=None, height=dp(52), **kw)
        self.unit, self.on_shift = unit, on_shift
        self.val = Cell("", 15, True, halign="center", shorten=False)
        self.add_widget(self.val)
        arrows = Panel(orientation="vertical", size_hint_x=None, width=dp(28))
        for txt, d in (("▲", 1), ("▼", -1)):
            arrows.add_widget(GlyphButton(txt, lambda d=d: self.on_shift(self.unit, d), fz=8, color=C["muted"]))
        self.add_widget(arrows)
    def on_touch_down(self, touch):
        if self.collide_point(*touch.pos) and touch.is_mouse_scrolling:
            self.on_shift(self.unit, 1 if touch.button == "scrollup" else -1); return True
        return super().on_touch_down(touch)


class Opt(SpinnerOption):
    def __init__(self, **kw):
        super().__init__(**kw)
        self.font_name = FONT; self.font_size = fs(10)
        self.background_normal = ""; self.background_down = ""
        self.background_color = rgba(C["panel"]); self.color = rgba(C["text"])


def make_input(hint="", text=""):
    return TextInput(text=text, hint_text=hint, multiline=False, write_tab=False,
                     font_name=FONT, font_size=fs(11), size_hint_y=None, height=dp(46),
                     padding=[dp(12), dp(13), dp(12), dp(10)], background_normal="", background_active="",
                     background_color=rgba(C["panel"]), foreground_color=rgba(C["text"]),
                     cursor_color=rgba(C["accent_dark"]), hint_text_color=rgba(C["muted"]))


def make_spinner(text, values):
    return Spinner(text=text, values=values, font_name=FONT, font_size=fs(10), option_cls=Opt,
                   background_normal="", background_down="", background_color=rgba(C["panel"]),
                   color=rgba(C["text"]), size_hint_y=None, height=dp(46))


def hline(): return Panel(bg=C["line"], size_hint_y=None, height=dp(1))


def make_popup(title, content, size_hint=(0.92, 0.9), **kw):
    pop = Popup(title=title, content=content, size_hint=size_hint, title_font=FONT,
                title_size=fs(12), title_color=rgba(C["text"]), background="",
                background_color=rgba(C["bg"]), separator_color=rgba(C["accent"]), **kw)
    pop.open(); return pop


class DataTable(BoxLayout):
    def __init__(self, columns, **kw):
        super().__init__(orientation="vertical", padding=[dp(8), dp(8)], **kw)
        self.columns = columns; self.visible = None
        self.head = Panel(bg=C["panel"], size_hint_y=None, height=dp(38), padding=[dp(4), 0])
        self.add_widget(self.head)
        self.scroll = ScrollView(do_scroll_x=False, bar_width=dp(4), scroll_type=["bars", "content"])
        self.rows_box = VStack(bg=C["line"], spacing=dp(1))
        self.scroll.add_widget(self.rows_box); self.add_widget(self.scroll)
        self.head_cells = {}; self.row_widgets = []
    def _spec(self, key): return next(c for c in self.columns if c[0] == key)
    def _rebuild_head(self):
        self.head.clear_widgets(); self.head_cells = {}
        for key in self.visible:
            _, weight, halign = self._spec(key)
            cell = Cell("", 9, True, C["muted"], halign=halign, pad=4, size_hint_x=weight)
            self.head.add_widget(cell); self.head_cells[key] = cell
    def _add_row(self):
        row = Panel(bg="#FFFFFF", orientation="horizontal", size_hint_y=None, height=dp(38), padding=[dp(4), 0])
        cells = {}
        for key in self.visible:
            _, weight, halign = self._spec(key)
            cell = Cell("", 10, halign=halign, pad=4, size_hint_x=weight)
            row.add_widget(cell); cells[key] = cell
        self.rows_box.add_widget(row); self.row_widgets.append((row, cells))
    def update(self, headers, rows, visible, colors=None):
        if visible != self.visible:
            self.visible = list(visible); self._rebuild_head()
            self.rows_box.clear_widgets(); self.row_widgets = []
        for key, cell in self.head_cells.items(): cell.text = headers.get(key, "")
        while len(self.row_widgets) < len(rows): self._add_row()
        while len(self.row_widgets) > len(rows):
            row, _ = self.row_widgets.pop(); self.rows_box.remove_widget(row)
        for i, values in enumerate(rows):
            _, cells = self.row_widgets[i]
            color = rgba(colors[i] if colors and colors[i] else C["text"])
            for key, cell in cells.items():
                cell.text = values.get(key, ""); cell.color = color


class PickRow(ButtonBehavior, Label):
    idx = NumericProperty(0); owner = ObjectProperty(None, allownone=True); selected = BooleanProperty(False)
    def __init__(self, **kw):
        super().__init__(**kw)
        self.font_name = FONT; self.font_size = fs(10); self.halign = "left"; self.valign = "middle"
        self.color = rgba(C["text"])
        with self.canvas.before:
            self._col = Color(*rgba(C["bg"]))
            self._rect = Rectangle(pos=self.pos, size=self.size)
            Color(*rgba(C["line"]))
            self._edge = Rectangle(pos=self.pos, size=(self.width, 1))
        self.bind(pos=self._sync, size=self._sync, selected=self._sync)
    def _sync(self, *_):
        self.text_size = (max(1, self.width - dp(24)), self.height)
        self._rect.pos = self.pos; self._rect.size = self.size
        self._edge.pos = self.pos; self._edge.size = (self.width, 1)
        self._col.rgba = rgba(C["selected"] if self.selected else C["bg"])
    def on_release(self):
        if self.owner is not None: self.owner.choose(self.idx)


class LocationPicker(BoxLayout):
    def __init__(self, current, allow_all, on_pick, **kw):
        super().__init__(orientation="vertical", spacing=dp(8), padding=dp(10), **kw)
        self.on_pick = on_pick; self.allow_all = allow_all; self.current = current; self.items = []
        values = (["Tüm ülkeler"] if allow_all else []) + list(LOCATIONS)
        start = current[0] if current[0] in values else values[0]
        self.search = make_input(hint="Şehir ara"); self.country = make_spinner(start, values)
        self.add_widget(self.search); self.add_widget(self.country)
        self.rv = RecycleView(do_scroll_x=False, bar_width=dp(4), scroll_type=["bars", "content"])
        layout = RecycleBoxLayout(default_size=(None, dp(44)), default_size_hint=(1, None),
                                  size_hint_y=None, orientation="vertical")
        layout.bind(minimum_height=layout.setter("height"))
        self.rv.add_widget(layout); self.rv.viewclass = PickRow; self.add_widget(self.rv)
        self.selected_lbl = Txt("", 10, True, C["transit"]); self.add_widget(self.selected_lbl)
        self.search.bind(text=self.fill); self.country.bind(text=self.fill)
        self.show_current(); self.fill()
    def show_current(self): self.selected_lbl.text = f"Seçili: {self.current[1]}, {self.current[0]}"
    def fill(self, *_):
        q, want = norm(self.search.text.strip()), self.country.text
        self.items = []; data = []
        for country, cities in LOCATIONS.items():
            if want not in ("Tüm ülkeler", country): continue
            for city in sorted(cities, key=norm):
                if q in norm(city):
                    self.items.append((country, city))
                    text = f"{city}  ({country})" if want == "Tüm ülkeler" else city
                    data.append({"text": text, "idx": len(data), "owner": self,
                                 "selected": (country, city) == tuple(self.current)})
        self.rv.data = data
        if tuple(self.current) in self.items and len(data) > 1:
            i = self.items.index(tuple(self.current))
            self.rv.scroll_y = max(0.0, min(1.0, 1 - i / (len(data) - 1)))
        else: self.rv.scroll_y = 1.0
    def choose(self, idx):
        if 0 <= idx < len(self.items):
            self.current = self.items[idx]; self.show_current(); self.on_pick(*self.current)


class ChartCanvas(StencilView):
    TICK = 7; tex_cache = {}; ext_cache = {}; labels = {}
    def __init__(self, mini=False, bg=None, **kw):
        super().__init__(**kw)
        self.mini = mini; self.bg = bg or C["bg"]; self.data = None
        self.zoom_factor = 1.0; self.pan = [0.0, 0.0]; self.geo = (0.0, 0.0, 0.0); self.shift = None
        self.trigger = Clock.create_trigger(self.redraw, 0); self.bind(pos=self.trigger, size=self.trigger)
    def set_data(self, data): self.data = data; self.redraw()
    def zoom_in(self):
        if self.zoom_factor < 1.8: self.zoom_factor += 0.1; self.redraw()
    def zoom_out(self):
        if self.zoom_factor > 0.6: self.zoom_factor -= 0.1; self.redraw()
    def on_touch_down(self, touch):
        if self.mini or not self.collide_point(*touch.pos): return False
        if touch.is_mouse_scrolling:
            (self.zoom_in if touch.button == "scrollup" else self.zoom_out)(); return True
        touch.grab(self); return True
    def on_touch_move(self, touch):
        if touch.grab_current is self:
            self.pan[0] += touch.dx; self.pan[1] += touch.dy
            if self.shift is not None: self.shift.x, self.shift.y = self.pan
            return True
        return False
    def on_touch_up(self, touch):
        if touch.grab_current is self: touch.ungrab(self); return True
        return False
    @staticmethod
    def px(size): return max(5, int(round(size * 1.3 * dp(1))))
    def label_for(self, px, bold):
        key = (px, bold); lab = ChartCanvas.labels.get(key)
        if lab is None:
            lab = CoreLabel(font_name=FONT, font_size=px, bold=bold); ChartCanvas.labels[key] = lab
        return lab
    def texture(self, s, px, bold):
        key = (s, px, bold); tex = ChartCanvas.tex_cache.get(key)
        if tex is None:
            if len(ChartCanvas.tex_cache) > 900: ChartCanvas.tex_cache.clear()
            lab = CoreLabel(text=s, font_name=FONT, font_size=px, bold=bold)
            lab.refresh(); tex = lab.texture; ChartCanvas.tex_cache[key] = tex
        return tex
    def measure(self, s, px, bold):
        key = (s, px, bold); w = ChartCanvas.ext_cache.get(key)
        if w is None:
            try: w = self.label_for(px, bold).get_extents(s)[0]
            except Exception: w = 0
            if not w: w = self.texture(s, px, bold).width
            ChartCanvas.ext_cache[key] = w
        return w
    def ang(self, lon): return math.radians(180 + lon - self.geo[2])
    def pt(self, lon, r):
        a = self.ang(lon); return self.geo[0] + r * math.cos(a), self.geo[1] + r * math.sin(a)
    def ring(self, r, fill, outline, width=1):
        cx, cy, _ = self.geo
        Color(*rgba(fill)); Ellipse(pos=(cx - r, cy - r), size=(2 * r, 2 * r))
        Color(*rgba(outline)); Line(circle=(cx, cy, r), width=width * dp(1))
    def dot(self, lon, r, size, color):
        x, y = self.pt(lon, r); s = size * dp(1)
        Color(*rgba(color)); Ellipse(pos=(x - s, y - s), size=(2 * s, 2 * s))
    def line(self, lon1, r1, lon2, r2, color, width=1, dashed=False):
        (x1, y1), (x2, y2) = self.pt(lon1, r1), self.pt(lon2, r2)
        Color(*rgba(color))
        if dashed: Line(points=[x1, y1, x2, y2], width=width * dp(1), dash_length=3 * dp(1), dash_offset=3 * dp(1))
        else: Line(points=[x1, y1, x2, y2], width=width * dp(1))
    def arrow(self, lon, r1, r2, color, width):
        u = dp(1); (x1, y1), (x2, y2) = self.pt(lon, r1), self.pt(lon, r2)
        Color(*rgba(color)); Line(points=[x1, y1, x2, y2], width=width * u)
        a = math.atan2(y2 - y1, x2 - x1)
        bx, by = x2 - 11 * u * math.cos(a), y2 - 11 * u * math.sin(a)
        hx, hy = -math.sin(a) * 5 * u, math.cos(a) * 5 * u
        Triangle(points=[x2, y2, bx + hx, by + hy, bx - hx, by - hy])
    def text(self, s, x, y, color, px, bold=False, angle=0, anchor="c"):
        tex = self.texture(s, px, bold); tw, th = tex.size
        if anchor == "w": x += tw / 2
        Color(*rgba(color))
        if angle:
            PushMatrix(); Rotate(angle=angle, origin=(x, y))
            Rectangle(texture=tex, pos=(x - tw / 2, y - th / 2), size=(tw, th)); PopMatrix()
        else: Rectangle(texture=tex, pos=(round(x - tw / 2), round(y - th / 2)), size=(tw, th))
    def redraw(self, *_):
        canvas = self.canvas; canvas.clear(); self.shift = None
        d, mini, u = self.data, self.mini, dp(1); w, h = self.size
        with canvas:
            Color(*rgba(self.bg)); Rectangle(pos=self.pos, size=self.size)
        if not d or w < 100 * u or h < 100 * u: return
        R = (min(w, h) / 2 - (12 if mini else 24) * u) * self.zoom_factor
        self.geo = (self.x + w / 2, self.y + h / 2, d["asc"])
        transit = d["transit"]; zone = R * (0.12 if mini else 0.13); rz = R - zone
        if transit: rt, rn, ra = 0.63 * R, 0.42 * R, 0.33 * R
        else: rt, rn, ra = rz, 0.58 * R, 0.48 * R
        with canvas:
            PushMatrix()
            self.shift = Translate(0 if mini else self.pan[0], 0 if mini else self.pan[1])
            self.draw_body(d, mini, u, R, zone, rz, rt, rn, ra, transit)
            PopMatrix()
            if not mini: self.draw_legend(d, transit)
    def draw_body(self, d, mini, u, R, zone, rz, rt, rn, ra, transit):
        self.ring(R, C["ring_zodiac"], C["text"], 2)
        for r, fill, outline, on in ((rz, C["ring_natal"], "#7C8596", True),
                                     (rt, C["ring_transit"], "#9AA3B2", transit),
                                     (rn, C["ring_house"], "#9AA3B2", True),
                                     (ra, "#FFFFFF", "#7C8596", True)):
            if on: self.ring(r, fill, outline)
        tick = self.TICK * u - (3 * u if mini else 0); gap = zone - tick
        gpx = int(max(7 * u, gap * 0.65))
        for i in range(12):
            self.line(i * 30, rz, i * 30, R, "#7C8596")
            x, y = self.pt(i * 30 + 15, rz + tick + gap / 2)
            self.text(ZODIAC_SIGNS[i], x, y, ELEMENT_COLORS[i % 4], gpx, True)
        for deg in range(360):
            if deg % 30 == 0 or (mini and deg % 5): continue
            ln = tick if deg % 10 == 0 else (tick * 5 / 7 if deg % 5 == 0 else tick * 3 / 7)
            self.line(deg, rz, deg, rz + ln, "#6B7280" if deg % 5 == 0 else "#A3ABB9")
        cusps = d["cusps"]
        for i in range(12):
            self.line(cusps[i], ra, cusps[i], rz, C["house_line"])
            if not mini:
                mid = cusps[i] + ((cusps[(i + 1) % 12] - cusps[i]) % 360) / 2
                x, y = self.pt(mid, (rn + ra) / 2)
                self.text(str(i + 1), x, y, C["muted"], self.px(8), True)
        for a in d.get("extra_aspects", []):
            self.line(a["a"]["lon"], ra, a["b"]["lon"], ra, "#C3C9D4", 1, True)
        for a in d["aspects"]:
            self.line(a["a"]["lon"], ra, a["b"]["lon"], ra, a["color"], 1)
        self.planets(d["natal"], rt if transit else rn, rz, C["natal"], ra)
        if transit: self.planets(transit, rn, rt, C["transit"], ra)
        for lon, name in ((d["asc"], "AC"), (d["mc"], "MC")):
            self.arrow(lon, ra, rz, C["axis"], 2)
            if not mini:
                x, y = self.pt(lon, R + 13 * u); self.text(name, x, y, C["axis"], self.px(9), True)
    def draw_legend(self, d, transit):
        u = dp(1)
        legends = [(d.get("legend", "Natal"), C["natal"])]
        if transit: legends.append((d.get("second_legend", "Transit"), C["transit"]))
        for i, (text, col) in enumerate(legends):
            if text:
                y = self.top - (14 + i * 18) * u
                Color(*rgba(col)); Ellipse(pos=(self.x + 10 * u, y - 4 * u), size=(8 * u, 8 * u))
                self.text(text, self.x + 24 * u, y, col, self.px(9), True, anchor="w")
    def parts(self, p, size, with_min, color):
        s, deg, mi = dms(p["lon"])
        out = [(p["sym"], self.px(size + 3), True, color)]
        if p["retro"]: out.append(("℞", self.px(max(6, size - 1)), True, C["danger"]))
        out.append((f"{deg}°", self.px(size), True, color))
        out.append((ZODIAC_SIGNS[s], self.px(size + 1), False, ELEMENT_COLORS[s % 4]))
        if with_min: out.append((f"{mi:02d}'", self.px(max(6, size - 1)), False, C["muted"]))
        return out
    def total(self, parts, gap=3):
        return sum(self.measure(t, px, b) for t, px, b, _ in parts) + gap * dp(1) * (len(parts) - 1)
    def planets(self, items, r_in, r_out, color, ra):
        if not items: return
        u = dp(1); r_mid = (r_in + r_out) / 2
        if self.mini:
            for p, lon in zip(items, spread([p["lon"] for p in items], 9)):
                self.dot(p["lon"], ra, 2, color)
                x, y = self.pt(lon, r_mid); self.text(p["sym"], x, y, color, self.px(8), True)
            return
        thick = r_out - r_in; room = thick - 10 * u
        def fits(size, with_min):
            return max(self.total(self.parts(p, size, with_min, color)) for p in items) <= room
        size, with_min = next(((s, m) for m, sizes in ((True, (9, 8, 7)), (False, (9, 8, 7, 6)))
                               for s in sizes if fits(s, m)), (6, False))
        min_gap = math.degrees((size + 3) * 1.45 * u / r_mid)
        for p, lon in zip(items, spread([p["lon"] for p in items], min_gap)):
            self.dot(p["lon"], r_out, 2, color); self.dot(p["lon"], ra, 2.5, color)
            a = self.ang(lon); rot = math.degrees(a) + (0 if math.cos(a) >= 0 else 180)
            parts = self.parts(p, size, with_min, color)
            cur = r_out - (thick - self.total(parts)) / 2
            for text, px, bold, col in parts:
                wd = self.measure(text, px, bold)
                x, y = self.pt(lon, cur - wd / 2)
                self.text(text, x, y, col, px, bold, rot); cur -= wd + 3 * u


class SlideDrawer(FloatLayout):
    """Sağdan kayarak açılan menü. Kapalıyken dokunuşları geçirir, açıkken arkaya karartma koyar."""
    progress = NumericProperty(0)
    def __init__(self, width_dp=300, **kw):
        super().__init__(**kw)
        self.drawer_w = dp(width_dp); self.is_open = False
        with self.canvas.before:
            self._scrim_color = Color(0, 0, 0, 0)
            self._scrim = Rectangle(pos=self.pos, size=self.size)
        self.panel = Panel(bg=C["bg"], border=C["line"], orientation="vertical", size_hint=(None, None))
        self.add_widget(self.panel)
        self.bind(pos=self._sync, size=self._sync, progress=self._sync); self._sync()
    def _sync(self, *_):
        w = min(self.drawer_w, self.width * 0.86)
        self.panel.size = (w, self.height)
        self.panel.pos = (self.right - w * self.progress, self.y)
        self.panel.opacity = 1 if self.progress > 0.001 else 0
        self._scrim.pos = self.pos; self._scrim.size = self.size
        self._scrim_color.a = 0.45 * self.progress
    def _go(self, target, d):
        Animation.cancel_all(self, "progress")
        Animation(progress=target, d=d, t="out_cubic").start(self)
    def open(self): self.is_open = True; self._go(1, 0.25)
    def close(self, *_): self.is_open = False; self._go(0, 0.2)
    def on_touch_down(self, touch):
        if not self.is_open: return False
        if self.panel.collide_point(*touch.pos): super().on_touch_down(touch); return True
        if self.collide_point(*touch.pos): self.close()
        return True
    def on_touch_move(self, touch):
        if not self.is_open: return False
        super().on_touch_move(touch); return True
    def on_touch_up(self, touch):
        if not self.is_open: return False
        super().on_touch_up(touch); return True


class DijitalIkiz(Bg, BoxLayout):
    def __init__(self, data_dir, **kw):
        super().__init__(orientation="vertical", **kw); self.init_bg(C["bg"]); self.data_dir = data_dir
        try: os.makedirs(data_dir, exist_ok=True)
        except Exception: pass
        self.people_file = os.path.join(data_dir, "kisiler.json")
        self.chats_file = os.path.join(data_dir, "sohbetler.json")
        self.chats = [c for c in load_json(self.chats_file, list) if isinstance(c, dict)]
        self.ai_chat = None; self.ai_busy = False; self.hist_drawer = None
        self.tloc = DEFAULT_TRANSIT_LOC
        if self.tloc[0] not in LOCATIONS or self.tloc[1] not in LOCATIONS[self.tloc[0]]:
            country = next(iter(LOCATIONS)); self.tloc = (country, next(iter(LOCATIONS[country])))
        self.kind, self.mode = "person", "Transit"; self.people = self.load_people()
        self.comments = COMMENTS; self.page = self.person = self.person_b = self.natal = self.natal_b = self.state = None
        self.chart = None; self.back_action = None; self.job = None
        self.transit_dt = self.now_local(); self.step_idx = 1; self.playing = False
        self.aspect_on = {k: True for k in ASPECTS}; self.natal_in_transit = False
        self.current_tab = "chart"; self.dirty = set(); self.comment_sig = None
        self.show_main_menu()
    def tloc_info(self):
        country, city = self.tloc; lat, lon, tz = LOCATIONS[country][city]
        return lat, lon, pytz.timezone(tz), f"{city}, {country}"
    def now_local(self): return datetime.now(self.tloc_info()[2]).replace(tzinfo=None, second=0, microsecond=0)
    def sky_at(self, dt):
        lat, lon, tz, name = self.tloc_info()
        return {**calc_sky(dt, lat, lon, tz), "label": name}
    def self_aspects(self, n): return find_aspects(n["planets"], n["planets"], self.aspect_on, same=True)
    def chart_data(self, n, aspects, transit=None, extra=(), legend="Natal", second_legend="Transit"):
        return {"natal": n["planets"], "transit": transit, "cusps": n["cusps"],
                "asc": n["asc"], "mc": n["mc"], "aspects": aspects,
                "extra_aspects": list(extra), "legend": legend, "second_legend": second_legend}
    def load_people(self):
        return load_json(self.people_file, list)
    def save_people(self):
        try:
            with open(self.people_file, "w", encoding="utf-8") as f: json.dump(self.people, f, ensure_ascii=False, indent=2)
        except Exception: pass
    def alert(self, title, message):
        box = BoxLayout(orientation="vertical", spacing=dp(12), padding=dp(12))
        box.add_widget(Txt(message, 10))
        pop = make_popup(title, box, size_hint=(0.88, None), height=dp(240))
        box.add_widget(Widget()); box.add_widget(FlatButton("Tamam", pop.dismiss, C["accent_dark"]))
    def confirm(self, title, message, on_yes):
        box = BoxLayout(orientation="vertical", spacing=dp(12), padding=dp(12))
        box.add_widget(Txt(message, 11)); box.add_widget(Widget())
        row = BoxLayout(orientation="horizontal", spacing=dp(10), size_hint_y=None, height=dp(46))
        pop = make_popup(title, box, size_hint=(0.88, None), height=dp(220))
        def yes(): pop.dismiss(); on_yes()
        row.add_widget(FlatButton("Vazgeç", pop.dismiss, C["muted"]))
        row.add_widget(FlatButton("Sil", yes, C["danger"]))
        box.add_widget(row)
    def _new_page(self):
        self.stop_play(); self.clear_widgets()
        self.chart = None; self.state = None; self.back_action = None
        self.page = BoxLayout(orientation="vertical"); self.add_widget(self.page); return self.page
    def _header(self, page, title, back):
        head = Panel(bg=C["navy_dark"], size_hint_y=None, height=dp(56))
        head.add_widget(GlyphButton("←", back, fz=20, size_hint_x=None, width=dp(56)))
        lbl = Cell(title, 16, True, "#FFFFFF"); head.add_widget(lbl); page.add_widget(head)
        self.back_action = back; return lbl
    def exit_app(self):
        self.stop_play()
        def _stop(dt):
            try:
                app = App.get_running_app()
                if app is not None: app.stop()
            except Exception: pass
            try: Window.close()
            except Exception: pass
        Clock.schedule_once(_stop, 0)
    def show_main_menu(self):
        page = self._new_page()
        head = VStack(bg=C["navy"])
        title_bar = Panel(bg=C["navy_dark"], size_hint_y=None, height=dp(56), padding=[dp(20), 0])
        title_bar.add_widget(Cell("Dijital İkiz", 20, True, "#FFFFFF")); head.add_widget(title_bar)
        now = self.now_local()
        try:
            n = self.sky_at(now); sky = self.chart_data(n, self.self_aspects(n), legend=None)
        except Exception: sky = None
        body = Tap(self.open_transit_direct, bg=C["navy"], orientation="horizontal",
                   size_hint_y=None, height=dp(190), padding=[dp(20), dp(8), dp(14), dp(14)], spacing=dp(8))
        left = Panel(orientation="vertical"); nav = dict(color=C["navy_text"])
        left.add_widget(Cell(self.tloc_info()[3], 12, **nav, size_hint_y=None, height=dp(26)))
        left.add_widget(Cell(now.strftime("%d.%m.%Y %H:%M"), 12, **nav, size_hint_y=None, height=dp(26)))
        left.add_widget(Txt("Geosentrik - Tropikal\nPlasidus", 10, **nav))
        if sky:
            for name, lon in (("Güneş", sky["natal"][0]["lon"]), ("Ay", sky["natal"][1]["lon"]), ("Yükselen", sky["asc"])):
                left.add_widget(Cell(f"{name}:  {sign_line(lon)[0]}", 11, color="#FFFFFF", shorten=False, size_hint_y=None, height=dp(26)))
        left.add_widget(Widget()); body.add_widget(left)
        if sky:
            mini = ChartCanvas(mini=True, bg=C["navy"], size_hint=(None, None), size=(dp(155), dp(155)), pos_hint={"center_y": 0.5})
            body.add_widget(mini); mini.set_data(sky)
        head.add_widget(body); page.add_widget(head)
        row1 = Panel(orientation="horizontal", size_hint_y=None, height=dp(186),
                     padding=[dp(12), dp(6), dp(12), dp(4)], spacing=dp(10))
        row1.add_widget(MenuCard("☉", "Natal Harita", lambda: self.open_people("Natal")))
        row1.add_widget(MenuCard("♁", "Transit Harita", lambda: self.open_people("Transit")))
        page.add_widget(row1)
        row2 = Panel(orientation="horizontal", size_hint_y=None, height=dp(186),
                     padding=[dp(12), dp(6), dp(12), dp(4)], spacing=dp(10))
        row2.add_widget(MenuCard("☍", "Sinastri Harita", self.show_synastry_select))
        row2.add_widget(MenuCard("↗", "Progress Harita", self.show_progress_select))
        page.add_widget(row2)
        page.add_widget(Widget())
        foot = Panel(orientation="vertical", size_hint_y=None, height=dp(70), padding=[dp(16), dp(12)])
        foot.add_widget(FlatButton("Çıkış", self.exit_app, C["danger"])); page.add_widget(foot)
    def open_transit_direct(self):
        self.kind, self.mode = "now", "Transit"; self.person = self.natal = None
        self.person_b = self.natal_b = None
        self.transit_dt = self.now_local(); self.show_chart()
    def open_people(self, mode): self.mode = mode; self.show_people()
    def show_people(self):
        page = self._new_page(); self._header(page, f"{self.mode} Harita", self.show_main_menu)
        page.add_widget(Txt("Haritasını açmak için bir kişi seç", 10, color=C["muted"], pad=(18, 12)))
        scroll = ScrollView(do_scroll_x=False, bar_width=dp(4))
        inner = VStack(padding=[dp(16), dp(4), dp(16), dp(12)], spacing=dp(10))
        scroll.add_widget(inner); page.add_widget(scroll)
        for idx, p in enumerate(self.people):
            inner.add_widget(PersonCard(p, lambda i=idx: self.open_chart(i), lambda i=idx: self.delete_person(i)))
        foot = Panel(orientation="vertical", size_hint_y=None, height=dp(78), padding=[dp(16), dp(14)])
        foot.add_widget(FlatButton("Kişi ekle", self.add_person_dialog, C["accent_dark"])); page.add_widget(foot)
    def show_synastry_select(self, first_idx=None):
        page = self._new_page()
        title = "Sinastri: 1. Kişi" if first_idx is None else "Sinastri: 2. Kişi"
        if first_idx is None:
            back = self.show_main_menu
        else:
            back = lambda: self.show_synastry_select()
        self._header(page, title, back)
        page.add_widget(Txt("Karşılaştırmak için bir kişi seç", 10, color=C["muted"], pad=(18, 12)))
        scroll = ScrollView(do_scroll_x=False, bar_width=dp(4))
        inner = VStack(padding=[dp(16), dp(4), dp(16), dp(12)], spacing=dp(10))
        scroll.add_widget(inner); page.add_widget(scroll)
        for idx, p in enumerate(self.people):
            if first_idx is not None and idx == first_idx: continue
            def pick(i=idx, f=first_idx):
                if f is None:
                    self.show_synastry_select(i)
                else:
                    self.open_synastry_chart(f, i)
            def dele(i=idx, f=first_idx):
                def do():
                    del self.people[i]; self.save_people()
                    if f is None:
                        self.show_synastry_select()
                    else:
                        nf = f - 1 if f > i else f
                        if nf < 0 or nf >= len(self.people):
                            self.show_synastry_select()
                        else:
                            self.show_synastry_select(nf)
                self.confirm("Kişiyi sil", f"{self.people[i]['name']} silinsin mi?", do)
            inner.add_widget(PersonCard(p, pick, dele))
    def show_progress_select(self):
        page = self._new_page()
        self._header(page, "Progress: Kişi Seç", self.show_main_menu)
        page.add_widget(Txt("Progress haritası için bir kişi seç", 10, color=C["muted"], pad=(18, 12)))
        scroll = ScrollView(do_scroll_x=False, bar_width=dp(4))
        inner = VStack(padding=[dp(16), dp(4), dp(16), dp(12)], spacing=dp(10))
        scroll.add_widget(inner); page.add_widget(scroll)
        for idx, p in enumerate(self.people):
            inner.add_widget(PersonCard(p, lambda i=idx: self.open_progress_chart(i),
                                         lambda i=idx: self.delete_person(i)))
        foot = Panel(orientation="vertical", size_hint_y=None, height=dp(78), padding=[dp(16), dp(14)])
        foot.add_widget(FlatButton("Kişi ekle", self.add_person_dialog, C["accent_dark"])); page.add_widget(foot)
    def add_person_dialog(self):
        form = VStack(padding=[dp(14), dp(8)], spacing=dp(4))
        default_country = "Türkiye" if "Türkiye" in LOCATIONS else next(iter(LOCATIONS))
        first_city = sorted(LOCATIONS[default_country], key=norm)[0]; place = {"v": (default_country, first_city)}
        def field(text, default=""):
            form.add_widget(Txt(text, 9, color=C["muted"]))
            e = make_input(text=default); form.add_widget(e)
            form.add_widget(Widget(size_hint_y=None, height=dp(6))); return e
        name_e = field("Ad soyad"); date_e = field("Doğum tarihi (YYYY-AA-GG)", "1990-01-01")
        time_e = field("Doğum saati (SS:DD)", "12:00")
        form.add_widget(Txt("Doğum yeri", 9, color=C["muted"]))
        def place_text(): return f"{place['v'][1]}, {place['v'][0]}"
        def choose_place():
            def picked(country, city):
                place["v"] = (country, city); place_btn.text = place_text(); loc_pop.dismiss()
            loc_pop = make_popup("Doğum yeri seçin", LocationPicker(place["v"], False, picked), size_hint=(0.94, 0.92))
        place_btn = FlatButton(place_text(), choose_place, C["panel"], C["text"], fz=10); form.add_widget(place_btn)
        scroll = ScrollView(do_scroll_x=False, bar_width=dp(4)); scroll.add_widget(form)
        root = BoxLayout(orientation="vertical", spacing=dp(8), padding=dp(8)); root.add_widget(scroll)
        def save():
            name, date, time = name_e.text.strip(), date_e.text.strip(), time_e.text.strip()
            if not name: self.alert("Eksik bilgi", "Lütfen bir isim girin."); return
            try:
                datetime.strptime(date, "%Y-%m-%d"); datetime.strptime(time, "%H:%M")
            except ValueError: self.alert("Hatalı biçim", "Tarih YYYY-AA-GG, saat SS:DD biçiminde olmalı."); return
            self.people.append({"name": name, "date": date, "time": time, "city": place["v"][1], "country": place["v"][0]})
            self.save_people(); pop.dismiss()
            if self.back_action == self.show_progress_select:
                self.show_progress_select()
            elif self.back_action is not None and callable(self.back_action):
                try:
                    self.back_action()
                except Exception:
                    self.show_people()
            else:
                self.show_people()
        root.add_widget(FlatButton("Kaydet", save, C["accent_dark"]))
        pop = make_popup("Yeni kişi", root, size_hint=(0.94, 0.9))
    def delete_person(self, idx):
        name = self.people[idx]["name"]
        def do():
            del self.people[idx]; self.save_people(); self.show_people()
        self.confirm("Kişiyi sil", f"{name} silinsin mi?", do)
    def open_chart(self, idx):
        self.kind, self.person = "person", self.people[idx]
        self.person_b = self.natal_b = None
        try: self.natal = calc_natal(self.person)
        except Exception as e:
            self.alert("Hesaplama hatası", f"Natal harita hesaplanamadı:\n{e}"); return
        self.transit_dt = self.now_local(); self.show_chart()
    def open_synastry_chart(self, idx_a, idx_b):
        self.kind = "person"
        self.mode = "Synastry"
        self.person = self.people[idx_a]
        self.person_b = self.people[idx_b]
        try:
            self.natal = calc_natal(self.person)
            self.natal_b = calc_natal(self.person_b)
        except Exception as e:
            self.alert("Hesaplama hatası", f"Sinastri hesaplanamadı:\n{e}"); return
        self.transit_dt = self.now_local(); self.show_chart()
    def open_progress_chart(self, idx):
        self.kind = "person"
        self.mode = "Progress"
        self.person = self.people[idx]
        self.person_b = self.natal_b = None
        try: self.natal = calc_natal(self.person)
        except Exception as e:
            self.alert("Hesaplama hatası", f"Natal harita hesaplanamadı:\n{e}"); return
        self.transit_dt = self.now_local(); self.show_chart()
    def show_chart(self):
        page = self._new_page()
        if self.kind == "now":
            back = self.show_main_menu
        elif self.mode == "Synastry":
            back = self.show_synastry_select
        elif self.mode == "Progress":
            back = self.show_progress_select
        else:
            back = self.show_people
        self.title_lbl = self._header(page, "", back); self.dirty = set(); self.comment_sig = None
        tabs = Panel(bg=C["navy"], size_hint_y=None, height=dp(46), padding=[dp(4), 0], spacing=dp(2))
        self.tab_widgets = {}
        for key, txt in (("chart", "Harita"), ("tables", "Tablolar"),
                         ("comments", "Yorumlar"), ("aspects", "Açılar"), ("ai", "Bilge AI")):
            tab = TabButton(txt, lambda k=key: self.select_tab(k))
            tabs.add_widget(tab); self.tab_widgets[key] = tab
        page.add_widget(tabs)
        self.body = Panel(orientation="vertical"); page.add_widget(self.body); self.build_bottom(page)
        self.tbl = DataTable([("g", 1.55, "left"), ("n", 1.65, "left"), ("e", 0.45, "center"),
                              ("t", 1.65, "left"), ("te", 0.45, "center")])
        self.asp_tbl = DataTable([("a", 1.4, "left"), ("asp", 1.2, "left"),
                                  ("b", 1.4, "left"), ("orb", 0.7, "center")])
        self.frames = {"chart": self.build_chart_tab(), "tables": self.tbl,
                       "comments": self.build_comments_tab(), "aspects": self.asp_tbl,
                       "ai": self.build_ai_tab()}
        self.select_tab("chart"); self.set_mode(self.mode)
    def select_tab(self, key):
        self.current_tab = key
        for k, tab in self.tab_widgets.items(): tab.set_active(k == key)
        self.body.clear_widgets(); self.body.add_widget(self.frames[key]); self.render(key)
    def build_chart_tab(self):
        f = Panel(orientation="vertical")
        if self.kind == "now":
            info = VStack(padding=[dp(16), dp(12), dp(16), dp(2)], spacing=dp(2))
            info.add_widget(Txt("Transit", 13, True)); self.info_now = Txt("", 9)
            info.add_widget(self.info_now)
        else:
            info = GridLayout(cols=2, size_hint_y=None, padding=[dp(16), dp(12), dp(16), dp(2)], spacing=dp(2))
            info.bind(minimum_height=info.setter("height")); n, p = self.natal, self.person
            info.add_widget(Txt(p["name"], 13, True))
            if self.mode == "Synastry":
                st = self.person_b["name"] if self.person_b else ""
            elif self.mode == "Progress":
                st = "Progress"
            elif self.mode == "Transit":
                st = "Transit"
            else:
                st = ""
            self.info_tr_title = Txt(st, 13, True, C["transit"]); info.add_widget(self.info_tr_title)
            info.add_widget(Txt(f"{dot_date(p['date'])} {p['time']} {n['gmt']}\n"
                                f"{p['city']}, {p['country']}\n"
                                f"Enlem {n['lat']:.2f}  Boylam {n['lon']:.2f}", 9))
            self.info_tr = Txt("", 9, color=C["transit"]); info.add_widget(self.info_tr)
        f.add_widget(info); self.chart = ChartCanvas(); f.add_widget(self.chart); return f
    def build_comments_tab(self):
        scroll = ScrollView(do_scroll_x=False, bar_width=dp(4))
        self.comments_inner = VStack(padding=[0, 0, 0, dp(16)]); scroll.add_widget(self.comments_inner)
        return scroll
    def build_ai_tab(self):
        root = Panel(orientation="vertical")
        bar = Panel(bg=C["panel"], orientation="horizontal", size_hint_y=None, height=dp(46),
                    padding=[dp(10), dp(6)], spacing=dp(6))
        bar.add_widget(Widget())
        bar.add_widget(FlatButton("≡", self.open_history, C["green"], fz=16, height=36,
                                  size_hint_x=None, width=dp(46), pos_hint={"center_y": 0.5}))
        root.add_widget(bar); root.add_widget(hline())
        self.ai_scroll = ScrollView(do_scroll_x=False, bar_width=dp(4), scroll_type=["bars", "content"])
        self.ai_messages = VStack(padding=[dp(10), dp(10), dp(10), dp(10)], spacing=dp(8))
        holder = Panel(orientation="vertical", size_hint_y=None)
        fit = lambda *_: setattr(holder, "height", max(self.ai_messages.minimum_height, self.ai_scroll.height))
        self.ai_messages.bind(minimum_height=fit); self.ai_scroll.bind(height=fit)
        holder.add_widget(self.ai_messages); holder.add_widget(Widget())
        self.ai_scroll.add_widget(holder); root.add_widget(self.ai_scroll)
        input_row = Panel(bg=C["panel"], orientation="horizontal", size_hint_y=None,
                          height=dp(58), padding=[dp(8), dp(8)], spacing=dp(6))
        self.ai_input = make_input("Bilge AI'ya bir soru yazın...")
        self.ai_input.size_hint_y = None; self.ai_input.height = dp(42)
        self.ai_input.bind(on_text_validate=lambda *_: self.send_ai_message())
        input_row.add_widget(self.ai_input)
        self.ai_send_btn = FlatButton("➤", self.send_ai_message, C["accent_dark"], fz=18,
                                       height=42, size_hint_x=None, width=dp(56))
        input_row.add_widget(self.ai_send_btn)
        root.add_widget(input_row)
        self.ai_inited = False; self.ai_chat = None; self.ai_busy = False
        wrap = FloatLayout()
        root.size_hint = (1, 1); root.pos_hint = {"x": 0, "y": 0}; wrap.add_widget(root)
        self.hist_drawer = self.build_history_drawer()
        self.hist_drawer.size_hint = (1, 1); self.hist_drawer.pos_hint = {"x": 0, "y": 0}
        wrap.add_widget(self.hist_drawer)
        return wrap
    def init_ai_tab(self):
        if self.ai_inited: return
        self.ai_inited = True
        self.ai_installing = False
        self.ai_messages.clear_widgets()
        if ai_model_installed():
            self.ai_messages.add_widget(Txt("Bilge AI hazır. Sorunuzu yazın.", 11, color=C["muted"]))
            self.ai_input.disabled = False
        else:
            warn = VStack(padding=[dp(16), dp(60)], spacing=dp(14), size_hint_y=None)
            warn.add_widget(Txt("Yapay zeka modeli kurulu değil!", 13, True, C["danger"], halign="center"))
            warn.add_widget(FlatButton("Modeli Kur", self.install_ai_model, C["accent_dark"]))
            self.ai_messages.add_widget(warn)
            self.ai_input.disabled = True
        Clock.schedule_once(lambda dt: setattr(self.ai_scroll, "scroll_y", 1), 0.12)
    def scroll_ai_bottom(self):
        Clock.schedule_once(lambda dt: setattr(self.ai_scroll, "scroll_y", 0), 0.12)
    def install_ai_model(self):
        if getattr(self, "ai_installing", False): return
        if not os.path.exists(AI_INSTALL_SCRIPT):
            self.ai_messages.add_widget(Txt(f"Kurulum betiği bulunamadı:\n{AI_INSTALL_SCRIPT}", 10, color=C["danger"]))
            self.scroll_ai_bottom(); return
        self.ai_installing = True
        # Uyarı yazısını ve "Modeli Kur" düğmesini kaldır
        self.ai_messages.clear_widgets()
        box = VStack(padding=[dp(6), dp(40), dp(6), dp(6)], spacing=dp(10))
        box.add_widget(Txt("Model indiriliyor, lütfen bekleyin...", 12, True, C["accent_dark"]))
        track = Panel(bg=C["seg"], radius=5, orientation="horizontal", size_hint_y=None, height=dp(12))
        self.ai_bar_fill = Panel(bg=C["accent_dark"], radius=5, size_hint_x=0.0001)
        self.ai_bar_rest = Widget(size_hint_x=0.9999)
        track.add_widget(self.ai_bar_fill); track.add_widget(self.ai_bar_rest)
        box.add_widget(track)
        self.ai_percent_lbl = Txt("Hazırlanıyor...", 11, True, C["text"])
        self.ai_detail_lbl = Txt("", 10, color=C["muted"])
        box.add_widget(self.ai_percent_lbl); box.add_widget(self.ai_detail_lbl)
        self.ai_messages.add_widget(box); self.scroll_ai_bottom()

        self.ai_total = None
        self.ai_samples = deque(maxlen=8)
        self.ai_dl_start = time.time()
        self.ai_base_bytes = ai_downloaded_bytes()

        def fetch_total():  # toplam boyutu Hugging Face'ten öğren
            try:
                from huggingface_hub import HfApi
                bilgi = HfApi().get_paths_info(AI_MODEL_ID, [AI_MODEL_FILE])
                self.ai_total = (bilgi[0].size if bilgi else None) or AI_GGUF_TAHMIN
            except Exception:
                self.ai_total = AI_GGUF_TAHMIN
        threading.Thread(target=fetch_total, daemon=True).start()

        self.ai_poll_ev = Clock.schedule_interval(self._poll_ai_progress, 0.5)

        def worker():
            try:
                env = dict(os.environ, HF_HUB_DISABLE_PROGRESS_BARS="1", PYTHONIOENCODING="utf-8")
                proc = subprocess.run([sys.executable, AI_INSTALL_SCRIPT], cwd=BASE_DIR, env=env,
                                       capture_output=True, text=True, encoding="utf-8",
                                       errors="replace", timeout=None)
                out = (proc.stdout or "") + (proc.stderr or "")
            except Exception as e:
                out = f"Hata: {e}"
            Clock.schedule_once(lambda dt: self.on_install_done(out), 0)
        threading.Thread(target=worker, daemon=True).start()
    def _poll_ai_progress(self, dt):
        now = time.time()
        done = ai_downloaded_bytes()
        self.ai_samples.append((now, done))
        speed = 0.0
        if len(self.ai_samples) >= 2:
            t0, b0 = self.ai_samples[0]; t1, b1 = self.ai_samples[-1]
            if t1 > t0: speed = max(0.0, (b1 - b0) / (t1 - t0))
        total = self.ai_total
        speed_txt = f"{fmt_bytes(speed)}/sn" if speed > 0 else "hesaplanıyor..."
        if total:
            frac = min(done / total, 0.99)
            self.ai_bar_fill.size_hint_x = max(frac, 0.0001)
            self.ai_bar_rest.size_hint_x = max(1 - frac, 0.0001)
            self.ai_percent_lbl.text = f"%{frac * 100:.1f}"
            eta = f" • Kalan: {fmt_eta((total - done) / speed)}" if speed > 0 and total > done else ""
            self.ai_detail_lbl.text = f"{fmt_bytes(done)} / {fmt_bytes(total)}\nHız: {speed_txt}{eta}"
        else:
            self.ai_percent_lbl.text = "İndiriliyor..."
            self.ai_detail_lbl.text = f"İndirilen: {fmt_bytes(done)}\nHız: {speed_txt}"
    def on_install_done(self, output):
        ev = getattr(self, "ai_poll_ev", None)
        if ev is not None: ev.cancel(); self.ai_poll_ev = None
        self.ai_installing = False
        ok = ai_model_installed()
        self.ai_inited = False; self.init_ai_tab()
        if ok:
            self.ai_messages.add_widget(Txt("Model kurulumu tamamlandı.", 11, True, C["accent_dark"]))
        else:
            tail = output.strip()[-500:] if output.strip() else "Bilinmeyen hata."
            self.ai_messages.add_widget(Txt(f"Model kurulumu tamamlanamadı.\n{tail}", 10, color=C["danger"]))
        self.scroll_ai_bottom()
    def ai_person(self, p):
        lat, lon, tz = LOCATIONS[p["country"]][p["city"]]
        return {"ad": p.get("name", ""), "tarih": f"{p['date']} {p['time']}", "enlem": lat, "boylam": lon, "tz": tz}
    def build_ai_request(self, text):
        """Mod burada (anamenüde seçilene göre) belirlenir; Bilge AI yalnızca verilen veriyi yorumlar."""
        req = {"soru": text}
        if self.kind == "person":
            req["kisi"] = self.ai_person(self.person)
            if self.mode == "Synastry": req["kisi_b"] = self.ai_person(self.person_b)
        if self.kind == "now" or self.mode in ("Transit", "Progress"):
            req["gecis"] = self.transit_dt.strftime("%Y-%m-%d %H:%M")
            req["gecis_tz"] = LOCATIONS[self.tloc[0]][self.tloc[1]][2]
            req["ilerleme"] = self.mode == "Progress"
        return req
    def send_ai_message(self):
        if not ai_model_installed():
            self.ai_messages.add_widget(Txt("Önce modeli kurmalısınız.", 11, color=C["danger"]))
            self.scroll_ai_bottom(); return
        if not os.path.exists(AI_RUN_SCRIPT):
            self.ai_messages.add_widget(Txt(f"Çalıştırma betiği bulunamadı:\n{AI_RUN_SCRIPT}", 10, color=C["danger"]))
            self.scroll_ai_bottom(); return
        text = self.ai_input.text.strip()
        if not text or self.ai_busy: return
        self.ai_input.text = ""
        self.ai_messages.add_widget(Txt(f"Siz: {text}", 11, True, C["navy"], emoji=True))
        loading = Txt("Bilge AI düşünüyor...", 11, color=C["muted"])
        self.ai_messages.add_widget(loading); self.scroll_ai_bottom()
        if self.ai_chat is None:
            now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            self.ai_chat = {"id": str(int(time.time() * 1000)), "bag": self.ai_chat_key(),
                            "etiket": self.ai_chat_label(), "olusturma": now, "guncelleme": now, "mesajlar": []}
        chat = self.ai_chat
        req = self.build_ai_request(text)
        # Önceki soru-cevaplar modele gönderilir; model bu sayede konuyu hatırlar.
        req["gecmis"] = [{"rol": "user" if m["r"] == "u" else "assistant", "icerik": m["t"]}
                         for m in chat["mesajlar"][-20:]]
        self.ai_busy = True
        def worker():
            try: out = AI_SERVIS.sor(req)
            except Exception as e: out = f"Hata: {e}"
            Clock.schedule_once(lambda dt: self.on_ai_done(loading, out, chat, text), 0)
        threading.Thread(target=worker, daemon=True).start()
    def on_ai_done(self, loading, output, chat=None, question=""):
        self.ai_busy = False
        try:
            if loading.parent is not None: loading.parent.remove_widget(loading)
        except Exception: pass
        clean = output.strip() or "(Yanıt alınamadı.)"
        basarili = bool(output.strip()) and not output.startswith(("Hata", "Yanıt üretilemedi"))
        if chat is not None and basarili:
            chat["mesajlar"] += [{"r": "u", "t": question}, {"r": "a", "t": clean}]
            chat["guncelleme"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            if chat not in self.chats: self.chats.append(chat)
            self.save_chats()
        if chat is None or self.ai_chat is chat:
            self.add_ai_response(clean); self.scroll_ai_bottom()
    # --- Sohbet geçmişi (kayıt + sağdan kayan menü) ---
    def ai_chat_key(self):
        if self.kind == "now": return "now"
        a = (self.person or {}).get("name", ""); b = (self.person_b or {}).get("name", "") if self.mode == "Synastry" else ""
        return f"{a}|{b}|{self.mode}"
    def ai_chat_label(self):
        if self.kind == "now": return "Şu An"
        a = (self.person or {}).get("name", "")
        if self.mode == "Synastry": return f"{a} + {(self.person_b or {}).get('name', '')} · Sinastri"
        return f"{a} · {'Progress' if self.mode == 'Progress' else 'Transit' if self.mode == 'Transit' else 'Natal'}"
    def save_chats(self):
        self.chats.sort(key=lambda c: c.get("guncelleme", ""), reverse=True); del self.chats[100:]
        try:
            with open(self.chats_file, "w", encoding="utf-8") as f: json.dump(self.chats, f, ensure_ascii=False, indent=1)
        except Exception: pass
    def build_history_drawer(self):
        d = SlideDrawer()
        head = Panel(bg=C["green"], orientation="horizontal", size_hint_y=None, height=dp(52), padding=[dp(14), 0, 0, 0])
        head.add_widget(Cell("Sohbet Geçmişi", 13, True, "#FFFFFF"))
        head.add_widget(GlyphButton("✕", d.close, fz=16, size_hint_x=None, width=dp(52)))
        d.panel.add_widget(head)
        top = Panel(orientation="vertical", size_hint_y=None, height=dp(62), padding=[dp(12), dp(10)])
        top.add_widget(FlatButton("+  Yeni Sohbet", self.new_chat, C["accent_dark"], fz=10, height=42))
        d.panel.add_widget(top); d.panel.add_widget(hline())
        scroll = ScrollView(do_scroll_x=False, bar_width=dp(4))
        self.hist_list = VStack(); scroll.add_widget(self.hist_list); d.panel.add_widget(scroll)
        return d
    def refresh_history(self):
        self.hist_list.clear_widgets(); key = self.ai_chat_key()
        items = sorted((c for c in self.chats if c.get("bag") == key and c.get("mesajlar")),
                       key=lambda c: c.get("guncelleme", ""), reverse=True)
        if not items:
            self.hist_list.add_widget(Txt("Bu harita için kayıtlı sohbet yok.", 10, color=C["muted"],
                                          halign="center", pad=(12, 28))); return
        for c in items:
            row = Panel(orientation="horizontal", size_hint_y=None, height=dp(62),
                        bg=C["selected"] if c is self.ai_chat else None)
            tap = Tap(lambda c=c: self.open_chat(c), orientation="vertical", padding=[dp(12), dp(6), dp(4), dp(6)])
            title = c["mesajlar"][0]["t"].replace("\n", " ")
            try: when = datetime.strptime(c["guncelleme"], "%Y-%m-%d %H:%M:%S").strftime("%d.%m.%Y %H:%M")
            except Exception: when = ""
            tap.add_widget(Cell(title, 10, True, C["text"]))
            tap.add_widget(Cell(f"{when} · {len(c['mesajlar']) // 2} soru", 8, False, C["muted"]))
            row.add_widget(tap)
            row.add_widget(GlyphButton("✕", lambda c=c: self.delete_chat(c), fz=12, color=C["muted"],
                                       size_hint_x=None, width=dp(44)))
            self.hist_list.add_widget(row); self.hist_list.add_widget(hline())
    def open_history(self):
        self.refresh_history(); self.hist_drawer.open()
    def _chat_busy(self):
        if not self.ai_busy: return False
        self.alert("Bilge AI yanıt yazıyor", "Lütfen yanıt gelene kadar bekleyin."); return True
    def new_chat(self):
        if self._chat_busy(): return
        self.hist_drawer.close(); self.ai_chat = None; self.ai_messages.clear_widgets()
        self.ai_messages.add_widget(Txt("Yeni sohbet başladı. Sorunuzu yazın.", 11, color=C["muted"]))
    def open_chat(self, chat):
        if self._chat_busy(): return
        self.hist_drawer.close(); self.ai_chat = chat; self.ai_messages.clear_widgets()
        for m in chat["mesajlar"]:
            if m["r"] == "u": self.ai_messages.add_widget(Txt(f"Siz: {m['t']}", 11, True, C["navy"], emoji=True))
            else: self.add_ai_response(m["t"])
        self.ai_messages.add_widget(Txt("Sohbet yüklendi; kaldığınız yerden devam edebilirsiniz.", 10, color=C["muted"]))
        self.scroll_ai_bottom()
    def delete_chat(self, chat):
        def yes():
            if chat in self.chats: self.chats.remove(chat)
            self.save_chats()
            if self.ai_chat is chat and not self.ai_busy: self.ai_chat = None; self.ai_messages.clear_widgets()
            self.refresh_history()
        self.confirm("Sohbeti sil", "Bu sohbet kalıcı olarak silinecek.", yes)
    def close_overlays(self):
        d = self.hist_drawer
        if d is not None and d.is_open and d.get_root_window() is not None: d.close(); return True
        return False
    def add_ai_response(self, text):
        box = VStack(padding=[dp(6), dp(6), dp(6), dp(6)], spacing=dp(4))
        box.add_widget(Txt(text, 10, emoji=True))
        row = Panel(orientation="horizontal", size_hint_y=None, height=dp(32))
        row.add_widget(Widget())
        btn = FlatButton("Kopyala", lambda t=text: self.copy_ai_text(t),
                         C["panel"], C["accent_dark"], fz=9, height=32,
                         size_hint_x=None, width=dp(96))
        row.add_widget(btn)
        box.add_widget(row)
        self.ai_messages.add_widget(box)
    def copy_ai_text(self, text):
        try:
            Clipboard.copy(text)
        except Exception:
            self.ai_messages.add_widget(Txt("Kopyalama başarısız.", 9, color=C["danger"]))
            self.scroll_ai_bottom()
    def build_bottom(self, page):
        self.bar = VStack(bg=C["panel"]); self.bar.add_widget(hline())
        self.row = Panel(orientation="horizontal", size_hint_y=None, height=dp(62), padding=[dp(14), dp(10), dp(14), dp(8)])
        self.bar.add_widget(self.row)
        self.zoom_frame = Panel(orientation="horizontal", size_hint_x=None, width=dp(82), spacing=dp(6))
        self.zoom_frame.add_widget(RoundBtn("+", self.zoom_in, size=38, bg=C["navy"]))
        self.zoom_frame.add_widget(RoundBtn("-", self.zoom_out, size=38, bg=C["navy"]))
        self.tr_controls = Panel(orientation="horizontal", size_hint_x=None, spacing=dp(8))
        self.tr_controls.bind(minimum_width=self.tr_controls.setter("width"))
        self.step_btn = FlatButton(STEPS[self.step_idx][0], self.cycle_step, C["seg"], C["text"], fz=10, height=42, size_hint_x=None, width=dp(84))
        self.step_btn.pos_hint = {"center_y": 0.5}; self.tr_controls.add_widget(self.step_btn)
        self.tr_controls.add_widget(RoundBtn("↺", self.go_now, size=42, bg="#5B6B8C"))
        self.play_btn = RoundBtn("▶", self.toggle_play, size=42); self.tr_controls.add_widget(self.play_btn)
        self.gear = RoundBtn("⚙", self.open_settings, size=42, bg="#5B6B8C")
        self.spin_row = Panel(orientation="horizontal", size_hint_y=None, height=dp(68),
                              padding=[dp(12), 0, dp(12), dp(14)], spacing=dp(4))
        self.spin_vals = {}
        for unit in ("year", "month", "day", "hour", "minute"):
            cell = SpinCell(unit, self.shift); self.spin_row.add_widget(cell); self.spin_vals[unit] = cell.val
        page.add_widget(self.bar)
    def layout_bottom(self):
        self.row.clear_widgets(); self.row.add_widget(self.zoom_frame); self.row.add_widget(Widget())
        if self.mode in ("Transit", "Progress"):
            self.row.add_widget(self.tr_controls); self.row.add_widget(Widget(size_hint_x=None, width=dp(8)))
        self.row.add_widget(self.gear)
        if self.mode in ("Transit", "Progress"):
            if self.spin_row.parent is None: self.bar.add_widget(self.spin_row)
        elif self.spin_row.parent is not None: self.bar.remove_widget(self.spin_row)
    def zoom_in(self):
        if self.chart is not None: self.chart.zoom_in()
    def zoom_out(self):
        if self.chart is not None: self.chart.zoom_out()
    def set_mode(self, mode):
        self.mode = mode
        if self.kind == "now":
            self.title_lbl.text = "Şu An"
        elif mode == "Synastry":
            self.title_lbl.text = "Sinastri Harita"
        elif mode == "Progress":
            self.title_lbl.text = "Progress Harita"
        else:
            self.title_lbl.text = f"{mode} Harita"
        if mode not in ("Transit", "Progress"): self.stop_play()
        self.layout_bottom(); self.refresh()
    @staticmethod
    def _add_months(dt, n):
        y, m = divmod(dt.year * 12 + dt.month - 1 + n, 12); m += 1
        return dt.replace(year=y, month=m, day=min(dt.day, calendar.monthrange(y, m)[1]))
    def shift(self, unit, delta):
        dt = self.transit_dt
        try:
            if unit in ("year", "month"): dt = self._add_months(dt, delta * (12 if unit == "year" else 1))
            else: dt += timedelta(**{unit + "s": delta})
        except (ValueError, OverflowError): return
        if not 1900 <= dt.year <= 2100: self.stop_play(); return
        self.transit_dt = dt; self.refresh()
    def go_now(self): self.transit_dt = self.now_local(); self.refresh()
    def cycle_step(self):
        self.step_idx = (self.step_idx + 1) % len(STEPS); self.step_btn.text = STEPS[self.step_idx][0]
    def toggle_play(self):
        self.playing = not self.playing
        self.play_btn.set_text("‖" if self.playing else "▶")
        if self.playing: self._tick()
    def _tick(self, *_):
        self.job = None
        if self.playing:
            self.shift(*STEPS[self.step_idx][1])
            if self.playing: self.job = Clock.schedule_once(self._tick, 0.35)
    def stop_play(self):
        self.playing = False
        if self.job is not None: self.job.cancel(); self.job = None
        btn = getattr(self, "play_btn", None)
        if btn is not None: btn.set_text("▶")
    def open_location_dialog(self, on_done):
        def picked(country, city):
            self.tloc = (country, city); loc_pop.dismiss(); on_done(); self.refresh()
        loc_pop = make_popup("Şehir Arayın", LocationPicker(self.tloc, True, picked), size_hint=(0.94, 0.92))
    def open_settings(self):
        box = VStack(padding=[dp(14), dp(8)], spacing=dp(4))
        if self.mode == "Transit":
            box.add_widget(Txt("Transit konumu", 12, True, pad=(0, 4)))
            def loc_text(): return f"{self.tloc[1]}, {self.tloc[0]}"
            def refresh_text(): loc_btn.text = loc_text()
            loc_btn = FlatButton(loc_text(), lambda: self.open_location_dialog(refresh_text), C["panel"], C["transit"], fz=10)
            box.add_widget(loc_btn); box.add_widget(Widget(size_hint_y=None, height=dp(8)))
            box.add_widget(hline()); box.add_widget(Widget(size_hint_y=None, height=dp(8)))
        box.add_widget(Txt("Gösterilecek açılar", 12, True, pad=(0, 4)))
        for name, cfg in ASPECTS.items():
            def toggle(v, n=name): self.aspect_on[n] = v; self.refresh()
            box.add_widget(ToggleRow(f"{name} ({cfg['angle']}°)", self.aspect_on[name], toggle, chip=cfg["color"]))
        if self.kind == "person" and self.mode == "Transit":
            def toggle_natal(v): self.natal_in_transit = v; self.refresh()
            box.add_widget(Widget(size_hint_y=None, height=dp(8)))
            box.add_widget(ToggleRow("Transit modunda natal açılarını da göster", self.natal_in_transit, toggle_natal))
        scroll = ScrollView(do_scroll_x=False, bar_width=dp(4)); scroll.add_widget(box)
        root = BoxLayout(orientation="vertical", spacing=dp(8), padding=dp(8)); root.add_widget(scroll)
        pop = make_popup("Harita ayarları", root, size_hint=(0.94, 0.9))
        root.add_widget(FlatButton("Tamam", pop.dismiss, C["accent_dark"]))
    def refresh(self):
        if self.chart is None or (self.kind == "person" and self.natal is None): return
        transit, extra, legend, gmt = None, [], "Natal", ""
        second_legend = "Transit"
        try:
            lat, lon, _, base_place = self.tloc_info()
            place = base_place
            if self.kind == "now":
                n = self.natal = self.sky_at(self.transit_dt)
                gmt, legend = n["gmt"], None
                lat, lon = n["lat"], n["lon"]
            else:
                n = self.natal
                lat, lon = n["lat"], n["lon"]
                place = f"{self.person['city']}, {self.person['country']}"
            if self.mode == "Synastry":
                transit = self.natal_b["planets"]
                legend = self.person["name"]
                second_legend = self.person_b["name"]
                aspects = find_aspects(n["planets"], transit, self.aspect_on)
            elif self.mode == "Progress":
                prog = calc_progressed(self.person, self.transit_dt)
                transit = prog["planets"]
                legend = "Natal"
                second_legend = "Progress"
                gmt = prog["gmt"]
                aspects = find_aspects(transit, n["planets"], self.aspect_on)
            elif self.kind == "person" and self.mode == "Transit":
                tsky = self.sky_at(self.transit_dt)
                transit, gmt = tsky["planets"], tsky["gmt"]
                aspects = self.self_aspects(n)
                if self.natal_in_transit: extra = aspects
                aspects = find_aspects(transit, n["planets"], self.aspect_on)
            else:
                aspects = self.self_aspects(n)
        except Exception as e:
            self.stop_play(); self.alert("Hesaplama hatası", f"Bir hata oluştu:\n{e}"); return
        if self.mode == "Synastry":
            pb, nb = self.person_b, self.natal_b
            coords = f"{dot_date(pb['date'])} {pb['time']} {nb['gmt']}\n{pb['city']}, {pb['country']}\nEnlem {nb['lat']:.2f}  Boylam {nb['lon']:.2f}"
        elif self.mode == "Progress":
            try:
                ndt = datetime.strptime(f"{self.person['date']} {self.person['time']}", "%Y-%m-%d %H:%M")
                age = (self.transit_dt - ndt).total_seconds() / 86400.0 / 365.2422
            except Exception:
                age = 0.0
            coords = f"{self.transit_dt.strftime('%d.%m.%Y')}  (~{age:.1f} yaş)\n{place}\nEnlem {lat:.2f}  Boylam {lon:.2f}"
        else:
            stamp = f"{self.transit_dt.strftime('%d.%m.%Y %H:%M')} {gmt}" if gmt else ""
            coords = f"{stamp}\n{place}\nEnlem {lat:.2f}  Boylam {lon:.2f}"
        self.state = {"n": n, "transit": transit, "aspects": aspects, "extra": extra,
                      "legend": legend, "second_legend": second_legend, "coords": coords}
        if self.kind == "now" or self.mode in ("Transit", "Progress"):
            for unit, fmt in (("year", "%Y"), ("day", "%d"), ("hour", "%H"), ("minute", "%M")):
                self.spin_vals[unit].text = self.transit_dt.strftime(fmt)
            self.spin_vals["month"].text = MONTHS_SHORT[self.transit_dt.month - 1]
        self.dirty = {"chart", "tables", "comments", "aspects"}; self.render(self.current_tab)
    def render(self, key):
        if key == "ai":
            self.init_ai_tab(); return
        if self.state is None or key not in self.dirty: return
        self.dirty.discard(key); s = self.state
        if key == "chart":
            if self.kind == "now":
                self.info_now.text = f"{s['coords']}\nGeosentrik, Tropikal\nPlasidus"
            else:
                if self.mode == "Synastry":
                    self.info_tr_title.text = self.person_b["name"]
                elif self.mode == "Progress":
                    self.info_tr_title.text = "Progress"
                else:
                    self.info_tr_title.text = "Transit" if s["transit"] else ""
                self.info_tr.text = s["coords"] if s["transit"] else ""
            self.chart.set_data(self.chart_data(s["n"], s["aspects"], s["transit"], s["extra"],
                                                 s["legend"], s["second_legend"]))
        elif key == "tables": self.fill_tables(s["transit"])
        elif key == "aspects": self.fill_aspects(s["aspects"], s["transit"] is not None)
        elif key == "comments": self.fill_comments()
    def fill_tables(self, transit):
        n = self.natal
        if self.mode == "Synastry":
            headers = {"g": "Gezegen", "n": self.person["name"][:12], "e": "Ev",
                       "t": self.person_b["name"][:12], "te": "Ev"}
        elif self.mode == "Progress":
            headers = {"g": "Gezegen", "n": "Natal", "e": "Ev", "t": "Progress", "te": "Ev"}
        elif self.kind == "now":
            headers = {"g": "Gezegen", "n": "Konum", "e": "Ev", "t": "Transit", "te": "Ev"}
        else:
            headers = {"g": "Gezegen", "n": "Natal", "e": "Ev", "t": "Transit", "te": "Ev"}
        rows = [{"g": "AC  Yükselen", "n": pos_text(n["asc"]), "e": "1"},
                {"g": "MC  Tepe", "n": pos_text(n["mc"]), "e": "10"}]
        for i, p in enumerate(n["planets"]):
            tp = transit[i] if transit else None
            rows.append({"g": f"{p['sym']} {p['name']}", "n": pos_text(p["lon"], p["retro"]),
                         "e": str(house_of(p["lon"], n["cusps"])),
                         "t": pos_text(tp["lon"], tp["retro"]) if tp else "",
                         "te": str(house_of(tp["lon"], n["cusps"])) if tp else ""})
        visible = ["g", "n", "e", "t", "te"] if transit else ["g", "n", "e"]
        self.tbl.update(headers, rows, visible)
    def fill_aspects(self, aspects, is_transit):
        if self.mode == "Synastry":
            first, second = self.person["name"][:12], self.person_b["name"][:12]
        elif self.mode == "Progress":
            first, second = "Progress", "Natal"
        elif is_transit:
            first, second = "Transit", "Natal"
        else:
            first, second = "Gezegen", "Gezegen"
        headers = {"a": first, "asp": "Açı", "b": second, "orb": "Orb"}
        rows, colors = [], []
        if not aspects: rows.append({"a": "Seçili açı bulunamadı"}); colors.append(C["muted"])
        for a in sorted(aspects, key=lambda x: x["orb"]):
            rows.append({"a": f"{a['a']['sym']} {a['a']['name']}", "asp": a["name"],
                         "b": f"{a['b']['sym']} {a['b']['name']}", "orb": f"{a['orb']:.1f}°"})
            colors.append(ASPECTS[a["name"]]["color"])
        self.asp_tbl.update(headers, rows, ["a", "asp", "b", "orb"], colors)
    def fill_comments(self):
        n = self.natal
        if not n: return
        sections = [("Yükselen", "yukselen", n["asc"])]
        planet_map = {p["name"]: p for p in n["planets"]}
        for cat_key, pname in (("gunes", "Güneş"), ("ay", "Ay"), ("merkur", "Merkür"), ("venus", "Venüs"),
                               ("mars", "Mars"), ("jupiter", "Jüpiter"), ("saturn", "Satürn"),
                               ("uranus", "Uranüs"), ("neptune", "Neptün"), ("pluto", "Plüton")):
            if pname in planet_map: sections.append((pname, cat_key, planet_map[pname]["lon"]))
        sig = tuple((cat, dms(lon)[0]) for _, cat, lon in sections)
        if sig == self.comment_sig: return
        self.comment_sig = sig
        inner = self.comments_inner; inner.clear_widgets()
        for title, cat_key, lon in sections:
            idx = dms(lon)[0]; text = self.comments.get(cat_key, {}).get(SIGN_KEYS[idx], "")
            if not text: text = "Bu konum için yorum bulunamadı."
            block = VStack(padding=[dp(18), dp(14), dp(18), 0], spacing=dp(4))
            block.add_widget(Txt(title, 11, True, C["muted"]))
            block.add_widget(Txt(f"{ZODIAC_SIGNS[idx]} {ZODIAC_NAMES[idx]}", 14, True))
            block.add_widget(Widget(size_hint_y=None, height=dp(2)))
            block.add_widget(hline()); block.add_widget(Widget(size_hint_y=None, height=dp(4)))
            block.add_widget(Txt(text, 10)); inner.add_widget(block)


class DijitalIkizApp(App):
    title = "Dijital İkiz"
    def build(self):
        Window.clearcolor = rgba(C["bg"])
        if MOBILE: Window.softinput_mode = "below_target"
        Window.bind(on_keyboard=self.on_key); Window.bind(on_request_close=self.on_request_close)
        if not LOCATIONS:
            box = Panel(bg=C["bg"], orientation="vertical", padding=dp(20), spacing=dp(16))
            box.add_widget(Txt(f"Konum dosyası bulunamadı veya okunamadı:\n{LOCATIONS_FILE}", 11, color=C["danger"]))
            box.add_widget(Widget()); box.add_widget(FlatButton("Çıkış", self.stop, C["danger"]))
            self.ui = None; return box
        self.ui = DijitalIkiz(self.user_data_dir); return self.ui
    def on_key(self, window, key, *args):
        if key != 27: return False
        if self.ui is not None and self.ui.close_overlays(): return True
        if self.ui is not None and self.ui.back_action is not None: self.ui.back_action(); return True
        Clock.schedule_once(lambda dt: self.stop(), 0); return True
    def on_request_close(self, *args):
        if getattr(self, "_closing", False): return False
        self._closing = True; ui = getattr(self, "ui", None)
        if ui is not None:
            try: ui.stop_play()
            except Exception: pass
        def _stop(dt):
            try:
                app = App.get_running_app()
                if app is not None: app.stop()
            except Exception: pass
            try: Window.close()
            except Exception: pass
        Clock.schedule_once(_stop, 0); return True
    def on_pause(self): return True
    def on_stop(self):
        try:
            if self.ui is not None: self.ui.stop_play()
        except Exception: pass


if __name__ == "__main__":
    DijitalIkizApp().run()