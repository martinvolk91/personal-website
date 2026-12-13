import json
import logging
import os
import pickle

import implicit  # noqa: F401  (needed so the pickled model's classes can be resolved)
import numpy as np
import pandas as pd
from flask import Flask, request, jsonify
from scipy.sparse import csr_matrix
from werkzeug.exceptions import HTTPException

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MODEL_PATH = os.environ.get(
    "MODEL_PATH", os.path.join(BASE_DIR, "artifacts", "movielens_implicit_cpu_v02.pkl")
)
MOVIES_PATH = os.environ.get(
    "MOVIES_PATH", os.path.join(BASE_DIR, "artifacts", "movies.parquet")
)

MAX_INPUT_MOVIES = 100
NUM_RESULTS = 10
# Most of the model's item ids have no title in movies.parquet, so ask the model
# for extra candidates and keep the first NUM_RESULTS that have one.
NUM_CANDIDATES = 30

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
)
log = logging.getLogger("movie-recommender")

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024  # bytes; larger bodies get a 413

# Load the recommender model and the movie catalogue once at startup
with open(MODEL_PATH, "rb") as file:
    model = pickle.load(file)
NUM_ITEMS = model.item_factors.shape[0]
# Fill the model's lazily cached item Gram matrix now, so request threads only read it
_ = model.YtY

movies = pd.read_parquet(MOVIES_PATH, columns=["movie_id", "title"])
TITLES = {
    int(movie_id): title
    for movie_id, title in zip(movies.movie_id, movies.title)
    if 0 <= movie_id < NUM_ITEMS
}
if len(TITLES) != len(movies):
    log.warning("Ignoring %d movies whose id is not in the model", len(movies) - len(TITLES))
del movies


class InvalidInput(Exception):
    """Bad request input. The message is shown to the site visitor."""


def parse_movie_ids(payload):
    """Validate the request body and return the movie ids, deduplicated and sorted."""
    if not isinstance(payload, dict):
        raise InvalidInput("The request must be a JSON object.")
    movie_ids = payload.get("movie_ids")
    if not isinstance(movie_ids, list):
        raise InvalidInput("Please send the selected movies as a list in 'movie_ids'.")
    if not 1 <= len(movie_ids) <= MAX_INPUT_MOVIES:
        raise InvalidInput(f"Please select between 1 and {MAX_INPUT_MOVIES} movies.")
    # Exact type check: bool is a subclass of int, and floats/strings are not ids
    if any(type(movie_id) is not int for movie_id in movie_ids):
        raise InvalidInput("Movie ids must be whole numbers.")
    if any(movie_id not in TITLES for movie_id in movie_ids):
        raise InvalidInput("Some of the selected movies are not in our catalogue.")
    return sorted(set(movie_ids))


def recommend_titles(movie_ids):
    """Return up to NUM_RESULTS recommended titles for the given movies, best first."""
    k = len(movie_ids)
    user_items = csr_matrix(
        (np.ones(k), np.array(movie_ids), np.array([0, k])), shape=(1, NUM_ITEMS)
    )
    # recalculate_user=True computes a factor for this one-off user from user_items
    # and does not write to the model, so concurrent requests cannot affect each
    # other. The userid (0) is only used for shape checks; its factors are not read.
    ids, _ = model.recommend(0, user_items, N=NUM_CANDIDATES, recalculate_user=True)
    titles = [TITLES[i] for i in ids.tolist() if i in TITLES]
    return titles[:NUM_RESULTS]


@app.route("/api/movies/recommend", methods=["POST"])
def recommend():
    try:
        movie_ids = parse_movie_ids(request.get_json(silent=True))
    except InvalidInput as exc:
        log.info("Rejected request: %s", exc)
        return jsonify(error=str(exc)), 400

    titles = recommend_titles(movie_ids)
    log.info("Input: %s Output: %s", movie_ids, titles)
    return jsonify(titles)


@app.route("/api/movies/health", methods=["GET"])
def health():
    return jsonify(status="ok")


ERROR_MESSAGES = {
    404: "Not found.",
    405: "This method is not allowed here.",
    413: "The request is too large.",
    500: "Something went wrong on our side. Please try again later.",
}


@app.errorhandler(HTTPException)
def handle_http_error(exc):
    """Return HTTP errors (404, 405, 413, 500, ...) as JSON instead of HTML.

    Unhandled exceptions reach this as a 500 after Flask has logged the traceback,
    so the response never contains internal details.
    """
    response = exc.get_response()  # keeps headers such as Allow on a 405
    response.data = json.dumps({"error": ERROR_MESSAGES.get(exc.code, exc.name)})
    response.content_type = "application/json"
    return response


if __name__ == "__main__":
    app.run(port=8000)
