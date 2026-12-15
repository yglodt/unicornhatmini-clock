# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project

Single-file Python script (`clock.py`) that turns a Raspberry Pi + Pimoroni **Unicorn HAT Mini** (17×7 RGB LED matrix) into a digital clock. Designed to run directly on the Pi; there is no build, lint, or test setup.

## Running

```bash
./clock.py                              # or: python3 clock.py
./clock.py --color-mode float           # CLI flag chooses initial mode
COLOR_MODE=sparkle ./clock.py           # env var fallback
./clock.py --help
```

Initial color mode resolves as: `--color-mode` (CLI) → `$COLOR_MODE` → `'solid'`. Argparse runs *before* the simulator clears the screen, so `--help` prints normally off-Pi. Button X still cycles `solid → sparkle → float → rainbow` at runtime on a real Pi.

On a Pi: requires the `gpiozero` and `unicornhatmini` packages plus the physical HAT.

Off-Pi (dev machine): if either package is missing, `clock.py` falls back to a built-in console simulator that buffers the 17×7 matrix and repaints it on each `show()` using ANSI 24-bit color blocks (two chars per LED). Brightness is intentionally ignored in the sim and buttons are inert — exercise mode-switching on a real Pi. The fallback hides the cursor while running and restores it via `atexit`. Requires a terminal with truecolor and ANSI cursor-positioning support.

## Architecture notes

- **Display layout (17 px wide).** Digits are 3 px wide, rendered at x-offsets `0, 4, 10, 14`; the colon/date-dot sits at x-offset `7`. Together this fills `HHMM` or `DDMM` with a separator in the middle.
- **Glyphs are hand-coded pixel lists.** The `numbers` dict maps each character (`"0"`–`"9"`, `":"`, `"."`) to a list of `[x, y]` coordinates in a 3×7 cell, lit by `letter(char, offset)`. To add or change a glyph, edit those coordinate lists directly.
- **Main loop runs at 2 Hz** (`time.sleep(0.5)`) and lights the colon during the first half of each wall-clock second (`now.microsecond < 500_000`), so the blink stays in sync. On minute rollover (tracked via `previousNow`) `fade_minute()` blocks ~0.6 s: it dims the old frame to black by scaling RGB with the global `fade`, re-randomizes the color, then brightens the new frame. Tune with `FADE_STEPS` / `FADE_STEP_DELAY`. When the hour changes (and it is not night), `hour_sweep()` runs a diagonal rainbow band across the dark panel between fade-out and fade-in.
- **Buttons** (wired to GPIO 5 / 6 / 16 on the HAT):
  - `button_a` (GPIO 5) — *while held* switches `mode` to `'date'`; on release reverts to `'time'` (uses `when_pressed`/`when_released`, so it's a press-and-hold, not a toggle).
  - `button_b` (GPIO 6) — forces a new random color (only visible in `'solid'` color mode).
  - `button_x` (GPIO 16) — cycles `color_mode` through `solid → sparkle → float → rainbow`.
  - `button_y` (GPIO 24) — cycles `brightness` through `BRIGHTNESS_LEVELS` (0.02 / 0.05 / 0.1).
- **Color modes** (orthogonal to `mode`):
  - `'solid'` — all lit pixels share the global `red/green/blue`, re-rolled each minute or by button B.
  - `'sparkle'` — `pixel_color()` returns a fresh random triple per pixel per redraw; the global RGB is unused.
  - `'float'` — each `(x, y)` keeps its own RGB in `pixel_colors`, nudged by ±15 per channel each tick by `drift_float_colors()`. The cache is lazily seeded on first lit-up of a coordinate and persists across mode changes.
  - `'rainbow'` — fully-saturated HSV rainbow where hue is a function of column band (`x // RAINBOW_BAND_WIDTH`) and the global `hue_offset` advances each tick via `advance_rainbow()`. Defaults give ~6 visible bands across the 17-px display, scrolling one full hue cycle every ~25 s. Adjacent pixels in the same band share a color — that's the "more pixels same color" knob; widen `RAINBOW_BAND_WIDTH` for chunkier bands.
- **Brightness is intentionally very low** (default `brightness = 0.05`) — raise cautiously, the panel is bright. The main loop calls `set_brightness()` every tick with `brightness`, multiplied by `NIGHT_DIM` while `is_night()` (`NIGHT_START`–`NIGHT_END`, whole hours, may wrap midnight; `NIGHT_DIM = 0` turns the panel off at night). The simulator ignores brightness, so night mode and button Y only show on a real Pi.

## Conventions

- Mutable display state (`red/green/blue`, `mode`, `previousNow`, `fade`, `brightness`) lives at module scope and is mutated via `global` inside handlers. Keep new state in the same style rather than introducing a class — it's deliberately small.
