# SAKI — AI4Bharat Indic Parler-TTS & Offline Multilingual Voice Benchmark

## 1. `ai4bharat/indic-parler-tts` Pre-Check & Authentication Status
- **Target Model**: `https://huggingface.co/ai4bharat/indic-parler-tts`
- **Observed HuggingFace Hub Metadata (`HfApi`)**:
  - License: `apache-2.0`
  - Repository Size: `3.76 GB` (`model.safetensors = 3751.3 MB`, `tokenizer.json = 10.3 MB`, `tokenizer.model = 1.8 MB`)
  - Gating Status: **`gated = auto`**
  - Live Download Probe Result: **`HTTP Error 401: Unauthorized`** (`HF token present: False`).
- **Hardware & Runtime Context**:
  - GPU: `NVIDIA GeForce RTX 5060 Laptop GPU` (`8151 MiB` total, `7899 MiB` free), System RAM `16.44 GB` (`~1.95 GB` free under active desktop load), Disk `C:` `258.79 GB` free.
  - Current `venv` PyTorch build: `torch 2.13.0+cpu` (`cuda: False`). Running a `3.76 GB` transformer model on CPU PyTorch would yield high RTF (`>2–5x`) and threaten host RAM alongside Ollama unless executed on GPU (`torch` CUDA wheel + VRAM swap coordination with `gemma3:4b`).
- **Security Policy**: HuggingFace gating was **not** bypassed; `ai4bharat/indic-parler-tts` could not be downloaded or executed in this run due to `HTTP 401: Unauthorized` (`HF_TOKEN` absent).

## 2. Open-Access MIT Multilingual Neural Benchmark (`task-29903`)
While `ai4bharat/indic-parler-tts` awaits HuggingFace user authentication, we evaluated **open-access (`gated=False`, `MIT` license)** local ONNX speech engines already compatible with Saki's offline `onnxruntime` + `espeakng-loader` environment (`scratch/benchmark_tts.py`, `scratch/tts_benchmark_results.json`):

- **English**: `Kokoro-82M` (`models/kokoro/kokoro-v1.0.onnx`, `af_heart`, `af_bella`, `24 kHz`)
- **Telugu (Native Unicode -> IPA -> VITS Neural ONNX)**: `rhasspy/piper-voices` (`te_IN-maya-medium.onnx` `62.95 MB`, `te_IN-padmavathi-medium.onnx` `63.52 MB`, `22.05 kHz`)
- **Kannada (Native Unicode -> IPA -> VITS Neural ONNX)**: `rhasspy/piper-voices` (`kn_IN-google-medium.onnx` `76.84 MB`, `22.05 kHz`, 45 speakers including female `knf_09696 sid=0`, `knf_00254 sid=1` vs male ref `knm_02894 sid=20`)

### Measured Quantitative Metrics (CPU ONNX, Offline `HF_HUB_OFFLINE=1`)

| Engine | Lang | Candidate Speaker | Load (ms) | Warm Latency (ms) | Audio Dur (s) | RTF | Sample Rate | Peak Amp | RSS RAM (MB) |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| `kokoro-82m-onnx` | `en` | `af_heart` (Female) | `1836.9` | `852.1` | `2.65` | `0.3221` | `24000` | `0.629` | `513.5` |
| `kokoro-82m-onnx` | `en` | `af_bella` (Female) | `1836.9` | `925.6` | `2.69` | `0.3443` | `24000` | `0.499` | `545.9` |
| `piper-vits-onnx` | `te` | **`te_IN-maya-medium` (Female)** | `1599.9` | **`209.1`** | `4.86` | **`0.0430`** | `22050` | `0.442` | **`261.3`** |
| `piper-vits-onnx` | `te` | `te_IN-padmavathi-medium` (Female) | `2864.2` | `215.9` | `5.25` | `0.0412` | `22050` | `0.562` | `285.9` |
| `piper-vits-onnx` | `kn` | **`kn_IN-google-medium:knf_00254` (`sid=1` Female)** | `1698.4` | **`166.6`** | `4.03` | **`0.0413`** | `22050` | **`0.694`** | **`303.8`** |
| `piper-vits-onnx` | `kn` | `kn_IN-google-medium:knf_09696` (`sid=0` Female) | `1786.1` | `177.9` | `4.39` | `0.0405` | `22050` | `0.239` | `274.7` |
| `piper-vits-onnx` | `kn` | `kn_IN-google-medium:knm_02894` (`sid=20` Male Ref) | `1799.8` | `183.2` | `4.45` | `0.0412` | `22050` | `0.364` | `276.0` |
| `piper-vits-onnx` | `mixed` | `te_IN-maya-medium` (Tenglish) | `1599.9` | `246.0` | `5.70` | `0.0432` | `22050` | `0.322` | `744.8` |

### Stress Tests (15–25s Continuous Utterances)
- `kokoro-82m-onnx` (`en_long`, `19.90 s`): `6156.7 ms` total synthesis latency (`RTF = 0.3093`).
- `piper-vits-onnx` (`te_long`, `25.32 s`): `1083.0 ms` total synthesis latency (`RTF = 0.0428`).

## 3. Summary Comparison & Path to Indic Parler-TTS
- **Tested Offline Today (`MIT`)**: Replacing `IndicTTSProvider`'s ASCII-latin-transliteration-into-English-Kokoro workaround with real **Piper VITS ONNX Indic female models** cuts Telugu/Kannada latency to **`166–215 ms`** (`~23x faster than real-time` on CPU, `0 MB` GPU VRAM conflict with `gemma3:4b`, `~260–305 MB` RAM).
- **Adapter Ready for `ai4bharat/indic-parler-tts`**: `IndicParlerTTSProvider` (`BaseTTSProvider`) supports `Lalitha` (`te`), `Anu` (`kn`), and `Mary` (`en`) with `local_files_only=True` and sentence chunking; once the user authenticates `HF_TOKEN` after accepting the HF repo license, Saki can audition `ai4bharat/indic-parler-tts` directly alongside Piper/Kokoro without re-architecting the voice pipeline.
