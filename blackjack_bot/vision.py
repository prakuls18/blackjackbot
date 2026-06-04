from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterable

from blackjack_bot.cards import RANKS, Rank, normalize_rank
from blackjack_bot.config import CaptureRegion


@dataclass(frozen=True, slots=True)
class Recognition:
    rank: Rank | None
    confidence: float
    region_name: str


@dataclass(slots=True)
class Calibration:
    regions: dict[str, CaptureRegion]
    template_dir: Path

    @classmethod
    def load(cls, path: str | Path) -> "Calibration":
        path = Path(path)
        data = json.loads(path.read_text(encoding="utf-8"))
        return cls(
            regions={
                name: CaptureRegion.from_mapping(region)
                for name, region in data.get("regions", {}).items()
            },
            template_dir=Path(data.get("template_dir", "templates")),
        )

    def save(self, path: str | Path) -> None:
        path = Path(path)
        payload = {
            "regions": {name: asdict(region) for name, region in self.regions.items()},
            "template_dir": str(self.template_dir),
        }
        path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


class OptionalDependencyError(RuntimeError):
    pass


class ScreenCapture:
    def __init__(self):
        try:
            import mss  # type: ignore
        except ModuleNotFoundError as exc:
            raise OptionalDependencyError(
                "Screen capture requires the vision extra: pip install -e '.[vision]'"
            ) from exc
        self._mss = mss.mss()

    def capture_region(self, region: CaptureRegion):
        return self._mss.grab(region.to_mss())

    def save_region(self, region: CaptureRegion, output_path: str | Path) -> None:
        try:
            import mss.tools  # type: ignore
        except ModuleNotFoundError as exc:
            raise OptionalDependencyError(
                "Saving captures requires the vision extra: pip install -e '.[vision]'"
            ) from exc
        image = self.capture_region(region)
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        mss.tools.to_png(image.rgb, image.size, output=str(output_path))


class TemplateMatcher:
    def __init__(self, template_dir: str | Path):
        try:
            import cv2  # type: ignore
            import numpy as np  # type: ignore
        except ModuleNotFoundError as exc:
            raise OptionalDependencyError(
                "Template matching requires the vision extra: pip install -e '.[vision]'"
            ) from exc
        self.cv2 = cv2
        self.np = np
        self.template_dir = Path(template_dir)
        self.templates = self._load_templates()

    def _load_templates(self) -> dict[Rank, list[object]]:
        templates: dict[Rank, list[object]] = {rank: [] for rank in RANKS}
        if not self.template_dir.exists():
            return templates
        for rank_dir in self.template_dir.iterdir():
            if not rank_dir.is_dir():
                continue
            try:
                rank = normalize_rank(rank_dir.name)
            except ValueError:
                continue
            for image_path in rank_dir.glob("*"):
                if image_path.suffix.lower() not in {".png", ".jpg", ".jpeg"}:
                    continue
                image = self.cv2.imread(str(image_path), self.cv2.IMREAD_GRAYSCALE)
                if image is not None:
                    templates[rank].append(image)
        return templates

    def recognize(self, image, region_name: str, confidence_threshold: float = 0.82) -> Recognition:
        frame = self._to_gray(image)
        best_rank: Rank | None = None
        best_score = 0.0
        for rank, templates in self.templates.items():
            for template in templates:
                score = self._score(frame, template)
                if score > best_score:
                    best_rank = rank
                    best_score = score
        if best_score < confidence_threshold:
            return Recognition(None, best_score, region_name)
        return Recognition(best_rank, best_score, region_name)

    def recognize_many(
        self,
        named_images: Iterable[tuple[str, object]],
        confidence_threshold: float = 0.82,
    ) -> list[Recognition]:
        return [
            self.recognize(image, name, confidence_threshold)
            for name, image in named_images
        ]

    def _to_gray(self, image):
        array = self.np.asarray(image)
        if array.ndim == 2:
            return array
        if array.shape[-1] == 4:
            return self.cv2.cvtColor(array, self.cv2.COLOR_BGRA2GRAY)
        return self.cv2.cvtColor(array, self.cv2.COLOR_BGR2GRAY)

    def _score(self, frame, template) -> float:
        if frame.shape[0] < template.shape[0] or frame.shape[1] < template.shape[1]:
            template = self.cv2.resize(template, (frame.shape[1], frame.shape[0]))
        result = self.cv2.matchTemplate(frame, template, self.cv2.TM_CCOEFF_NORMED)
        return float(result.max())
