import logging
from pathlib import Path

from ultralytics import YOLO
from ultralytics.engine.results import Results

from config.config_loader import ModelConfig
from models.base_model import BaseModel
from ultralytics.utils import set_logging

from project_root import PROJECT_ROOT

logger = logging.getLogger(__name__)

DEFAULT_TRACKER_PATH = PROJECT_ROOT / "config" / "botsort.yaml"
DEFAULT_IMGSZ = 640


class YOLOModel(BaseModel):
    def __init__(self, dataset_path: str):
        super().__init__(dataset_path)
        self.config = self.config_loader.load_config(ModelConfig.YOLO)
        self.model = None
        if self.config.get("logging", False):
            set_logging()
            logging.basicConfig(level=logging.INFO, format="%(message)s")
            logger.setLevel(logging.INFO)
            logger.info("YOLO logging enabled")

    def _get_model(self):
        if self.model is None:
            logger.info("Loading YOLO model: %s", self.config["weights"])
            self.model = YOLO(self.config["weights"])
        return self.model

    def _predict_kwargs(self, show: bool | None, stream: bool, overrides: dict) -> dict:
        kwargs = dict(
            source=self.dataset_path,
            show=self.config.get("show", False) if show is None else show,
            classes=self.config["classes"],
            device=self.config["device"],
            conf=self.config["conf"],
            iou=self.config["iou"],
            imgsz=self.config.get("imgsz", DEFAULT_IMGSZ),
            stream=stream,
        )
        kwargs.update(overrides)
        return kwargs

    def run_prediction(self, show: bool = None, stream: bool = False, **overrides) -> list[Results]:
        logger.info("Running YOLO prediction on source: %s", self.dataset_path)
        return self._get_model().predict(**self._predict_kwargs(show, stream, overrides))

    def run_tracking(
        self,
        show: bool = None,
        stream: bool = False,
        tracker_path: str | Path | None = None,
        **overrides,
    ):
        logger.info("Running YOLO tracking on source: %s", self.dataset_path)
        return self._get_model().track(
            **self._predict_kwargs(show, stream, overrides),
            persist=True,
            tracker=str(tracker_path or DEFAULT_TRACKER_PATH),
        )
