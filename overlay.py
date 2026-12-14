"""The arc reactor that glides onto the screen when Jarvis is called."""
import ctypes
import math
import queue
import tkinter as tk

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageTk

KEY = (1, 2, 3)  # this colour is see-through
FRAMES, COILS = 24, 10
COLOURS = {"blue": (95, 215, 255), "gold": (255, 185, 60)}
SPEED = {"listening": 0.4, "thinking": 1.6, "speaking": 0.8, "waiting": 0.3}


def draw_reactor(size: int, turn: float, colour) -> Image.Image:
    """turn runs 0..1 over one coil spacing, so the animation loops smoothly."""
    s = size * 2
    c, image = s / 2, Image.new("RGB", (s, s), (4, 11, 17))
    d = ImageDraw.Draw(image)

    def ring(radius, width, shade):
        r = radius * c
        d.ellipse((c - r, c - r, c + r, c + r), outline=tuple(int(v * shade) for v in colour),
                  width=max(1, int(width * c)))

    step = 360 / COILS
    ring(0.97, 0.015, 0.45)
    for i in range(COILS):
        a = (i + turn) * step
        d.arc((c * 0.1, c * 0.1, c * 1.9, c * 1.9), a, a + step * 0.62, fill=colour, width=int(c * 0.10))
        b = (i - turn) * step
        points = [(0.50, b + 3), (0.74, b + 5), (0.74, b + step - 5), (0.50, b + step - 3)]
        d.polygon([(c + c * r * math.cos(math.radians(t)), c + c * r * math.sin(math.radians(t)))
                   for r, t in points], fill=tuple(int(v * 0.55) for v in colour), outline=colour)
    ring(0.44, 0.03, 1)
    r = c * 0.33
    d.ellipse((c - r, c - r, c + r, c + r), fill=tuple(int(170 + v / 3) for v in colour))
    image = ImageChops.add(image, image.filter(ImageFilter.GaussianBlur(s / 22)))
    image = image.resize((size, size), Image.LANCZOS)
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).ellipse((1, 1, size - 2, size - 2), fill=255)
    return Image.composite(image, Image.new("RGB", (size, size), KEY), mask)


class Overlay:
    def __init__(self, on_click):
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except (AttributeError, OSError):
            pass
        self.root = tk.Tk()
        self.root.withdraw()
        self.commands = queue.Queue()
        self.size = int(170 * self.root.winfo_fpixels("1i") / 96)
        self.state, self.shown, self.phase, self.time = "idle", 0.0, 0.0, 0.0
        self.images = {name: [ImageTk.PhotoImage(draw_reactor(self.size, i / FRAMES, rgb), master=self.root)
                              for i in range(FRAMES)] for name, rgb in COLOURS.items()}
        key = "#%02x%02x%02x" % KEY
        self.win = tk.Toplevel(self.root, bg=key)
        self.win.withdraw()
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True, "-transparentcolor", key)
        self.label = tk.Label(self.win, bg=key, bd=0, cursor="hand2", image=self.images["blue"][0])
        self.label.pack()
        self.label.bind("<Button-1>", lambda _: on_click())
        self.win.update_idletasks()
        self._never_take_focus()

    def _never_take_focus(self):
        user32 = ctypes.WinDLL("user32")
        user32.GetParent.argtypes, user32.GetParent.restype = [ctypes.c_void_p], ctypes.c_void_p
        user32.GetWindowLongPtrW.argtypes = [ctypes.c_void_p, ctypes.c_int]
        user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
        user32.SetWindowLongPtrW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_ssize_t]
        user32.SetWindowLongPtrW.restype = ctypes.c_ssize_t
        hwnd = user32.GetParent(self.win.winfo_id())
        style = user32.GetWindowLongPtrW(hwnd, -20)
        user32.SetWindowLongPtrW(hwnd, -20, style | 0x08000000 | 0x80)  # no-activate, tool window

    def set_state(self, state: str):
        """Safe to call from any thread."""
        self.commands.put(state)

    def quit(self):
        self.commands.put(None)

    def run(self):
        self._tick()
        self.root.mainloop()

    def _tick(self):
        while True:
            try:
                state = self.commands.get_nowait()
            except queue.Empty:
                break
            if state is None:
                self.root.destroy()
                return
            self.state = state
        visible = self.state != "idle"
        before = self.shown
        self.shown = min(1.0, before + 0.09) if visible else max(0.0, before - 0.09)
        if self.shown:
            self._paint()
            if not before:
                self.win.deiconify()
                self.win.attributes("-topmost", True)
        elif before:
            self.win.withdraw()
        self.root.after(33 if self.shown or visible else 100, self._tick)

    def _paint(self):
        self.time += 0.033
        self.phase = (self.phase + SPEED.get(self.state, 0.6)) % FRAMES
        self.label.configure(image=self.images["gold" if self.state == "waiting" else "blue"][int(self.phase)])
        ease = 1 - (1 - self.shown) ** 3
        rise = (self.size * 1.5) * ease + math.sin(self.time * 2.4) * self.size * 0.04
        x = (self.root.winfo_screenwidth() - self.size) // 2
        self.win.geometry(f"{self.size}x{self.size}+{x}+{int(self.root.winfo_screenheight() - rise)}")
        self.win.attributes("-alpha", 0.97 * ease)
