from __future__ import annotations

import argparse
from pathlib import Path

from blackjack_bot.cards import parse_rank_csv
from blackjack_bot.config import AppConfig, load_config, save_config
from blackjack_bot.engine import BlackjackEngine, DecisionContext
from blackjack_bot.features import build_features
from blackjack_bot.overlay import run_overlay
from blackjack_bot.shoe import ShoeState
from blackjack_bot.vision import OptionalDependencyError, ScreenCapture, TemplateMatcher


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="blackjack-bot")
    parser.add_argument("--config", default="blackjack.config.yaml")
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("init-config", help="Write a default blackjack.config.yaml")

    advise = subparsers.add_parser("advise", help="Evaluate a visible blackjack state")
    advise.add_argument("--player", required=True, help="Comma-separated player ranks, e.g. 10,6")
    advise.add_argument("--dealer", required=True, help="Dealer upcard rank, e.g. A or 10")
    advise.add_argument(
        "--seen",
        default="",
        help="Comma-separated ranks already visible in this shoe. Defaults to player + dealer.",
    )
    advise.add_argument("--after-split", action="store_true")
    advise.add_argument("--allow-dealer-blackjack", action="store_true")

    subparsers.add_parser("overlay", help="Start the floating desktop overlay")

    capture = subparsers.add_parser("capture-region", help="Capture a screen region to a PNG")
    capture.add_argument("--x", type=int, required=True)
    capture.add_argument("--y", type=int, required=True)
    capture.add_argument("--width", type=int, required=True)
    capture.add_argument("--height", type=int, required=True)
    capture.add_argument("--output", required=True)

    subparsers.add_parser("recognize", help="Print template matches for configured card regions")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    config_path = Path(args.config)

    if args.command == "init-config":
        if config_path.exists():
            parser.error(f"{config_path} already exists")
        save_config(AppConfig.default(), config_path)
        print(f"Wrote {config_path}")
        return 0

    if args.command == "overlay":
        return run_overlay(config_path)

    if args.command == "capture-region":
        from blackjack_bot.config import CaptureRegion

        try:
            ScreenCapture().save_region(
                CaptureRegion(args.x, args.y, args.width, args.height),
                args.output,
            )
        except OptionalDependencyError as exc:
            parser.error(str(exc))
        print(f"Wrote {args.output}")
        return 0

    if args.command == "recognize":
        config = load_config(config_path)
        card_regions = {
            name: region
            for name, region in config.capture.regions.items()
            if name == "dealer_upcard" or name.startswith("player")
        }
        if not card_regions:
            parser.error("No card regions configured")
        try:
            capture = ScreenCapture()
            matcher = TemplateMatcher(config.capture.template_dir)
            recognitions = matcher.recognize_many(
                [
                    (name, capture.capture_region(region))
                    for name, region in card_regions.items()
                ],
                config.capture.confidence_threshold,
            )
        except OptionalDependencyError as exc:
            parser.error(str(exc))
        for item in recognitions:
            rank = item.rank or "?"
            print(f"{item.region_name}: {rank} ({item.confidence:.3f})")
        return 0

    if args.command == "advise":
        config = load_config(config_path)
        player = parse_rank_csv(args.player)
        dealer = parse_rank_csv(args.dealer)
        if len(dealer) != 1:
            parser.error("--dealer must contain exactly one rank")
        seen = parse_rank_csv(args.seen) if args.seen else player + dealer
        shoe_state = ShoeState(config.rules.deck_count)
        shoe_state.add_seen(seen)
        context = DecisionContext(
            player_cards=player,
            dealer_upcard=dealer[0],
            shoe=shoe_state.remaining_counts(),
            rules=config.rules,
            after_split=bool(args.after_split),
            no_dealer_blackjack_after_peek=not args.allow_dealer_blackjack,
        )
        engine = BlackjackEngine(config.rules)
        features = build_features(engine, context, shoe_state)
        print(f"Best action: {features.best_action.upper()} ({features.best_ev:+.4f} EV)")
        print(f"Running count: {features.running_count:+d}")
        print(f"True count: {features.true_count:+.2f}")
        print(f"Remaining cards: {features.remaining_cards}")
        print(f"Dealer bust probability: {features.dealer_bust_probability:.2%}")
        print("")
        print("Actions:")
        for metric in features.action_evs:
            suffix = " approx" if metric.approximate else ""
            print(
                f"  {metric.action:<9} EV {metric.ev:+.4f} | "
                f"W {metric.win_prob:.2%} L {metric.loss_prob:.2%} "
                f"P {metric.push_prob:.2%} Bust {metric.bust_prob:.2%}{suffix}"
            )
        return 0

    parser.error("unknown command")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
