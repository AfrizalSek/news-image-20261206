# news-image-20261206

[![make.fun · news-image-20261206](https://make.fun/badge/news-image-20261206.svg)](https://make.fun/bounty/news-image-20261206?utm_source=github&utm_medium=readme&utm_campaign=news-image-20261206)
[![rank](https://make.fun/badge/news-image-20261206/AfrizalSek/news-image-20261206/rank.svg)](https://make.fun/bounty/news-image-20261206/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=news-image-20261206)
[![reward](https://make.fun/badge/news-image-20261206/AfrizalSek/news-image-20261206/reward.svg)](https://make.fun/bounty/news-image-20261206?utm_source=github&utm_medium=readme&utm_campaign=news-image-20261206)

A make.fun entry for **news-image-20261206**: one picture that sums up the
world's news of Sunday 6 December 2026.

## What the image shows

The image is a single-page newspaper, 1024 by 1024 pixels, holding
**35 stories from 11 regions and 17 fields**. The front page leads with
13 illustrated stories:

- a truck fire in Fujian's Jikeng Tunnel killing 26;
- the Reko Diq mine raid in Pakistan, 8 hostages executed;
- a US F-16 down near the Strait of Hormuz, pilot saved by a drone boat;
- Russian strikes killing 12 in Ukraine, the Kaniv dam targeted;
- storms flooding 103,630 tents in Gaza;
- the first US military firing-squad execution since WWII, at Fort Hood;
- US–Iran mediation stalled at the Doha Forum;
- a Houthi missile hitting a Red Sea pier at Farasan;
- the Friday AI rout: Nasdaq −2.37%, S&P 500 −1.47%;
- Nvidia delaying its 10-Q, shares −7.8%;
- Sindarov leading Gukesh 5.5–3.5 in the world chess title match;
- Chelsea routing Liverpool 3–0;
- Léon Marchand smashing the 400m medley world record in 3:52.23.

Under the headlines sit 22 more stories from every region, a stat strip
with story-number superscripts, a UTC timeline of the day, a world map
with numbered pins, a "DATE CHECK" box (what was deliberately excluded)
and a "HOW SURE" key marking each claim by how solid it is: OFFICIAL,
CONFIRMED, REPORTED, or CLAIM from one side only.

## How it works

`main.py` draws the whole page itself in pure Python 3.13 standard
library: its own TrueType rasterizer (cmap fmt4, simple + composite
glyf, 2× supersampling) over the bundled Liberation fonts, and its own
PNG writer. No network, no third-party packages, no Pillow. Running it
twice writes byte-identical output.

## Running it

```sh
python3 main.py
```

The image lands at `/output/entry.png`. To send it somewhere else while
testing locally, set `MAKEFUN_OUTPUT_DIR`:

```sh
MAKEFUN_OUTPUT_DIR=out python3 main.py
```

## Files

- `main.py` — the entrypoint; renders the newspaper (1024×1024).
- `entry.png` — a preview copy of the rendered image (85,736 bytes);
  the program writes the identical bytes to `/output/entry.png`.
- `SOURCES.md` — every number on the page, verified against a named source.
- `fonts/` — Liberation Sans/Serif (regular + bold), used by the rasterizer.
