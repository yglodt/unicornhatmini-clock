#!/usr/bin/env python3

import time
import datetime
import argparse
import colorsys
import os
from random import randrange

try:
    from gpiozero import Button
    from unicornhatmini import UnicornHATMini
except ImportError:
    # Off-Pi fallback: the real driver packages aren't installed, so substitute
    # stubs that buffer pixels and repaint the terminal on show(). Brightness
    # is intentionally ignored here so the output stays visible regardless of
    # what the script sets — this is a dev aid, not a brightness simulation.
    # Buttons become inert (no keyboard mapping); use a real Pi to exercise them.
    import atexit
    import sys

    class Button:
        def __init__(self, pin):
            pass

        when_pressed = None
        when_released = None

    class UnicornHATMini:
        WIDTH = 17
        HEIGHT = 7

        def __init__(self):
            self._buf = [[(0, 0, 0)] * self.WIDTH for _ in range(self.HEIGHT)]
            # Clear screen, home cursor, hide cursor; restore on exit so the
            # terminal isn't left in a weird state if the script is killed.
            sys.stdout.write("\x1b[2J\x1b[H\x1b[?25l")
            sys.stdout.flush()
            atexit.register(lambda: sys.stdout.write("\x1b[?25h\n"))

        def set_brightness(self, _b):
            pass

        def clear(self):
            self._buf = [[(0, 0, 0)] * self.WIDTH for _ in range(self.HEIGHT)]

        def set_pixel(self, x, y, r, g, b):
            if 0 <= x < self.WIDTH and 0 <= y < self.HEIGHT:
                self._buf[y][x] = (r, g, b)

        def show(self):
            # Home cursor (without clear) to avoid flicker; each LED is two
            # spaces wide so the matrix looks roughly square in the terminal.
            out = ["\x1b[H"]
            for row in self._buf:
                for (r, g, b) in row:
                    out.append(f"\x1b[48;2;{r};{g};{b}m  ")
                out.append("\x1b[0m\n")
            sys.stdout.write("".join(out))
            sys.stdout.flush()

_VALID_COLOR_MODES = ('solid', 'sparkle', 'float', 'rainbow')


def _parse_color_mode():
    # Initial color mode comes from --color-mode (highest precedence) or the
    # COLOR_MODE env var, falling back to 'solid'. Run argparse before the
    # simulator's screen-clear so --help renders cleanly off-Pi.
    env_default = os.environ.get('COLOR_MODE', 'solid')
    if env_default not in _VALID_COLOR_MODES:
        raise SystemExit(
            f"COLOR_MODE must be one of {list(_VALID_COLOR_MODES)}, got {env_default!r}"
        )
    parser = argparse.ArgumentParser(description="UnicornHAT Mini clock")
    parser.add_argument(
        '--color-mode',
        choices=_VALID_COLOR_MODES,
        default=env_default,
        help="initial color mode (default: %(default)s; or set $COLOR_MODE)",
    )
    return parser.parse_args().color_mode


# Color rendering mode for lit pixels.
#   'solid'   - all pixels share the per-minute random color (original behavior)
#   'sparkle' - fresh random color per pixel on every redraw (TV-static look)
#   'float'   - each (x, y) keeps its own color that drifts a little each tick
#   'rainbow' - hue is a function of column (in bands), the whole spectrum
#               scrolls slowly each tick — adjacent pixels share a color
# Initial value chosen from --color-mode / $COLOR_MODE; button X cycles at runtime.
color_mode = _parse_color_mode()

# Per-pixel color cache used only by 'float' mode; keys are (x, y), values are
# mutable [r, g, b] lists so drift_float_colors() can nudge them in place.
pixel_colors = {}

# 'rainbow' state. Bands are RAINBOW_BAND_WIDTH columns wide so several lit
# pixels share the same hue (the user-visible "rainbow" effect rather than
# per-pixel noise). hue_offset advances RAINBOW_DRIFT_PER_TICK each main-loop
# tick (2 Hz), so a full hue cycle takes ~25 s at the default 0.02.
RAINBOW_BAND_WIDTH = 3
RAINBOW_HUE_STEP = 1.0 / 6  # ~6 distinct bands fit across the 17-px display
RAINBOW_DRIFT_PER_TICK = 0.02
hue_offset = 0.0

# Minute-change fade: the old digits dim to black, the color re-rolls, then the
# new digits brighten back. `fade` scales every lit pixel's RGB (1.0 = full).
FADE_STEPS = 10
FADE_STEP_DELAY = 0.03  # 10 x 0.03 s = 0.3 s out, then 0.3 s in
fade = 1.0

