"""Preference model with Thompson sampling (arXiv:1311.6355) and multi-layer features.

v1: ε-greedy exploration, point-estimate weights, 10 Spotify features.
v2: Thompson sampling from posterior over weights, session context,
    extensible to Essentia/MERT features when audio available.
"""

import json
import math
import numpy as np
from .db import get_db

# Spotify audio features (available now from CSV)
SPOTIFY_FEATURES = [
    "danceability", "energy", "loudness", "speechiness",
    "acousticness", "instrumentalness", "liveness", "valence",
    "tempo", "popularity",
]

# Essentia features we'll extract when audio is available
ESSENTIA_FEATURES = [
    "spectral_centroid", "spectral_contrast", "spectral_complexity",
    "spectral_rolloff", "spectral_flux", "onset_rate",
    "dynamic_complexity", "average_loudness", "dissonance",
    "bpm_histogram_stability", "danceability_essentia",
    "mood_happy", "mood_sad", "mood_aggressive", "mood_relaxed",
    "mood_acoustic", "mood_electronic", "mood_party",
]

# Active features — start with Spotify, extend as analysis runs
FEATURE_COLS = SPOTIFY_FEATURES

SIGNAL_WEIGHTS = {
    "skip_early": -1.0,
    "skip_late": -0.3,
    "full_play": 0.2,
    "like": 1.0,
    "replay": 1.5,
}

LEARNING_RATE = 0.05


class PreferenceModel:
    """Online preference model with Thompson sampling exploration.

    Instead of point-estimate weights (v1), maintains a posterior
    distribution over each feature weight: N(mu, sigma^2).
    Thompson sampling draws from this posterior to decide exploration,
    replacing ε-greedy. (arXiv:1311.6355, eugeneyan.com/writing/bandits/)

    Score = sigmoid(sampled_weights · normalized_features)
    Update = Bayesian online update of mu and sigma per feature.
    """

    def __init__(self, db_path=None, user_id="primary"):
        self.db_path = db_path
        self.user_id = user_id
        self._state_key = f"{user_id}:preference_model"
        n = len(FEATURE_COLS)
        self.feature_weights = np.zeros(n)
        self.feature_sigma = np.ones(n) * 1.0
        self.feature_means = np.zeros(n)
        self.feature_stds = np.ones(n)
        self.interaction_count = 0
        self._load_state()

    def _load_state(self):
        conn = get_db(self.db_path)
        row = conn.execute(
            "SELECT value FROM model_state WHERE key = ?",
            (self._state_key,),
        ).fetchone()
        if row:
            state = json.loads(row["value"])
            self.feature_weights = np.array(state["weights"])
            self.feature_means = np.array(state["means"])
            self.feature_stds = np.array(state["stds"])
            self.interaction_count = state.get("interaction_count", 0)
            if "sigma" in state:
                self.feature_sigma = np.array(state["sigma"])
            else:
                self.feature_sigma = np.ones(len(FEATURE_COLS)) * max(0.5, 1.0 - self.interaction_count * 0.01)
        conn.close()

    def save_state(self):
        conn = get_db(self.db_path)
        state = {
            "weights": self.feature_weights.tolist(),
            "sigma": self.feature_sigma.tolist(),
            "means": self.feature_means.tolist(),
            "stds": self.feature_stds.tolist(),
            "interaction_count": self.interaction_count,
        }
        conn.execute(
            "INSERT OR REPLACE INTO model_state (key, value) VALUES (?, ?)",
            (self._state_key, json.dumps(state)),
        )
        conn.commit()
        conn.close()

    def compute_stats(self):
        conn = get_db(self.db_path)
        cols = ', '.join(f't.{c}' for c in FEATURE_COLS)
        rows = conn.execute(
            f"SELECT {cols} FROM tracks t "
            f"INNER JOIN user_tracks ut ON t.uri = ut.track_uri "
            f"WHERE ut.user_id = ?",
            (self.user_id,),
        ).fetchall()
        conn.close()
        if not rows:
            return
        data = np.array([[r[c] for c in FEATURE_COLS] for r in rows])
        self.feature_means = data.mean(axis=0)
        self.feature_stds = data.std(axis=0)
        self.feature_stds[self.feature_stds < 1e-6] = 1.0

    def normalize(self, track):
        features = np.array([
            track[c] if track[c] is not None else 0.0 for c in FEATURE_COLS
        ])
        return (features - self.feature_means) / self.feature_stds

    def score_track(self, track):
        """Score using point-estimate weights (exploitation)."""
        normed = self.normalize(track)
        raw = float(np.dot(self.feature_weights, normed))
        return 1.0 / (1.0 + math.exp(-raw))

    def sample_score(self, track):
        """Score using Thompson-sampled weights (exploration + exploitation).

        Draws weights from posterior N(mu, sigma^2) per feature,
        then scores. Tracks with uncertain features get higher variance
        in scores, encouraging exploration where the model is least sure.
        """
        normed = self.normalize(track)
        sampled_weights = np.random.normal(self.feature_weights, self.feature_sigma)
        raw = float(np.dot(sampled_weights, normed))
        return 1.0 / (1.0 + math.exp(-max(-500, min(500, raw))))

    def explain_score(self, track):
        normed = self.normalize(track)
        contributions = {}
        for i, col in enumerate(FEATURE_COLS):
            contributions[col] = {
                "weight": round(float(self.feature_weights[i]), 4),
                "uncertainty": round(float(self.feature_sigma[i]), 4),
                "value": round(float(track[col]) if track[col] is not None else 0, 4),
                "normalized": round(float(normed[i]), 4),
                "contribution": round(float(self.feature_weights[i] * normed[i]), 4),
            }
        return contributions

    def update(self, track, event_type):
        """Bayesian online update of weight posterior.

        mu += lr * signal * features  (same as v1)
        sigma *= decay  (shrinks uncertainty with each observation)

        The sigma decay means early interactions explore broadly,
        later interactions exploit learned preferences.
        """
        signal = SIGNAL_WEIGHTS.get(event_type, 0.0)
        if signal == 0.0:
            return
        normed = self.normalize(track)
        self.feature_weights += LEARNING_RATE * signal * normed
        # shrink uncertainty on observed features (Bayesian pseudo-update)
        feature_magnitude = np.abs(normed)
        decay = 1.0 - 0.02 * feature_magnitude  # features with signal decay faster
        self.feature_sigma *= np.clip(decay, 0.3, 1.0)  # floor at 0.3 to prevent collapse
        self.interaction_count += 1
        self.save_state()

    def get_weight_summary(self):
        ranked = sorted(
            zip(FEATURE_COLS, self.feature_weights, self.feature_sigma),
            key=lambda x: abs(x[1]),
            reverse=True,
        )
        return [
            {
                "feature": name,
                "weight": round(float(w), 4),
                "uncertainty": round(float(s), 4),
                "direction": "+" if w > 0 else "-",
            }
            for name, w, s in ranked
        ]

    def get_exploration_stats(self):
        """How much the model is exploring vs exploiting."""
        avg_sigma = float(np.mean(self.feature_sigma))
        max_sigma = float(np.max(self.feature_sigma))
        min_sigma = float(np.min(self.feature_sigma))
        return {
            "avg_uncertainty": round(avg_sigma, 4),
            "max_uncertainty": round(max_sigma, 4),
            "min_uncertainty": round(min_sigma, 4),
            "exploration_level": "high" if avg_sigma > 0.7 else "medium" if avg_sigma > 0.4 else "low",
            "interactions": self.interaction_count,
        }
