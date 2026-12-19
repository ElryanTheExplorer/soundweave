import random
import math
from .db import get_db
from .transitions import transition_score
from .preference import PreferenceModel

RECENCY_WINDOW = 20
DISCOVERY_BONUS = 0.1
EXPLORATION_EPSILON = 0.1


class FlowEngine:
    def __init__(self, db_path=None):
        self.db_path = db_path
        self.model = PreferenceModel(db_path)
        self.recently_played = []
        self.session_energy_target = 0.0
        self.session_tracks_played = 0

    def set_energy_slope(self, slope):
        self.session_energy_target = slope

    def record_event(self, track_uri, event_type, position_ms=None, duration_ms=None, context=None):
        conn = get_db(self.db_path)
        from datetime import datetime, timezone
        import json as _json
        conn.execute(
            "INSERT INTO events (timestamp, track_uri, event_type, position_ms, duration_ms, context) VALUES (?, ?, ?, ?, ?, ?)",
            (
                datetime.now(timezone.utc).isoformat(),
                track_uri,
                event_type,
                position_ms,
                duration_ms,
                _json.dumps(context) if context else None,
            ),
        )
        conn.commit()

        track = conn.execute("SELECT * FROM tracks WHERE uri = ?", (track_uri,)).fetchone()
        conn.close()
        if track:
            self.model.update(dict(track), event_type)

    def pick_next(self, current_track=None, pool_source=None, n_candidates=50):
        conn = get_db(self.db_path)

        query = "SELECT * FROM tracks"
        params = []
        if pool_source:
            query += " WHERE source = ?"
            params.append(pool_source)

        all_tracks = [dict(r) for r in conn.execute(query, params).fetchall()]
        conn.close()

        recent_uris = set(self.recently_played[-RECENCY_WINDOW:])
        candidates = [t for t in all_tracks if t["uri"] not in recent_uris]

        if not candidates:
            candidates = all_tracks

        if random.random() < EXPLORATION_EPSILON:
            pick = random.choice(candidates)
            return pick, {"method": "exploration", "scores": {}}

        scored = []
        for track in candidates:
            pref_score = self.model.score_track(track)

            trans_total = 0.5
            trans_detail = {}
            if current_track:
                trans_total, trans_detail = transition_score(
                    current_track, track, self.session_energy_target
                )

            discovery = DISCOVERY_BONUS if track["source"] == "saved_album" else 0.0

            combined = (pref_score * 0.5) + (trans_total * 0.4) + (discovery * 0.1)
            scored.append((combined, pref_score, trans_total, trans_detail, track))

        scored.sort(key=lambda x: x[0], reverse=True)
        top = scored[:n_candidates]

        weights = [s[0] for s in top]
        total_w = sum(weights)
        if total_w > 0:
            probs = [w / total_w for w in weights]
        else:
            probs = [1.0 / len(top)] * len(top)

        idx = random.choices(range(len(top)), weights=probs, k=1)[0]
        combined, pref, trans, trans_detail, pick = top[idx]

        self.recently_played.append(pick["uri"])
        self.session_tracks_played += 1

        explanation = {
            "method": "scored",
            "combined": round(combined, 4),
            "preference": round(pref, 4),
            "transition": round(trans, 4),
            "transition_detail": {k: round(v, 4) for k, v in trans_detail.items()},
            "feature_contributions": self.model.explain_score(pick),
            "rank": idx + 1,
            "pool_size": len(candidates),
        }

        return pick, explanation

    def get_queue(self, current_track=None, n=5):
        queue = []
        prev = current_track
        played_in_queue = set(self.recently_played[-RECENCY_WINDOW:])

        for _ in range(n):
            pick, explanation = self.pick_next(prev)
            if pick["uri"] in played_in_queue:
                continue
            played_in_queue.add(pick["uri"])
            queue.append({"track": pick, "explanation": explanation})
            prev = pick

        return queue

    def get_model_state(self):
        return {
            "weights": self.model.get_weight_summary(),
            "interaction_count": self.model.interaction_count,
            "session_tracks": self.session_tracks_played,
            "recently_played": len(self.recently_played),
        }
