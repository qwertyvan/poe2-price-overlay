"""Draws the overlay as a Path of Exile 2 style item box. Windows only, standard library only.

The frame is drawn here with GDI+. Item and orb pictures are not part of this project: they are
loaded from the game's own image server while the overlay runs (see Trade.picture).
"""
import ctypes
import math
from ctypes import wintypes

gdip = ctypes.WinDLL("gdiplus")
gdi32 = ctypes.WinDLL("gdi32")
user32 = ctypes.WinDLL("user32")

NAME = {  # item name colours, as in the game
    "Normal": 0xC8C8C8, "Magic": 0x8C8CFF, "Rare": 0xF7F07A, "Unique": 0xD07A3A, "Currency": 0xC3B48E,
}
PLATE = {  # the tint of the header behind the name
    "Normal": 0x3A3835, "Magic": 0x23264F, "Rare": 0x4A3F17, "Unique": 0x54290F, "Currency": 0x3B3222,
}
VERDICT = {"sell": 0x93D977, "maybe": 0xE9C662, "skip": 0x9C9486, "info": 0xD9C9A3, "error": 0xDE6A50}
WORD = {"sell": "Sell", "maybe": "Maybe", "skip": "Skip"}
TEXT, DIM, FLAVOUR = 0xE6DCC6, 0x9C9486, 0xC98A52
GOLD, BRONZE, DARK = 0xC9A86A, 0x7A5C33, 0x2B2116


class PointF(ctypes.Structure):
    _fields_ = [("x", ctypes.c_float), ("y", ctypes.c_float)]


class RectF(ctypes.Structure):
    _fields_ = [("x", ctypes.c_float), ("y", ctypes.c_float), ("w", ctypes.c_float), ("h", ctypes.c_float)]


class StartupInput(ctypes.Structure):
    _fields_ = [("version", ctypes.c_uint32), ("callback", ctypes.c_void_p),
                ("no_thread", wintypes.BOOL), ("no_codecs", wintypes.BOOL)]


class BitmapInfo(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("width", wintypes.LONG), ("height", wintypes.LONG),
                ("planes", wintypes.WORD), ("bits", wintypes.WORD), ("compression", wintypes.DWORD),
                ("image", wintypes.DWORD), ("xppm", wintypes.LONG), ("yppm", wintypes.LONG),
                ("used", wintypes.DWORD), ("important", wintypes.DWORD), ("colours", wintypes.DWORD * 3)]


class Blend(ctypes.Structure):
    _fields_ = [("op", ctypes.c_byte), ("flags", ctypes.c_byte), ("alpha", ctypes.c_ubyte), ("format", ctypes.c_byte)]


for dll, names in ((gdi32, ("CreateCompatibleDC", "CreateDIBSection", "SelectObject")), (user32, ("GetDC",))):
    for name in names:
        getattr(dll, name).restype = ctypes.c_void_p
VP = ctypes.c_void_p
gdi32.CreateCompatibleDC.argtypes = [VP]
gdi32.CreateDIBSection.argtypes = [VP, VP, ctypes.c_uint, VP, VP, ctypes.c_uint32]
gdi32.SelectObject.argtypes = [VP, VP]
gdi32.DeleteObject.argtypes = gdi32.DeleteDC.argtypes = [VP]
user32.ReleaseDC.argtypes = [VP, VP]
user32.UpdateLayeredWindow.argtypes = [VP, VP, VP, VP, VP, VP, wintypes.DWORD, VP, wintypes.DWORD]

token = ctypes.c_void_p()
gdip.GdiplusStartup(ctypes.byref(token), ctypes.byref(StartupInput(1, None, False, False)), None)


def f(value):
    return ctypes.c_float(value)


def argb(rgb, alpha=255):
    return ctypes.c_uint32(int(alpha) << 24 | rgb)


def made(function, *args):
    """Call a GDI+ function whose last argument receives a new object."""
    out = ctypes.c_void_p()
    getattr(gdip, function)(*args, ctypes.byref(out))
    return out


