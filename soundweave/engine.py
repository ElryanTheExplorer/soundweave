"""Flow Engine v2 — session-aware recommendation with Thompson sampling.

Changes from v1:
- Thompson sampling replaces ε-greedy (exploration driven by uncertainty)
- Session tracking (Brost WWW'19: previous tracks predict skips)
- Play count integration from streaming history
- Time-of-day context awareness
"""

import random
from datetime import datetime, timezone
import json as _json
from .db import get_db
from .transitions import transition_score
from .preference import PreferenceModel

RECENCY_WINDOW = 20
DISCOVERY_BONUS = 0.1


class FlowEngine:
    def __init__(self, db_path=None, user_id="primary"):
        self.db_path = db_path
        self.user_id = user_id
        self.model = PreferenceModel(db_path, user_id=user_id)
        self.recently_played = []
        self.session_energy_target = 0.0
        self.session_tracks_played = 0
        self.current_session_id = None
        self._start_session()

    def _start_session(self):
        conn = get_db(self.db_path)
        now = datetime.now(timezone.utc)
        context = {
            "hour": now.hour,
            "day_of_week": now.weekday(),
            "time_category": _time_category(now.hour),
        }
        cursor = conn.execute(
            "INSERT INTO sessions (started_at, context, user_id) VALUES (?, ?, ?)",
            (now.isoformat(), _json.dumps(context), self.user_id),
        )
        self.current_session_id = cursor.lastrowid
        conn.commit()
        conn.close()

    def set_energy_slope(self, slope):
        self.session_energy_target = slope
        if self.current_session_id:
            conn = get_db(self.db_path)
            conn.execute(
                "UPDATE sessions SET energy_target = ? WHERE id = ?",
                (slope, self.current_session_id),
            )
            conn.commit()
            conn.close()

    def record_event(self, track_uri, event_type, position_ms=None,
                     duration_ms=None, context=None):
        conn = get_db(self.db_path)
        conn.execute(
            """INSERT INTO events (timestamp, track_uri, event_type,
               position_ms, duration_ms, context, session_id, user_id)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                datetime.now(timezone.utc).isoformat(),
                track_uri,
                event_type,
                position_ms,
                duration_ms,
                _json.dumps(context) if context else None,
                self.current_session_id,
                self.user_id,
            ),
        )
        # update session track count
        if self.current_session_id:
            conn.execute(
                "UPDATE sessions SET track_count = track_count + 1 WHERE id = ?",
                (self.current_session_id,),
            )
        conn.commit()

        track = conn.execute(
            "SELECT * FROM tracks WHERE uri = ?", (track_uri,)
        ).fetchone()
        conn.close()
        if track:
            self.model.update(dict(track), event_type)

    def pick_next(self, current_track=None, pool_source=None, n_candidates=50):
        conn = get_db(self.db_path)

        query = """SELECT t.* FROM tracks t
                   INNER JOIN user_tracks ut ON t.uri = ut.track_uri
                   WHERE ut.user_id = ?"""
        params = [self.user_id]
        if pool_source:
            query += " AND t.source = ?"
            params.append(pool_source)

        all_tracks = [dict(r) for r in conn.execute(query, params).fetchall()]

        feature_cols = ("energy", "valence", "danceability", "tempo", "loudness")
        all_tracks = [
            t for t in all_tracks
            if any(t.get(c) is not None and t.get(c) != 0.0 for c in feature_cols)
        ]

        # get play counts from streaming history for replay bonus
        play_counts = {}
        try:
            rows = conn.execute(
                """SELECT matched_uri, COUNT(*) as plays
                   FROM streaming_history WHERE matched_uri IS NOT NULL
                   GROUP BY matched_uri"""
            ).fetchall()
            play_counts = {r["matched_uri"]: r["plays"] for r in rows}
        except Exception:
            pass

        conn.close()

        recent_uris = set(self.recently_played[-RECENCY_WINDOW:])
        candidates = [t for t in all_tracks if t["uri"] not in recent_uris]
        if not candidates:
            candidates = all_tracks

        # Thompson sampling: scores are drawn from posterior,
        # so exploration happens naturally where uncertainty is high
        scored = []
        for track in candidates:
            # Thompson-sampled preference score
            pref_score = self.model.sample_score(track)

            trans_total = 0.5
            trans_detail = {}
            if current_track:
                trans_total, trans_detail = transition_score(
                    current_track, track, self.session_energy_target
                )

            discovery = DISCOVERY_BONUS if track["source"] == "saved_album" else 0.0

            # play count factor: slight penalty for overplayed tracks
            plays = play_counts.get(track["uri"], 0)
            fatigue = min(plays * 0.005, 0.15) if plays > 10 else 0.0

            combined = (pref_score * 0.5) + (trans_total * 0.4) + (discovery * 0.1) - fatigue
            scored.append((combined, pref_score, trans_total, trans_detail, fatigue, track))

        scored.sort(key=lambda x: x[0], reverse=True)
        top = scored[:n_candidates]

        # weighted random from top candidates (Thompson sampling already
        # injected stochasticity, so this is lighter than v1's ε-greedy)
        weights = [max(s[0], 0.001) for s in top]
        total_w = sum(weights)
        probs = [w / total_w for w in weights]

        idx = random.choices(range(len(top)), weights=probs, k=1)[0]
        combined, pref, trans, trans_detail, fatigue, pick = top[idx]

        self.recently_played.append(pick["uri"])
        self.session_tracks_played += 1

        # get point-estimate score for display
        exploit_score = self.model.score_track(pick)

        explanation = {
            "method": "thompson",
            "combined": round(combined, 4),
            "preference": round(pref, 4),
            "preference_exploit": round(exploit_score, 4),
            "transition": round(trans, 4),
            "transition_detail": {k: round(v, 4) for k, v in trans_detail.items()},
            "fatigue": round(fatigue, 4),
            "feature_contributions": self.model.explain_score(pick),
            "exploration": self.model.get_exploration_stats(),
            "rank": idx + 1,
            "pool_size": len(candidates),
            "session_track": self.session_tracks_played,
        }

        return pick, explanation

    def get_queue(self, current_track=None, n=5):
        saved_recent = list(self.recently_played)
        saved_count = self.session_tracks_played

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

        self.recently_played = saved_recent
        self.session_tracks_played = saved_count
        return queue

    def get_model_state(self):
        return {
            "weights": self.model.get_weight_summary(),
            "exploration": self.model.get_exploration_stats(),
            "interaction_count": self.model.interaction_count,
            "session_tracks": self.session_tracks_played,
            "session_id": self.current_session_id,
            "recently_played": len(self.recently_played),
        }


def _time_category(hour):
    if 5 <= hour < 9:
        return "early_morning"
    elif 9 <= hour < 12:
        return "morning"
    elif 12 <= hour < 17:
        return "afternoon"
    elif 17 <= hour < 21:
        return "evening"
    elif 21 <= hour < 24:
        return "late_night"
    else:
        return "night"
