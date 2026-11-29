import shutil
import signal

import numpy as np
import pytest

from app.services.mp4_encoder import Mp4Encoder, Mp4EncoderError

pytestmark = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")


def test_write_frame_after_sigkill_reports_likely_oom(tmp_path) -> None:
    # The kernel OOM killer SIGKILLs ffmpeg, which leaves stderr empty; the
    # error must still say why instead of "(no ffmpeg output captured)" alone.
    encoder = Mp4Encoder(tmp_path / "out.mp4", width=64, height=64, fps=10)
    encoder._process.send_signal(signal.SIGKILL)
    encoder._process.wait()

    frame = np.zeros((64, 64, 3), dtype=np.uint8)
    with pytest.raises(Mp4EncoderError, match="SIGKILL, most likely out of memory"):
        for _ in range(100):  # first writes can land in the pipe buffer
            encoder.write_frame(frame)


def test_exit_reason_formats() -> None:
    assert Mp4Encoder._exit_reason(None) == ""
    assert Mp4Encoder._exit_reason(1) == " with code 1"
    assert Mp4Encoder._exit_reason(-signal.SIGTERM) == f" (killed by signal {int(signal.SIGTERM)})"