class Canvas:
    """A see-through picture that GDI+ draws on and Windows can show directly."""

    def __init__(self, width, height):
        self.width, self.height = int(width), int(height)
        info = BitmapInfo(40, self.width, -self.height, 1, 32)
        bits = ctypes.c_void_p()
        self.dc = gdi32.CreateCompatibleDC(None)
        self.handle = gdi32.CreateDIBSection(self.dc, ctypes.byref(info), 0, ctypes.byref(bits), None, 0)
        self.before = gdi32.SelectObject(self.dc, self.handle)
        self.bitmap = made("GdipCreateBitmapFromScan0", self.width, self.height, self.width * 4, 0xE200B, bits)
        self.g = made("GdipGetImageGraphicsContext", self.bitmap)
        gdip.GdipSetSmoothingMode(self.g, 4)
        gdip.GdipSetTextRenderingHint(self.g, 4)
        gdip.GdipSetInterpolationMode(self.g, 7)
        gdip.GdipSetPixelOffsetMode(self.g, 4)

    def close(self):
        gdip.GdipDeleteGraphics(self.g)
        gdip.GdipDisposeImage(self.bitmap)
        gdi32.SelectObject(self.dc, self.before)
        gdi32.DeleteObject(self.handle)
        gdi32.DeleteDC(self.dc)

    def fill(self, x, y, w, h, colour, alpha=255):
        brush = made("GdipCreateSolidFill", argb(colour, alpha))
        gdip.GdipFillRectangle(self.g, brush, f(x), f(y), f(w), f(h))
        gdip.GdipDeleteBrush(brush)

    def fade(self, x, y, w, h, stops, vertical=False):
        """Fill with a gradient. stops: (position 0-1, colour, alpha)."""
        end = PointF(x, y + h) if vertical else PointF(x + w, y)
        brush = made("GdipCreateLineBrush", ctypes.byref(PointF(x, y)), ctypes.byref(end), argb(0), argb(0), 3)
        colours = (ctypes.c_uint32 * len(stops))(*[argb(c, a).value for _, c, a in stops])
        places = (ctypes.c_float * len(stops))(*[p for p, _, _ in stops])
        gdip.GdipSetLinePresetBlend(brush, colours, places, len(stops))
        gdip.GdipFillRectangle(self.g, brush, f(x), f(y), f(w), f(h))
        gdip.GdipDeleteBrush(brush)

    def shape(self, points, colour, alpha=255):
        brush = made("GdipCreateSolidFill", argb(colour, alpha))
        array = (PointF * len(points))(*[PointF(*p) for p in points])
        gdip.GdipFillPolygon(self.g, brush, array, len(points), 0)
        gdip.GdipDeleteBrush(brush)

    def curve(self, points, colour, width, alpha=255):
        pen = made("GdipCreatePen1", argb(colour, alpha), f(width), 2)
        array = (PointF * len(points))(*[PointF(*p) for p in points])
        gdip.GdipDrawBeziers(self.g, pen, array, len(points))
        gdip.GdipDeletePen(pen)

    def diamond(self, x, y, size, colour, alpha=255):
        self.shape([(x, y - size), (x + size, y), (x, y + size), (x - size, y)], colour, alpha)

    def frame(self, x, y, w, h, line, colour, alpha=255):
        for box in ((x, y, w, line), (x, y + h - line, w, line), (x, y + line, line, h - 2 * line),
                    (x + w - line, y + line, line, h - 2 * line)):
            self.fill(*box, colour, alpha)

    def picture(self, path, x, y, w, h, fit=True):
        """Draw an image file inside a box, keeping its shape."""
        image = made("GdipLoadImageFromFile", ctypes.c_wchar_p(str(path)))
        if not image:
            return False
        iw, ih = ctypes.c_uint(), ctypes.c_uint()
        gdip.GdipGetImageWidth(image, ctypes.byref(iw))
        gdip.GdipGetImageHeight(image, ctypes.byref(ih))
        if iw.value and ih.value:
            size = min(w / iw.value, h / ih.value)
            dw, dh = iw.value * size, ih.value * size
            gdip.GdipDrawImageRect(self.g, image, f(x + (w - dw) / 2), f(y + (h - dh) / 2), f(dw), f(dh))
        gdip.GdipDisposeImage(image)
        return bool(iw.value)

    def save(self, path):
        png = (ctypes.c_ubyte * 16)(*bytes.fromhex("06f47c55041ad3119a730000f81ef32e"))
        gdip.GdipSaveImageToFile(self.bitmap, ctypes.c_wchar_p(str(path)), ctypes.byref(png), None)


