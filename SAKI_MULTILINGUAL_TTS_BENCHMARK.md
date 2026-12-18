# SAKI — Production Multilingual TTS Benchmark Report

## Comparison of Integrated Local Backends (Offline `HF_HUB_OFFLINE=1`)

| Language | Integrated Provider | Voice / Speaker ID | Sample Rate | Direct Latency (ms) | Audio Duration (s) | Direct RTF | Standalone Warm RTF (`benchmark_tts.py`) | Visemes Generated | VRAM Used |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| `en` | `kokoro` (`kokoro-v1.0.onnx`) | `af_heart` | `24000 Hz` | `1441.4` | `2.65 s` | `0.5449` | `0.3221` | `38` | `0 MB` |
| `te` | `piper_indic_onnx` (`te_IN-maya-medium`) | `te_saki` | `22050 Hz` | `2321.9` (1st session load) | `4.99 s` | `0.4651` | **`0.0430`** (`209.1 ms`) | `730` | `0 MB` |
| `kn` | `piper_indic_onnx` (`kn_IN-google-medium`) | `kn_saki` (`sid=1`) | `22050 Hz` | `2586.3` (1st session load) | `4.12 s` | `0.6275` | **`0.0413`** (`166.6 ms`) | `72` | `0 MB` |
| `mixed` (chunk) | `piper_indic_onnx` (script-routed) | `te_saki` | `22050 Hz` | — | `4.13 s` | `<0.05` warm | `0.0432` | `306` | `0 MB` |
| `te/kn/en` (optional) | `ai4bharat/indic-parler-tts` (`IndicParlerTTSProvider`) | `Lalitha` / `Anu` / `Mary` | `44100 Hz` | Not tested (`HTTP 401`) | — | — | — | — | — |

## Key Notes
1. **Verified vs Gated**: Kokoro English (`af_heart`) and MIT Piper VITS Indic ONNX (`te_IN-maya-medium`, `te_IN-padmavathi-medium`, `kn_IN-google-medium:knf_00254`) ran 100% locally offline with `0` VRAM usage, leaving `100%` of the RTX 5060 `8151 MiB` GPU free for Ollama (`gemma3:4b` at `3.34 GB`). `ai4bharat/indic-parler-tts` requires a HuggingFace user token (`HTTP 401` on gated `ai4bharat/indic-parler-tts` repo card) and CUDA PyTorch (`torch` in `venv` is currently `2.13.0+cpu`).
2. **Streaming Synchronization**: Sentence-level chunk synthesis produces synchronized base64 WAV chunks + `VisemeFrame` arrays across English, Telugu, Kannada, and code-mixed utterances while honoring turn cancellation immediately.
