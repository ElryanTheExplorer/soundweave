"""Local audio feature extraction — Essentia + MERT.

Replaces Spotify's dead Audio Features API with local analysis.
Essentia: ~127 low/mid-level descriptors + mood/genre classifiers.
MERT: 768-dim learned music embeddings (fine-tunable).

References:
  - Essentia: essentia.upf.edu (Bogdanov et al., ISMIR 2013)
  - MERT: arXiv:2306.00107 (m-a-p/MERT-v1-95M)
"""

import json
import struct
import logging
from pathlib import Path
from datetime import datetime, timezone

from .db import get_db

log = logging.getLogger(__name__)

# lazy imports — these are heavy and optional
_essentia = None
_essentia_tf = None
_mert_model = None
_mert_processor = None


def _load_essentia():
    global _essentia
    if _essentia is not None:
        return _essentia
    try:
        import essentia.standard as es
        _essentia = es
        log.info("Essentia loaded")
        return es
    except ImportError:
        log.warning("essentia not installed — pip install essentia-tensorflow")
        return None


def _load_mert():
    global _mert_model, _mert_processor
    if _mert_model is not None:
        return _mert_model, _mert_processor
    try:
        from transformers import AutoModel, AutoFeatureExtractor
        import torch
        model_name = "m-a-p/MERT-v1-95M"
        log.info("Loading MERT model: %s", model_name)
        _mert_processor = AutoFeatureExtractor.from_pretrained(
            model_name, trust_remote_code=True
        )
        _mert_model = AutoModel.from_pretrained(
            model_name, trust_remote_code=True
        )
        _mert_model.eval()
        device = "cuda" if torch.cuda.is_available() else "cpu"
        _mert_model = _mert_model.to(device)
        log.info("MERT loaded (95M params, 768-dim embeddings) on %s", device)
        return _mert_model, _mert_processor
    except ImportError:
        log.warning("transformers/torch not installed for MERT")
        return None, None
    except Exception as e:
        log.error("Failed to load MERT: %s", e)
        return None, None


def extract_essentia_features(audio_path):
    """Extract ~127 descriptors from an audio file using Essentia.

    Returns a dict of feature_name -> value.
    """
    es = _load_essentia()
    if es is None:
        return None

    try:
        loader = es.MonoLoader(filename=str(audio_path), sampleRate=44100)
        audio = loader()
    except Exception as e:
        log.error("Failed to load audio %s: %s", audio_path, e)
        return None

    features = {}

    # rhythm
    try:
        rhythm_extractor = es.RhythmExtractor2013(method="multifeature")
        bpm, beats, beats_confidence, _, beats_intervals = rhythm_extractor(audio)
        features["bpm_essentia"] = float(bpm)
        features["beats_confidence"] = float(beats_confidence)
        features["onset_rate"] = float(es.OnsetRate()(audio)[0])
    except Exception as e:
        log.debug("Rhythm extraction failed: %s", e)

    # key and scale
    try:
        key_extractor = es.KeyExtractor()
        key, scale, strength = key_extractor(audio)
        features["key_essentia"] = key
        features["scale_essentia"] = scale
        features["key_strength"] = float(strength)
    except Exception as e:
        log.debug("Key extraction failed: %s", e)

    # spectral
    try:
        spectrum = es.Spectrum()(audio)
        features["spectral_centroid"] = float(es.Centroid()(spectrum))
        features["spectral_complexity"] = float(es.SpectralComplexity()(spectrum))
        features["spectral_rolloff"] = float(es.RollOff()(spectrum))
    except Exception as e:
        log.debug("Spectral extraction failed: %s", e)

    # dynamics
    try:
        features["dynamic_complexity"], features["loudness_dynamic"] = [
            float(x) for x in es.DynamicComplexity()(audio)
        ]
        features["average_loudness"] = float(es.Loudness()(audio))
    except Exception as e:
        log.debug("Dynamics extraction failed: %s", e)

    # danceability
    try:
        features["danceability_essentia"] = float(es.Danceability()(audio)[0])
    except Exception as e:
        log.debug("Danceability extraction failed: %s", e)

    # dissonance
    try:
        spectral_peaks = es.SpectralPeaks()(spectrum)
        if len(spectral_peaks[0]) > 0:
            features["dissonance"] = float(
                es.Dissonance()(spectral_peaks[0], spectral_peaks[1])
            )
    except Exception as e:
        log.debug("Dissonance extraction failed: %s", e)

    # MFCCs (timbral fingerprint)
    try:
        mfcc_bands, mfcc_coeffs = es.MFCC(numberCoefficients=13)(spectrum)
        for i, coeff in enumerate(mfcc_coeffs):
            features[f"mfcc_{i}"] = float(coeff)
    except Exception as e:
        log.debug("MFCC extraction failed: %s", e)

    # chroma (pitch class profile)
    try:
        hpcp = es.HPCP()(spectral_peaks[0], spectral_peaks[1])
        for i, val in enumerate(hpcp):
            features[f"chroma_{i}"] = float(val)
    except Exception as e:
        log.debug("Chroma extraction failed: %s", e)

    return features


