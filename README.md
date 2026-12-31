# Rain Prediction Model

A team-based machine learning project for predicting rainfall using weather parameters and a Flask web application.

## Team Members

* Ayush Sharma
* Shivpratap Rathore
* Vipul Kumar Sahu
* Pankaj Yadav
* Vansh Rastogi
* Kum Kum
* Dipanshi Khare

## Project attribution

This is a team coursework project. Individual contributions have not been
documented or independently verified, so this README does not assign specific
backend, frontend or model ownership to any team member.

## Features

* Predict Rain / No Rain
* Flask Backend API
* ML Model Integration
* Responsive Frontend

## Tech Stack

* Python
* Flask
* Scikit-learn
* HTML/CSS/JavaScript

## Run the local demo

From the project root, create a virtual environment (`python -m venv .venv`),
activate it, then install the pinned packages:

```sh
python -m pip install -r requirements.txt
python app.py
```

Open `http://127.0.0.1:10000`. Flask listens on loopback for local development,
not as a hardened public deployment. The browser submits JSON to `POST /predict`
with `cloud`, `humidity`, `pressure`, `wind_speed`, `direction`, `dewpoint` and
`sunshine`. The server expects finite numeric fields in that feature order.
Successful model results must contain exactly one numeric class label (0 or 1),
which maps to `Rain Tomorrow` or `No Rain`. Malformed or overflowing inputs
return HTTP 400. Duplicate JSON keys, extra fields, malformed or excessively
nested JSON, and non-JSON requests are rejected before invoking the model. JSON bodies over 8 KiB return a JSON HTTP 413 response
before model invocation. Model failures return a generic HTTP 500 response. The
browser rejects malformed prediction payloads rather than presenting a result. Numeric
validation is not a check of realistic weather ranges or model accuracy.

See [app.py](app.py) for the input contract and [index.html](index.html) for the
interface. [PPT.pdf](PPT.pdf) is the original project presentation.

Only load a trusted, reviewed model file from this project; joblib/pickle files
can execute code while loading. The model file and README are not exposed as static
downloads. Concurrent first predictions share one lazy model load per Flask app
instance; an artifact without a callable predict method does not occupy the
cache. A later valid request
can retry loading after a failure. This is not a model thread-safety or
accuracy guarantee. This is a coursework demonstration and should not be relied upon for
operational weather or safety decisions.

Run `python -m unittest -v test_app.py` to exercise the page, stylesheet, request
validation, feature ordering, concurrent initialization and error recovery with
a synthetic model and mocked artifact loader. These
tests do not load or assess the accuracy of the training artifact.

The frontend also invalidates a result when weather inputs change. Run
`node test_prediction_ui.cjs` to check the actual inline script with a synthetic
DOM and deferred responses. This test sends no network requests and does not
invoke or assess the model.