WIDTH, HEIGHT = 17, 7

# Full-hour animation: a soft diagonal rainbow band sweeps across the dark
# panel between the fade-out and fade-in (~1.2 s). Skipped at night.
SWEEP_HALF_WIDTH = 3
SWEEP_STEP_DELAY = 0.04

# Brightness: button Y cycles BRIGHTNESS_LEVELS. Between NIGHT_START and
# NIGHT_END (whole hours; the window may wrap midnight) it is multiplied by
# NIGHT_DIM; set NIGHT_DIM = 0 to switch the panel off at night.
BRIGHTNESS_LEVELS = (0.02, 0.05, 0.1)
brightness = 0.05
NIGHT_START = 22
NIGHT_END = 7
NIGHT_DIM = 0.4

unicornhatmini = UnicornHATMini()

red = 0
green = 0
blue = 0
previousNow = None  # datetime of the last drawn frame
mode = 'time'

numbers = {
    "0": [[2, 0], [1, 0], [0, 0], [0, 1], [0, 2], [0, 3], [0, 4], [0, 5], [0, 6], [1, 6], [2, 6], [2, 5], [2, 4], [2, 3], [2, 2], [2, 1]],
    "1": [[0, 1], [1, 0], [1, 1], [1, 2], [1, 3], [1, 4], [1, 5], [1, 6], [0, 6], [2, 6]],
    "2": [[0, 0], [1, 0], [2, 0], [2, 1], [2, 2], [1, 3], [0, 4], [0, 5], [0, 6], [1, 6], [2, 6]],
    "3": [[0, 0], [1, 0], [2, 0], [2, 1], [2, 2], [2, 3], [1, 3], [0, 3], [2, 4], [2, 5], [2, 6], [1, 6], [0, 6]],
    "4": [[0, 0], [0, 1], [0, 2], [0, 3], [1, 3], [2, 3], [2, 0], [2, 1], [2, 2], [2, 3], [2, 4], [2, 5], [2, 6]],
    "5": [[0, 0], [1, 0], [2, 0], [0, 1], [0, 2], [0, 3], [1, 3], [2, 3], [2, 4], [2, 5], [2, 6], [1, 6], [0, 6]],
    "6": [[2, 0], [1, 0], [0, 0], [0, 1], [0, 2], [0, 3], [0, 4], [0, 5], [0, 6], [1, 6], [2, 6], [2, 5], [2, 4], [2, 3], [1, 3]],
    "7": [[0, 0], [1, 0], [2, 0], [2, 1], [2, 2], [2, 3], [1, 4], [1, 5], [1, 6]],
    "8": [[2, 0], [1, 0], [0, 0], [0, 1], [0, 2], [0, 3], [0, 4], [0, 5], [0, 6], [1, 6], [2, 6], [2, 5], [2, 4], [2, 3], [1, 3], [2, 2], [2, 1]],
    "9": [[2, 0], [1, 0], [0, 0], [0, 1], [0, 2], [0, 3], [0, 6], [1, 6], [2, 6], [2, 5], [2, 4], [2, 3], [1, 3], [2, 2], [2, 1]],
    ":": [[1, 2], [1, 4]],
    ".": [[1, 6]]
}

button_a = Button(5)
button_b = Button(6)
button_x = Button(16)
button_y = Button(24)


def enable_show_time(button):
    global mode
    mode = 'time'


def enable_show_date(button):
    global mode
    mode = 'date'


def change_color():
    global red
    global green
    global blue
    red = randrange(256)
    green = randrange(256)
    blue = randrange(256)


def cycle_color_mode(button):
    # Step through solid -> sparkle -> float -> rainbow -> solid.
    global color_mode
    modes = list(_VALID_COLOR_MODES)
    color_mode = modes[(modes.index(color_mode) + 1) % len(modes)]


def cycle_brightness(button):
    # Step through BRIGHTNESS_LEVELS; the main loop applies it on its next tick.
    global brightness
    levels = BRIGHTNESS_LEVELS
    brightness = levels[(levels.index(brightness) + 1) % len(levels)]


def is_night(now):
    if NIGHT_START > NIGHT_END:  # window wraps midnight, e.g. 22 -> 7
        return now.hour >= NIGHT_START or now.hour < NIGHT_END
    return NIGHT_START <= now.hour < NIGHT_END


button_a.when_pressed = enable_show_date
button_a.when_released = enable_show_time
button_b.when_pressed = change_color
button_x.when_pressed = cycle_color_mode
button_y.when_pressed = cycle_brightness


