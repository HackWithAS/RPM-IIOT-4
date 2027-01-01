"""Local rainfall prediction demo; the model is loaded only on demand."""

import json
import math
from pathlib import Path
from threading import Lock

from flask import Flask, jsonify, render_template, request, send_from_directory
import joblib
import numpy as np
from werkzeug.exceptions import RequestEntityTooLarge

ROOT = Path(__file__).resolve().parent
# Seven scalar weather inputs require very little JSON. Reject oversized
# bodies before parsing and never pass them into the model.
MAX_PREDICTION_BODY_BYTES = 8 * 1024
FEATURES = (
    "cloud", "humidity", "pressure", "wind_speed", "direction", "dewpoint", "sunshine",
)


def parse_features(data):
    if not isinstance(data, dict):
        raise ValueError("Provide a JSON object with all weather inputs.")

    if set(data) - set(FEATURES):
        raise ValueError("Use only the requested weather inputs.")

    values = []
    for key in FEATURES:
        value = data.get(key)
        if isinstance(value, bool) or value is None:
            raise ValueError(f"Provide a finite number for {key}.")
        try:
            number = float(value)
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError(f"Provide a finite number for {key}.") from exc
        if not math.isfinite(number):
            raise ValueError(f"Provide a finite number for {key}.")
        values.append(number)
    return np.array([values])


def unique_fields(pairs):
    fields = {}
    for key, value in pairs:
        if key in fields:
            raise ValueError("Duplicate JSON field.")
        fields[key] = value
    return fields


def create_app(model=None):
    app = Flask(__name__, template_folder=str(ROOT), static_folder=None)
    app.config["MAX_CONTENT_LENGTH"] = MAX_PREDICTION_BODY_BYTES
    cached_model = model
    model_load_lock = Lock()

    @app.errorhandler(RequestEntityTooLarge)
    def payload_too_large(_error):
        return jsonify(error="Weather input is too large. Enter only the requested numbers."), 413

    @app.get("/")
    def home():
        return render_template("index.html")

    @app.get("/style.css")
    def stylesheet():
        # Expose only the stylesheet; do not serve the model or arbitrary files.
        return send_from_directory(ROOT, "style.css")

    @app.post("/predict")
    def predict():
        nonlocal cached_model
        if not request.is_json:
            return jsonify(error="Provide a valid JSON object with weather inputs."), 400
        try:
            data = json.loads(request.get_data(cache=False), object_pairs_hook=unique_fields)
        except (ValueError, UnicodeDecodeError, RecursionError):
            return jsonify(error="Provide a valid JSON object with unique weather inputs."), 400
        try:
            features = parse_features(data)
        except ValueError as exc:
            return jsonify(error=str(exc)), 400

        try:
            # Coordinate lazy initialization within this Flask app instance.
            # Cache only an artifact with a callable predict method. A later
            # valid request may retry a failure to load. Predictions run
            # outside the load lock.
            with model_load_lock:
                if cached_model is None:
                    # Pickle/joblib model files execute code when loading. Only
                    # use a reviewed project artifact, never user uploads.
                    loaded = joblib.load(ROOT / "rainfall_prediction_model.pkl")
                    candidate = loaded["model"]
                    if not callable(getattr(candidate, "predict", None)):
                        raise ValueError("Unexpected model artifact")
                    cached_model = candidate
                current_model = cached_model
            predictions = np.asarray(current_model.predict(features))
            # One request contains one feature row. A batched, nested or
            # nonnumeric output is a model failure, not a weather result.
            if predictions.shape != (1,) or predictions.dtype.kind not in "iuf":
                raise ValueError("Unexpected model output")
            result = predictions[0]
            if result not in (0, 1):
                raise ValueError("Unexpected model output")
        except Exception:
            # Browser users need a recovery path, not internal exception details.
            app.logger.exception("Rainfall model unavailable or prediction failed")
            return jsonify(error="Could not make a prediction. Try again later."), 500

        label = "🌧 Rain Tomorrow" if result == 1 else "☀ No Rain"
        return jsonify(prediction=label)

    return app


app = create_app()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=10000)