def extract_essentia_mood(audio_path):
    """Run Essentia TF mood/genre classifiers.

    Returns dict of classifier -> probability.
    Requires essentia-tensorflow and downloaded model files.
    """
    try:
        from essentia.standard import (
            MonoLoader, TensorflowPredictMusiCNN,
            TensorflowPredict2D,
        )
    except ImportError:
        log.warning("essentia-tensorflow not available for mood classification")
        return None, None

    try:
        audio = MonoLoader(filename=str(audio_path), sampleRate=16000)()
    except Exception as e:
        log.error("Failed to load audio for mood: %s", e)
        return None, None

    mood_tags = {}
    genre_tags = {}

    model_dir = Path(__file__).parent.parent / "models"

    mood_models = {
        "happy": "mood_happy-musicnn-msd-2.pb",
        "sad": "mood_sad-musicnn-msd-2.pb",
        "aggressive": "mood_aggressive-musicnn-msd-2.pb",
        "relaxed": "mood_relaxed-musicnn-msd-2.pb",
        "acoustic": "mood_acoustic-musicnn-msd-2.pb",
        "electronic": "mood_electronic-musicnn-msd-2.pb",
        "party": "mood_party-musicnn-msd-2.pb",
    }

    for mood, model_file in mood_models.items():
        model_path = model_dir / model_file
        if not model_path.exists():
            continue
        try:
            embeddings = TensorflowPredictMusiCNN(
                graphFilename=str(model_path)
            )(audio)
            mood_tags[mood] = round(float(embeddings.mean()), 4)
        except Exception as e:
            log.debug("Mood model %s failed: %s", mood, e)

    return mood_tags or None, genre_tags or None


def extract_mert_embedding(audio_path):
    """Extract 768-dim MERT embedding from audio.

    Returns bytes (packed float32 array) for efficient storage.
    """
    model, processor = _load_mert()
    if model is None:
        return None

    try:
        import torch
        import numpy as np
        from essentia.standard import MonoLoader
        audio = MonoLoader(filename=str(audio_path), sampleRate=24000)()
    except ImportError:
        try:
            import librosa
            audio, _ = librosa.load(str(audio_path), sr=24000, mono=True)
        except ImportError:
            log.warning("Need essentia or librosa to load audio for MERT")
            return None

    try:
        import torch
        # process 30-second chunk (MERT-v1-95M input size)
        chunk_samples = 24000 * 30
        if len(audio) > chunk_samples:
            # take middle 30 seconds
            start = (len(audio) - chunk_samples) // 2
            audio = audio[start:start + chunk_samples]

        inputs = processor(
            audio, sampling_rate=24000, return_tensors="pt"
        )
        device = next(model.parameters()).device
        inputs = {k: v.to(device) for k, v in inputs.items()}
        with torch.no_grad():
            outputs = model(**inputs)
        embedding = outputs.last_hidden_state.mean(dim=1).squeeze().cpu().numpy()
        return struct.pack(f"{len(embedding)}f", *embedding)
    except Exception as e:
        log.error("MERT embedding extraction failed: %s", e)
        return None


def analyze_track(conn, track_uri):
    """Run full analysis pipeline on a single track."""
    track = conn.execute(
        "SELECT * FROM tracks WHERE uri = ?", (track_uri,)
    ).fetchone()
    if not track:
        return False

    audio_path = track["local_path"]
    if not audio_path or not Path(audio_path).exists():
        conn.execute(
            "UPDATE tracks SET analysis_status = 'no_audio' WHERE uri = ?",
            (track_uri,),
        )
        conn.commit()
        return False

    updates = {}

    # essentia features
    features = extract_essentia_features(audio_path)
    if features:
        updates["essentia_features"] = json.dumps(features)

    # mood/genre
    mood_tags, genre_tags = extract_essentia_mood(audio_path)
    if mood_tags:
        updates["mood_tags"] = json.dumps(mood_tags)
    if genre_tags:
        updates["genre_tags"] = json.dumps(genre_tags)

    # MERT embedding
    embedding = extract_mert_embedding(audio_path)
    if embedding:
        updates["mert_embedding"] = embedding

    if updates:
        set_clause = ", ".join(f"{k} = ?" for k in updates)
        values = list(updates.values())
        conn.execute(
            f"UPDATE tracks SET {set_clause}, analysis_status = 'analyzed', "
            f"analyzed_at = ? WHERE uri = ?",
            values + [datetime.now(timezone.utc).isoformat(), track_uri],
        )
    else:
        conn.execute(
            "UPDATE tracks SET analysis_status = 'failed' WHERE uri = ?",
            (track_uri,),
        )
    conn.commit()
    return bool(updates)


def analyze_library(db_path=None, limit=None):
    """Run analysis on all tracks with local audio files."""
    conn = get_db(db_path)
    query = """SELECT uri FROM tracks
               WHERE local_path IS NOT NULL
               AND analysis_status = 'pending'"""
    if limit:
        query += f" LIMIT {int(limit)}"

    tracks = conn.execute(query).fetchall()
    total = len(tracks)
    analyzed = 0
    failed = 0

    for i, row in enumerate(tracks):
        log.info("Analyzing %d/%d: %s", i + 1, total, row["uri"])
        if analyze_track(conn, row["uri"]):
            analyzed += 1
        else:
            failed += 1

    conn.close()
    return {"total": total, "analyzed": analyzed, "failed": failed}


def backfill_mert(db_path=None, limit=None):
    """MERT-only backfill for tracks already analyzed but missing embeddings."""
    conn = get_db(db_path)
    query = """SELECT uri, local_path FROM tracks
               WHERE analysis_status = 'analyzed'
               AND mert_embedding IS NULL
               AND local_path IS NOT NULL"""
    if limit:
        query += f" LIMIT {int(limit)}"

    tracks = conn.execute(query).fetchall()
    total = len(tracks)
    done = 0

    for i, row in enumerate(tracks):
        log.info("MERT backfill %d/%d: %s", i + 1, total, row["uri"])
        embedding = extract_mert_embedding(row["local_path"])
        if embedding:
            conn.execute(
                "UPDATE tracks SET mert_embedding = ? WHERE uri = ?",
                (embedding, row["uri"]),
            )
            conn.commit()
            done += 1

    conn.close()
    log.info("MERT backfill complete: %d/%d", done, total)
    return {"total": total, "done": done}