class Font:
    FAMILIES = ("Fontin", "Palatino Linotype", "Book Antiqua", "Georgia", "Times New Roman")
    _family = None

    def __init__(self, size, style=0):
        if Font._family is None:
            Font._family = next(x for x in (made("GdipCreateFontFamilyFromName", ctypes.c_wchar_p(n), None)
                                            for n in self.FAMILIES) if x)
        self.size, self.style = size, style
        self.font = made("GdipCreateFont", Font._family, f(size), style, 2)
        up, em = ctypes.c_uint16(), ctypes.c_uint16()
        gdip.GdipGetCellAscent(Font._family, style, ctypes.byref(up))
        gdip.GdipGetEmHeight(Font._family, style, ctypes.byref(em))
        self.ascent = size * up.value / em.value


class Pen:
    """Text drawing. Every y is the line the letters stand on."""

    def __init__(self, scale):
        self.scale, self.fonts = scale, {}
        self.format = made("GdipStringFormatGetGenericTypographic")
        self.format = made("GdipCloneStringFormat", self.format)
        gdip.GdipSetStringFormatFlags(self.format, 0x800 | 0x1000 | 0x4000)  # keep spaces, one line, no clipping
        self.ruler = Canvas(8, 8)

    def font(self, size, style=0):
        key = (round(size * self.scale, 2), style)
        if key not in self.fonts:
            self.fonts[key] = Font(*key)
        return self.fonts[key]

    def runs(self, text, size, style, caps):
        """Small capitals: lower case letters become smaller upper case ones."""
        if not caps:
            return [(text, self.font(size, style))]
        out = []
        for letter in text:
            font = self.font(size * (0.8 if letter.islower() else 1), style)
            if out and out[-1][1] is font:
                out[-1] = (out[-1][0] + letter.upper(), font)
            else:
                out.append((letter.upper(), font))
        return out

    def width(self, text, size, style=0, caps=False):
        total = 0
        for run, font in self.runs(text, size, style, caps):
            box = RectF()
            gdip.GdipMeasureString(self.ruler.g, ctypes.c_wchar_p(run), len(run), font.font,
                                   ctypes.byref(RectF(0, 0, 9999, 999)), self.format, ctypes.byref(box), None, None)
            total += box.w
        return total

    def write(self, canvas, text, x, y, size, colour, style=0, caps=False, align="left", alpha=255):
        x -= {"left": 0, "center": 0.5, "right": 1}[align] * self.width(text, size, style, caps)
        shade, brush = made("GdipCreateSolidFill", argb(0, alpha * 0.8)), made("GdipCreateSolidFill", argb(colour, alpha))
        for run, font in self.runs(text, size, style, caps):
            for paint, offset in ((shade, max(1, self.scale)), (brush, 0)):
                place = RectF(x + offset, y - font.ascent + offset, 9999, 999)
                gdip.GdipDrawString(canvas.g, ctypes.c_wchar_p(run), len(run), font.font, ctypes.byref(place),
                                    self.format, paint)
            x += self.width(run, font.size / self.scale, font.style)
        gdip.GdipDeleteBrush(shade)
        gdip.GdipDeleteBrush(brush)
        return x

    def wrap(self, text, size, style, width, most=2):
        lines = [""]
        for word in text.split():
            longer = f"{lines[-1]} {word}".strip()
            if self.width(longer, size, style) <= width or not lines[-1]:
                lines[-1] = longer
            elif len(lines) == most:
                lines[-1] += "..."
                break
            else:
                lines.append(word)
        return lines


def rule(canvas, x, y, w, k, colour=GOLD, alpha=190):
    """The thin line with a diamond that separates parts of an item box."""
    canvas.fade(x, y, w, max(1, round(k)), [(0, colour, 0), (0.5, colour, alpha), (1, colour, 0)])
    canvas.diamond(x + w / 2, y + k / 2, 3.6 * k, DARK)
    canvas.diamond(x + w / 2, y + k / 2, 2.4 * k, colour)


def running_light(canvas, x, y, w, k, pulse):
    """The same line with a light moving along it, while a search is under way."""
    line = max(1, round(k))
    canvas.fade(x, y, w, line, [(0, BRONZE, 0), (0.15, BRONZE, 170), (0.85, BRONZE, 170), (1, BRONZE, 0)])
    spot, glow = x + w * (0.5 - 0.42 * math.cos(pulse * 2 * math.pi)), 34 * k
    canvas.fade(spot - glow, y - line, 2 * glow, 3 * line, [(0, GOLD, 0), (0.5, 0xFFE9B8, 235), (1, GOLD, 0)])
    canvas.diamond(spot, y + line / 2, 4 * k, GOLD)


