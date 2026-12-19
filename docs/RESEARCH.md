# SoundWeave Research Corpus

Standing on the shoulders of giants. Every design decision in SoundWeave traces back to published research, open datasets, or validated practice. This document maps each component to its academic foundation.

---

## 1. Implicit Feedback & Skip Signals

The core insight: skips carry more information than likes.

### Key Papers

- **Brost, Mehrotra & Jehan, "The Music Streaming Sessions Dataset" (WWW '19)**
  [arXiv:1901.09851](https://arxiv.org/pdf/1901.09851)
  - 130M+ listening sessions from Spotify, released for the WSDM 2019 Skip Prediction Challenge
  - Defined `skip_1` through `skip_3` labels at different play positions
  - Established that session context (what played before) is critical for skip prediction
  - **Our use:** SoundWeave's skip_early (<25%) vs skip_late (>25%) classification derives from this position-based framing

- **Mei, Bembom & Knees, "Negative Feedback for Music Personalization" (UMAP '24)**
  [ACM DL](https://dl.acm.org/doi/fullHtml/10.1145/3627043.3659553)
  - Adds skip signals as both input features and negative samples to transformer-based recommenders
  - Finding: >50% of clicks on music are followed by skips — clicks alone overstate preference
  - Including skips improves personalization coverage while maintaining accuracy
  - **Our use:** Validates our asymmetric signal weights (skip_early=-1.0 vs full_play=+0.2)

- **Seshadri, Shashaani & Knees, "Enhancing Sequential Music Recommendation with Negative Feedback-informed Contrastive Learning" (RecSys '24)**
  [ACM DL](https://dl.acm.org/doi/fullHtml/10.1145/3640457.3688188)
  - Contrastive loss on skipped tracks for session-based recommendation
  - Consistent gains in hit rate and skip down-ranking across three datasets
  - **Our use:** Future contrastive learning extension for the preference model

- **"Leveraging Negative Signals with Self-Attention for Sequential Music Recommendation" (arXiv 2309.11623)**
  [arXiv](https://arxiv.org/html/2309.11623v2)
  - Skip-informed self-attention consistently outperforms feedback-agnostic baselines
  - **Our use:** Validates that negative signals should be first-class features, not just absence of positive

- **"Why People Skip Music? On Predicting Music Skips using Deep Reinforcement Learning" (ACM '23)**
  [ACM DL](https://dl.acm.org/doi/pdf/10.1145/3576840.3578312)
  - RL approach to sequential skip prediction
  - Argues recommenders rely almost entirely on implicit feedback (skipping) to gauge satisfaction

### Design Implications for SoundWeave
- Signal weights should be asymmetric: skips are strong negatives, full plays are weak positives
- Position matters: a skip at 10% is different from a skip at 40%
- Session context (previous tracks) affects whether a track gets skipped
- Replay is the strongest positive signal (stronger than explicit "like")

---

## 2. Exploration vs Exploitation

How to balance playing what the model thinks you'll like vs discovering new music.

### Key Papers

- **"Exploration in Interactive Personalized Music Recommendation: A Reinforcement Learning Approach" (2013)**
  [arXiv:1311.6355](https://arxiv.org/pdf/1311.6355)
  - Frames interactive music recommendation as a multi-armed bandit problem
  - Bandit approach mitigates cold-start without requiring user/song metadata
  - **Our use:** Foundation for our 10% exploration rate

- **"Efficient Exploration and Exploitation for Sequential Music Recommendation" (ACM '23)**
  [ACM DL](https://dl.acm.org/doi/10.1145/3625827)
  - Sequential exploration that avoids unpromising candidate directions
  - Feature-space learning (preferences over features, not individual tracks)
  - **Our use:** Our preference model learns per-feature weights, exactly this paradigm

- **"Explore, Exploit, and Explain: Personalizing Explainable Recommendations with Bandits"**
  [ResearchGate](https://www.researchgate.net/publication/327948537_Explore_exploit_and_explain_personalizing_explainable_recommendations_with_bandits)
  - Explainability and exploration combined — users see why each recommendation was made
  - **Our use:** Direct inspiration for SoundWeave's "Why This Track" panel

- **Thompson Sampling vs ε-Greedy vs UCB**
  [Eugene Yan's survey](https://eugeneyan.com/writing/bandits/)
  - Thompson sampling outperforms ε-greedy and often matches UCB in contextual recommendation
  - Advantage strongest with delayed feedback
  - Short horizons can favor ε-greedy
  - **Our use:** Current v1 uses ε-greedy (10% random) for simplicity. Thompson sampling is the upgrade path — sample from posterior over feature weights rather than point estimates

### Design Implications
- Pure exploitation creates filter bubbles; pure exploration frustrates users
- 10% exploration is a common starting point; adaptive rates based on model confidence are better
- Thompson sampling is the natural upgrade from ε-greedy for our per-feature weight model
- Explainability ("why this track") increases user trust in exploratory picks

---

## 3. DJ-Style Transitions

The science of harmonic mixing, tempo matching, and energy flow.

### Key Papers & Systems

- **Sowula, "mosaikbox: Improving Fully Automatic DJ Mixing Through Rule-based Stem Modification" (TU Wien, 2024)**
  [PDF](https://repositum.tuwien.at/bitstream/20.500.12708/212628/1/Sowula-2024-Mosaikbox%20Improving%20Fully%20Automatic%20DJ%20Mixing%20Through%20Rule-ba...-vor.pdf)
  - Rule-based automatic mixing with stem separation
  - Measures harmonic and rhythmic similarity at transition points
  - Uses similarity to guide EQ during mix
  - **Our use:** Validates our transition scoring approach; stem-aware mixing is a future feature

- **"Psychoacoustic Approaches for Harmonic Music Mixing"**
  [ResearchGate](https://www.researchgate.net/publication/301827829_Psychoacoustic_Approaches_for_Harmonic_Music_Mixing)
  - Argues against pure circle-of-fifths matching
  - Proposes psychoacoustic consonance as an alternative to Camelot-based key compatibility
  - **Our use:** Our key_score() degrades by circle-of-fifths distance, which aligns with this graded approach rather than binary compatible/incompatible

- **Aspillaga & Cobb, "MIXME: A Recommendation System for DJs" (ISMIR 2011, Late-Breaking)**
  [PDF](https://ismir2011.ismir.net/latebreaking/LB-1.pdf)
  - Recommends tracks using key and tempo for DJ mixing
  - Normalizes tracks to a 120 BPM reference for key comparison
  - Notes that key clashes matter more as mix lengths increase
  - **Our use:** Validates key+BPM as primary transition features

- **Camelot Wheel / Open Key Notation**
  [Camelot Wheel Notation (GitHub)](https://github.com/regorxxx/Camelot-Wheel-Notation)
  - Camelot is copyrighted (Mixed In Key); Open Key Notation is the open alternative (used in Traktor)
  - Compatible keys: same number, ±1 on the wheel, or relative major/minor (A↔B at same number)
  - Key detection accuracy ranges from ~41% to ~86% depending on the tool
  - **Our use:** Our CAMELOT_MAP and key_score() implement this directly

### Design Implications
- Key compatibility is the strongest transition quality predictor
- BPM matching should use half/double time normalization (our normalize_bpm() does this)
- Energy slope matters for set flow — sudden drops or spikes feel jarring
- Practitioner rule: stay within ±6% BPM for dance transitions

---

## 4. Audio Feature Extraction (Replacing Spotify's Dead API)

Spotify killed their Audio Features API (Nov 2024, expanded Feb 2026). Local extraction is the path forward.

### Tools

- **Essentia** (MTG, Universitat Pompeu Fabra)
  [docs.rs/essentia](https://docs.rs/crate/bliss-audio/) | [essentia.upf.edu](https://essentia.upf.edu)
  - Open-source C++ library with Python bindings
  - Built-in algorithms for: tempo, key+mode, danceability, energy, loudness, spectral features
  - Used in AcousticBrainz (2.5M+ tracks analyzed)
  - Key detection reportedly more accurate than librosa on some benchmarks
  - **Our use:** Primary candidate for local feature extraction in v2

- **librosa** (Python)
  - Pure Python, easier to install, large community
  - Strong for: MFCCs, chroma, spectral contrast, tempo
  - No built-in danceability or mode estimator (must build from primitives)
  - Better out-of-sample validation accuracy in one small study

- **bliss-audio** (Rust)
  [docs.rs/bliss-audio](https://docs.rs/crate/bliss-audio/)
  - Rust library for song similarity via acoustic feature distance
  - Extracts ~20 float features per track, computes Euclidean distance
  - Chroma extraction rewritten from librosa's Python implementation
  - Decoder-agnostic (FFmpeg or Symphonia)
  - Supports custom distance metrics via metric learning
  - **Our use:** If we ever do a Rust/Tauri desktop version, bliss-audio is the extraction layer

### Open Datasets for Validation

- **Free Music Archive (FMA)**: 106K tracks, full audio, pre-computed features, CC BY 4.0 + MIT
  [arXiv:1612.01840](https://arxiv.org/pdf/1612.01840)
- **Million Song Dataset (MSD)**: 1M tracks, features only (no audio), artist-level metadata
  [Columbia](https://www.ee.columbia.edu/~dpwe/pubs/BertEWL11-msd.pdf)
- **AcousticBrainz**: 2.5M+ tracks, community-uploaded descriptors, no audio distributed

### Design Implications
- Essentia is the most complete drop-in replacement for Spotify's feature set
- Key accuracy varies 41-86% by tool — ensemble or user-correctable key is worth considering
- Our existing CSVs with Spotify audio features are now irreplaceable data (API is dead)
- Local extraction adds ~250ms/track (bliss-audio on Apple Silicon) — batch processing is fine

---

## 5. Emotion & Mood: Valence-Arousal Model

How audio features map to emotional dimensions.

### Key Papers

- **Russell, "A Circumplex Model of Affect" (1980)**
  - Foundation: 2D space of valence (pleasure-displeasure) × arousal (activation-deactivation)
  - All emotions map to points in this space
  - **Our use:** Our valence_score() in transitions.py operates on this dimension

- **Griffiths et al., "Audio Features and Perceived Emotion" (Journal of New Music Research, 2021)**
  [Taylor & Francis](https://informahealthcare.com/doi/abs/10.1080/09298215.2021.1977336)
  - Mapped specific audio features to arousal and valence via linear regression (n=44)
  - "Particularly effective in the prediction of valence"
  - **Our use:** Guides which features to weight for mood-aware recommendations

- **Panda, "Emotion Recognition in Music" (PhD Thesis, 2019)**
  [PDF](https://eden.dei.uc.pt/~ruipedro/publications/SupPhDTheses/PhD_Thesis_2019_RenatoPanda.pdf)
  - Comprehensive feature engineering for music emotion recognition
  - Features: timbre, harmonicity, register, rhythm, articulation, structural
  - **Our use:** Reference for extending beyond Spotify's 10 audio features

- **"Exploring Audio-Based Sentiment Analysis in Music" (arXiv, 2024)**
  [arXiv:2403.17379](https://arxiv.org/pdf/2403.17379)
  - Recent survey of audio-based sentiment/emotion analysis methods

### Key Finding
- Audio features predict arousal better than valence
- Lyrics are more relevant for valence prediction
- Low-arousal quadrants (sad vs relaxed) are hardest to distinguish from audio alone
- **Implication for SoundWeave:** Our energy_score (arousal proxy) is on firmer ground than valence_score; valence matching should have lower weight or use additional signals

---

## 6. Physiological Signal Integration

Heart rate, motion, and biometric context for music recommendation.

### Key Papers

- **"MusicalHeart: A Hearty Way of Listening to Music" (SenSys '12)**
  [PDF](https://www.cs.unc.edu/~nirjon/paper/musicalheart-sensys2012.pdf)
  - Monitors heart rate via earphone sensors, suggests music to reach target HR
  - Average error <12.2% in reaching desired intensity
  - **Our use:** Validates HR as a usable input signal for music selection

- **"HeartDJ: Music Recommendation and Generation through Biofeedback from Heart Rate Variability" (Dartmouth, Master's Thesis)**
  [PDF](https://digitalcommons.dartmouth.edu/cgi/viewcontent.cgi?article=1224&context=masters_theses)
  - Compares AI-generated music vs Spotify recommendations using HRV
  - HRV assessed after each track to decide calming vs energizing next pick
  - **Our use:** HRV (not just HR) as a richer biometric signal; post-track assessment model

- **"Music Playlist Recommendation Based on User Heartbeat and Music Preference" (ICCTD '09)**
  [PDF](https://rauterberg.employee.id.tue.nl/publications/ICCTD2009paper.pdf)
  - Heart rate as stress indicator: high HR → calming tracks, low HR → uplifting tracks
  - **Our use:** Simple HR-to-energy mapping as a starting point

- **Frontiers in Computer Science (2025) — Interpersonal Physiological Music Recommendation**
  [Frontiers](https://www.frontiersin.org/journals/computer-science/articles/10.3389/fcomp.2025.1593905/full)
  - Two-stage training for interpersonal physiological attunement via music
  - Notes that prior HR/EEG systems targeted individual states only
  - **Our use:** Future multi-user listening sessions

### Critical Design Constraint
> SoundWeave uses physiological signals as **context**, never as an **optimization target**.
> The system does not try to induce a target heart rate or emotional state.
> HR/motion data informs recommendations ("you seem active, here's something that matches")
> but never drives them ("let's calm you down whether you want it or not").
> This is the fundamental difference between SoundWeave and Moodify-style approaches.

### Integration Path (via Oneiro/Fitbit infrastructure)
- Fitbit Sense 2 provides: heart rate (continuous), HRV, motion (accelerometer), SpO2
- Oneiro project already has batch data logger for Sense 2
- Signal pipeline: watch → batch log → SoundWeave context features
- Features to derive: resting vs active HR, HR trend (rising/falling), motion intensity

---

## 7. Existing Systems & Prior Art

What exists, what it does, and where SoundWeave is different.

| System | What it does | What it lacks |
|--------|-------------|---------------|
| **Pandora / Music Genome Project** | 450+ hand-curated attributes per song, trained musicologists | Proprietary, patented, cloud-only, no user inspection |
| **Spotify Discover Weekly** | Collaborative + content-based filtering at scale | Opaque, engagement-optimized, API killed |
| **TuneLog** (113★, MIT) | Skip/replay learning for Navidrome, tunable weights | No transition scoring, no audio analysis, no weight viz |
| **Onzer** (0★, single author) | Rust/Tauri local player, bliss-audio features, ADR-documented | macOS only, no weight transparency UI, no transitions |
| **bliss-audio** | Rust acoustic similarity library | Library, not a recommendation system |
| **Mopidy** | Extensible music server | No built-in recommendation engine |
| **Funkwhale** | Self-hosted music streaming | Social features, no personalized recommendation |

### What SoundWeave uniquely combines
1. **Transition scoring** (Camelot + BPM + energy + valence) — DJ territory, not recommendation territory
2. **Real-time auditable weights** — visible per-feature contributions in the UI
3. **Online learning from implicit signals** — model updates with every interaction
4. **Anti-manipulation as explicit constraint** — optimizes for stated intent, never engagement
5. **Planned physiological integration** — HR/motion as context, not optimization target
6. **Fully open source** — MIT, every weight inspectable, no cloud dependency

---

## 8. Upgrade Path: What Research Suggests We Build Next

### Near-term (grounded in validated research)
1. **Thompson sampling** for exploration — replace ε-greedy with posterior sampling over feature weights
2. **Essentia-based local feature extraction** — replace dependency on Spotify CSV exports
3. **Session-aware sequencing** — use Brost et al.'s insight that previous tracks predict skips
4. **Time-of-day features** — from StreamingHistory data when Spotify export arrives

### Medium-term (promising research, needs adaptation)
5. **Contrastive learning on skipped tracks** — Seshadri et al. (RecSys '24) approach
6. **HR/HRV context features** — via Oneiro/Fitbit pipeline, as context not target
7. **Psychoacoustic key compatibility** — replace binary Camelot matching with graded consonance
8. **Stem-aware transitions** — mosaikbox-style EQ adjustment at transition points

### Long-term (research frontier)
9. **Metric learning for audio similarity** — bliss-audio's custom distance approach
10. **Chatbot mood correlation** — NLP sentiment from conversation context as a recommendation feature
11. **Multi-user sessions** — interpersonal physiological attunement (Frontiers 2025)

---

## References (BibTeX)

```bibtex
@inproceedings{brost2019music,
  title={The Music Streaming Sessions Dataset},
  author={Brost, Brian and Mehrotra, Rishabh and Jehan, Tristan},
  booktitle={The World Wide Web Conference},
  year={2019}
}

@inproceedings{mei2024negative,
  title={Negative Feedback for Music Personalization},
  author={Mei, M Jeffrey and Bembom, Oliver and Knees, Peter},
  booktitle={UMAP},
  year={2024}
}

@inproceedings{seshadri2024enhancing,
  title={Enhancing Sequential Music Recommendation with Negative Feedback-informed Contrastive Learning},
  author={Seshadri, Aman and Shashaani, Ashay and Knees, Peter},
  booktitle={RecSys},
  year={2024}
}

@article{russell1980circumplex,
  title={A circumplex model of affect},
  author={Russell, James A},
  journal={Journal of Personality and Social Psychology},
  year={1980}
}

@inproceedings{defferrard2017fma,
  title={FMA: A Dataset For Music Analysis},
  author={Defferrard, Micha{\"e}l and Benzi, Kirell and Vandergheynst, Pierre and Bresson, Xavier},
  booktitle={ISMIR},
  year={2017}
}

@article{griffiths2021audio,
  title={Audio features and perceived emotion},
  author={Griffiths, Thomas and others},
  journal={Journal of New Music Research},
  year={2021}
}

@mastersthesis{heartdj,
  title={HeartDJ: Music Recommendation and Generation through Biofeedback from Heart Rate Variability},
  school={Dartmouth College},
  year={2023}
}

@inproceedings{musicalheart2012,
  title={MusicalHeart: A Hearty Way of Listening to Music},
  author={Nirjon, Shahriar and others},
  booktitle={SenSys},
  year={2012}
}

@inproceedings{sowula2024mosaikbox,
  title={mosaikbox: Improving Fully Automatic DJ Mixing Through Rule-based Stem Modification},
  author={Sowula, Robert},
  institution={TU Wien},
  year={2024}
}
```

---

## 9. Open Pre-trained Models (Weights We Can Clone & Fine-tune)

The preference model in v1 learns from scratch. These pre-trained models give us a massive head start — rich audio embeddings that already understand music structure, mood, genre, and timbre.

### Music Foundation Models

- **MERT (Music Understanding)** — m-a-p/MERT-v1-95M, MERT-v1-330M, MERT-v2-30s, MERT-v2-FullSong
  [HuggingFace](https://huggingface.co/m-a-p/MERT-v2-30s) | [GitHub](https://github.com/yizhilll/MERT) | [Paper: arXiv:2306.00107](https://arxiv.org/pdf/2306.00107v2)
  - Self-supervised acoustic music encoder (HuBERT-style masked language modeling)
  - 95M params (768-dim embeddings) or 330M params (1024-dim)
  - v2-FullSong handles 30–360 second songs natively
  - Pre-trained on 160K hours of music
  - Benchmarked on [MARBLE](https://arxiv.org/pdf/2306.10548) across tagging, genre, key, beat, emotion tasks
  - Loads with standard HuggingFace Transformers; `device_map="auto"` for CPU or GPU
  - **Our use:** Replace our 10-dimensional Spotify feature vector with a 768/1024-dim learned embedding. Fine-tune a linear probe on our skip/like/replay signals. The embedding already encodes genre, mood, rhythm, timbre — features Spotify never exposed.

- **LAION CLAP (Audio-Text Alignment)**
  [HuggingFace](https://huggingface.co/yuhuacheng/clap-musicgen)
  - Contrastive audio-text model trained on LAION-Audio-630K
  - Music-specific checkpoint: "music_audioset_epoch_15_esc_90.14"
  - Maps audio and text descriptions into a shared embedding space
  - **Our use:** Text-to-music search ("find something that sounds like late-night jazz"), or zero-shot mood classification via text prompts

- **HeartMuLa Family (Music Foundation + Audio-Text)**
  [Paper: arXiv:2601.10547](https://arxiv.org/pdf/2601.10547)
  - Open-sourced family including HeartCLAP for audio-text alignment
  - Enables music tagging and cross-modal retrieval
  - Weights and evaluation protocols released

- **MOSS-Music-8B-Instruct**
  [HuggingFace](https://huggingface.co/OpenMOSS-Team/MOSS-Music-8B-Instruct)
  - 8B parameter music understanding model
  - Natural language descriptions of mood, genre, instrumentation, production style
  - Generative captioner — produces text descriptions from audio
  - **Our use:** Auto-generate rich text descriptions per track for search and browsing

### Essentia Pre-trained Classifiers

[essentia.upf.edu/models.html](https://essentia.upf.edu/models.html) | [Tutorial](https://essentia.upf.edu/tutorial_tensorflow_auto-tagging_classification_embeddings.html)

These run locally via `pip install essentia-tensorflow` (Linux). No GPU required.

| Model | Task | Training Data | Accuracy |
|-------|------|---------------|----------|
| MusiCNN-MSD | Auto-tagging (top 50 tags) | Million Song Dataset | varies by tag |
| mood_happy | Binary mood | MTG annotations | 0.79–0.81 |
| mood_aggressive | Binary mood | MTG annotations | 0.95–0.96 |
| mood_sad | Binary mood | MTG annotations | varies |
| mood_relaxed | Binary mood | MTG annotations | varies |
| mood_acoustic | Binary mood | MTG annotations | varies |
| mood_electronic | Binary mood | MTG annotations | varies |
| mood_party | Binary mood | MTG annotations | varies |
| genre_tzanetakis | Genre (10 classes) | GTZAN | varies |
| genre_electronic | Subgenre | Custom | ambient, dnb, house, techno, trance |
| Discogs-EffNet | Multi-label genre+style | Discogs | used by third-party taggers |
| MAEST | Transformer auto-tagger | Discogs | 5s–30s input variants |

**License caveat:** MTG's SVM models are CC BY-NC-ND 4.0; some TF models are CC BY-NC-SA. Check each model's README.

### Key Embedding Strategy for SoundWeave v2

**Current (v1):** 10 Spotify audio features → 10-dim preference vector → online SGD

**Proposed (v2):** Three-layer feature architecture:
1. **Low-level (Essentia):** ~127 descriptors — BPM, key, MFCCs, spectral centroid, spectral contrast, onset rate, dynamic complexity, etc. Computed locally per track. No GPU needed.
2. **Mid-level (Essentia TF models):** Mood labels (happy/sad/aggressive/relaxed), genre tags, danceability score. Pre-trained classifiers, no fine-tuning needed.
3. **High-level (MERT embeddings):** 768-dim dense representation of musical structure, timbre, rhythm. Fine-tune a projection head on our skip/like/replay data.

The preference model then learns weights over all three levels, with the MERT embedding giving it access to musical concepts that individual features can't capture.

---

## 10. Richer Track Metrics (Beyond Spotify's 10 Features)

Spotify gave us: danceability, energy, loudness, speechiness, acousticness, instrumentalness, liveness, valence, tempo, popularity.

Here's what we can extract locally that Spotify never exposed:

### From Essentia (~127 descriptors)

**Spectral:**
- Spectral centroid (brightness)
- Spectral contrast (peak-valley difference per band)
- Spectral complexity
- Spectral rolloff
- Spectral flux (rate of change)
- ERB band energies (perceptual frequency bands)
- MFCCs (13 coefficients — timbral fingerprint)
- Gammatone cepstral coefficients

**Rhythm:**
- Onset rate (attacks per second)
- Beat histogram (rhythmic pattern)
- BPM histogram (tempo stability)
- Beat loudness
- Danceability (Essentia's own algorithm)

**Tonal:**
- Key + mode + strength (confidence)
- Chroma features (12-dim pitch class profile)
- HPCP (harmonic pitch class profile)
- Tuning frequency
- Dissonance

**Dynamics:**
- Dynamic complexity (variation in loudness)
- Loudness (EBU R128)
- Average loudness
- Loudness range

**High-level:**
- Mood classifiers (happy, sad, aggressive, relaxed, acoustic, electronic, party)
- Genre classifiers
- Voice/instrumental ratio
- Tonal/atonal ratio
- Gender of vocalist (if applicable)

### From MERT Embeddings (768-dim)

A single forward pass through MERT-v1-95M gives a 768-dimensional embedding that encodes:
- Timbral texture (what instruments, production style)
- Rhythmic structure (groove, swing, complexity)
- Harmonic language (jazz chords vs power chords vs ambient drones)
- Temporal structure (verse-chorus vs through-composed)
- "Vibe" — the holistic quality that makes two songs feel similar even with different genre labels

### From MusicBrainz (via ISRC lookup)

Your Exportify CSVs may contain ISRCs. MusicBrainz accepts ISRC lookups at `/isrc/<isrc>` and returns:
- MusicBrainz Recording ID (links to AcousticBrainz data dumps if available)
- Artist credits, release info, work relationships
- Tags (community-contributed genre/mood/instrument labels)
- Relationships (samples, covers, remixes, live versions)

**Normalize ISRCs to uppercase before querying** — Spotify sometimes returns lowercase.

### From DISCO-10M (10M+ tracks, NeurIPS 2023)

[Paper: arXiv:2306.13512](https://arxiv.org/pdf/2306.13512)
- Pre-computed CLAP embeddings for ~10M tracks
- Spotify metadata (track name, preview URL, release date)
- YouTube cross-references
- Multi-stage quality filtering
- **Limitation:** Audio not hosted directly; must download from YouTube/Spotify previews
- **Our use:** Cross-reference our library against DISCO-10M for pre-computed CLAP embeddings, avoiding local computation for tracks that match

### From AcousticBrainz Data Dump (CC0, Public Domain)

[AcousticBrainz Genre Dataset](https://mtg.github.io/acousticbrainz-genre-dataset/)
- Full dump available (~30GB compressed, 83GB JSON)
- ~2.5M tracks with both low-level (~120 descriptors) and high-level (mood, genre, instrument detection) features
- Organized by MusicBrainz Recording ID
- Collection stopped in 2022, but dump is still downloadable
- **Our use:** Lookup by MBID for tracks that match — free features without running extraction

---

## 11. What We Still Need

### Have (irreplaceable)
- [x] 7,524 liked tracks with Spotify audio features (API is dead — this data can't be regenerated)
- [x] 1,418 saved album tracks (discovery pool)
- [x] 517 historical skip/play events from Spotify telemetry
- [x] Camelot wheel transition math
- [x] Online preference model with auditable weights
- [x] Web UI with real-time weight visualization

### Waiting on
- [ ] **Spotify extended data export** — StreamingHistory with full play counts, timestamps, ms_played
- [ ] **Local audio files** — needed for Essentia/MERT feature extraction (currently only metadata)

### Can pull now
- [ ] **AcousticBrainz data dump** — cross-reference via ISRC → MBID for ~120 descriptors per matched track
- [ ] **MERT-v1-95M weights** — `pip install transformers` + download from HuggingFace (~380MB)
- [ ] **Essentia + TF models** — `pip install essentia-tensorflow` + download classifiers (~50MB total)
- [ ] **MTG-Jamendo dataset** — 55K tracks with 195 tags (genre/mood/instrument) for validation
- [ ] **FMA dataset** — 106K tracks with full audio + features (CC BY 4.0) for benchmarking

### Research papers to implement
- [ ] Thompson sampling (replace ε-greedy exploration)
- [ ] Contrastive learning on skipped tracks (Seshadri RecSys '24)
- [ ] Session-aware sequencing (Brost WWW '19)
- [ ] Psychoacoustic key compatibility (graded consonance, not binary Camelot)
