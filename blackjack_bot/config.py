from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from blackjack_bot.rules import TableRules


@dataclass(frozen=True, slots=True)
class CaptureRegion:
    x: int
    y: int
    width: int
    height: int

    @classmethod
    def from_mapping(cls, mapping: dict[str, Any]) -> "CaptureRegion":
        return cls(
            x=int(mapping["x"]),
            y=int(mapping["y"]),
            width=int(mapping["width"]),
            height=int(mapping["height"]),
        )

    def to_mss(self) -> dict[str, int]:
        return {"left": self.x, "top": self.y, "width": self.width, "height": self.height}


@dataclass(slots=True)
class CaptureConfig:
    monitor: int = 1
    polling_interval_ms: int = 700
    confidence_threshold: float = 0.82
    template_dir: str = "templates"
    regions: dict[str, CaptureRegion] = field(default_factory=dict)

    @classmethod
    def from_mapping(cls, mapping: dict[str, Any] | None) -> "CaptureConfig":
        if not mapping:
            return cls()
        regions = {
            name: CaptureRegion.from_mapping(region)
            for name, region in (mapping.get("regions") or {}).items()
        }
        return cls(
            monitor=int(mapping.get("monitor", 1)),
            polling_interval_ms=int(mapping.get("polling_interval_ms", 700)),
            confidence_threshold=float(mapping.get("confidence_threshold", 0.82)),
            template_dir=str(mapping.get("template_dir", "templates")),
            regions=regions,
        )


@dataclass(slots=True)
class AppConfig:
    rules: TableRules = field(default_factory=TableRules)
    capture: CaptureConfig = field(default_factory=CaptureConfig)

    @classmethod
    def default(cls) -> "AppConfig":
        return cls()

    @classmethod
    def from_mapping(cls, mapping: dict[str, Any]) -> "AppConfig":
        return cls(
            rules=TableRules.from_mapping(mapping.get("rules")),
            capture=CaptureConfig.from_mapping(mapping.get("capture")),
        )

    def to_mapping(self) -> dict[str, Any]:
        capture = asdict(self.capture)
        capture["regions"] = {
            name: asdict(region) for name, region in self.capture.regions.items()
        }
        return {
            "rules": asdict(self.rules) | {"metadata": dict(self.rules.metadata)},
            "capture": capture,
        }


def load_config(path: str | Path) -> AppConfig:
    path = Path(path)
    if not path.exists():
        return AppConfig.default()
    text = path.read_text(encoding="utf-8")
    if path.suffix.lower() == ".json":
        return AppConfig.from_mapping(json.loads(text))
    try:
        import yaml  # type: ignore
    except ModuleNotFoundError:
        return AppConfig.from_mapping(_parse_simple_yaml(text))
    return AppConfig.from_mapping(yaml.safe_load(text) or {})


def save_config(config: AppConfig, path: str | Path) -> None:
    path = Path(path)
    mapping = config.to_mapping()
    if path.suffix.lower() == ".json":
        path.write_text(json.dumps(mapping, indent=2) + "\n", encoding="utf-8")
        return
    try:
        import yaml  # type: ignore
    except ModuleNotFoundError:
        path.write_text(_dump_simple_yaml(mapping), encoding="utf-8")
        return
    path.write_text(yaml.safe_dump(mapping, sort_keys=False), encoding="utf-8")


def _parse_scalar(value: str) -> Any:
    value = value.strip()
    if value.lower() in {"true", "false"}:
        return value.lower() == "true"
    if value.lower() in {"null", "none", "~"}:
        return None
    if value == "{}":
        return {}
    if value.startswith("[") and value.endswith("]"):
        inner = value[1:-1].strip()
        if not inner:
            return []
        return [_parse_scalar(part) for part in inner.split(",")]
    try:
        if "." in value:
            return float(value)
        return int(value)
    except ValueError:
        return value.strip("\"'")


def _parse_simple_yaml(text: str) -> dict[str, Any]:
    root: dict[str, Any] = {}
    stack: list[tuple[int, dict[str, Any]]] = [(-1, root)]
    for raw_line in text.splitlines():
        if not raw_line.strip() or raw_line.lstrip().startswith("#"):
            continue
        indent = len(raw_line) - len(raw_line.lstrip(" "))
        key, _, raw_value = raw_line.strip().partition(":")
        while stack and indent <= stack[-1][0]:
            stack.pop()
        parent = stack[-1][1]
        if raw_value.strip() == "":
            child: dict[str, Any] = {}
            parent[key] = child
            stack.append((indent, child))
        else:
            parent[key] = _parse_scalar(raw_value)
    return root


def _dump_simple_yaml(mapping: dict[str, Any], indent: int = 0) -> str:
    lines: list[str] = []
    prefix = " " * indent
    for key, value in mapping.items():
        if isinstance(value, dict):
            if value:
                lines.append(f"{prefix}{key}:")
                lines.append(_dump_simple_yaml(value, indent + 2).rstrip())
            else:
                lines.append(f"{prefix}{key}: {{}}")
        elif isinstance(value, tuple):
            lines.append(f"{prefix}{key}: {list(value)}")
        elif value is None:
            lines.append(f"{prefix}{key}: null")
        else:
            lines.append(f"{prefix}{key}: {str(value).lower() if isinstance(value, bool) else value}")
    return "\n".join(line for line in lines if line != "") + "\n"
