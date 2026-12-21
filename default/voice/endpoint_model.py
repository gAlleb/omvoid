"""Optional local end-of-turn prediction for a pause in live 16 kHz speech."""
import sys

import models


def _filters(np):
    # Whisper uses 80 area-normalized Slaney triangles on a 400-point spectrum.
    # The frequency scale is linear below 1 kHz and logarithmic above it.
    scale = 27 / np.log(6.4)
    mel = np.linspace(0, 15 + scale * np.log(8), 82)
    edges = np.where(mel < 15, mel * (1000 / 15), 1000 * np.exp((mel - 15) / scale))
    low, mid, high = edges[:-2, None], edges[1:-1, None], edges[2:, None]
    hz = np.arange(201) * 40
    slope = np.minimum((hz - low) / (mid - low), (high - hz) / (high - mid))
    return (np.maximum(0, slope) * 2 / (high - low)).astype(np.float32)


def _features(np, audio, filters, window):
    # Smart Turn classifies the last eight seconds, including the pause.
    x = np.asarray(audio[-128000:], dtype=np.float32)
    x = np.pad(x, (128000 - len(x), 0))
    x = (x - x.mean()) / np.sqrt(x.var() + 1e-7)
    frames = np.lib.stride_tricks.sliding_window_view(np.pad(x, 200, mode="reflect"), 400)
    power = np.abs(np.fft.rfft(frames[:-1:160] * window)) ** 2
    mel = np.einsum("mf,tf->mt", filters, power)
    db = np.log10(np.maximum(mel, 1e-10))
    return ((np.maximum(db, db.max() - 8) + 4) / 4).astype(np.float32)[None]


def load_detector(cfg):
    if not cfg.get("smart_turn") or not models.turn_installed():
        return None
    for key in models.TURN_ASSETS[1:]:
        sys.path.insert(0, str(models.path(key)))
    import numpy as np
    import onnxruntime as ort

    options = ort.SessionOptions()
    options.intra_op_num_threads = options.inter_op_num_threads = 1
    options.add_session_config_entry("session.intra_op.allow_spinning", "0")
    engine = ort.InferenceSession(str(models.path("smart-turn") / "smart-turn.onnx"),
                                  sess_options=options, providers=["CPUExecutionProvider"])
    filters = _filters(np)
    window = np.hanning(401)[:-1].astype(np.float32)

    def complete(audio):
        features = _features(np, audio, filters, window)
        prediction = engine.run(None, {"input_features": features})[0]
        return prediction.item() > 0.5

    return complete
