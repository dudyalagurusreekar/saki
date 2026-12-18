# SAKI — Voice Audition Report

## 1. Standardized Audition Texts
1. **Telugu (`te`)**: `"నమస్కారం, నేను సకి. ఈ రోజు మీకు ఎలా సహాయం చేయగలను?"`
2. **Kannada (`kn`)**: `"ನಮಸ್ಕಾರ, ನಾನು ಸಕಿ. ಇಂದು ನಿಮಗೆ ಹೇಗೆ ಸಹಾಯ ಮಾಡಲಿ?"`
3. **English (`en`)**: `"Hello, I am Saki. How can I help you today?"`
4. **Code-Mixed Tenglish (`mixed`)**: `"Hey! Nuvvu ready ga unte ee roju study session start cheddam."`

## 2. Planned Indic Parler-TTS Speakers vs Accessible MIT Audition Set
- **Requested `ai4bharat/indic-parler-tts` Candidates**: Telugu `Lalitha` (+ male/alt ref), Kannada `Anu` (+ alt ref), English `Mary` — **Not generated yet**: `ai4bharat/indic-parler-tts` returned `HTTP 401: Unauthorized` (`gated=auto`, `HF_TOKEN` absent).
- **Generated Local Offline Audition WAVs (`scratch/audition_wavs/`, verified zero clipping & clean durations)**:
  - English (`en`): `en_kokoro_af_heart.wav` (`2.65 s`, peak `0.629`, RTF `0.322`), `en_kokoro_af_bella.wav` (`2.69 s`, peak `0.499`, RTF `0.344`).
  - Telugu (`te`): `te_maya_female.wav` (`4.86 s`, peak `0.442`, RTF `0.043`), `te_padmavathi_female.wav` (`5.25 s`, peak `0.562`, RTF `0.041`).
  - Kannada (`kn`): `kn_knf_00254_female.wav` (`sid=1`, `4.03 s`, peak `0.694`, RTF `0.041`), `kn_knf_09696_female.wav` (`sid=0`, `4.39 s`, peak `0.239`, RTF `0.041`), `kn_knm_02894_male_ref.wav` (`sid=20`, `4.45 s`, peak `0.364`).
  - Code-Mixed (`mixed`): `mixed_kokoro_af_heart.wav` (`3.86 s`), `mixed_te_maya.wav` (`5.70 s`, peak `0.322`).

## 3. Selected Voice Profile Recommendations (Offline Verified)
- **English (`en`)**: **`Kokoro-82M` (`af_heart`)** — natural conversational female warmth, `24 kHz`, zero clipping (`peak = 0.629`), RTF `0.322`.
- **Telugu (`te`)**: **`te_IN-maya-medium`** (MIT Piper VITS ONNX) — smooth female prosody, native IPA phonemization via local `espeak-ng`, `209 ms` warm synthesis (`RTF = 0.043`), clean amplitude (`0.442`).
- **Kannada (`kn`)**: **`kn_IN-google-medium` (`sid=1`, speaker `knf_00254`)** — clear female voice, stronger & cleaner dynamic level (`peak = 0.694` vs `0.239` for `sid=0`), `166.6 ms` warm latency (`RTF = 0.041`).
- **Code-Mixed (`mixed`)**: Routed cleanly per script/clause (English/Latin phrases via `Kokoro af_heart`, Telugu/Kannada script segments via `Piper Indic`) so mixed utterances preserve natural pronunciation across both scripts.
