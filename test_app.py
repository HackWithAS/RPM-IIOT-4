"""HTTP behaviour tests using an injected synthetic model, not a pickle."""
import unittest
import numpy as np
from app import FEATURES, create_app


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
