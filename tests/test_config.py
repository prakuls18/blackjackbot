import tempfile
import unittest
from pathlib import Path

from blackjack_bot.config import AppConfig, load_config, save_config


class ConfigTests(unittest.TestCase):
    def test_default_config_round_trips_without_yaml_dependency(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "blackjack.config.yaml"
            save_config(AppConfig.default(), path)
            text = path.read_text(encoding="utf-8")
            self.assertIn("double_allowed_totals: null", text)
            self.assertIn("regions: {}", text)
            loaded = load_config(path)
            self.assertEqual(loaded.rules.deck_count, 6)
            self.assertEqual(loaded.capture.regions, {})


if __name__ == "__main__":
    unittest.main()

