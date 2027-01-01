"""HTTP behaviour tests using an injected synthetic model, not a pickle."""
import unittest
import json
import threading
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
import numpy as np
from app import FEATURES, MAX_PREDICTION_BODY_BYTES, create_app


class FakeModel:
    def __init__(self):
        self.calls = []

    def predict(self, features):
        self.calls.append(features)
        return np.array([1])


class RainfallAppTests(unittest.TestCase):
    def setUp(self):
        self.model = FakeModel()
        self.client = create_app(self.model).test_client()
        self.inputs = {key: i for i, key in enumerate(FEATURES)}

    def test_page_and_stylesheet(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"/style.css", response.data)
        with self.client.get("/style.css") as response:
            self.assertEqual(response.status_code, 200)

    def test_other_repo_files_not_exposed(self):
        self.assertEqual(self.client.get("/rainfall_prediction_model.pkl").status_code, 404)
        self.assertEqual(self.client.get("/static/README.md").status_code, 404)

    def test_prediction_uses_feature_order(self):
        response = self.client.post("/predict", json=self.inputs)
        self.assertEqual(response.status_code, 200)
        self.assertIn("Rain Tomorrow", response.json["prediction"])
        np.testing.assert_array_equal(self.model.calls[0], np.array([list(range(7))]))

    def test_missing_and_invalid_values_not_sent_to_model(self):
        for bad in (None, {}, {"cloud": 1}, {**self.inputs, "cloud": True},
                    {**self.inputs, "cloud": "nan"}, {**self.inputs, "cloud": "inf"}):
            with self.subTest(bad=bad):
                self.assertEqual(self.client.post("/predict", json=bad).status_code, 400)
        self.assertEqual(self.model.calls, [])

    def test_overflowing_integers_return_input_error(self):
        for value in (10 ** 309, -(10 ** 309), "1e309"):
            with self.subTest(value_type=type(value).__name__, negative=str(value).startswith("-")):
                response = self.client.post("/predict", json={**self.inputs, "pressure": value})
                self.assertEqual(response.status_code, 400)
                self.assertIn("pressure", response.json["error"])
        self.assertEqual(self.model.calls, [])

        # Large values that are finite are still accepted by this demo's
        # numeric input contract (no realistic meteorological range checks).
        response = self.client.post("/predict", json={**self.inputs, "pressure": 10 ** 300})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.model.calls[0][0, 2], 1e300)

    def test_request_body_limit_returns_json_before_model_invocation(self):
        body = json.dumps(self.inputs).encode("utf-8")
        at_limit = body + b" " * (MAX_PREDICTION_BODY_BYTES - len(body))
        accepted = self.client.post("/predict", data=at_limit, content_type="application/json")
        self.assertEqual(accepted.status_code, 200)
        self.assertEqual(len(self.model.calls), 1)

        for extra in (1, 4096):
            with self.subTest(extra=extra):
                oversized = self.client.post(
                    "/predict", data=at_limit + b" " * extra, content_type="application/json",
                )
                self.assertEqual(oversized.status_code, 413)
                self.assertEqual(
                    oversized.json,
                    {"error": "Weather input is too large. Enter only the requested numbers."},
                )
        # The server rejected both over-limit bodies without running prediction.
        self.assertEqual(len(self.model.calls), 1)

        recovered = self.client.post("/predict", json=self.inputs)
        self.assertEqual(recovered.status_code, 200)
        self.assertEqual(len(self.model.calls), 2)

    def test_prediction_rejects_duplicate_or_unrequested_fields(self):
        # A duplicated field must not silently replace the first value.
        duplicate = json.dumps(self.inputs)[:-1] + ', "cloud": 999}'
        for raw in (duplicate, json.dumps({**self.inputs, "unexpected": "synthetic"})):
            with self.subTest(raw=raw):
                response = self.client.post("/predict", data=raw, content_type="application/json")
                self.assertEqual(response.status_code, 400)
                self.assertIn("error", response.json)
        self.assertEqual(self.model.calls, [])
        self.assertEqual(self.client.post("/predict", json=self.inputs).status_code, 200)
        self.assertEqual(len(self.model.calls), 1)

    def test_malformed_and_deep_json_fail_closed(self):
        deep = "[" * 1400 + "0" + "]" * 1400
        for raw in ("{", deep, b"\xff\xfe\xff"):
            with self.subTest(kind=type(raw).__name__):
                response = self.client.post("/predict", data=raw, content_type="application/json")
                self.assertEqual(response.status_code, 400)
                self.assertIn("error", response.json)
        self.assertEqual(self.model.calls, [])
        self.assertEqual(self.client.post("/predict", data=json.dumps(self.inputs), content_type="text/plain").status_code, 400)

    def test_model_response_requires_one_numeric_binary_label(self):
        class OutputModel:
            def __init__(self, output):
                self.output = output

            def predict(self, features):
                return self.output

        for invalid in ([1, 0], [[1]], np.array([[1]]), [True], ["1"], [float("nan")], 1, [], [2], [1+0j]):
            with self.subTest(output=invalid):
                client = create_app(OutputModel(invalid)).test_client()
                with self.assertLogs("app", level="ERROR"):
                    response = client.post("/predict", json=self.inputs)
                self.assertEqual(response.status_code, 500)
                self.assertEqual(response.json, {"error": "Could not make a prediction. Try again later."})

        for valid, expected in ((np.array([0]), "No Rain"), (np.array([1.0]), "Rain Tomorrow")):
            with self.subTest(output=valid):
                response = create_app(OutputModel(valid)).test_client().post("/predict", json=self.inputs)
                self.assertEqual(response.status_code, 200)
                self.assertIn(expected, response.json["prediction"])

    def test_concurrent_first_requests_load_model_once(self):
        app = create_app()
        start = threading.Barrier(2)
        second_load = threading.Event()
        load_calls = []
        load_lock = threading.Lock()

        def fake_load(_path):
            with load_lock:
                load_calls.append(1)
                if len(load_calls) > 1:
                    second_load.set()
            # Give the other simultaneous request an opportunity to enter
            # the loader. A guarded loader will time out here exactly once.
            second_load.wait(timeout=0.5)
            return {"model": FakeModel()}

        def request_prediction():
            start.wait(timeout=3)
            with app.test_client() as client:
                response = client.post("/predict", json=self.inputs)
                return response.status_code, response.json

        with patch("app.joblib.load", side_effect=fake_load):
            with ThreadPoolExecutor(max_workers=2) as pool:
                pending = [pool.submit(request_prediction) for _ in range(2)]
                answers = [future.result(timeout=5) for future in pending]
            self.assertEqual(len(load_calls), 1)
            self.assertTrue(all(status == 200 and "Rain Tomorrow" in payload["prediction"]
                                for status, payload in answers))
            with app.test_client() as client:
                self.assertEqual(client.post("/predict", json=self.inputs).status_code, 200)
            self.assertEqual(len(load_calls), 1)

    def test_invalid_loaded_model_does_not_poison_cache(self):
        app = create_app()
        good_model = FakeModel()
        with patch("app.joblib.load", side_effect=[
            {"model": object()}, RuntimeError("synthetic load error"), {"model": good_model},
        ]) as loader, app.test_client() as client:
            for _ in range(2):
                with self.assertLogs("app", level="ERROR"):
                    response = client.post("/predict", json=self.inputs)
                self.assertEqual(response.status_code, 500)
                self.assertEqual(response.json, {"error": "Could not make a prediction. Try again later."})
            for _ in range(2):
                self.assertEqual(client.post("/predict", json=self.inputs).status_code, 200)
            self.assertEqual(loader.call_count, 3)
            self.assertEqual(len(good_model.calls), 2)

    def test_invalid_request_does_not_load_model(self):
        with patch("app.joblib.load") as loader:
            with create_app().test_client() as client:
                self.assertEqual(client.get("/").status_code, 200)
                self.assertEqual(client.post("/predict", json={"cloud": False}).status_code, 400)
            loader.assert_not_called()

    def test_model_error_does_not_expose_internal_exception(self):
        class BadModel:
            def predict(self, features):
                raise RuntimeError("synthetic private path")
        client = create_app(BadModel()).test_client()
        with self.assertLogs("app", level="ERROR"):
            response = client.post("/predict", json=self.inputs)
        self.assertEqual(response.status_code, 500)
        self.assertNotIn("synthetic private path", response.json["error"])


if __name__ == "__main__":
    unittest.main()
