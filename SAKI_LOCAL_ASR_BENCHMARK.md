# SAKI — Local ASR Benchmark Report (Phase 2)

## 1. Benchmark Setup & Constraints
- **System Environment**: Windows, `torch 2.13.0+cpu` (`CUDA False`), `faster-whisper 1.2.1`, `ctranslate2 4.8.1`, `compute_type="int8"`, `cpu_threads=4`, `HF_HUB_OFFLINE=1`, `local_files_only=True`.
- **Memory & Isolation**: Sequential loading — one ASR model initialized at a time, unloaded with `del model; gc.collect()` between runs (measured from `16.44 GB` host RAM).
- **Audio Dataset**: Synchronized spoken WAVs generated locally (`en_kokoro_af_heart.wav` `2.65 s`, `te_maya_female.wav` `4.86 s`, `kn_knf_09696_female.wav` `4.39 s` / `kn_knf_00254_female.wav` `4.03 s`, `mixed_kokoro_af_heart.wav` `3.86 s`) tested in **clean** and **12 dB SNR additive noise** conditions (`scratch/benchmark_asr.py`, `scratch/asr_benchmark_results.json`).

## 2. Candidate Models Evaluated vs Gated Blocker

### A. `AI4Bharat IndicConformer` (`ai4bharat/indic-conformer-600m-multilingual`)
- **Status**: **BLOCKED ON HUGGINGFACE GATED AUTH (`HTTP Error 401: Unauthorized`)**
- **Observed Metadata (`HfApi`)**: License `mit`, size `2.56 GB` (`assets/encoder.onnx`, `assets/ctc_decoder.onnx`, `assets/joint_enc.onnx`, `assets/joint_pred.onnx`), `gated=auto`.
- **Policy Compliance**: Because `HF token present: False`, HuggingFace gating was **not** bypassed and the model was not downloaded or fabricated.
- **Required Step to Unlock**: Accept license terms on `https://huggingface.co/ai4bharat/indic-conformer-600m-multilingual` and authenticate locally via `hf auth login` / `HF_TOKEN`.

### B. Locally Cached `faster-whisper` Models (MIT License, Tested Offline `task-29908`)

