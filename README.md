# Blackjack Screen Advisor

Local, advise-only blackjack assistant for a Chrome blackjack table. The app was built around Bovada-style RNG blackjack, but the engine is site-agnostic: it works from visible card ranks, configured table rules, and the cards already seen in the current shoe.

The project does not click game controls, place bets, read credentials, call casino APIs, or bypass browser protections. Before using it anywhere real money is involved, check the table rules and the site's terms.

## What it does

- Calculates composition-aware EV for stand, hit, double, surrender, and approximate split.
- Tracks a session shoe and reports Hi-Lo running count, true count, remaining cards, and dealer bust probability.
- Provides a CLI for manual advice and config generation.
- Provides optional screen capture and template matching for calibrated card regions.
- Provides an optional always-on-top PySide6 overlay.

## Requirements

- Python 3.11 or newer.
- A desktop environment if you want screen capture or the overlay.
- For macOS screen capture, your terminal app may need Screen Recording permission in System Settings.

## Install

Create and activate a virtual environment:

```bash
python3 -m venv .venv
source .venv/bin/activate
```

Install the core CLI and EV engine:

```bash
pip install -e .
```

Install everything needed for screen capture, template matching, YAML parsing, and the overlay:

```bash
pip install -e ".[all]"
```

For development and tests:

```bash
pip install -e ".[dev,all]"
pytest
```

## Quick Start: Manual CLI Advice

Create a default config file:

```bash
blackjack-bot init-config
```

Edit `blackjack.config.yaml` so the `rules` section matches the table you are playing. The defaults are common six-deck assumptions, not a guarantee that they match your table.

Ask for advice from visible cards:

```bash
blackjack-bot advise --player 10,6 --dealer 10 --seen 10,6,10
```

Example output:

```text
Best action: HIT (-0.5347 EV)
Running count: -1
True count: -0.17
Remaining cards: 309
Dealer bust probability: 22.95%
```

Card input is rank-only:

- Use `A,2,3,4,5,6,7,8,9,10`.
- `T`, `J`, `Q`, and `K` are accepted and treated as `10`.
- Suits do not matter for the advisor.

The important `advise` flags are:

- `--player`: comma-separated player cards, for example `A,7` or `8,8`.
- `--dealer`: the dealer upcard, for example `6` or `A`.
- `--seen`: all visible ranks already out of the shoe. If omitted, the bot uses `--player` plus `--dealer`.
- `--after-split`: evaluates the hand as a post-split hand, which affects double/split legality.
- `--allow-dealer-blackjack`: use this when dealer blackjack is still possible because the table has not peeked or resolved it.

Use another config path with `--config`:

```bash
blackjack-bot --config tables/bovada-rng.yaml advise --player A,7 --dealer 9 --seen A,7,9,10,5
```

## Config

`blackjack-bot init-config` writes `blackjack.config.yaml`. The main fields are:

```yaml
rules:
  deck_count: 6
  dealer_hits_soft_17: true
  blackjack_payout: 1.5
  allow_surrender: false
  allow_double: true
  double_after_split: true
  double_allowed_totals: null
  max_split_hands: 4
  resplit_aces: true
  hit_split_aces: false
  dealer_peek: true

capture:
  monitor: 1
  polling_interval_ms: 700
  confidence_threshold: 0.82
  template_dir: templates
  regions: {}
```

Common rule changes:

- Set `dealer_hits_soft_17` to `false` for stand-on-soft-17 tables.
- Set `allow_surrender` to `true` only if late surrender is available.
- Set `blackjack_payout` to `1.2` for 6:5 tables, or `1.5` for 3:2 tables.
- Set `double_allowed_totals` to a list such as `[9, 10, 11]` if the table only allows doubling on those totals.

## Overlay and Screen Recognition

The overlay only works after you configure card regions and provide card templates. Until then, use `blackjack-bot advise` for manual checks.

Install the optional dependencies:

```bash
pip install -e ".[all]"
```

Add capture regions to `blackjack.config.yaml`. Coordinates are screen pixels for the card areas to capture:

```yaml
capture:
  monitor: 1
  polling_interval_ms: 700
  confidence_threshold: 0.82
  template_dir: templates
  regions:
    dealer_upcard:
      x: 920
      y: 310
      width: 80
      height: 110
    player_card_1:
      x: 830
      y: 650
      width: 80
      height: 110
    player_card_2:
      x: 900
      y: 650
      width: 80
      height: 110
```

Region names matter:

- `dealer_upcard` is required.
- Any region starting with `player` is treated as a player card, for example `player_card_1`, `player_card_2`, and `player_card_3`.

Create templates by capturing examples of each rank from the same browser zoom and table layout you plan to use:

```bash
blackjack-bot capture-region --x 100 --y 200 --width 80 --height 110 --output templates/10/ten_1.png
blackjack-bot capture-region --x 100 --y 200 --width 80 --height 110 --output templates/A/ace_1.png
```

Store templates by rank:

```text
templates/
  A/
    ace_1.png
  2/
    two_1.png
  3/
    three_1.png
  ...
  10/
    ten_1.png
```

Check recognition before starting the overlay:

```bash
blackjack-bot recognize
```

Start the overlay:

```bash
blackjack-bot overlay
```

The overlay samples the configured regions, withholds advice when confidence is below `confidence_threshold`, and tracks newly visible cards during the session. Restarting the overlay resets the in-memory shoe count.

## Command Reference

```bash
blackjack-bot init-config
blackjack-bot advise --player 10,6 --dealer 10 --seen 10,6,10
blackjack-bot capture-region --x 100 --y 200 --width 80 --height 110 --output templates/10/ten_1.png
blackjack-bot recognize
blackjack-bot overlay
```

Use `blackjack-bot --help` or `blackjack-bot <command> --help` for the latest CLI flags.

## Troubleshooting

- `blackjack-bot: command not found`: activate the virtual environment, then run `pip install -e .` again.
- `Screen capture requires the vision extra`: run `pip install -e ".[vision]"` or `pip install -e ".[all]"`.
- `Overlay requires the ui extra`: run `pip install -e ".[ui]"` or `pip install -e ".[all]"`.
- `Calibration required`: add `capture.regions` and templates to `blackjack.config.yaml`.
- `Uncertain state`: tighten the capture regions, add cleaner templates, or lower `capture.confidence_threshold` carefully.
- `blackjack.config.yaml already exists`: edit the existing file or pass a different path with `--config`.

## Limitations

- Split EV is marked approximate because exact finite-shoe split recursion must account for dependent cards across multiple split hands.
- Screen recognition depends on stable browser zoom, table layout, card art, and template quality.
- The overlay is session-local. It does not persist shoe history across restarts.
- The advisor is only as accurate as the configured rules and visible-card history.
