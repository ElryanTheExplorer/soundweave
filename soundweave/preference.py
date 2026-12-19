import json
import math
import numpy as np
from .db import get_db

FEATURE_COLS = [
    "danceability", "energy", "loudness", "speechiness",
    "acousticness", "instrumentalness", "liveness", "valence",
    "tempo", "popularity",
]

SIGNAL_WEIGHTS = {
    "skip_early": -1.0,
    "skip_late": -0.3,
    "full_play": 0.2,
    "like": 1.0,
    "replay": 1.5,
}

LEARNING_RATE = 0.05


class PreferenceModel:
    def __init__(self, db_path=None):
        self.db_path = db_path
        self.feature_weights = np.zeros(len(FEATURE_COLS))
        self.feature_means = np.zeros(len(FEATURE_COLS))
        self.feature_stds = np.ones(len(FEATURE_COLS))
        self.interaction_count = 0
        self._load_state()

    def _load_state(self):
        conn = get_db(self.db_path)
        row = conn.execute(
            "SELECT value FROM model_state WHERE key = 'preference_model'"
        ).fetchone()
        if row:
            state = json.loads(row["value"])
            self.feature_weights = np.array(state["weights"])
            self.feature_means = np.array(state["means"])
            self.feature_stds = np.array(state["stds"])
            self.interaction_count = state.get("interaction_count", 0)
        conn.close()

    def save_state(self):
        conn = get_db(self.db_path)
        state = {
            "weights": self.feature_weights.tolist(),
            "means": self.feature_means.tolist(),
            "stds": self.feature_stds.tolist(),
            "interaction_count": self.interaction_count,
        }
        conn.execute(
            "INSERT OR REPLACE INTO model_state (key, value) VALUES (?, ?)",
            ("preference_model", json.dumps(state)),
        )
        conn.commit()
        conn.close()

    def compute_stats(self):
        conn = get_db(self.db_path)
        rows = conn.execute(
            f"SELECT {', '.join(FEATURE_COLS)} FROM tracks WHERE source = 'liked'"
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
        normed = self.normalize(track)
        raw = float(np.dot(self.feature_weights, normed))
        return 1.0 / (1.0 + math.exp(-raw))

    def explain_score(self, track):
        normed = self.normalize(track)
        contributions = {}
        for i, col in enumerate(FEATURE_COLS):
            contributions[col] = {
                "weight": round(float(self.feature_weights[i]), 4),
                "value": round(float(track[col]) if track[col] is not None else 0, 4),
                "normalized": round(float(normed[i]), 4),
                "contribution": round(float(self.feature_weights[i] * normed[i]), 4),
            }
        return contributions

    def update(self, track, event_type):
        signal = SIGNAL_WEIGHTS.get(event_type, 0.0)
        if signal == 0.0:
            return
        normed = self.normalize(track)
        self.feature_weights += LEARNING_RATE * signal * normed
        self.interaction_count += 1
        self.save_state()

    def get_weight_summary(self):
        ranked = sorted(
            zip(FEATURE_COLS, self.feature_weights),
            key=lambda x: abs(x[1]),
            reverse=True,
        )
        return [
            {"feature": name, "weight": round(float(w), 4), "direction": "+" if w > 0 else "-"}
            for name, w in ranked
        ]
