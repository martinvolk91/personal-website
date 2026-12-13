import os
import pickle

import implicit  # noqa: F401  (needed so the pickled model's classes can be resolved)
import numpy as np
import pandas as pd
from flask import Flask, request, jsonify
from scipy.sparse import csr_matrix

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MODEL_PATH = os.environ.get(
    "MODEL_PATH", os.path.join(BASE_DIR, "artifacts", "movielens_implicit_cpu_v02.pkl")
)
MOVIES_PATH = os.environ.get(
    "MOVIES_PATH", os.path.join(BASE_DIR, "artifacts", "movies.parquet")
)

app = Flask(__name__)

# Load the recommender model and the movie catalogue once at startup
with open(MODEL_PATH, "rb") as file:
    model_load = pickle.load(file)

movies = pd.read_parquet(MOVIES_PATH)


@app.route('/api/movies/recommend', methods=['POST'])
def recommend():
    data = request.get_json()
    movie_indices = data.get('movie_ids')

    print(f"Input: {movie_indices}")

    # Create the data, indices, and indptr arrays
    data = np.ones(len(movie_indices))
    indices = np.array(movie_indices)
    indptr = np.array([0, len(movie_indices)])
    csr_matrix_manual = csr_matrix((data, indices, indptr))

    model_load.partial_fit_users([162542], csr_matrix_manual)
    ids, scores = model_load.recommend(162542, csr_matrix_manual)

    recommended_movies = list(movies[movies.movie_id.isin(ids)].title)

    print(f"Output: {recommended_movies}")
    return jsonify(recommended_movies)


if __name__ == '__main__':
    app.run(port=8000)