| Model | Cold Load (ms) | Peak RSS (MB) | Lang | Condition | Latency (ms) | RTF | Detected Lang | CER | Sample Transcript Output |
|---|---:|---:|---|---|---:|---:|---|---:|---|
| **`faster-whisper-tiny`** | `1388.7` | `306.5` | `en` | Clean | `277.2` | `0.105` | `en` (`1.00`) | **`0.000`** | `Hello, I am Saki. How can I help you today?` |
| `faster-whisper-tiny` | — | `306.5` | `en` | Noise 12dB | `269.8` | `0.102` | `en` (`1.00`) | **`0.000`** | `Hello, I am Saki. How can I help you today?` |
| `faster-whisper-tiny` | — | `306.5` | `te` | Clean | `320.9` | `0.066` | `te` (`1.00`) | `0.894` | `Namaskaram,您 nsaki 以 로ju...` (mixed scripts) |
| `faster-whisper-tiny` | — | `306.5` | `te` | Noise 12dB | `334.5` | `0.069` | `te` (`1.00`) | `1.000` | `Namaskaram, mene sa ki, iroju...` (phonetic Latin) |
| `faster-whisper-tiny` | — | `306.5` | `kn` | Clean | `292.4` | `0.067` | `kn` (`1.00`) | `1.000` | `Amaskara Nanusaki, Indu Nima Gehege Sahaya Madali` |
| `faster-whisper-tiny` | — | `306.5` | `mixed` | Clean | `513.2` | `0.133` | `en` (`0.994`) | `0.305` | `Hey, now have a ready-got anti-Eraju study sessions. Start Chetam.` |
| **`faster-whisper-base`** | **`642.9`** | `349.6` | `en` | Clean | `536.2` | `0.203` | `en` (`1.00`) | **`0.000`** | `Hello, I am Saki. How can I help you today?` |
| `faster-whisper-base` | — | `349.6` | `en` | Noise 12dB | `565.9` | `0.214` | `en` (`1.00`) | **`0.000`** | `Hello, I am Saki. How can I help you today?` |
| `faster-whisper-base` | — | `349.6` | `te` | Clean | `661.5` | `0.136` | `te` (`1.00`) | `0.936` | Tamil/Arabic script transliteration |
| `faster-whisper-base` | — | `349.6` | `kn` | Clean | `1839.2` | `0.419` | `kn` (`1.00`) | `1.000` | Punctuation tokens (`knf_09696` quiet sample) |
| `faster-whisper-base` | — | `349.6` | `kn` | Noise 12dB | `573.5` | `0.131` | `kn` (`1.00`) | `1.000` | `Amaskara Nalusaki, Indu Nima Gehge Sahaya Maadali` |
| `faster-whisper-base` | — | `349.6` | `mixed` | Clean | `973.9` | `0.252` | `en` (`0.985`) | `0.305` | `Hey, never ready got on T. E. Raju's study session, start chatting.` |
| **`faster-whisper-small`** | `1094.5` | `523.3` | `en` | Clean | `1948.9` | `0.737` | `en` (`1.00`) | **`0.000`** | `Hello, I am Saki. How can I help you today?` |
| `faster-whisper-small` | — | `523.3` | `en` | Noise 12dB | `1751.6` | `0.662` | `en` (`1.00`) | **`0.000`** | `Hello, I am Saki. How can I help you today?` |
| `faster-whisper-small` | — | `523.3` | `te` | Clean | `2387.1` | `0.491` | `te` (`1.00`) | `0.915` | Devanagari phonetic (`नामस्कारम नेनसकी इरोजु मिकु येला सहायं चेगलनू`) |
| `faster-whisper-small` | — | `523.3` | `kn` | Clean | `4770.0` | `1.087` | `kn` (`1.00`) | `2.419` | Repetition loop (`ಕಾರಿಕಿಕಿಕಾ...`) |
| **`faster-whisper-small`** | — | `523.3` | `mixed` | Clean | `2935.1` | `0.760` | `en` (`0.994`) | **`0.169`** | `Hey, novel ready Ga-unty-e-Raju study sessions start chetum.` |
| `faster-whisper-small` | — | `523.3` | `mixed` | Noise 12dB | `2998.2` | `0.776` | `en` (`0.990`) | **`0.220`** | `Hey, novel ready Ga-unty E. Raju study sessions start chatting.` |

## 3. Script-Conditioned Prompt Probe (`task-29920`)
- Tested adding native Unicode `initial_prompt` + `repetition_penalty=1.15` on `base` and `small` for Telugu (`te_maya_female.wav`) and Kannada (`kn_knf_00254_female.wav`).
- **Observed Result**: Forced native script characters cleanly (`cer` dropped on `base` to `0.723`/`0.744`), **but induced decoder hallucination / repetition** (`"రేను, స్లోను, తెను, పేను, నేను..."`, `"నేతులో మారిందాస్లో..."`, latency jumped to `8.6–9.0 s` on `small`). Therefore script-forcing `initial_prompt` must **not** be enabled in production.

## 4. Production Selection & Next Action
- **Active Default**: `faster-whisper-base` (`int8`, `local_files_only=True` added in [stt_service.py](file:///c:/Users/gurus/work/saki/backend/services/stt_service.py)) — fast `536 ms` EN turn latency (`0.000` CER, `349.6 MB` peak RSS) and accurate language-ID (`1.00` probability for `te`, `kn`, `en`), pairing directly with local `gemma3:4b` which interprets both Unicode and phonetic Latin inputs cleanly.
- **High-Accuracy Telugu/Kannada Path**: Once the user provides a HuggingFace token with `ai4bharat/indic-conformer-600m-multilingual` terms accepted, its open `MIT` `2.56 GB` ONNX artifacts (`encoder.onnx`, `ctc_decoder.onnx`) can run natively in `onnxruntime` for dedicated Telugu/Kannada script ASR.
