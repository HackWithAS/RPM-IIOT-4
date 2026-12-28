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

## My Contribution

* Backend / Frontend / Model Integration / UI Development
  (Replace with your actual contribution)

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

Create a virtual environment, install `requirements.txt`, and run
`python app.py`. Open `http://127.0.0.1:10000`. The endpoint validates finite
weather inputs before inference and returns an explicit error status on failure.

Only load a trusted, reviewed model file from this project; joblib/pickle files
can execute code while loading. The model file and README are not exposed as static
downloads. This is a coursework demonstration and should not be relied upon for
operational weather or safety decisions.

Run `python -m unittest -v test_app.py` to exercise the page, stylesheet, request
validation, feature ordering and error responses with a synthetic model. These
tests do not load or assess the accuracy of the training artifact.

The frontend also invalidates a result when weather inputs change. Run
`node test_prediction_ui.cjs` to check the actual inline script with a synthetic
DOM and deferred responses. This test sends no network requests and does not
invoke or assess the model.
