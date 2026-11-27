"""Epic Seven Secret Shop refresh bot (Windows, Steam client, fullscreen).

  python e7_shop_bot.py                open the app (asks for administrator)
  python e7_shop_bot.py capture NAME   save one template image
  python e7_shop_bot.py check          show what the bot sees (no clicking)
  python e7_shop_bot.py run            start the bot
Use the app: the typed commands below do not ask for administrator.
Stop: press your stop key (default 1), or slam the mouse into the top-left corner of the screen.
"""
import colorsys
import ctypes
import json
import queue
import subprocess
import sys
import threading
import time
import traceback
from pathlib import Path

import cv2
import numpy as np

MAX_REFRESHES = 20
THRESHOLD = 0.90
MAX_COLOR_DIFF = 18
ROW_TOLERANCE = 0.07
CLICK_PAUSE = 0.5
BETWEEN_BUYS = 0.6
AFTER_REFRESH = 1.3
AFTER_SCROLL = 0.5
TIMEOUT = 6.0
SCROLL_X = 0.70
SCROLL_FROM_Y = 0.75
SCROLL_TO_Y = 0.30

ITEMS = {"covenant": "Covenant Bookmarks", "mystic": "Mystic Medals"}
TEMPLATE_NAMES = [f"{k}_{part}" for k in ITEMS for part in ("icon", "price", "confirm")]
TEMPLATE_NAMES += ["refresh_button", "refresh_confirm"]

FROZEN = getattr(sys, "frozen", False)
HERE = Path(sys.executable if FROZEN else __file__).resolve().parent
TEMPLATE_DIR = HERE / "templates"
SCROLL_FILE = HERE / "scroll.json"
CLICKS_FILE = HERE / "clicks.json"
SETTINGS_FILE = HERE / "settings.json"


class StopBot(Exception):
    pass


