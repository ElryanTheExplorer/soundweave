CAMELOT_COMPATIBLE = {}

def _build_camelot_graph():
    for num in range(1, 13):
        for letter in ("A", "B"):
            key = f"{num}{letter}"
            compatible = set()
            compatible.add(key)
            prev_num = 12 if num == 1 else num - 1
            next_num = 1 if num == 12 else num + 1
            compatible.add(f"{prev_num}{letter}")
            compatible.add(f"{next_num}{letter}")
            other = "B" if letter == "A" else "A"
            compatible.add(f"{num}{other}")
            CAMELOT_COMPATIBLE[key] = compatible

_build_camelot_graph()


def key_score(camelot_a, camelot_b):
    if not camelot_a or not camelot_b or camelot_a == "?" or camelot_b == "?":
        return 0.5
    if camelot_b in CAMELOT_COMPATIBLE.get(camelot_a, set()):
        return 1.0
    num_a = int(camelot_a[:-1])
    num_b = int(camelot_b[:-1])
    dist = min(abs(num_a - num_b), 12 - abs(num_a - num_b))
    return max(0.0, 1.0 - dist * 0.15)


def bpm_score(bpm_a, bpm_b):
    if not bpm_a or not bpm_b or bpm_a <= 0 or bpm_b <= 0:
        return 0.5
    delta = abs(bpm_a - bpm_b)
    half_delta = abs(bpm_a - bpm_b * 2)
    double_delta = abs(bpm_a - bpm_b / 2)
    best_delta = min(delta, half_delta, double_delta)
    if best_delta <= 3:
        return 1.0
    if best_delta <= 8:
        return 0.85
    if best_delta <= 15:
        return 0.6
    return max(0.0, 1.0 - best_delta * 0.02)


def energy_score(energy_a, energy_b, target_slope=0.0):
    if energy_a is None or energy_b is None:
        return 0.5
    actual_slope = energy_b - energy_a
    diff = abs(actual_slope - target_slope)
    return max(0.0, 1.0 - diff * 2.0)


def valence_score(valence_a, valence_b):
    if valence_a is None or valence_b is None:
        return 0.5
    diff = abs(valence_a - valence_b)
    if diff <= 0.15:
        return 1.0
    if diff <= 0.3:
        return 0.7
    return max(0.0, 1.0 - diff)


def transition_score(track_a, track_b, energy_target_slope=0.0):
    scores = {
        "key": key_score(track_a["camelot"], track_b["camelot"]),
        "bpm": bpm_score(track_a["effective_bpm"], track_b["effective_bpm"]),
        "energy": energy_score(track_a["energy"], track_b["energy"], energy_target_slope),
        "valence": valence_score(track_a["valence"], track_b["valence"]),
    }
    weights = {"key": 0.35, "bpm": 0.30, "energy": 0.20, "valence": 0.15}
    total = sum(scores[k] * weights[k] for k in scores)
    return total, scores