def corner(canvas, x, y, dx, dy, k):
    """A small engraved curl. dx and dy point into the box."""
    def at(a, b):
        return x + dx * a * k, y + dy * b * k
    canvas.curve([at(4, 25), at(4, 13), at(13, 4), at(25, 4)], GOLD, 1.3 * k, 230)
    canvas.curve([at(8, 17), at(7, 11), at(13, 7), at(15, 12), at(16, 15), at(11, 16), at(11, 13)], BRONZE, 1.2 * k)
    canvas.diamond(*at(4, 4), 3.4 * k, GOLD)
    canvas.diamond(*at(4, 4), 1.5 * k, DARK)


def number(value):
    """A price the way a player would say it."""
    return f"{value:,.0f}" if value >= 9.95 else f"{value:.1f}".removesuffix(".0")


def draw(card, pen, pulse=0.0):
    """Paint one card. Keys: name, base, rarity, kind, chaos, also, detail, model, note,
    picture, orbs, busy, title."""
    k, kind, rarity = pen.scale, card.get("kind", "info"), card.get("rarity") or "Normal"
    name, base = card.get("name") or "", card.get("base") or ""
    ink = NAME.get(rarity, NAME["Normal"])
    plate = PLATE.get(rarity, PLATE["Normal"])
    size = 23 if len(name) < 30 else 19
    wide = max(pen.width(name, size, 0, True), pen.width(base, 18, 0, True))
    width = round(min(max(400 * k, wide + 150 * k), 640 * k))
    inner, edge = width - 48 * k, 24 * k
    note = pen.wrap(card["note"], 16, 2, inner) if card.get("note") else []
    head = round((70 if base else 48) * k)
    slot_w, slot_h = 84 * k, 98 * k
    extra = 20 * k if card.get("model") else 0  # one more line of text
    body = round(slot_h + 30 * k + extra)
    height = round(head + body + (len(note) * 21 + 17 if note else 0) * k)
    c = Canvas(width, height)

    # The box: near black, slightly lighter in the middle, with a double metal edge.
    c.fill(0, 0, width, height, 0x060504, 240)
    c.fade(0, head, width, height - head, [(0, 0x1A140D, 215), (0.35, 0x0D0A07, 120), (1, 0x000000, 0)], True)
    line = max(1, round(k))

    # Header plate in the colour of the item's rarity.
    c.fade(0, 0, width, head, [(0, 0x0A0806, 255), (0.5, plate, 255), (1, 0x0A0806, 255)])
    c.fade(0, 0, width, head, [(0, 0xFFFFFF, 26), (0.45, 0xFFFFFF, 0), (0.55, 0, 0), (1, 0, 130)], True)
    c.fade(0, head - line, width, line, [(0, BRONZE, 120), (0.5, GOLD, 255), (1, BRONZE, 120)])
    c.fade(0, head + 2 * line, width, line, [(0, BRONZE, 0), (0.5, BRONZE, 200), (1, BRONZE, 0)])
    c.diamond(width / 2, head - line / 2, 5.5 * k, DARK)
    c.diamond(width / 2, head - line / 2, 4 * k, GOLD)
    c.diamond(width / 2, head - line / 2, 1.6 * k, DARK)

    # Engraved points on both sides of the name.
    mid = (head - line) / 2
    for side in (-1, 1):
        x = width / 2 + side * (wide / 2 + 14 * k)
        far = min(44 * k, abs((width / 2 + side * (width / 2 - 30 * k)) - x))
        if far > 12 * k:
            c.shape([(x + side * 5 * k, mid - 1.6 * k), (x + side * far, mid), (x + side * 5 * k, mid + 1.6 * k)], GOLD, 210)
            c.diamond(x + side * 3 * k, mid, 3.4 * k, GOLD)
            c.diamond(x + side * 3 * k, mid, 1.4 * k, DARK)

    c.frame(0, 0, width, height, line, 0x000000)
    c.frame(line, line, width - 2 * line, height - 2 * line, line, BRONZE)
    c.frame(4 * line, 4 * line, width - 8 * line, height - 8 * line, line, BRONZE, 80)
    for x, dx in ((line, 1), (width - line, -1)):
        for y, dy in ((line, 1), (height - line, -1)):
            corner(c, x, y, dx, dy, k)

    if base:
        pen.write(c, name, width / 2, mid - 3 * k, size, ink, 0, True, "center")
        pen.write(c, base, width / 2, mid + 19 * k, 18, ink, 0, True, "center")
    else:
        pen.write(c, name, width / 2, mid + 8 * k, size, ink, 0, True, "center")

    # The item in an inventory slot.
    top = head + 15 * k
    c.fade(edge, top, slot_w, slot_h, [(0, 0x050505, 255), (1, 0x191510, 255)], True)
    c.fade(edge, top, slot_w, slot_h, [(0, plate, 0), (0.5, plate, 90), (1, plate, 0)])
    c.frame(edge, top, slot_w, slot_h, line, BRONZE, 220)
    c.frame(edge + line, top + line, slot_w - 2 * line, slot_h - 2 * line, line, 0x000000, 200)
    if not (card.get("picture") and c.picture(card["picture"], edge + 6 * k, top + 6 * k, slot_w - 12 * k, slot_h - 12 * k)):
        x, y = edge + slot_w / 2, top + slot_h / 2
        c.diamond(x, y, 15 * k, BRONZE, 120)
        c.diamond(x, y, 13 * k, 0x0D0A07)
        c.diamond(x, y, 5 * k, BRONZE, 160)

    # What it is worth.
    left = edge + slot_w + 20 * k
    room = width - edge - left
    orbs = card.get("orbs") or {}
    colour = VERDICT[kind]
    if card.get("chaos") is not None:
        word = card.get("title") or WORD.get(kind, "")
        pen.write(c, word, left, top + 19 * k, 22, colour, 0, True)
        x = pen.write(c, number(card["chaos"]), left, top + 63 * k, 40, {"sell": 0xC4F0AE, "maybe": 0xF6DE9A}.get(kind, 0xB9B0A0))
        orb = 38 * k
        if orbs.get("chaos") and c.picture(orbs["chaos"], x + 7 * k, top + 30 * k, orb, orb):
            x += 7 * k + orb
        else:
            x = pen.write(c, "chaos", x + 9 * k, top + 63 * k, 22, TEXT, 0, True)
        if card.get("also"):
            amount, currency = card["also"]
            x = pen.write(c, f"or {number(amount)}", x + 16 * k, top + 60 * k, 19, DIM)
            if not (orbs.get(currency) and c.picture(orbs[currency], x + 5 * k, top + 41 * k, 25 * k, 25 * k)):
                pen.write(c, currency, x + 6 * k, top + 60 * k, 16, DIM, 0, True)
    else:
        for i, text in enumerate(pen.wrap(card.get("title") or "", 23, 0, room / 1.02)):
            pen.write(c, text, left, top + (30 + i * 27) * k, 23, colour)
    if card.get("busy") and not note:
        running_light(c, left, top + 62 * k, room, k, pulse)
    if card.get("detail"):
        low = 93 if card.get("chaos") is not None or card.get("busy") else 62
        for i, text in enumerate(pen.wrap(card["detail"], 16, 0, room, 1 if low == 93 else 2)):
            pen.write(c, text, left, top + (low + i * 21) * k, 16, DIM)

    if card.get("model"):
        pen.write(c, card["model"], left, top + 114 * k, 16, GOLD)

    if note:
        y = head + body
        if card.get("busy"):
            running_light(c, edge, y, inner, k, pulse)
        else:
            rule(c, edge, y, inner, k)
        for i, text in enumerate(note):
            pen.write(c, text, width / 2, y + (23 + i * 21) * k, 16, FLAVOUR, 2, False, "center")
    return c


def present(hwnd, canvas, x, y, alpha=255):
    """Put a canvas on screen as the whole window, see-through parts included."""
    size, place, origin = wintypes.SIZE(canvas.width, canvas.height), wintypes.POINT(int(x), int(y)), wintypes.POINT(0, 0)
    user32.UpdateLayeredWindow(hwnd, None, ctypes.byref(place), ctypes.byref(size), canvas.dc, ctypes.byref(origin),
                               0, ctypes.byref(Blend(0, 0, int(alpha), 1)), 2)