def find_all(screen, template):
    """Return [(center_x, center_y, score)], sorted top to bottom."""
    h, w = template.shape[:2]
    result = cv2.matchTemplate(screen, template, cv2.TM_CCOEFF_NORMED)
    ys, xs = np.where(result >= THRESHOLD)
    candidates = sorted(zip(result[ys, xs], xs, ys), reverse=True)
    kept = []
    for score, x, y in candidates:
        if any(abs(x - kx) < w // 2 and abs(y - ky) < h // 2 for kx, ky, _ in kept):
            continue
        patch = screen[y:y + h, x:x + w]
        if cv2.absdiff(patch, template).mean() > MAX_COLOR_DIFF:
            continue
        kept.append((int(x), int(y), float(score)))
    return sorted([(x + w // 2, y + h // 2, s) for x, y, s in kept], key=lambda m: m[1])


def resize(template, scale):
    if scale == 1.0:
        return template
    return cv2.resize(template, None, fx=scale, fy=scale,
                      interpolation=cv2.INTER_AREA if scale < 1 else cv2.INTER_CUBIC)


def best_match(screen, template):
    """Closest match at any size from 50% to 200%: (score, scale, color_diff, x, y, w, h)."""
    best = (-1.0, 1.0, 255.0, 0, 0, 0, 0)

    def attempt(scale):
        nonlocal best
        t = resize(template, scale)
        h, w = t.shape[:2]
        if h < 8 or w < 8 or h > screen.shape[0] or w > screen.shape[1]:
            return
        _, score, _, (x, y) = cv2.minMaxLoc(cv2.matchTemplate(screen, t, cv2.TM_CCOEFF_NORMED))
        if score > best[0]:
            diff = float(cv2.absdiff(screen[y:y + h, x:x + w], t).mean())
            best = (float(score), scale, diff, x, y, w, h)

    attempt(1.0)
    if best[0] < 0.97:
        for percent in range(50, 201, 5):
            attempt(percent / 100)
        center = best[1]
        for step in range(-4, 5):
            attempt(round(center + step / 100, 2))
    return best


def calibrate(screen, templates):
    """Use the Refresh button to work out whether the pictures need resizing."""
    score, scale, diff, x, y, w, h = best_match(screen, templates["refresh_button"])
    if score >= THRESHOLD and diff <= MAX_COLOR_DIFF:
        print(f"Found Refresh (match {score:.2f}, picture size {scale:.0%})")
        return {n: resize(t, scale) for n, t in templates.items()}
    debug = screen.copy()
    cv2.rectangle(debug, (x, y), (x + w, y + h), (0, 0, 255), 3)
    cv2.imwrite(str(HERE / "debug_refresh.png"), debug)
    if screen.std() < 3:
        why = "The screenshot is blank. Try borderless/windowed mode."
    elif score >= THRESHOLD:
        why = "The shape matches but the colors differ (dimmed, HDR, or edited picture?)."
    else:
        why = "Nothing on screen looks enough like refresh_button.png."
    raise StopBot(f"Can't find Refresh. {why}\n  best match {score:.2f} (need {THRESHOLD}), "
                  f"color difference {diff:.0f} (max {MAX_COLOR_DIFF})\n"
                  "  Open debug_refresh.png: the red box is the closest thing it saw.")


def find_wanted(screen, templates):
    """Items whose icon AND matching price button are on the same row."""
    found = []
    max_gap = screen.shape[0] * ROW_TOLERANCE
    for key in ITEMS:
        buttons = find_all(screen, templates[f"{key}_price"])
        for ix, iy, _ in find_all(screen, templates[f"{key}_icon"]):
            row = [b for b in buttons if b[0] > ix and abs(b[1] - iy) <= max_gap]
            if row:
                best = min(row, key=lambda b: abs(b[1] - iy))
                found.append((key, best[0], best[1]))
    return sorted(found, key=lambda f: f[2])


def find_template(name):
    """Find NAME.png in templates/, next to the script, or in a folder next to it."""
    folders = [TEMPLATE_DIR, HERE] + sorted(d for d in HERE.iterdir() if d.is_dir())
    for folder in folders:
        for filename in (f"{name}.png", f"{name}.png.png"):
            if (folder / filename).is_file():
                return folder / filename
    return None


def read_template(name):
    path = find_template(name)
    if path is None:
        return None
    return cv2.imdecode(np.fromfile(str(path), np.uint8), cv2.IMREAD_COLOR)


def load_templates():
    templates = {n: read_template(n) for n in TEMPLATE_NAMES}
    missing = [n for n, img in templates.items() if img is None]
    if missing:
        sys.exit(f"Missing pictures: {', '.join(missing)}\nPut them in: {TEMPLATE_DIR}")
    return templates


def grab_screen():
    """Screenshot of the main monitor using Windows itself (no Pillow/pyscreeze)."""
    if sys.platform != "win32":
        raise RuntimeError("Screen capture only works on Windows")
    from ctypes import wintypes as wt
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)

    def api(dll, name, result, *args):
        f = getattr(dll, name)
        f.restype, f.argtypes = result, args
        return f

    get_dc = api(user32, "GetDC", wt.HDC, wt.HWND)
    release_dc = api(user32, "ReleaseDC", ctypes.c_int, wt.HWND, wt.HDC)
    metric = api(user32, "GetSystemMetrics", ctypes.c_int, ctypes.c_int)
    make_dc = api(gdi32, "CreateCompatibleDC", wt.HDC, wt.HDC)
    make_bmp = api(gdi32, "CreateCompatibleBitmap", wt.HBITMAP, wt.HDC, ctypes.c_int, ctypes.c_int)
    select = api(gdi32, "SelectObject", wt.HGDIOBJ, wt.HDC, wt.HGDIOBJ)
    blit = api(gdi32, "BitBlt", wt.BOOL, wt.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int,
               ctypes.c_int, wt.HDC, ctypes.c_int, ctypes.c_int, wt.DWORD)
    get_bits = api(gdi32, "GetDIBits", ctypes.c_int, wt.HDC, wt.HBITMAP, wt.UINT, wt.UINT,
                   ctypes.c_void_p, ctypes.c_void_p, wt.UINT)
    delete_obj = api(gdi32, "DeleteObject", wt.BOOL, wt.HGDIOBJ)
    delete_dc = api(gdi32, "DeleteDC", wt.BOOL, wt.HDC)

    class Header(ctypes.Structure):
        _fields_ = [("size", wt.DWORD), ("width", wt.LONG), ("height", wt.LONG),
                    ("planes", wt.WORD), ("bits", wt.WORD), ("compression", wt.DWORD),
                    ("image_size", wt.DWORD), ("xppm", wt.LONG), ("yppm", wt.LONG),
                    ("used", wt.DWORD), ("important", wt.DWORD)]

    w, h = metric(0), metric(1)
    screen_dc = get_dc(None)
    memory_dc = make_dc(screen_dc)
    bitmap = make_bmp(screen_dc, w, h)
    try:
        old = select(memory_dc, bitmap)
        copied = blit(memory_dc, 0, 0, w, h, screen_dc, 0, 0, 0x00CC0020 | 0x40000000)
        select(memory_dc, old)
        header = Header(ctypes.sizeof(Header), w, -h, 1, 32, 0)
        info = ctypes.create_string_buffer(bytes(header), ctypes.sizeof(Header) + 16)
        pixels = np.empty((h, w, 4), np.uint8)
        lines = get_bits(memory_dc, bitmap, 0, h, pixels.ctypes.data, info, 0)
        if not copied or lines != h:
            raise RuntimeError("Windows could not capture the screen (is the PC locked?)")
        return pixels[:, :, :3].copy()
    finally:
        delete_obj(bitmap)
        delete_dc(memory_dc)
        release_dc(None, screen_dc)


def load_stop_key():
    """Return (display name, Windows key codes). The default is 1, including numpad 1."""
    try:
        data = json.loads(SETTINGS_FILE.read_text())
        return str(data["stop_name"]), (int(data["stop_vk"]),)
    except (OSError, ValueError, KeyError, TypeError):
        return "1", (0x31, 0x61)


def save_stop_key(name, code):
    SETTINGS_FILE.write_text(json.dumps({"stop_name": name, "stop_vk": code}))


def stop_pressed():
    if sys.platform != "win32":
        return False
    states = [ctypes.windll.user32.GetAsyncKeyState(k) for k in load_stop_key()[1]]
    return any(state & 0x8001 for state in states)


class Desktop:
    def __init__(self):
        if sys.platform == "win32":
            try:
                ctypes.windll.shcore.SetProcessDpiAwareness(2)
            except Exception:
                ctypes.windll.user32.SetProcessDPIAware()
        import pyautogui
        pyautogui.FAILSAFE = True
        self.gui = pyautogui

    def check_stop(self):
        if stop_pressed():
            raise StopBot("Stop key pressed")

    def sleep(self, seconds):
        end = time.time() + seconds
        while time.time() < end:
            self.check_stop()
            time.sleep(0.05)

    def grab(self):
        return grab_screen()

    def click(self, x, y):
        self.check_stop()
        self.gui.moveTo(x, y, duration=0.15)
        self.gui.mouseDown()
        time.sleep(0.08)
        self.gui.mouseUp()
        w, h = self.gui.size()
        self.gui.moveTo(w // 2, int(h * 0.04))
        self.sleep(CLICK_PAUSE)

    def scroll_down(self):
        self.check_stop()
        w, h = self.gui.size()
        (x1, y1), (x2, y2) = load_scroll()
        self.gui.moveTo(int(w * x1), int(h * y1), duration=0.15)
        self.gui.mouseDown()
        try:
            time.sleep(0.15)
            self.gui.moveTo(int(w * x2), int(h * y2), duration=0.5)
            time.sleep(0.2)
        finally:
            self.gui.mouseUp()
        self.sleep(AFTER_SCROLL)


def load_scroll():
    """Drag start and end, as fractions of the screen."""
    try:
        data = json.loads(SCROLL_FILE.read_text())
        return data["start"], data["end"]
    except (OSError, ValueError, KeyError):
        return (SCROLL_X, SCROLL_FROM_Y), (SCROLL_X, SCROLL_TO_Y)


def load_clicks():
    """Where to click inside each price picture, as fractions of its size."""
    try:
        return json.loads(CLICKS_FILE.read_text())
    except (OSError, ValueError):
        return {}


def click_point(x, y, template, spot):
    """Turn a match center plus a saved spot into screen coordinates."""
    h, w = template.shape[:2]
    return int(round(x + (spot[0] - 0.5) * w)), int(round(y + (spot[1] - 0.5) * h))


def pick_buy_spot(key):
    image = read_template(f"{key}_price")
    if image is None:
        print(f"{key}_price.png is missing")
        return
    h, w = image.shape[:2]
    zoom = min(3.0, 1200 / w, 700 / h)
    shown = cv2.resize(image, None, fx=zoom, fy=zoom)
    picked = []

    def on_mouse(event, x, y, flags, param):
        if event == cv2.EVENT_LBUTTONDOWN:
            picked[:] = [(x, y)]

    title = f"{ITEMS[key]}: click the middle of the buy button, then press enter".lower()
    cv2.namedWindow(title)
    cv2.setWindowProperty(title, cv2.WND_PROP_TOPMOST, 1)
    cv2.setMouseCallback(title, on_mouse)
    print(title)
    while True:
        view = shown.copy()
        if picked:
            cv2.drawMarker(view, picked[0], (0, 0, 255), cv2.MARKER_CROSS, 30, 3)
        cv2.imshow(title, view)
        pressed = cv2.waitKey(30) & 0xFF
        if pressed == 13 and picked:
            break
        if pressed == 27 or cv2.getWindowProperty(title, cv2.WND_PROP_VISIBLE) < 1:
            cv2.destroyAllWindows()
            print("Cancelled")
            return
    cv2.destroyAllWindows()
    clicks = load_clicks()
    clicks[key] = (picked[0][0] / shown.shape[1], picked[0][1] / shown.shape[0])
    CLICKS_FILE.write_text(json.dumps(clicks))
    print("Saved.")


class Bot:
    def __init__(self, device, templates):
        self.device = device
        self.t = templates
        self.clicks = {}
        self.bought = {k: 0 for k in ITEMS}
        self.refreshes = 0

    def wait_for(self, name):
        end = time.time() + TIMEOUT
        while True:
            matches = find_all(self.device.grab(), self.t[name])
            if matches:
                return matches[0]
            if time.time() >= end:
                raise StopBot(f"Timed out waiting for '{name}'")
            self.device.sleep(0.25)

    def wait_gone(self, name):
        end = time.time() + TIMEOUT
        while find_all(self.device.grab(), self.t[name]):
            if time.time() >= end:
                raise StopBot(f"'{name}' did not disappear")
            self.device.sleep(0.25)

    def wait_for_confirm(self, key):
        """Wait for the popup, and require THIS item's price to be the best match."""
        match = self.wait_for(f"{key}_confirm")
        self.device.sleep(0.3)
        screen = self.device.grab()
        scores = {k: max((m[2] for m in find_all(screen, self.t[f"{k}_confirm"])), default=0)
                  for k in ITEMS}
        others = max(v for k, v in scores.items() if k != key)
        if scores[key] <= others:
            raise StopBot(f"Confirm price doesn't look like {ITEMS[key]}; not clicking")
        return self.wait_for(f"{key}_confirm")

    def buy(self, key, x, y):
        print(f"  Buying {ITEMS[key]}")
        spot = self.clicks.get(key, (0.5, 0.5))
        bx_click, by_click = click_point(x, y, self.t[f"{key}_price"], spot)
        print(f"  Clicking Buy at ({bx_click}, {by_click})")
        self.device.click(bx_click, by_click)
        cx, cy, _ = self.wait_for_confirm(key)
        self.device.click(cx, cy)
        self.wait_gone(f"{key}_confirm")
        self.device.sleep(BETWEEN_BUYS)
        for k, bx, by in find_wanted(self.device.grab(), self.t):
            if k == key and abs(bx - x) < 15 and abs(by - y) < 15:
                raise StopBot("Row still shows as buyable after confirming; check the game")
        self.bought[key] += 1

    def buy_visible(self):
        while True:
            wanted = find_wanted(self.device.grab(), self.t)
            if not wanted:
                return
            self.buy(*wanted[0])

    def process_shop(self):
        self.wait_for("refresh_button")
        self.buy_visible()
        self.device.scroll_down()
        self.buy_visible()

    def refresh(self):
        x, y, _ = self.wait_for("refresh_button")
        self.device.click(x, y)
        x, y, _ = self.wait_for("refresh_confirm")
        self.device.click(x, y)
        self.wait_gone("refresh_confirm")
        self.refreshes += 1
        self.device.sleep(AFTER_REFRESH)

    def run(self):
        while True:
            self.process_shop()
            if self.refreshes >= MAX_REFRESHES:
                return
            self.refresh()
            print(f"Refresh {self.refreshes}/{MAX_REFRESHES}")

    def summary(self):
        print(f"\nRefreshes: {self.refreshes} (about {self.refreshes * 3} skystones)")
        for key, name in ITEMS.items():
            print(f"{name}: {self.bought[key]} purchase(s)")


def countdown():
    for i in range(5, 0, -1):
        print(f"Switch to the game... {i}")
        time.sleep(1)


def capture(name):
    if name not in TEMPLATE_NAMES:
        sys.exit("NAME must be one of: " + ", ".join(TEMPLATE_NAMES))
    device = Desktop()
    countdown()
    shot = device.grab()
    title = "drag a box, press enter (c cancels)"
    cv2.namedWindow(title, cv2.WINDOW_NORMAL)
    cv2.setWindowProperty(title, cv2.WND_PROP_FULLSCREEN, cv2.WINDOW_FULLSCREEN)
    x, y, w, h = cv2.selectROI(title, shot, showCrosshair=False)
    cv2.destroyAllWindows()
    if w == 0 or h == 0:
        sys.exit("Cancelled")
    TEMPLATE_DIR.mkdir(exist_ok=True)
    if not cv2.imwrite(str(TEMPLATE_DIR / f"{name}.png"), shot[y:y + h, x:x + w]):
        sys.exit("Could not save the template")
    clicks = load_clicks()
    if name.endswith("_price") and clicks.pop(name.split("_")[0], None):
        CLICKS_FILE.write_text(json.dumps(clicks))
    print(f"Saved templates/{name}.png")


def check():
    device = Desktop()
    countdown()
    screen = device.grab()
    out = screen.copy()
    for name in TEMPLATE_NAMES:
        template = read_template(name)
        if template is None:
            print(f"{name}: not captured")
            continue
        score, scale, diff = best_match(screen, template)[:3]
        print(f"{name}: closest {score:.2f} at size {scale:.0%}, color difference {diff:.0f}")
        matches = find_all(screen, resize(template, scale))
        template = resize(template, scale)
        print(f"{name}: {len(matches)} match(es) " + ", ".join(f"{m[2]:.2f}" for m in matches))
        h, w = template.shape[:2]
        for x, y, _ in matches:
            cv2.rectangle(out, (x - w // 2, y - h // 2), (x + w // 2, y + h // 2), (0, 255, 0), 2)
            cv2.putText(out, name, (x - w // 2, y - h // 2 - 5),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)
    cv2.imwrite(str(HERE / "check_result.png"), out)
    print("Open check_result.png to see the boxes.")


def beep():
    if sys.platform == "win32":
        import winsound
        winsound.Beep(1000, 250)


def set_scroll():
    device = Desktop()
    w, h = device.gui.size()
    points = {}
    for key, label in (("start", "where the drag STARTS"), ("end", "where the drag ENDS")):
        print(f"\nSwitch to the shop and hold the mouse still {label}.")
        for i in range(6, 0, -1):
            print(f"  saving in {i}...")
            time.sleep(1)
        x, y = device.gui.position()
        points[key] = (x / w, y / h)
        print(f"  Saved {key}: ({x}, {y})")
        beep()
    SCROLL_FILE.write_text(json.dumps(points))
    print("Saved. Use 't' to try it.")


def test_mouse():
    """Moves the mouse in a square, then does one drag. Never clicks a button."""
    device = Desktop()
    countdown()
    w, h = device.gui.size()
    before = device.gui.position()
    for fx, fy in ((0.3, 0.3), (0.7, 0.3), (0.7, 0.7), (0.3, 0.7)):
        device.gui.moveTo(int(w * fx), int(h * fy), duration=0.4)
    after = device.gui.position()
    print(f"Mouse position: before {tuple(before)}, after {tuple(after)}")
    stop_pressed()
    try:
        device.scroll_down()
        print("Drag finished. Did the shop list scroll?")
    except StopBot as e:
        print(f"Stopped: {e}")


def run():
    templates = load_templates()
    device = Desktop()
    for key in ITEMS:
        if key not in load_clicks():
            print(f"First, mark the Buy button for {ITEMS[key]}.")
            pick_buy_spot(key)
        if key not in load_clicks():
            print("Not running: the Buy spot was not set.")
            return
    bot = Bot(device, templates)
    bot.clicks = load_clicks()
    countdown()
    print(f"Looking for the shop's Refresh button... (press {load_stop_key()[0]} to stop)")
    stop_pressed()
    try:
        bot.t = calibrate(device.grab(), templates)
        bot.run()
        print("Reached MAX_REFRESHES.")
    except (StopBot, KeyboardInterrupt, device.gui.FailSafeException) as e:
        print(f"Stopped: {e}")
        try:
            cv2.imwrite(str(HERE / "last_screen.png"), device.grab())
        except Exception:
            pass
    finally:
        bot.summary()


def ensure_admin():
    """The game runs as administrator, so Windows drops clicks from normal programs."""
    if sys.platform != "win32" or ctypes.windll.shell32.IsUserAnAdmin():
        return
    exe = Path(sys.executable)
    windowless = exe.with_name("pythonw.exe")
    if windowless.exists():
        exe = windowless
    params = "" if FROZEN else subprocess.list2cmdline([str(Path(__file__).resolve())])
    if ctypes.windll.shell32.ShellExecuteW(None, "runas", str(exe), params, str(HERE), 1) <= 32:
        ctypes.windll.user32.MessageBoxW(None, "administrator access was not granted.",
                                         "itu's bot #1", 0x10)
    sys.exit()


BG, CARD, SOFT, SOFT_HOVER = "#05070d", "#0b101c", "#10182a", "#172340"
BORDER, BORDER_HOVER = "#1d2b4d", "#3b6cff"
BLUE, BLUE_HOVER, TEXT, MUTED = "#1f4fd8", "#2b62f5", "#dce6ff", "#6f7fa6"
TAB_TITLE = "dont touch (if you dont know what youre doing).."
TITLE = "itu's bot #1"


class LogWriter:
    """Sends print() output to the app; the window is only touched by its own thread."""
    def __init__(self, messages):
        self.messages = messages

    def write(self, text):
        if text:
            self.messages.put(text)

    def flush(self):
        pass


class RoundButton:
    """A button with rounded corners, drawn on a canvas."""
    def __init__(self, tk, parent, text, command, width, height, scale,
                 fill=SOFT, hover=SOFT_HOVER, color=TEXT, size=10,
                 border=BORDER, border_hover=BORDER_HOVER):
        self.border, self.border_hover = border, border_hover
        self.text, self.command = text, command
        self.fill, self.hover, self.color = fill, hover, color
        self.font = ("Segoe UI", size, "bold")
        self.width, self.height = int(width * scale), int(height * scale)
        self.radius = int(10 * scale)
        self.enabled, self.inside = True, False
        self.canvas = tk.Canvas(parent, width=self.width, height=self.height,
                                bg=parent["bg"], highlightthickness=0, bd=0, cursor="hand2")
        self.canvas.bind("<Enter>", lambda e: self.set_inside(True))
        self.canvas.bind("<Leave>", lambda e: self.set_inside(False))
        self.canvas.bind("<ButtonRelease-1>", self.click)
        self.draw()

    def draw(self):
        w, h = self.width - 1, self.height - 1
        r = min(self.radius, h // 2)
        points = [r, 0, r, 0, w - r, 0, w - r, 0, w, 0, w, r, w, r, w, h - r, w, h - r,
                  w, h, w - r, h, w - r, h, r, h, r, h, 0, h, 0, h - r, 0, h - r,
                  0, r, 0, r, 0, 0]
        active = self.inside and self.enabled
        self.canvas.delete("all")
        self.canvas.create_polygon(points, smooth=True,
                                   fill=self.hover if active else self.fill,
                                   outline=self.border_hover if active else self.border)
        self.canvas.create_text(self.width // 2, self.height // 2, text=self.text,
                                font=self.font, fill=self.color if self.enabled else MUTED)

    def set_inside(self, inside):
        self.inside = inside
        self.draw()

    def set_text(self, text):
        self.text = text
        self.draw()

    def set_enabled(self, enabled):
        self.enabled = enabled
        self.draw()

    def click(self, event):
        inside = 0 <= event.x <= self.width and 0 <= event.y <= self.height
        if self.enabled and inside:
            self.command()


class App:
    def __init__(self, root):
        import tkinter as tk
        self.tk, self.root = tk, root
        self.scale = root.winfo_fpixels("1i") / 96
        self.messages = queue.Queue()
        self.worker = None
        self.waiting_for_key = False
        self.tab_open = False
        self.buttons = []
        root.title(TITLE)
        root.configure(bg=BG)
        root.resizable(False, False)
        sys.stdout = sys.stderr = LogWriter(self.messages)

        body = tk.Frame(root, bg=BG)
        body.pack(padx=self.px(24), pady=self.px(18))

        title = tk.Frame(body, bg=BG)
        title.pack()
        self.letters = []
        for character in TITLE:
            letter = tk.Label(title, text=character, bg=BG, bd=0, padx=0,
                              font=("Segoe UI", 24, "bold"))
            letter.pack(side="left")
            self.letters.append(letter)
        self.hue = 0.0
        self.animate_title()
        self.status = tk.Label(body, bg=BG, fg=MUTED, font=("Segoe UI", 10),
                               wraplength=self.px(360))
        self.status.pack(pady=(0, self.px(12)))

        card = tk.Frame(body, bg=CARD)
        card.pack(fill="x")
        card.columnconfigure(0, weight=1)
        for row, label in enumerate(("redo", "stop key (for when shi goes south)")):
            tk.Label(card, text=label, bg=CARD, fg=TEXT, font=("Segoe UI", 10)).grid(
                row=row, column=0, sticky="w", padx=self.px(14), pady=self.px(9))
        self.limit = tk.StringVar(value=str(MAX_REFRESHES))
        tk.Spinbox(card, from_=1, to=9999, textvariable=self.limit, width=8, bg=SOFT, fg=TEXT,
                   insertbackground=TEXT, buttonbackground=SOFT, relief="flat", bd=0,
                   highlightthickness=0, justify="center", font=("Segoe UI", 12)).grid(
            row=0, column=1, padx=self.px(14), ipady=self.px(4))
        self.key_button = self.button(card, load_stop_key()[0].lower(), self.change_stop_key, 96, 32)
        self.key_button.canvas.grid(row=1, column=1, padx=self.px(14), pady=self.px(6))

        self.button(body, "start", self.start_run, 360, 48, fill=BLUE, hover=BLUE_HOVER,
                    color="#ffffff", size=13, border=BLUE_HOVER,
                    border_hover="#8fb0ff").canvas.pack(pady=self.px(14))

        self.log = tk.Text(body, bg=CARD, fg=MUTED, relief="flat", bd=0, highlightthickness=0,
                           width=44, height=8, wrap="word", font=("Segoe UI", 9),
                           padx=self.px(10), pady=self.px(8), state="disabled")
        self.log.pack(fill="x")

        self.tab_button = self.button(body, "+  " + TAB_TITLE, self.toggle_tab, 360, 34,
                                      fill=BG, hover=CARD, color=MUTED, size=8)
        self.tab_button.canvas.pack(pady=(self.px(10), 0))
        self.tab = tk.Frame(body, bg=BG)
        actions = [("check (no clicking)", check, True),
                   ("test mouse and drag", test_mouse, True),
                   ("set buy click spots", self.set_buy_spots, False),
                   ("set drag points", set_scroll, True)]
        for i, (label, job, hide) in enumerate(actions):
            button = self.button(self.tab, label,
                                 lambda j=job, h=hide: self.start(j, h), 176, 38)
            button.canvas.grid(row=i // 2, column=i % 2, padx=self.px(2), pady=self.px(3))

        self.refresh_status()
        self.poll()

    def animate_title(self):
        self.hue = (self.hue + 0.008) % 1.0
        for i, letter in enumerate(self.letters):
            rgb = colorsys.hsv_to_rgb((self.hue + i / len(self.letters)) % 1.0, 0.75, 1.0)
            letter.config(fg="#%02x%02x%02x" % tuple(int(v * 255) for v in rgb))
        self.root.after(50, self.animate_title)

    def px(self, value):
        return int(value * self.scale)

    def button(self, parent, text, command, width, height, **style):
        button = RoundButton(self.tk, parent, text, command, width, height,
                             self.scale, **style)
        self.buttons.append(button)
        return button

    def toggle_tab(self):
        self.tab_open = not self.tab_open
        if self.tab_open:
            self.tab.pack(pady=(self.px(4), 0))
        else:
            self.tab.pack_forget()
        self.tab_button.set_text(("-  " if self.tab_open else "+  ") + TAB_TITLE)

    def change_stop_key(self):
        self.waiting_for_key = True
        self.key_button.set_text("press a key...")
        self.root.focus_force()
        self.root.bind_all("<KeyPress>", self.key_chosen)

    def key_chosen(self, event):
        self.root.unbind_all("<KeyPress>")
        self.waiting_for_key = False
        name = event.keysym.upper() if len(event.keysym) == 1 else event.keysym
        save_stop_key(name, event.keycode)
        self.key_button.set_text(name.lower())
        print(f"Stop key set to {name}")
        return "break"

    def refresh_status(self):
        missing = [n for n in TEMPLATE_NAMES if find_template(n) is None]
        if missing:
            self.status.config(text="missing pictures: " + ", ".join(missing))
        else:
            self.status.config(text="ready to go")

    def set_buy_spots(self):
        for key in ITEMS:
            pick_buy_spot(key)

    def start_run(self):
        global MAX_REFRESHES
        try:
            count = int(self.limit.get())
            if count < 1:
                raise ValueError
        except ValueError:
            print("Redo must be a whole number, 1 or more.")
            return
        MAX_REFRESHES = count
        self.start(run, True)

    def start(self, job, hide):
        if self.waiting_for_key or (self.worker and self.worker.is_alive()):
            return
        for button in self.buttons:
            button.set_enabled(False)
        if hide:
            self.root.iconify()

        def work():
            try:
                job()
            except SystemExit as e:
                print(e)
            except Exception:
                traceback.print_exc()

        self.worker = threading.Thread(target=work, daemon=True)
        self.worker.start()
        self.watch(hide)

    def watch(self, hidden):
        if self.worker.is_alive():
            self.root.after(200, self.watch, hidden)
            return
        for button in self.buttons:
            button.set_enabled(True)
        self.refresh_status()
        if hidden:
            self.root.deiconify()

    def poll(self):
        while not self.messages.empty():
            self.log.config(state="normal")
            self.log.insert("end", self.messages.get().lower())
            self.log.see("end")
            self.log.config(state="disabled")
        self.root.after(100, self.poll)


def dark_title_bar(root):
    if sys.platform != "win32":
        return
    try:
        root.update()
        window = ctypes.windll.user32.GetParent(root.winfo_id())
        enabled = ctypes.c_int(1)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(window, 20, ctypes.byref(enabled), 4)
    except (OSError, AttributeError):
        pass


def gui():
    ensure_admin()
    try:
        if sys.platform == "win32":
            Desktop()
        import tkinter as tk
        root = tk.Tk()
        App(root)
        dark_title_bar(root)
        root.mainloop()
    except Exception:
        error = traceback.format_exc()
        if sys.platform == "win32":
            ctypes.windll.user32.MessageBoxW(None, error.lower(), "itu's bot #1", 0x10)
        else:
            raise


if __name__ == "__main__":
    args = sys.argv[1:]
    if not args:
        gui()
    elif len(args) == 2 and args[0] == "capture":
        capture(args[1])
    elif args == ["check"]:
        check()
    elif args == ["run"]:
        run()
    else:
        print(__doc__)
