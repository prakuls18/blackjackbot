from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path

from blackjack_bot.cards import Rank
from blackjack_bot.config import AppConfig, load_config
from blackjack_bot.engine import BlackjackEngine, DecisionContext
from blackjack_bot.features import build_features
from blackjack_bot.shoe import ShoeState
from blackjack_bot.vision import OptionalDependencyError, ScreenCapture, TemplateMatcher


@dataclass(slots=True)
class OverlayState:
    message: str
    detail: str = ""


class OverlayController:
    def __init__(self, config: AppConfig):
        self.config = config
        self.engine = BlackjackEngine(config.rules)
        self.shoe_state = ShoeState(config.rules.deck_count)
        self.capture: ScreenCapture | None = None
        self.matcher: TemplateMatcher | None = None
        self.last_visible_counts: dict[Rank, int] = {}
        self.last_visible_total = 0
        if config.capture.regions:
            self.capture = ScreenCapture()
            self.matcher = TemplateMatcher(config.capture.template_dir)

    def sample(self) -> OverlayState:
        if not self.config.capture.regions:
            return OverlayState(
                "Calibration required",
                "Add capture.regions and templates to blackjack.config.yaml.",
            )
        if self.capture is None or self.matcher is None:
            return OverlayState("Vision unavailable", "Install the vision extra.")
        card_regions = {
            name: region
            for name, region in self.config.capture.regions.items()
            if name == "dealer_upcard" or name.startswith("player")
        }
        images = [
            (name, self.capture.capture_region(region))
            for name, region in card_regions.items()
        ]
        recognitions = self.matcher.recognize_many(
            images,
            self.config.capture.confidence_threshold,
        )
        uncertain = [item for item in recognitions if item.rank is None]
        if uncertain:
            detail = ", ".join(f"{item.region_name}={item.confidence:.2f}" for item in uncertain)
            return OverlayState("Uncertain state", detail)

        ranks = {item.region_name: item.rank for item in recognitions}
        dealer = ranks.get("dealer_upcard")
        player_cards = tuple(
            rank
            for name, rank in sorted(ranks.items())
            if name.startswith("player") and rank is not None
        )
        if dealer is None or not player_cards:
            return OverlayState(
                "Incomplete regions",
                "Expected dealer_upcard and one or more player_* regions.",
            )

        self._record_visible_cards((dealer,) + player_cards)
        context = DecisionContext(
            player_cards=player_cards,
            dealer_upcard=dealer,
            shoe=self.shoe_state.remaining_counts(),
            rules=self.config.rules,
        )
        features = build_features(self.engine, context, self.shoe_state)
        detail = (
            f"EV {features.best_ev:+.3f} | "
            f"TC {features.true_count:+.2f} | "
            f"dealer bust {features.dealer_bust_probability:.1%}"
        )
        return OverlayState(features.best_action.upper(), detail)

    def _record_visible_cards(self, visible: tuple[Rank, ...]) -> None:
        visible_counts: dict[Rank, int] = {}
        for rank in visible:
            visible_counts[rank] = visible_counts.get(rank, 0) + 1

        current_total = sum(visible_counts.values())
        new_round = current_total < self.last_visible_total
        if new_round:
            additions = visible_counts
        else:
            additions = {
                rank: max(count - self.last_visible_counts.get(rank, 0), 0)
                for rank, count in visible_counts.items()
            }

        new_cards: list[Rank] = []
        for rank, count in additions.items():
            new_cards.extend([rank] * count)
        if new_cards:
            try:
                self.shoe_state.add_seen(new_cards)
            except ValueError:
                self.shoe_state.reset()
                self.shoe_state.add_seen(visible)

        self.last_visible_counts = visible_counts
        self.last_visible_total = current_total


def run_overlay(config_path: str | Path = "blackjack.config.yaml") -> int:
    try:
        from PySide6.QtCore import Qt, QTimer
        from PySide6.QtWidgets import QApplication, QLabel, QMainWindow, QVBoxLayout, QWidget
    except ModuleNotFoundError:
        print("Overlay requires the ui extra: pip install -e '.[ui]'", file=sys.stderr)
        return 2

    try:
        controller = OverlayController(load_config(config_path))
    except OptionalDependencyError as exc:
        print(str(exc), file=sys.stderr)
        return 2

    app = QApplication(sys.argv)
    window = QMainWindow()
    window.setWindowTitle("Blackjack Advisor")
    window.setWindowFlags(window.windowFlags() | Qt.WindowStaysOnTopHint)

    root = QWidget()
    layout = QVBoxLayout(root)
    title = QLabel("Blackjack Advisor")
    title.setStyleSheet("font-size: 16px; font-weight: 700;")
    message = QLabel("Starting...")
    message.setStyleSheet("font-size: 28px; font-weight: 800;")
    detail = QLabel("")
    detail.setStyleSheet("font-size: 13px;")
    detail.setWordWrap(True)
    layout.addWidget(title)
    layout.addWidget(message)
    layout.addWidget(detail)
    window.setCentralWidget(root)
    window.resize(320, 150)

    def refresh() -> None:
        state = controller.sample()
        message.setText(state.message)
        detail.setText(state.detail)

    timer = QTimer()
    timer.timeout.connect(refresh)
    timer.start(controller.config.capture.polling_interval_ms)
    refresh()
    window.show()
    return app.exec()