def pixel_color(x, y):
    # Pick the (r, g, b) for one lit pixel based on the active color_mode.
    # 'sparkle' returns a fresh random triple every call; 'float' lazily seeds
    # per-pixel colors that drift_float_colors() then nudges over time;
    # 'rainbow' derives the hue from the column band and the global hue_offset
    # so adjacent pixels in the same band share a color and bands scroll over
    # time via advance_rainbow().
    if color_mode == 'sparkle':
        return randrange(256), randrange(256), randrange(256)
    if color_mode == 'float':
        if (x, y) not in pixel_colors:
            pixel_colors[(x, y)] = [randrange(256), randrange(256), randrange(256)]
        r, g, b = pixel_colors[(x, y)]
        return r, g, b
    if color_mode == 'rainbow':
        hue = ((x // RAINBOW_BAND_WIDTH) * RAINBOW_HUE_STEP + hue_offset) % 1.0
        r, g, b = colorsys.hsv_to_rgb(hue, 1.0, 1.0)
        return int(r * 255), int(g * 255), int(b * 255)
    return red, green, blue


def drift_float_colors():
    # Nudge every cached pixel by a small random delta in each channel so the
    # 'float' look slowly evolves instead of looking static.
    for rgb in pixel_colors.values():
        for i in range(3):
            rgb[i] = max(0, min(255, rgb[i] + randrange(-15, 16)))


def advance_rainbow():
    # Slide the rainbow one notch each tick so the bands appear to scroll.
    global hue_offset
    hue_offset = (hue_offset + RAINBOW_DRIFT_PER_TICK) % 1.0


def letter(char, offset):
    for pixel in numbers[char]:
        x = pixel[0] + offset
        y = pixel[1]
        r, g, b = pixel_color(x, y)
        unicornhatmini.set_pixel(x, y, int(r * fade), int(g * fade), int(b * fade))


def show(now, fmt, sep):
    # Draw two 2-digit fields (HHMM or DDMM) with a separator glyph between.
    unicornhatmini.clear()
    digits = now.strftime(fmt)
    letter(digits[0], 0)
    letter(digits[1], 4)
    if sep:
        letter(sep, 7)
    letter(digits[2], 10)
    letter(digits[3], 14)
    unicornhatmini.show()


def draw(now):
    if mode == 'date':
        show(now, "%d%m", ".")
    else:
        # Colon is lit for the first half of each real second, so it never drifts.
        show(now, "%H%M", ":" if now.microsecond < 500_000 else None)


def hour_sweep():
    # Band is centred on the diagonal x + y == step; hue follows the diagonal,
    # value falls off towards the band edges.
    span = WIDTH + HEIGHT
    for step in range(-SWEEP_HALF_WIDTH, span + SWEEP_HALF_WIDTH):
        unicornhatmini.clear()
        for x in range(WIDTH):
            for y in range(HEIGHT):
                d = abs(x + y - step)
                if d < SWEEP_HALF_WIDTH:
                    r, g, b = colorsys.hsv_to_rgb((x + y) / span, 1.0, 1 - d / SWEEP_HALF_WIDTH)
                    unicornhatmini.set_pixel(x, y, int(r * 255), int(g * 255), int(b * 255))
        unicornhatmini.show()
        time.sleep(SWEEP_STEP_DELAY)


def fade_minute(old_now, sweep):
    # Blocks for ~2 x FADE_STEPS x FADE_STEP_DELAY (plus the sweep); buttons
    # still update state.
    global fade
    for i in range(FADE_STEPS - 1, -1, -1):
        fade = i / FADE_STEPS
        draw(old_now)
        time.sleep(FADE_STEP_DELAY)
    if sweep:
        hour_sweep()
    change_color()
    for i in range(1, FADE_STEPS + 1):
        fade = i / FADE_STEPS
        draw(datetime.datetime.now())
        time.sleep(FADE_STEP_DELAY)


while True:
    now = datetime.datetime.now()
    unicornhatmini.set_brightness(brightness * (NIGHT_DIM if is_night(now) else 1))
    if previousNow is None:
        change_color()
    elif now.minute != previousNow.minute:
        fade_minute(previousNow, now.hour != previousNow.hour and not is_night(now))
        now = datetime.datetime.now()

    # Evolve the per-pixel palette every tick while in 'float' mode, or scroll
    # the hue offset for 'rainbow'. Other modes need no per-tick state update.
    if color_mode == 'float':
        drift_float_colors()
    elif color_mode == 'rainbow':
        advance_rainbow()

    draw(now)

    previousNow = now
    time.sleep(0.5)
