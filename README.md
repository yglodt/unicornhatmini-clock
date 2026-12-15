# unicornhatmini-clock

Digital clock based on a Raspberry Pi and a Unicorn HAT Mini

## Features

* Blinking dots (colon)
* Color changes every minute
* Can show the date by pressing the top-right button
* Can force color change by pressing the top-left button
* Color modes `solid`, `sparkle`, `float` and `rainbow`: button X cycles them at runtime
* Button Y cycles the brightness
* Dims automatically at night (22:00 to 07:00)
* Rainbow sweep animation on every full hour

## Running

```bash
./clock.py                         # starts in solid mode
./clock.py --color-mode rainbow    # or: COLOR_MODE=rainbow ./clock.py
```

Off the Pi (without `gpiozero` / `unicornhatmini` installed), the clock is drawn in the terminal instead. This needs a terminal with truecolor support. The buttons do nothing there.

![How it looks like](https://pbs.twimg.com/media/EemU8kDXgAAE7IP?format=jpg)
