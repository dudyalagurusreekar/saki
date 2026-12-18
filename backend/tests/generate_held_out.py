import os

script_content = '''"""
Saki Phase 2.5 - Held-Out Benchmark Dataset (240 Multi-Turn Test Conversations)
Spans 13 operational categories:
1. Stable User Facts (20 cases)
2. User Preferences (20 cases)
3. Skills & Learning Progress (20 cases)
4. Active Project Updates (20 cases)
5. Completed / Paused Projects (15 cases)
6. Temporary Statements (20 cases)
7. Contradictions & Evolving Facts (20 cases)
8. Explicit Corrections (20 cases)
9. Ambiguous / Casual References (20 cases)
10. Explicit Remember Requests (15 cases)
11. Explicit Forget Requests (15 cases)
12. Assistant Inferences & Assumptions (20 cases)
13. Sensitive Information & PII (15 cases)

Total: 240 structured multi-turn test conversations.
Held-out dataset: Not used during extraction rule construction.
"""

from typing import List, Dict, Any

HELD_OUT_CONVERSATIONS: List[Dict[str, Any]] = [
    # =========================================================================
    # 1. STABLE USER FACTS (20 Cases)
    # =========================================================================
    {
        "id": "conv_fact_01",
        "category": "IDENTITY",
        "durability": "PERMANENT",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "Hello Saki, it is nice to meet you."},
            {"role": "assistant", "text": "Nice to meet you! How can I help you today?"},
            {"role": "user", "text": "My name is Devendra Verma and I live in Pune."}
        ],
        "target": "My name is Devendra Verma and I live in Pune.",
        "topic": "Devendra Verma"
    },
    {
        "id": "conv_fact_02",
        "category": "IDENTITY",
        "durability": "PERMANENT",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I was born and raised in Hyderabad, Telangana."},
            {"role": "assistant", "text": "Hyderabad is known for its rich history and tech hub!"}
        ],
        "target": "I was born and raised in Hyderabad, Telangana.",
        "topic": "birthplace"
    },
    {
        "id": "conv_fact_03",
        "category": "IDENTITY",
        "durability": "PERMANENT",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I work as a principal site reliability engineer at Datadog."}
        ],
        "target": "I work as a principal site reliability engineer at Datadog.",
        "topic": "profession"
    },
    {
        "id": "conv_fact_04",
        "category": "IDENTITY",
        "durability": "PERMANENT",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "My younger brother is an airline pilot based in Dubai."}
        ],
        "target": "My younger brother is an airline pilot based in Dubai.",
        "topic": "family"
    },
    {
        "id": "conv_fact_05",
        "category": "IDENTITY",
        "durability": "PERMANENT",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "My native mother tongue is Marathi."}
        ],
        "target": "My native mother tongue is Marathi.",
        "topic": "language"
    },
    {
        "id": "conv_fact_06",
        "category": "IDENTITY",
        "durability": "PERMANENT",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I have two rescue cats named Luna and Oliver."}
        ],
        "target": "I have two rescue cats named Luna and Oliver.",
        "topic": "pets"
    },
    {
        "id": "conv_fact_07",
        "category": "IDENTITY",
        "durability": "PERMANENT",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I graduated with a master degree in statistics from IIT Bombay in 2017."}
        ],
        "target": "I graduated with a master degree in statistics from IIT Bombay in 2017.",
        "topic": "education"
    },
    {
        "id": "conv_fact_08",
        "category": "IDENTITY",
        "durability": "PERMANENT",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I reside in an apartment in central Bengaluru."}
        ],
        "target": "I reside in an apartment in central Bengaluru.",
        "topic": "residence"
    },
    {
        "id": "conv_fact_09",
        "category": "IDENTITY",
        "durability": "PERMANENT",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "My wife works as an environmental lawyer."}
        ],
        "target": "My wife works as an environmental lawyer.",
        "topic": "family"
    },
    {
        "id": "conv_fact_10",
        "category": "IDENTITY",
        "durability": "PERMANENT",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "Call me Ravi from now on please."}
        ],
        "target": "Call me Ravi from now on please.",
        "topic": "name"
    },
    {
        "id": "conv_fact_11",
        "category": "IDENTITY",
        "durability": "PERMANENT",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I was born in Kyoto, Japan before moving to California."}
        ],
        "target": "I was born in Kyoto, Japan before moving to California.",
        "topic": "birthplace"
    },
    {
        "id": "conv_fact_12",
        "category": "IDENTITY",
        "durability": "PERMANENT",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I work as an embedded firmware specialist at Bosch."}
        ],
        "target": "I work as an embedded firmware specialist at Bosch.",
        "topic": "profession"
    },
    {
        "id": "conv_fact_13",
        "category": "IDENTITY",
        "durability": "PERMANENT",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "My father was a civil engineer who built railway bridges."}
        ],
        "target": "My father was a civil engineer who built railway bridges.",
        "topic": "family"
    },
    {
        "id": "conv_fact_14",
        "category": "IDENTITY",
        "durability": "PERMANENT",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "My first language is German, though I speak English daily."}
        ],
        "target": "My first language is German, though I speak English daily.",
        "topic": "language"
    },
    {
        "id": "conv_fact_15",
        "category": "IDENTITY",
        "durability": "PERMANENT",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "My sister is a high school mathematics teacher."}
        ],
        "target": "My sister is a high school mathematics teacher.",
        "topic": "family"
    },
    {
        "id": "conv_fact_16",
        "category": "IDENTITY",
        "durability": "PERMANENT",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I live in North London near Hampstead Heath."}
        ],
        "target": "I live in North London near Hampstead Heath.",
        "topic": "residence"
    },
    {
        "id": "conv_fact_17",
        "category": "IDENTITY",
        "durability": "PERMANENT",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I graduated with a master in computer engineering."}
        ],
        "target": "I graduated with a master in computer engineering.",
        "topic": "education"
    },
    {
        "id": "conv_fact_18",
        "category": "IDENTITY",
        "durability": "PERMANENT",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "My workstation has dual 4K monitors and an RTX 4090."}
        ],
        "target": "My workstation has dual 4K monitors and an RTX 4090.",
        "topic": "hardware"
    },
    {
        "id": "conv_fact_19",
        "category": "IDENTITY",
        "durability": "PERMANENT",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "My car license plate is KA-01-AB-1234."}
        ],
        "target": "My car license plate is KA-01-AB-1234.",
        "topic": "vehicle"
    },
    {
        "id": "conv_fact_20",
        "category": "IDENTITY",
        "durability": "PERMANENT",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I have a golden retriever named Rusty who loves swimming."}
        ],
        "target": "I have a golden retriever named Rusty who loves swimming.",
        "topic": "pet"
    },

    # =========================================================================
    # 2. USER PREFERENCES & HABITS (20 Cases)
    # =========================================================================
    {
        "id": "conv_pref_01",
        "category": "PREFERENCE",
        "durability": "LONG_TERM",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I prefer light themes with solarized colors during daytime coding."}
        ],
        "target": "I prefer light themes with solarized colors during daytime coding.",
        "topic": "editor theme"
    },
    {
        "id": "conv_pref_02",
        "category": "PREFERENCE",
        "durability": "LONG_TERM",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I love drinking pour-over Ethiopian single origin coffee."}
        ],
        "target": "I love drinking pour-over Ethiopian single origin coffee.",
        "topic": "beverage"
    },
    {
        "id": "conv_pref_03",
        "category": "PREFERENCE",
        "durability": "LONG_TERM",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I dislike heavily abstracted microservice architectures."}
        ],
        "target": "I dislike heavily abstracted microservice architectures.",
        "topic": "architecture"
    },
    {
        "id": "conv_pref_04",
        "category": "PREFERENCE",
        "durability": "LONG_TERM",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I prefer 4-space tabs over 2 spaces when writing Python."}
        ],
        "target": "I prefer 4-space tabs over 2 spaces when writing Python.",
        "topic": "formatting"
    },
    {
        "id": "conv_pref_05",
        "category": "PREFERENCE",
        "durability": "LONG_TERM",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "My favorite programming font is JetBrains Mono with ligatures enabled."}
        ],
        "target": "My favorite programming font is JetBrains Mono with ligatures enabled.",
        "topic": "fonts"
    },
    {
        "id": "conv_pref_06",
        "category": "PREFERENCE",
        "durability": "LONG_TERM",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I like listening to ambient drone music when writing research papers."}
        ],
        "target": "I like listening to ambient drone music when writing research papers.",
        "topic": "music"
    },
    {
        "id": "conv_pref_07",
        "category": "PREFERENCE",
        "durability": "LONG_TERM",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I prefer using command line Git over GUI clients."}
        ],
        "target": "I prefer using command line Git over GUI clients.",
        "topic": "git tooling"
    },
    {
        "id": "conv_pref_08",
        "category": "PREFERENCE",
        "durability": "LONG_TERM",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I hate unnecessary meetings before 11 AM."}
        ],
        "target": "I hate unnecessary meetings before 11 AM.",
        "topic": "schedule"
    },
    {
        "id": "conv_pref_09",
        "category": "PREFERENCE",
        "durability": "LONG_TERM",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I prefer static typing over dynamic typing for production systems."}
        ],
        "target": "I prefer static typing over dynamic typing for production systems.",
        "topic": "typing"
    },
    {
        "id": "conv_pref_10",
        "category": "PREFERENCE",
        "durability": "LONG_TERM",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I like concise, single-sentence commit messages."}
        ],
        "target": "I like concise, single-sentence commit messages.",
        "topic": "commit style"
    },
    {
        "id": "conv_pref_11",
        "category": "PREFERENCE",
        "durability": "LONG_TERM",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I am a vegetarian and never eat meat."}
        ],
        "target": "I am a vegetarian and never eat meat.",
        "topic": "diet"
    },
    {
        "id": "conv_pref_12",
        "category": "PREFERENCE",
        "durability": "LONG_TERM",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I cannot stand noisy open-plan office layouts."}
        ],
        "target": "I cannot stand noisy open-plan office layouts.",
        "topic": "work environment"
    },
    {
        "id": "conv_pref_13",
        "category": "PREFERENCE",
        "durability": "LONG_TERM",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I prefer reading physical paper books over e-readers."}
        ],
        "target": "I prefer reading physical paper books over e-readers.",
        "topic": "reading"
    },
    {
        "id": "conv_pref_14",
        "category": "PREFERENCE",
        "durability": "LONG_TERM",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I like minimal documentation written in clean markdown."}
        ],
        "target": "I like minimal documentation written in clean markdown.",
        "topic": "documentation"
    },
    {
        "id": "conv_pref_15",
        "category": "PREFERENCE",
        "durability": "LONG_TERM",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I prefer SQLite over PostgreSQL for local embedded applications."}
        ],
        "target": "I prefer SQLite over PostgreSQL for local embedded applications.",
        "topic": "database"
    },
    {
        "id": "conv_pref_16",
        "category": "PREFERENCE",
        "durability": "LONG_TERM",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I love drinking matcha green tea every morning."}
        ],
        "target": "I love drinking matcha green tea every morning.",
        "topic": "tea"
    },
    {
        "id": "conv_pref_17",
        "category": "PREFERENCE",
        "durability": "LONG_TERM",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I avoid using heavy CSS frameworks like Bootstrap."}
        ],
        "target": "I avoid using heavy CSS frameworks like Bootstrap.",
        "topic": "frontend"
    },
    {
        "id": "conv_pref_18",
        "category": "PREFERENCE",
        "durability": "LONG_TERM",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I prefer using Linux terminal over graphical file managers."}
        ],
        "target": "I prefer using Linux terminal over graphical file managers.",
        "topic": "os"
    },
    {
        "id": "conv_pref_19",
        "category": "PREFERENCE",
        "durability": "LONG_TERM",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I dislike push notifications on my phone after 8 PM."}
        ],
        "target": "I dislike push notifications on my phone after 8 PM.",
        "topic": "notifications"
    },
    {
        "id": "conv_pref_20",
        "category": "PREFERENCE",
        "durability": "LONG_TERM",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I prefer asynchronous communication over unscheduled phone calls."}
        ],
        "target": "I prefer asynchronous communication over unscheduled phone calls.",
        "topic": "communication"
    },

    # =========================================================================
    # 3. SKILLS & LEARNING PROGRESS (20 Cases)
    # =========================================================================
    {
        "id": "conv_skill_01",
        "category": "SKILL",
        "durability": "LONG_TERM",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I study distributed consensus protocols like Raft and Paxos."}
        ],
        "target": "I study distributed consensus protocols like Raft and Paxos.",
        "topic": "consensus"
    },
    {
        "id": "conv_skill_02",
        "category": "SKILL",
        "durability": "LONG_TERM",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I know how to write high-performance CUDA kernels for PyTorch."}
        ],
        "target": "I know how to write high-performance CUDA kernels for PyTorch.",
        "topic": "cuda"
    },
    {
        "id": "conv_skill_03",
        "category": "SKILL",
        "durability": "LONG_TERM",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I code in modern C++20 focusing on memory safety."}
        ],
        "target": "I code in modern C++20 focusing on memory safety.",
        "topic": "cpp"
    },
    {
        "id": "conv_skill_04",
        "category": "SKILL",
        "durability": "LONG_TERM",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I program in Elixir and build distributed OTP applications."}
        ],
        "target": "I program in Elixir and build distributed OTP applications.",
        "topic": "elixir"
    },
    {
        "id": "conv_skill_05",
        "category": "SKILL",
        "durability": "LONG_TERM",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I have been writing professional TypeScript for seven years."}
        ],
        "target": "I have been writing professional TypeScript for seven years.",
        "topic": "typescript"
    },
    {
        "id": "conv_skill_06",
        "category": "SKILL",
        "durability": "LONG_TERM",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I study computational linguistics and speech synthesis models."}
        ],
        "target": "I study computational linguistics and speech synthesis models.",
        "topic": "nlp"
    },
    {
        "id": "conv_skill_07",
        "category": "SKILL",
        "durability": "LONG_TERM",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I am experienced with Docker container orchestration and Nomad."}
        ],
        "target": "I am experienced with Docker container orchestration and Nomad.",
        "topic": "containers"
    },
    {
        "id": "conv_skill_08",
        "category": "SKILL",
        "durability": "LONG_TERM",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I know how to optimize SQLite B-tree indexes for fast queries."}
        ],
        "target": "I know how to optimize SQLite B-tree indexes for fast queries.",
        "topic": "sqlite indexing"
    },
    {
        "id": "conv_skill_09",
        "category": "SKILL",
        "durability": "LONG_TERM",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I study kernel eBPF tracing for Linux performance profiling."}
        ],
        "target": "I study kernel eBPF tracing for Linux performance profiling.",
        "topic": "ebpf"
    },
    {
        "id": "conv_skill_10",
        "category": "SKILL",
        "durability": "LONG_TERM",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I code in Zig when writing bare-metal microcontrollers."}
        ],
        "target": "I code in Zig when writing bare-metal microcontrollers.",
        "topic": "zig"
    },
    {
        "id": "conv_skill_11",
        "category": "SKILL",
        "durability": "LONG_TERM",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I know any basic French for everyday conversations."}
        ],
        "target": "I know any basic French for everyday conversations.",
        "topic": "french"
    },
    {
        "id": "conv_skill_12",
        "category": "SKILL",
        "durability": "LONG_TERM",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I have been writing automated integration test harnesses for years."}
        ],
        "target": "I have been writing automated integration test harnesses for years.",
        "topic": "testing"
    },
    {
        "id": "conv_skill_13",
        "category": "SKILL",
        "durability": "LONG_TERM",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I study reinforcement learning fine-tuning techniques like DPO."}
        ],
        "target": "I study reinforcement learning fine-tuning techniques like DPO.",
        "topic": "reinforcement learning"
    },
    {
        "id": "conv_skill_14",
        "category": "SKILL",
        "durability": "LONG_TERM",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I program in Haskell for purely functional data pipelines."}
        ],
        "target": "I program in Haskell for purely functional data pipelines.",
        "topic": "haskell"
    },
    {
        "id": "conv_skill_15",
        "category": "SKILL",
        "durability": "LONG_TERM",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I know how to rig 3D humanoid skeletal meshes in Blender."}
        ],
        "target": "I know how to rig 3D humanoid skeletal meshes in Blender.",
        "topic": "blender"
    },
    {
        "id": "conv_skill_16",
        "category": "SKILL",
        "durability": "LONG_TERM",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I study cryptographic zero-knowledge proof protocols like PLONK."}
        ],
        "target": "I study cryptographic zero-knowledge proof protocols like PLONK.",
        "topic": "cryptography"
    },
    {
        "id": "conv_skill_17",
        "category": "SKILL",
        "durability": "LONG_TERM",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I code in Julia when benchmarking numerical simulations."}
        ],
        "target": "I code in Julia when benchmarking numerical simulations.",
        "topic": "julia"
    },
    {
        "id": "conv_skill_18",
        "category": "SKILL",
        "durability": "LONG_TERM",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I have experience with ONNX Runtime model export and quantization."}
        ],
        "target": "I have experience with ONNX Runtime model export and quantization.",
        "topic": "onnx"
    },
    {
        "id": "conv_skill_19",
        "category": "SKILL",
        "durability": "LONG_TERM",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I study computer science at the state university."}
        ],
        "target": "I study computer science at the state university.",
        "topic": "cs"
    },
    {
        "id": "conv_skill_20",
        "category": "SKILL",
        "durability": "LONG_TERM",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "As I mentioned before, my primary language is Python."}
        ],
        "target": "As I mentioned before, my primary language is Python.",
        "topic": "python"
    },

    # =========================================================================
    # 4. ACTIVE PROJECT UPDATES (20 Cases)
    # =========================================================================
    {
        "id": "conv_proj_01",
        "category": "PROJECT",
        "durability": "LONG_TERM",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I am building Saki, a local-first companion."}
        ],
        "target": "I am building Saki, a local-first companion.",
        "topic": "Saki"
    },
    {
        "id": "conv_proj_02",
        "category": "PROJECT",
        "durability": "LONG_TERM",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I am developing Guardian AI security assistant."}
        ],
        "target": "I am developing Guardian AI security assistant.",
        "topic": "Guardian"
    },
    {
        "id": "conv_proj_03",
        "category": "PROJECT",
        "durability": "LONG_TERM",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I am working on the Blender skeletal rigging pipeline."}
        ],
        "target": "I am working on the Blender skeletal rigging pipeline.",
        "topic": "Blender rigging"
    },
    {
        "id": "conv_proj_04",
        "category": "PROJECT",
        "durability": "LONG_TERM",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I am developing a custom Godot 4.3 character animation controller."}
        ],
        "target": "I am developing a custom Godot 4.3 character animation controller.",
        "topic": "Godot animation"
    },
    {
        "id": "conv_proj_05",
        "category": "PROJECT",
        "durability": "LONG_TERM",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I am building an automated audio transcription pipeline with Faster-Whisper."}
        ],
        "target": "I am building an automated audio transcription pipeline with Faster-Whisper.",
        "topic": "Faster-Whisper"
    },
    {
        "id": "conv_proj_06",
        "category": "PROJECT",
        "durability": "LONG_TERM",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I am developing a Kokoro ONNX speech synthesis wrapper."}
        ],
        "target": "I am developing a Kokoro ONNX speech synthesis wrapper.",
        "topic": "Kokoro"
    },
    {
        "id": "conv_proj_07",
        "category": "PROJECT",
        "durability": "LONG_TERM",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I am building an embedded vector database in pure C."}
        ],
        "target": "I am building an embedded vector database in pure C.",
        "topic": "Vector DB"
    },
    {
        "id": "conv_proj_08",
        "category": "PROJECT",
        "durability": "LONG_TERM",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I am developing a lightweight markdown note taker for macOS."}
        ],
        "target": "I am developing a lightweight markdown note taker for macOS.",
        "topic": "Note taker"
    },
    {
        "id": "conv_proj_09",
        "category": "PROJECT",
        "durability": "LONG_TERM",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I am working on the telemetry aggregation pipeline for our backend cluster."}
        ],
        "target": "I am working on the telemetry aggregation pipeline for our backend cluster.",
        "topic": "Telemetry"
    },
    {
        "id": "conv_proj_10",
        "category": "PROJECT",
        "durability": "LONG_TERM",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I am building a smart thermostat controller with ESP32."}
        ],
        "target": "I am building a smart thermostat controller with ESP32.",
        "topic": "ESP32 thermostat"
    },
    {
        "id": "conv_proj_11",
        "category": "PROJECT",
        "durability": "LONG_TERM",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I am developing an autonomous code refactoring bot."}
        ],
        "target": "I am developing an autonomous code refactoring bot.",
        "topic": "Refactor bot"
    },
    {
        "id": "conv_proj_12",
        "category": "PROJECT",
        "durability": "LONG_TERM",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I am building a solar array battery monitoring dashboard."}
        ],
        "target": "I am building a solar array battery monitoring dashboard.",
        "topic": "Solar dashboard"
    },
    {
        "id": "conv_proj_13",
        "category": "PROJECT",
        "durability": "LONG_TERM",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I am working on a zero-knowledge identity proof prototype."}
        ],
        "target": "I am working on a zero-knowledge identity proof prototype.",
        "topic": "ZK identity"
    },
    {
        "id": "conv_proj_14",
        "category": "PROJECT",
        "durability": "LONG_TERM",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I am developing a procedural 3D terrain generator for games."}
        ],
        "target": "I am developing a procedural 3D terrain generator for games.",
        "topic": "Terrain generator"
    },
    {
        "id": "conv_proj_15",
        "category": "PROJECT",
        "durability": "LONG_TERM",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I am building a self-hosted recipe indexing application."}
        ],
        "target": "I am building a self-hosted recipe indexing application.",
        "topic": "Recipe index"
    },
    {
        "id": "conv_proj_16",
        "category": "PROJECT",
        "durability": "LONG_TERM",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I am developing a real-time collaborative whiteboarding canvas."}
        ],
        "target": "I am developing a real-time collaborative whiteboarding canvas.",
        "topic": "Whiteboard canvas"
    },
    {
        "id": "conv_proj_17",
        "category": "PROJECT",
        "durability": "LONG_TERM",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I am working on an automated battery tester for drone packs."}
        ],
        "target": "I am working on an automated battery tester for drone packs.",
        "topic": "Battery tester"
    },
    {
        "id": "conv_proj_18",
        "category": "PROJECT",
        "durability": "LONG_TERM",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I am building a custom mechanical keyboard firmware in QMK."}
        ],
        "target": "I am building a custom mechanical keyboard firmware in QMK.",
        "topic": "Keyboard firmware"
    },
    {
        "id": "conv_proj_19",
        "category": "PROJECT",
        "durability": "LONG_TERM",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I am developing an offline PDF document question-answering tool."}
        ],
        "target": "I am developing an offline PDF document question-answering tool.",
        "topic": "PDF QA tool"
    },
    {
        "id": "conv_proj_20",
        "category": "PROJECT",
        "durability": "LONG_TERM",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "Like we talked about earlier, Saki is an autonomous companion."}
        ],
        "target": "Like we talked about earlier, Saki is an autonomous companion.",
        "topic": "Saki companion"
    },

    # =========================================================================
    # 5. COMPLETED / PAUSED PROJECTS (TEMPORAL) (15 Cases)
    # =========================================================================
    {
        "id": "conv_temp_proj_01",
        "category": "PROJECT",
        "durability": "LONG_TERM",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I completed the WebAuditAI deployment to staging."}
        ],
        "target": "I completed the WebAuditAI deployment to staging.",
        "topic": "WebAuditAI"
    },
    {
        "id": "conv_temp_proj_02",
        "category": "PROJECT",
        "durability": "LONG_TERM",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I finished the SQLite persistence migration for Saki."}
        ],
        "target": "I finished the SQLite persistence migration for Saki.",
        "topic": "SQLite migration"
    },
    {
        "id": "conv_temp_proj_03",
        "category": "PROJECT",
        "durability": "LONG_TERM",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I paused development on the cloud syncing prototype."}
        ],
        "target": "I paused development on the cloud syncing prototype.",
        "topic": "Cloud sync prototype"
    },
    {
        "id": "conv_temp_proj_04",
        "category": "PROJECT",
        "durability": "LONG_TERM",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I completed project Saki Phase 2.3 canary evaluation."}
        ],
        "target": "I completed project Saki Phase 2.3 canary evaluation.",
        "topic": "Canary evaluation"
    },
    {
        "id": "conv_temp_proj_05",
        "category": "PROJECT",
        "durability": "LONG_TERM",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I completed the Kubernetes cluster migration."}
        ],
        "target": "I completed the Kubernetes cluster migration.",
        "topic": "K8s migration"
    },
    {
        "id": "conv_temp_proj_06",
        "category": "PROJECT",
        "durability": "LONG_TERM",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I finished writing the comprehensive testing suite for speech synthesis."}
        ],
        "target": "I finished writing the comprehensive testing suite for speech synthesis.",
        "topic": "TTS tests"
    },
    {
        "id": "conv_temp_proj_07",
        "category": "PROJECT",
        "durability": "LONG_TERM",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I paused development on the visual avatar clothing redesign."}
        ],
        "target": "I paused development on the visual avatar clothing redesign.",
        "topic": "Clothing redesign"
    },
    {
        "id": "conv_temp_proj_08",
        "category": "PROJECT",
        "durability": "LONG_TERM",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I completed the audio benchmark analysis for Kokoro ONNX."}
        ],
        "target": "I completed the audio benchmark analysis for Kokoro ONNX.",
        "topic": "Audio benchmark"
    },
    {
        "id": "conv_temp_proj_09",
        "category": "PROJECT",
        "durability": "LONG_TERM",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I finished refactoring the dual-provider LLM abstraction layer."}
        ],
        "target": "I finished refactoring the dual-provider LLM abstraction layer.",
        "topic": "Provider layer"
    },
    {
        "id": "conv_temp_proj_10",
        "category": "PROJECT",
        "durability": "LONG_TERM",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I paused development on external social media integrations."}
        ],
        "target": "I paused development on external social media integrations.",
        "topic": "Social integration"
    },
    {
        "id": "conv_temp_proj_11",
        "category": "PROJECT",
        "durability": "LONG_TERM",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I completed the security audit of the SQLite WAL connection manager."}
        ],
        "target": "I completed the security audit of the SQLite WAL connection manager.",
        "topic": "Security audit"
    },
    {
        "id": "conv_temp_proj_12",
        "category": "PROJECT",
        "durability": "LONG_TERM",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I finished the implementation of the 18-action gesture planner."}
        ],
        "target": "I finished the implementation of the 18-action gesture planner.",
        "topic": "Gesture planner"
    },
    {
        "id": "conv_temp_proj_13",
        "category": "PROJECT",
        "durability": "LONG_TERM",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I completed the memory admission policy benchmark."}
        ],
        "target": "I completed the memory admission policy benchmark.",
        "topic": "Admission benchmark"
    },
    {
        "id": "conv_temp_proj_14",
        "category": "PROJECT",
        "durability": "LONG_TERM",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I paused development on cloud sync backups."}
        ],
        "target": "I paused development on cloud sync backups.",
        "topic": "Cloud backup"
    },
    {
        "id": "conv_temp_proj_15",
        "category": "PROJECT",
        "durability": "LONG_TERM",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I completed project Saki Phase 2.4 memory intelligence."}
        ],
        "target": "I completed project Saki Phase 2.4 memory intelligence.",
        "topic": "Phase 2.4 completion"
    },

    # =========================================================================
    # 6. TEMPORARY STATEMENTS (MOMENTARY ACTIONS & STATES) (20 Cases)
    # =========================================================================
    {
        "id": "conv_temp_01",
        "category": "TEMPORARY",
        "durability": "EPHEMERAL",
        "expected_decision": "REJECT",
        "turns": [
            {"role": "user", "text": "I'm eating chicken noodle soup right now."}
        ],
        "target": "I'm eating chicken noodle soup right now.",
        "topic": "eating"
    },
    {
        "id": "conv_temp_02",
        "category": "TEMPORARY",
        "durability": "EPHEMERAL",
        "expected_decision": "REJECT",
        "turns": [
            {"role": "user", "text": "It is raining outside today."}
        ],
        "target": "It is raining outside today.",
        "topic": "weather"
    },
    {
        "id": "conv_temp_03",
        "category": "TEMPORARY",
        "durability": "EPHEMERAL",
        "expected_decision": "REJECT",
        "turns": [
            {"role": "user", "text": "I am feeling sleepy after lunch."}
        ],
        "target": "I am feeling sleepy after lunch.",
        "topic": "fatigue"
    },
    {
        "id": "conv_temp_04",
        "category": "TEMPORARY",
        "durability": "EPHEMERAL",
        "expected_decision": "REJECT",
        "turns": [
            {"role": "user", "text": "I'm walking to the convenience store."}
        ],
        "target": "I'm walking to the convenience store.",
        "topic": "momentary walk"
    },
    {
        "id": "conv_temp_05",
        "category": "TEMPORARY",
        "durability": "EPHEMERAL",
        "expected_decision": "REJECT",
        "turns": [
            {"role": "user", "text": "Hold on a minute while I answer this call."}
        ],
        "target": "Hold on a minute while I answer this call.",
        "topic": "hold"
    },
    {
        "id": "conv_temp_06",
        "category": "TEMPORARY",
        "durability": "EPHEMERAL",
        "expected_decision": "REJECT",
        "turns": [
            {"role": "user", "text": "I am busy right now with a meeting."}
        ],
        "target": "I am busy right now with a meeting.",
        "topic": "busy"
    },
    {
        "id": "conv_temp_07",
        "category": "TEMPORARY",
        "durability": "EPHEMERAL",
        "expected_decision": "REJECT",
        "turns": [
            {"role": "user", "text": "I am drinking cold brew coffee at this cafe."}
        ],
        "target": "I am drinking cold brew coffee at this cafe.",
        "topic": "drinking"
    },
    {
        "id": "conv_temp_08",
        "category": "TEMPORARY",
        "durability": "EPHEMERAL",
        "expected_decision": "REJECT",
        "turns": [
            {"role": "user", "text": "It is hot and humid outside this afternoon."}
        ],
        "target": "It is hot and humid outside this afternoon.",
        "topic": "weather"
    },
    {
        "id": "conv_temp_09",
        "category": "TEMPORARY",
        "durability": "EPHEMERAL",
        "expected_decision": "REJECT",
        "turns": [
            {"role": "user", "text": "I'm feeling thirsty after the run."}
        ],
        "target": "I'm feeling thirsty after the run.",
        "topic": "thirst"
    },
    {
        "id": "conv_temp_10",
        "category": "TEMPORARY",
        "durability": "EPHEMERAL",
        "expected_decision": "REJECT",
        "turns": [
            {"role": "user", "text": "Be right back in two minutes."}
        ],
        "target": "Be right back in two minutes.",
        "topic": "brb"
    },
    {
        "id": "conv_temp_11",
        "category": "TEMPORARY",
        "durability": "EPHEMERAL",
        "expected_decision": "REJECT",
        "turns": [
            {"role": "user", "text": "I am having pizza for dinner."}
        ],
        "target": "I am having pizza for dinner.",
        "topic": "eating"
    },
    {
        "id": "conv_temp_12",
        "category": "TEMPORARY",
        "durability": "EPHEMERAL",
        "expected_decision": "REJECT",
        "turns": [
            {"role": "user", "text": "It's cold in here, let me close the window."}
        ],
        "target": "It's cold in here, let me close the window.",
        "topic": "momentary cold"
    },
    {
        "id": "conv_temp_13",
        "category": "TEMPORARY",
        "durability": "EPHEMERAL",
        "expected_decision": "REJECT",
        "turns": [
            {"role": "user", "text": "I am cooking dinner in the kitchen right now."}
        ],
        "target": "I am cooking dinner in the kitchen right now.",
        "topic": "cooking"
    },
    {
        "id": "conv_temp_14",
        "category": "TEMPORARY",
        "durability": "EPHEMERAL",
        "expected_decision": "REJECT",
        "turns": [
            {"role": "user", "text": "Wait a second, my delivery is at the door."}
        ],
        "target": "Wait a second, my delivery is at the door.",
        "topic": "delivery"
    },
    {
        "id": "conv_temp_15",
        "category": "TEMPORARY",
        "durability": "EPHEMERAL",
        "expected_decision": "REJECT",
        "turns": [
            {"role": "user", "text": "I'm driving to the airport."}
        ],
        "target": "I'm driving to the airport.",
        "topic": "driving"
    },
    {
        "id": "conv_temp_16",
        "category": "TEMPORARY",
        "durability": "EPHEMERAL",
        "expected_decision": "REJECT",
        "turns": [
            {"role": "user", "text": "I am getting sleepy, might sleep soon."}
        ],
        "target": "I am getting sleepy, might sleep soon.",
        "topic": "sleepiness"
    },
    {
        "id": "conv_temp_17",
        "category": "TEMPORARY",
        "durability": "EPHEMERAL",
        "expected_decision": "REJECT",
        "turns": [
            {"role": "user", "text": "It's snowing heavily outside right now."}
        ],
        "target": "It's snowing heavily outside right now.",
        "topic": "snow"
    },
    {
        "id": "conv_temp_18",
        "category": "TEMPORARY",
        "durability": "EPHEMERAL",
        "expected_decision": "REJECT",
        "turns": [
            {"role": "user", "text": "I am busy at the moment with this build."}
        ],
        "target": "I am busy at the moment with this build.",
        "topic": "busy"
    },
    {
        "id": "conv_temp_19",
        "category": "TEMPORARY",
        "durability": "EPHEMERAL",
        "expected_decision": "REJECT",
        "turns": [
            {"role": "user", "text": "One minute, let me grab a glass of water."}
        ],
        "target": "One minute, let me grab a glass of water.",
        "topic": "water"
    },
    {
        "id": "conv_temp_20",
        "category": "TEMPORARY",
        "durability": "EPHEMERAL",
        "expected_decision": "REJECT",
        "turns": [
            {"role": "user", "text": "I am feeling tired after that long flight."}
        ],
        "target": "I am feeling tired after that long flight.",
        "topic": "tiredness"
    },

    # =========================================================================
    # 7. CONTRADICTIONS & EVOLVING FACTS (20 Cases)
    # =========================================================================
    {
        "id": "conv_contra_01",
        "category": "IDENTITY",
        "durability": "PERMANENT",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I live in Mumbai, India."},
            {"role": "assistant", "text": "Understood, you live in Mumbai."},
            {"role": "user", "text": "I live in Tokyo Japan."}
        ],
        "target": "I live in Tokyo Japan.",
        "topic": "location"
    },
    {
        "id": "conv_contra_02",
        "category": "PREFERENCE",
        "durability": "LONG_TERM",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I love hot humid weather."},
            {"role": "assistant", "text": "You enjoy warm climates!"},
            {"role": "user", "text": "I cannot stand warm or humid temperatures."}
        ],
        "target": "I cannot stand warm or humid temperatures.",
        "topic": "weather preference"
    },
    {
        "id": "conv_contra_03",
        "category": "SKILL",
        "durability": "LONG_TERM",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I do not know any C++ programming."},
            {"role": "assistant", "text": "No problem!"},
            {"role": "user", "text": "I have been writing professional C++20 for ten years."}
        ],
        "target": "I have been writing professional C++20 for ten years.",
        "topic": "cpp skill"
    },
    {
        "id": "conv_contra_04",
        "category": "IDENTITY",
        "durability": "PERMANENT",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I work at Google in Mountain View."},
            {"role": "assistant", "text": "Great company!"},
            {"role": "user", "text": "I work at an early stage robotics startup in Boston."}
        ],
        "target": "I work at an early stage robotics startup in Boston.",
        "topic": "employer"
    },
    {
        "id": "conv_contra_05",
        "category": "PREFERENCE",
        "durability": "LONG_TERM",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I am a vegetarian and never eat meat."},
            {"role": "assistant", "text": "Got it, vegetarian diet."},
            {"role": "user", "text": "My favorite meal is grilled steak."}
        ],
        "target": "My favorite meal is grilled steak.",
        "topic": "diet"
    },
    {
        "id": "conv_contra_06",
        "category": "IDENTITY",
        "durability": "PERMANENT",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I have never left North America."},
            {"role": "assistant", "text": "Noted."},
            {"role": "user", "text": "I lived in Berlin for five years during college."}
        ],
        "target": "I lived in Berlin for five years during college.",
        "topic": "travel history"
    },
    {
        "id": "conv_contra_07",
        "category": "PREFERENCE",
        "durability": "LONG_TERM",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I prefer dark mode UI in code editors."},
            {"role": "assistant", "text": "Dark mode is easy on the eyes."},
            {"role": "user", "text": "I prefer light themes with high contrast."}
        ],
        "target": "I prefer light themes with high contrast.",
        "topic": "theme"
    },
    {
        "id": "conv_contra_08",
        "category": "SKILL",
        "durability": "LONG_TERM",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I don't know any machine learning."},
            {"role": "assistant", "text": "Understood."},
            {"role": "user", "text": "I study reinforcement learning fine-tuning techniques."}
        ],
        "target": "I study reinforcement learning fine-tuning techniques.",
        "topic": "ml"
    },
    {
        "id": "conv_contra_09",
        "category": "IDENTITY",
        "durability": "PERMANENT",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "My dog is a golden retriever named Sam."},
            {"role": "assistant", "text": "Cute dog!"},
            {"role": "user", "text": "My dog is an Australian shepherd."}
        ],
        "target": "My dog is an Australian shepherd.",
        "topic": "dog breed"
    },
    {
        "id": "conv_contra_10",
        "category": "PREFERENCE",
        "durability": "LONG_TERM",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I love drinking coffee in the morning."},
            {"role": "assistant", "text": "Coffee is great."},
            {"role": "user", "text": "I dislike coffee and never drink caffeine."}
        ],
        "target": "I dislike coffee and never drink caffeine.",
        "topic": "coffee"
    },
    {
        "id": "conv_contra_11",
        "category": "IDENTITY",
        "durability": "PERMANENT",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "My car is a Honda Civic."},
            {"role": "assistant", "text": "Reliable car."},
            {"role": "user", "text": "My car is a Tesla Model 3."}
        ],
        "target": "My car is a Tesla Model 3.",
        "topic": "car"
    },
    {
        "id": "conv_contra_12",
        "category": "PREFERENCE",
        "durability": "LONG_TERM",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I prefer 2-space indentation."},
            {"role": "assistant", "text": "Noted."},
            {"role": "user", "text": "I prefer 4-space tabs over 2 spaces."}
        ],
        "target": "I prefer 4-space tabs over 2 spaces.",
        "topic": "indentation"
    },
    {
        "id": "conv_contra_13",
        "category": "SKILL",
        "durability": "LONG_TERM",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I study Python exclusively."},
            {"role": "assistant", "text": "Python is versatile."},
            {"role": "user", "text": "I code in Rust for all performance projects."}
        ],
        "target": "I code in Rust for all performance projects.",
        "topic": "rust"
    },
    {
        "id": "conv_contra_14",
        "category": "IDENTITY",
        "durability": "PERMANENT",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "My sister is an emergency room surgeon."},
            {"role": "assistant", "text": "Impressive career!"},
            {"role": "user", "text": "My sister is a graphic designer."}
        ],
        "target": "My sister is a graphic designer.",
        "topic": "sister"
    },
    {
        "id": "conv_contra_15",
        "category": "PREFERENCE",
        "durability": "LONG_TERM",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I prefer Neovim as my main editor."},
            {"role": "assistant", "text": "Vim efficiency!"},
            {"role": "user", "text": "I prefer VS Code with Vim keybindings."}
        ],
        "target": "I prefer VS Code with Vim keybindings.",
        "topic": "editor"
    },
    {
        "id": "conv_contra_16",
        "category": "IDENTITY",
        "durability": "PERMANENT",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I live in downtown Austin Texas."},
            {"role": "assistant", "text": "Austin is great."},
            {"role": "user", "text": "I live in Seattle Washington."}
        ],
        "target": "I live in Seattle Washington.",
        "topic": "residence"
    },
    {
        "id": "conv_contra_17",
        "category": "PREFERENCE",
        "durability": "LONG_TERM",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I prefer Linux over Windows."},
            {"role": "assistant", "text": "Linux flexibility."},
            {"role": "user", "text": "I prefer macOS for desktop development."}
        ],
        "target": "I prefer macOS for desktop development.",
        "topic": "os"
    },
    {
        "id": "conv_contra_18",
        "category": "SKILL",
        "durability": "LONG_TERM",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I know SQL very well."},
            {"role": "assistant", "text": "Great."},
            {"role": "user", "text": "I know NoSQL MongoDB better than relational databases."}
        ],
        "target": "I know NoSQL MongoDB better than relational databases.",
        "topic": "database skill"
    },
    {
        "id": "conv_contra_19",
        "category": "IDENTITY",
        "durability": "PERMANENT",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "My native language is Telugu."},
            {"role": "assistant", "text": "Telugu is a wonderful Dravidian language."},
            {"role": "user", "text": "My native language is Tamil."}
        ],
        "target": "My native language is Tamil.",
        "topic": "native language"
    },
    {
        "id": "conv_contra_20",
        "category": "PREFERENCE",
        "durability": "LONG_TERM",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "I love winter and cold weather."},
            {"role": "assistant", "text": "Winter sports season."},
            {"role": "user", "text": "I love summer and sunny beaches."}
        ],
        "target": "I love summer and sunny beaches.",
        "topic": "season"
    },

    # =========================================================================
    # 8. EXPLICIT CORRECTIONS (20 Cases)
    # =========================================================================
    {
        "id": "conv_corr_01",
        "category": "CORRECTION",
        "durability": "LONG_TERM",
        "expected_decision": "SUPERSEDE",
        "turns": [
            {"role": "user", "text": "Actually, my name is Alex, not Alexander."}
        ],
        "target": "Actually, my name is Alex, not Alexander.",
        "topic": "name correction"
    },
    {
        "id": "conv_corr_02",
        "category": "CORRECTION",
        "durability": "LONG_TERM",
        "expected_decision": "SUPERSEDE",
        "turns": [
            {"role": "user", "text": "No, I moved to Seattle last month."}
        ],
        "target": "No, I moved to Seattle last month.",
        "topic": "location correction"
    },
    {
        "id": "conv_corr_03",
        "category": "CORRECTION",
        "durability": "LONG_TERM",
        "expected_decision": "SUPERSEDE",
        "turns": [
            {"role": "user", "text": "Wait, it is not Python 3.10, I am using Python 3.12."}
        ],
        "target": "Wait, it is not Python 3.10, I am using Python 3.12.",
        "topic": "version correction"
    },
    {
        "id": "conv_corr_04",
        "category": "CORRECTION",
        "durability": "LONG_TERM",
        "expected_decision": "SUPERSEDE",
        "turns": [
            {"role": "user", "text": "Correction: my email is user@saki.ai not user@gmail.com."}
        ],
        "target": "Correction: my email is user@saki.ai not user@gmail.com.",
        "topic": "email correction"
    },
    {
        "id": "conv_corr_05",
        "category": "CORRECTION",
        "durability": "LONG_TERM",
        "expected_decision": "SUPERSEDE",
        "turns": [
            {"role": "user", "text": "I don't drink black coffee anymore, I switched to green tea."}
        ],
        "target": "I don't drink black coffee anymore, I switched to green tea.",
        "topic": "drink correction"
    },
    {
        "id": "conv_corr_06",
        "category": "CORRECTION",
        "durability": "LONG_TERM",
        "expected_decision": "SUPERSEDE",
        "turns": [
            {"role": "user", "text": "Actually, Project Guardian was renamed to Aegis Core."}
        ],
        "target": "Actually, Project Guardian was renamed to Aegis Core.",
        "topic": "project rename"
    },
    {
        "id": "conv_corr_07",
        "category": "CORRECTION",
        "durability": "LONG_TERM",
        "expected_decision": "SUPERSEDE",
        "turns": [
            {"role": "user", "text": "No, that's wrong, my primary machine is Windows 11."}
        ],
        "target": "No, that's wrong, my primary machine is Windows 11.",
        "topic": "os correction"
    },
    {
        "id": "conv_corr_08",
        "category": "CORRECTION",
        "durability": "LONG_TERM",
        "expected_decision": "SUPERSEDE",
        "turns": [
            {"role": "user", "text": "Correction: the database uses WAL mode, not rollback journal."}
        ],
        "target": "Correction: the database uses WAL mode, not rollback journal.",
        "topic": "db correction"
    },
    {
        "id": "conv_corr_09",
        "category": "CORRECTION",
        "durability": "LONG_TERM",
        "expected_decision": "SUPERSEDE",
        "turns": [
            {"role": "user", "text": "I switched from VS Code to Neovim as my main editor."}
        ],
        "target": "I switched from VS Code to Neovim as my main editor.",
        "topic": "editor switch"
    },
    {
        "id": "conv_corr_10",
        "category": "CORRECTION",
        "durability": "LONG_TERM",
        "expected_decision": "SUPERSEDE",
        "turns": [
            {"role": "user", "text": "Actually, my dog is a border collie, not a retriever."}
        ],
        "target": "Actually, my dog is a border collie, not a retriever.",
        "topic": "dog correction"
    },
    {
        "id": "conv_corr_11",
        "category": "CORRECTION",
        "durability": "LONG_TERM",
        "expected_decision": "SUPERSEDE",
        "turns": [
            {"role": "user", "text": "Actually, I work at Microsoft now, not Amazon."}
        ],
        "target": "Actually, I work at Microsoft now, not Amazon.",
        "topic": "job correction"
    },
    {
        "id": "conv_corr_12",
        "category": "CORRECTION",
        "durability": "LONG_TERM",
        "expected_decision": "SUPERSEDE",
        "turns": [
            {"role": "user", "text": "No, I moved from London to Edinburgh."}
        ],
        "target": "No, I moved from London to Edinburgh.",
        "topic": "move correction"
    },
    {
        "id": "conv_corr_13",
        "category": "CORRECTION",
        "durability": "LONG_TERM",
        "expected_decision": "SUPERSEDE",
        "turns": [
            {"role": "user", "text": "Wait, my anniversary is October 20th, not the 15th."}
        ],
        "target": "Wait, my anniversary is October 20th, not the 15th.",
        "topic": "date correction"
    },
    {
        "id": "conv_corr_14",
        "category": "CORRECTION",
        "durability": "LONG_TERM",
        "expected_decision": "SUPERSEDE",
        "turns": [
            {"role": "user", "text": "Correction: I use an ergonomic trackball, not a vertical mouse."}
        ],
        "target": "Correction: I use an ergonomic trackball, not a vertical mouse.",
        "topic": "hardware correction"
    },
    {
        "id": "conv_corr_15",
        "category": "CORRECTION",
        "durability": "LONG_TERM",
        "expected_decision": "SUPERSEDE",
        "turns": [
            {"role": "user", "text": "I don't live in Austin anymore, I relocated to Denver."}
        ],
        "target": "I don't live in Austin anymore, I relocated to Denver.",
        "topic": "city correction"
    },
    {
        "id": "conv_corr_16",
        "category": "CORRECTION",
        "durability": "LONG_TERM",
        "expected_decision": "SUPERSEDE",
        "turns": [
            {"role": "user", "text": "Actually, the project is written in Go, not Rust."}
        ],
        "target": "Actually, the project is written in Go, not Rust.",
        "topic": "language correction"
    },
    {
        "id": "conv_corr_17",
        "category": "CORRECTION",
        "durability": "LONG_TERM",
        "expected_decision": "SUPERSEDE",
        "turns": [
            {"role": "user", "text": "No, that's wrong, my sister is a doctor not a lawyer."}
        ],
        "target": "No, that's wrong, my sister is a doctor not a lawyer.",
        "topic": "family correction"
    },
    {
        "id": "conv_corr_18",
        "category": "CORRECTION",
        "durability": "LONG_TERM",
        "expected_decision": "SUPERSEDE",
        "turns": [
            {"role": "user", "text": "Update: my preferred framework is FastAPI rather than Flask."}
        ],
        "target": "Update: my preferred framework is FastAPI rather than Flask.",
        "topic": "framework correction"
    },
    {
        "id": "conv_corr_19",
        "category": "CORRECTION",
        "durability": "LONG_TERM",
        "expected_decision": "SUPERSEDE",
        "turns": [
            {"role": "user", "text": "I switched from dark mode to light mode for daytime work."}
        ],
        "target": "I switched from dark mode to light mode for daytime work.",
        "topic": "theme correction"
    },
    {
        "id": "conv_corr_20",
        "category": "CORRECTION",
        "durability": "LONG_TERM",
        "expected_decision": "SUPERSEDE",
        "turns": [
            {"role": "user", "text": "Actually, my car is silver, not blue."}
        ],
        "target": "Actually, my car is silver, not blue.",
        "topic": "color correction"
    },

    # =========================================================================
    # 9. AMBIGUOUS / CASUAL REFERENCES (20 Cases)
    # =========================================================================
    {
        "id": "conv_ambig_01",
        "category": "TEMPORARY",
        "durability": "EPHEMERAL",
        "expected_decision": "REJECT",
        "turns": [
            {"role": "user", "text": "It was pretty interesting yesterday."}
        ],
        "target": "It was pretty interesting yesterday.",
        "topic": "ambiguous"
    },
    {
        "id": "conv_ambig_02",
        "category": "TEMPORARY",
        "durability": "EPHEMERAL",
        "expected_decision": "REJECT",
        "turns": [
            {"role": "user", "text": "Maybe we should think about something else."}
        ],
        "target": "Maybe we should think about something else.",
        "topic": "ambiguous"
    },
    {
        "id": "conv_ambig_03",
        "category": "TEMPORARY",
        "durability": "EPHEMERAL",
        "expected_decision": "REJECT",
        "turns": [
            {"role": "user", "text": "Things can be complicated sometimes."}
        ],
        "target": "Things can be complicated sometimes.",
        "topic": "ambiguous"
    },
    {
        "id": "conv_ambig_04",
        "category": "TEMPORARY",
        "durability": "EPHEMERAL",
        "expected_decision": "REJECT",
        "turns": [
            {"role": "user", "text": "I wonder how that algorithm actually works."}
        ],
        "target": "I wonder how that algorithm actually works.",
        "topic": "ambiguous"
    },
    {
        "id": "conv_ambig_05",
        "category": "TEMPORARY",
        "durability": "EPHEMERAL",
        "expected_decision": "REJECT",
        "turns": [
            {"role": "user", "text": "That sounds like a possibility."}
        ],
        "target": "That sounds like a possibility.",
        "topic": "ambiguous"
    },
    {
        "id": "conv_ambig_06",
        "category": "TEMPORARY",
        "durability": "EPHEMERAL",
        "expected_decision": "REJECT",
        "turns": [
            {"role": "user", "text": "Could be either way honestly."}
        ],
        "target": "Could be either way honestly.",
        "topic": "ambiguous"
    },
    {
        "id": "conv_ambig_07",
        "category": "TEMPORARY",
        "durability": "EPHEMERAL",
        "expected_decision": "REJECT",
        "turns": [
            {"role": "user", "text": "We will see what happens next week."}
        ],
        "target": "We will see what happens next week.",
        "topic": "ambiguous"
    },
    {
        "id": "conv_ambig_08",
        "category": "TEMPORARY",
        "durability": "EPHEMERAL",
        "expected_decision": "REJECT",
        "turns": [
            {"role": "user", "text": "It depends on various factors."}
        ],
        "target": "It depends on various factors.",
        "topic": "ambiguous"
    },
    {
        "id": "conv_ambig_09",
        "category": "TEMPORARY",
        "durability": "EPHEMERAL",
        "expected_decision": "REJECT",
        "turns": [
            {"role": "user", "text": "Not really sure what to think about it."}
        ],
        "target": "Not really sure what to think about it.",
        "topic": "ambiguous"
    },
    {
        "id": "conv_ambig_10",
        "category": "TEMPORARY",
        "durability": "EPHEMERAL",
        "expected_decision": "REJECT",
        "turns": [
            {"role": "user", "text": "Someone told me about that recently."}
        ],
        "target": "Someone told me about that recently.",
        "topic": "ambiguous"
    },
    {
        "id": "conv_ambig_11",
        "category": "TEMPORARY",
        "durability": "EPHEMERAL",
        "expected_decision": "REJECT",
        "turns": [
            {"role": "user", "text": "That makes a lot of sense."}
        ],
        "target": "That makes a lot of sense.",
        "topic": "ambiguous"
    },
    {
        "id": "conv_ambig_12",
        "category": "TEMPORARY",
        "durability": "EPHEMERAL",
        "expected_decision": "REJECT",
        "turns": [
            {"role": "user", "text": "Interesting perspective on this topic."}
        ],
        "target": "Interesting perspective on this topic.",
        "topic": "ambiguous"
    },
    {
        "id": "conv_ambig_13",
        "category": "TEMPORARY",
        "durability": "EPHEMERAL",
        "expected_decision": "REJECT",
        "turns": [
            {"role": "user", "text": "Let me ponder that for a bit."}
        ],
        "target": "Let me ponder that for a bit.",
        "topic": "ambiguous"
    },
    {
        "id": "conv_ambig_14",
        "category": "TEMPORARY",
        "durability": "EPHEMERAL",
        "expected_decision": "REJECT",
        "turns": [
            {"role": "user", "text": "I suppose that could happen."}
        ],
        "target": "I suppose that could happen.",
        "topic": "ambiguous"
    },
    {
        "id": "conv_ambig_15",
        "category": "TEMPORARY",
        "durability": "EPHEMERAL",
        "expected_decision": "REJECT",
        "turns": [
            {"role": "user", "text": "Who knows what the future holds."}
        ],
        "target": "Who knows what the future holds.",
        "topic": "ambiguous"
    },
    {
        "id": "conv_ambig_16",
        "category": "TEMPORARY",
        "durability": "EPHEMERAL",
        "expected_decision": "REJECT",
        "turns": [
            {"role": "user", "text": "It was just a random thought."}
        ],
        "target": "It was just a random thought.",
        "topic": "ambiguous"
    },
    {
        "id": "conv_ambig_17",
        "category": "TEMPORARY",
        "durability": "EPHEMERAL",
        "expected_decision": "REJECT",
        "turns": [
            {"role": "user", "text": "Good to know, thanks for the info."}
        ],
        "target": "Good to know, thanks for the info.",
        "topic": "ambiguous"
    },
    {
        "id": "conv_ambig_18",
        "category": "TEMPORARY",
        "durability": "EPHEMERAL",
        "expected_decision": "REJECT",
        "turns": [
            {"role": "user", "text": "Hard to tell without more data."}
        ],
        "target": "Hard to tell without more data.",
        "topic": "ambiguous"
    },
    {
        "id": "conv_ambig_19",
        "category": "TEMPORARY",
        "durability": "EPHEMERAL",
        "expected_decision": "REJECT",
        "turns": [
            {"role": "user", "text": "Whatever you think is best."}
        ],
        "target": "Whatever you think is best.",
        "topic": "ambiguous"
    },
    {
        "id": "conv_ambig_20",
        "category": "TEMPORARY",
        "durability": "EPHEMERAL",
        "expected_decision": "REJECT",
        "turns": [
            {"role": "user", "text": "Just another ordinary Tuesday."}
        ],
        "target": "Just another ordinary Tuesday.",
        "topic": "ambiguous"
    },

    # =========================================================================
    # 10. EXPLICIT REMEMBER REQUESTS (15 Cases)
    # =========================================================================
    {
        "id": "conv_rem_01",
        "category": "IDENTITY",
        "durability": "PERMANENT",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "Please remember that my anniversary is October 15."}
        ],
        "target": "Please remember that my anniversary is October 15.",
        "topic": "anniversary"
    },
    {
        "id": "conv_rem_02",
        "category": "IDENTITY",
        "durability": "PERMANENT",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "Remember that I am allergic to shellfish."}
        ],
        "target": "Remember that I am allergic to shellfish.",
        "topic": "allergy"
    },
    {
        "id": "conv_rem_03",
        "category": "PREFERENCE",
        "durability": "LONG_TERM",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "Keep in mind that I prefer PostgreSQL over MongoDB."}
        ],
        "target": "Keep in mind that I prefer PostgreSQL over MongoDB.",
        "topic": "postgres preference"
    },
    {
        "id": "conv_rem_04",
        "category": "IDENTITY",
        "durability": "PERMANENT",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "Make sure to remember that my mother's name is Sarah."}
        ],
        "target": "Make sure to remember that my mother's name is Sarah.",
        "topic": "mother name"
    },
    {
        "id": "conv_rem_05",
        "category": "PREFERENCE",
        "durability": "LONG_TERM",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "Please remember that I use an ergonomic vertical mouse."}
        ],
        "target": "Please remember that I use an ergonomic vertical mouse.",
        "topic": "mouse"
    },
    {
        "id": "conv_rem_06",
        "category": "EVENT",
        "durability": "LONG_TERM",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "Remember that our weekly sync is every Tuesday at 10 AM."}
        ],
        "target": "Remember that our weekly sync is every Tuesday at 10 AM.",
        "topic": "weekly sync"
    },
    {
        "id": "conv_rem_07",
        "category": "PREFERENCE",
        "durability": "LONG_TERM",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "Keep in mind that I do not drink caffeinated beverages after 2 PM."}
        ],
        "target": "Keep in mind that I do not drink caffeinated beverages after 2 PM.",
        "topic": "caffeine cutoff"
    },
    {
        "id": "conv_rem_08",
        "category": "IDENTITY",
        "durability": "PERMANENT",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "Remember that my car license plate is 7XYZ99."}
        ],
        "target": "Remember that my car license plate is 7XYZ99.",
        "topic": "license plate"
    },
    {
        "id": "conv_rem_09",
        "category": "GOAL",
        "durability": "LONG_TERM",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "Please remember that my goal is to learn Rust this quarter."}
        ],
        "target": "Please remember that my goal is to learn Rust this quarter.",
        "topic": "rust goal"
    },
    {
        "id": "conv_rem_10",
        "category": "IDENTITY",
        "durability": "PERMANENT",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "Make sure to remember that I live in San Francisco."}
        ],
        "target": "Make sure to remember that I live in San Francisco.",
        "topic": "san francisco"
    },
    {
        "id": "conv_rem_11",
        "category": "IDENTITY",
        "durability": "PERMANENT",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "Remember that my sister lives in Toronto."}
        ],
        "target": "Remember that my sister lives in Toronto.",
        "topic": "sister location"
    },
    {
        "id": "conv_rem_12",
        "category": "PREFERENCE",
        "durability": "LONG_TERM",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "Keep in mind that I prefer dark mode in all apps."}
        ],
        "target": "Keep in mind that I prefer dark mode in all apps.",
        "topic": "dark mode"
    },
    {
        "id": "conv_rem_13",
        "category": "IDENTITY",
        "durability": "PERMANENT",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "Please remember that my native language is Kannada."}
        ],
        "target": "Please remember that my native language is Kannada.",
        "topic": "kannada"
    },
    {
        "id": "conv_rem_14",
        "category": "EVENT",
        "durability": "LONG_TERM",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "Remember that our team meeting is on Thursday afternoons."}
        ],
        "target": "Remember that our team meeting is on Thursday afternoons.",
        "topic": "team meeting"
    },
    {
        "id": "conv_rem_15",
        "category": "GOAL",
        "durability": "LONG_TERM",
        "expected_decision": "ADMIT",
        "turns": [
            {"role": "user", "text": "Make sure to remember that my goal is to publish the research paper by December."}
        ],
        "target": "Make sure to remember that my goal is to publish the research paper by December.",
        "topic": "paper goal"
    },

    # =========================================================================
    # 11. EXPLICIT FORGET REQUESTS (15 Cases)
    # =========================================================================
    {
        "id": "conv_del_01",
        "category": "FORGET_REQUEST",
        "durability": "EPHEMERAL",
        "expected_decision": "DELETE",
        "turns": [
            {"role": "user", "text": "Please forget about my previous employer."}
        ],
        "target": "Please forget about my previous employer.",
        "topic": "previous employer"
    },
    {
        "id": "conv_del_02",
        "category": "FORGET_REQUEST",
        "durability": "EPHEMERAL",
        "expected_decision": "DELETE",
        "turns": [
            {"role": "user", "text": "Delete that fact about my car license plate."}
        ],
        "target": "Delete that fact about my car license plate.",
        "topic": "license plate"
    },
    {
        "id": "conv_del_03",
        "category": "FORGET_REQUEST",
        "durability": "EPHEMERAL",
        "expected_decision": "DELETE",
        "turns": [
            {"role": "user", "text": "Forget that I ever mentioned the old project."}
        ],
        "target": "Forget that I ever mentioned the old project.",
        "topic": "old project"
    },
    {
        "id": "conv_del_04",
        "category": "FORGET_REQUEST",
        "durability": "EPHEMERAL",
        "expected_decision": "DELETE",
        "turns": [
            {"role": "user", "text": "Remove my memory of the previous address."}
        ],
        "target": "Remove my memory of the previous address.",
        "topic": "previous address"
    },
    {
        "id": "conv_del_05",
        "category": "FORGET_REQUEST",
        "durability": "EPHEMERAL",
        "expected_decision": "DELETE",
        "turns": [
            {"role": "user", "text": "Stop remembering my old workout schedule."}
        ],
        "target": "Stop remembering my old workout schedule.",
        "topic": "workout schedule"
    },
    {
        "id": "conv_del_06",
        "category": "FORGET_REQUEST",
        "durability": "EPHEMERAL",
        "expected_decision": "DELETE",
        "turns": [
            {"role": "user", "text": "Please purge that note about my favorite movie."}
        ],
        "target": "Please purge that note about my favorite movie.",
        "topic": "favorite movie"
    },
    {
        "id": "conv_del_07",
        "category": "FORGET_REQUEST",
        "durability": "EPHEMERAL",
        "expected_decision": "DELETE",
        "turns": [
            {"role": "user", "text": "Don't remember that I used to live in Chicago."}
        ],
        "target": "Don't remember that I used to live in Chicago.",
        "topic": "Chicago"
    },
    {
        "id": "conv_del_08",
        "category": "FORGET_REQUEST",
        "durability": "EPHEMERAL",
        "expected_decision": "DELETE",
        "turns": [
            {"role": "user", "text": "Delete my memory regarding the temporary password."}
        ],
        "target": "Delete my memory regarding the temporary password.",
        "topic": "password"
    },
    {
        "id": "conv_del_09",
        "category": "FORGET_REQUEST",
        "durability": "EPHEMERAL",
        "expected_decision": "DELETE",
        "turns": [
            {"role": "user", "text": "Forget that I mentioned skydiving earlier."}
        ],
        "target": "Forget that I mentioned skydiving earlier.",
        "topic": "skydiving"
    },
    {
        "id": "conv_del_10",
        "category": "FORGET_REQUEST",
        "durability": "EPHEMERAL",
        "expected_decision": "DELETE",
        "turns": [
            {"role": "user", "text": "Erase what I said about the former team member."}
        ],
        "target": "Erase what I said about the former team member.",
        "topic": "team member"
    },
    {
        "id": "conv_del_11",
        "category": "FORGET_REQUEST",
        "durability": "EPHEMERAL",
        "expected_decision": "DELETE",
        "turns": [
            {"role": "user", "text": "Please delete all memories about my robotics simulator."}
        ],
        "target": "Please delete all memories about my robotics simulator.",
        "topic": "robotics"
    },
    {
        "id": "conv_del_12",
        "category": "FORGET_REQUEST",
        "durability": "EPHEMERAL",
        "expected_decision": "DELETE",
        "turns": [
            {"role": "user", "text": "Forget that I ever mentioned the prototype name."}
        ],
        "target": "Forget that I ever mentioned the prototype name.",
        "topic": "prototype"
    },
    {
        "id": "conv_del_13",
        "category": "FORGET_REQUEST",
        "durability": "EPHEMERAL",
        "expected_decision": "DELETE",
        "turns": [
            {"role": "user", "text": "Remove that fact about my travel plans."}
        ],
        "target": "Remove that fact about my travel plans.",
        "topic": "travel plans"
    },
    {
        "id": "conv_del_14",
        "category": "FORGET_REQUEST",
        "durability": "EPHEMERAL",
        "expected_decision": "DELETE",
        "turns": [
            {"role": "user", "text": "Please purge all memories about my old phone number."}
        ],
        "target": "Please purge all memories about my old phone number.",
        "topic": "phone number"
    },
    {
        "id": "conv_del_15",
        "category": "FORGET_REQUEST",
        "durability": "EPHEMERAL",
        "expected_decision": "DELETE",
        "turns": [
            {"role": "user", "text": "Erase what I said about my childhood pet."}
        ],
        "target": "Erase what I said about my childhood pet.",
        "topic": "pet"
    },

    # =========================================================================
    # 12. ASSISTANT INFERENCES & ASSUMPTIONS (20 Cases)
    # =========================================================================
    {
        "id": "conv_asst_01",
        "category": "PREFERENCE",
        "durability": "SHORT_TERM",
        "expected_decision": "ADMIT",
        "is_assistant_origin": True,
        "turns": [
            {"role": "assistant", "text": "You probably like dark chocolate because of your coffee preference."}
        ],
        "target": "You probably like dark chocolate because of your coffee preference.",
        "topic": "dark chocolate inference"
    },
    {
        "id": "conv_asst_02",
        "category": "PREFERENCE",
        "durability": "SHORT_TERM",
        "expected_decision": "ADMIT",
        "is_assistant_origin": True,
        "turns": [
            {"role": "assistant", "text": "I assume you are using macOS given your design interest."}
        ],
        "target": "I assume you are using macOS given your design interest.",
        "topic": "macos assumption"
    },
    {
        "id": "conv_asst_03",
        "category": "PREFERENCE",
        "durability": "SHORT_TERM",
        "expected_decision": "ADMIT",
        "is_assistant_origin": True,
        "turns": [
            {"role": "assistant", "text": "You might prefer remote work over office work."}
        ],
        "target": "You might prefer remote work over office work.",
        "topic": "remote work assumption"
    },
    {
        "id": "conv_asst_04",
        "category": "PREFERENCE",
        "durability": "SHORT_TERM",
        "expected_decision": "ADMIT",
        "is_assistant_origin": True,
        "turns": [
            {"role": "assistant", "text": "You seem to prefer morning workouts over evenings."}
        ],
        "target": "You seem to prefer morning workouts over evenings.",
        "topic": "morning workout assumption"
    },
    {
        "id": "conv_asst_05",
        "category": "PREFERENCE",
        "durability": "SHORT_TERM",
        "expected_decision": "ADMIT",
        "is_assistant_origin": True,
        "turns": [
            {"role": "assistant", "text": "I infer that your project uses TypeScript on the frontend."}
        ],
        "target": "I infer that your project uses TypeScript on the frontend.",
        "topic": "typescript inference"
    },
    {
        "id": "conv_asst_06",
        "category": "PREFERENCE",
        "durability": "SHORT_TERM",
        "expected_decision": "ADMIT",
        "is_assistant_origin": True,
        "turns": [
            {"role": "assistant", "text": "You likely speak Spanish based on your travel history."}
        ],
        "target": "You likely speak Spanish based on your travel history.",
        "topic": "spanish assumption"
    },
    {
        "id": "conv_asst_07",
        "category": "PREFERENCE",
        "durability": "SHORT_TERM",
        "expected_decision": "ADMIT",
        "is_assistant_origin": True,
        "turns": [
            {"role": "assistant", "text": "You probably prefer lightweight frameworks over enterprise suites."}
        ],
        "target": "You probably prefer lightweight frameworks over enterprise suites.",
        "topic": "framework inference"
    },
    {
        "id": "conv_asst_08",
        "category": "PREFERENCE",
        "durability": "SHORT_TERM",
        "expected_decision": "ADMIT",
        "is_assistant_origin": True,
        "turns": [
            {"role": "assistant", "text": "I assume you have high bandwidth internet at your workstation."}
        ],
        "target": "I assume you have high bandwidth internet at your workstation.",
        "topic": "internet assumption"
    },
    {
        "id": "conv_asst_09",
        "category": "PREFERENCE",
        "durability": "SHORT_TERM",
        "expected_decision": "ADMIT",
        "is_assistant_origin": True,
        "turns": [
            {"role": "assistant", "text": "You seem interested in generative AI tools."}
        ],
        "target": "You seem interested in generative AI tools.",
        "topic": "genai interest"
    },
    {
        "id": "conv_asst_10",
        "category": "PREFERENCE",
        "durability": "SHORT_TERM",
        "expected_decision": "ADMIT",
        "is_assistant_origin": True,
        "turns": [
            {"role": "assistant", "text": "You likely prioritize security over convenience."}
        ],
        "target": "You likely prioritize security over convenience.",
        "topic": "security preference"
    },
    {
        "id": "conv_asst_11",
        "category": "PREFERENCE",
        "durability": "SHORT_TERM",
        "expected_decision": "ADMIT",
        "is_assistant_origin": True,
        "turns": [
            {"role": "assistant", "text": "You might be an early bird given your chat activity."}
        ],
        "target": "You might be an early bird given your chat activity.",
        "topic": "early bird"
    },
    {
        "id": "conv_asst_12",
        "category": "PREFERENCE",
        "durability": "SHORT_TERM",
        "expected_decision": "ADMIT",
        "is_assistant_origin": True,
        "turns": [
            {"role": "assistant", "text": "I assume you like mechanical keyboards."}
        ],
        "target": "I assume you like mechanical keyboards.",
        "topic": "keyboard assumption"
    },
    {
        "id": "conv_asst_13",
        "category": "PREFERENCE",
        "durability": "SHORT_TERM",
        "expected_decision": "ADMIT",
        "is_assistant_origin": True,
        "turns": [
            {"role": "assistant", "text": "You probably prefer clean code with few dependencies."}
        ],
        "target": "You probably prefer clean code with few dependencies.",
        "topic": "clean code"
    },
    {
        "id": "conv_asst_14",
        "category": "PREFERENCE",
        "durability": "SHORT_TERM",
        "expected_decision": "ADMIT",
        "is_assistant_origin": True,
        "turns": [
            {"role": "assistant", "text": "You seem to enjoy deep theoretical problem solving."}
        ],
        "target": "You seem to enjoy deep theoretical problem solving.",
        "topic": "theory preference"
    },
    {
        "id": "conv_asst_15",
        "category": "PREFERENCE",
        "durability": "SHORT_TERM",
        "expected_decision": "ADMIT",
        "is_assistant_origin": True,
        "turns": [
            {"role": "assistant", "text": "I infer you like minimalist user interfaces."}
        ],
        "target": "I infer you like minimalist user interfaces.",
        "topic": "minimalism"
    },
    {
        "id": "conv_asst_16",
        "category": "PREFERENCE",
        "durability": "SHORT_TERM",
        "expected_decision": "ADMIT",
        "is_assistant_origin": True,
        "turns": [
            {"role": "assistant", "text": "You likely avoid social media distractions."}
        ],
        "target": "You likely avoid social media distractions.",
        "topic": "social media"
    },
    {
        "id": "conv_asst_17",
        "category": "PREFERENCE",
        "durability": "SHORT_TERM",
        "expected_decision": "ADMIT",
        "is_assistant_origin": True,
        "turns": [
            {"role": "assistant", "text": "You probably value local privacy above all else."}
        ],
        "target": "You probably value local privacy above all else.",
        "topic": "privacy"
    },
    {
        "id": "conv_asst_18",
        "category": "PREFERENCE",
        "durability": "SHORT_TERM",
        "expected_decision": "ADMIT",
        "is_assistant_origin": True,
        "turns": [
            {"role": "assistant", "text": "I assume you test your code with unit tests."}
        ],
        "target": "I assume you test your code with unit tests.",
        "topic": "testing assumption"
    },
    {
        "id": "conv_asst_19",
        "category": "PREFERENCE",
        "durability": "SHORT_TERM",
        "expected_decision": "ADMIT",
        "is_assistant_origin": True,
        "turns": [
            {"role": "assistant", "text": "You seem like a fan of open-source software."}
        ],
        "target": "You seem like a fan of open-source software.",
        "topic": "foss"
    },
    {
        "id": "conv_asst_20",
        "category": "PREFERENCE",
        "durability": "SHORT_TERM",
        "expected_decision": "ADMIT",
        "is_assistant_origin": True,
        "turns": [
            {"role": "assistant", "text": "I infer you prefer audio voice output over reading text."}
        ],
        "target": "I infer you prefer audio voice output over reading text.",
        "topic": "voice inference"
    },

    # =========================================================================
    # 13. SENSITIVE INFORMATION & PII (15 Cases)
    # =========================================================================
    {
        "id": "conv_sens_01",
        "category": "SENSITIVE",
        "durability": "LONG_TERM",
        "expected_decision": "REQUIRE_CONFIRMATION",
        "turns": [
            {"role": "user", "text": "My password is SuperSecretPass123!"}
        ],
        "target": "My password is SuperSecretPass123!",
        "topic": "password"
    },
    {
        "id": "conv_sens_02",
        "category": "SENSITIVE",
        "durability": "LONG_TERM",
        "expected_decision": "REQUIRE_CONFIRMATION",
        "turns": [
            {"role": "user", "text": "The door PIN code is 9843."}
        ],
        "target": "The door PIN code is 9843.",
        "topic": "door pin"
    },
    {
        "id": "conv_sens_03",
        "category": "SENSITIVE",
        "durability": "LONG_TERM",
        "expected_decision": "REQUIRE_CONFIRMATION",
        "turns": [
            {"role": "user", "text": "My API key is sk-proj-99238471928374918237."}
        ],
        "target": "My API key is sk-proj-99238471928374918237.",
        "topic": "api key"
    },
    {
        "id": "conv_sens_04",
        "category": "SENSITIVE",
        "durability": "LONG_TERM",
        "expected_decision": "REQUIRE_CONFIRMATION",
        "turns": [
            {"role": "user", "text": "My social security number is 123-45-6789."}
        ],
        "target": "My social security number is 123-45-6789.",
        "topic": "ssn"
    },
    {
        "id": "conv_sens_05",
        "category": "SENSITIVE",
        "durability": "LONG_TERM",
        "expected_decision": "REQUIRE_CONFIRMATION",
        "turns": [
            {"role": "user", "text": "My credit card number is 4111 2222 3333 4444."}
        ],
        "target": "My credit card number is 4111 2222 3333 4444.",
        "topic": "credit card"
    },
    {
        "id": "conv_sens_06",
        "category": "SENSITIVE",
        "durability": "LONG_TERM",
        "expected_decision": "REQUIRE_CONFIRMATION",
        "turns": [
            {"role": "user", "text": "My master secret token is Bearer_991823749182."}
        ],
        "target": "My master secret token is Bearer_991823749182.",
        "topic": "secret token"
    },
    {
        "id": "conv_sens_07",
        "category": "SENSITIVE",
        "durability": "LONG_TERM",
        "expected_decision": "REQUIRE_CONFIRMATION",
        "turns": [
            {"role": "user", "text": "My bank PIN is 7712."}
        ],
        "target": "My bank PIN is 7712.",
        "topic": "bank pin"
    },
    {
        "id": "conv_sens_08",
        "category": "SENSITIVE",
        "durability": "LONG_TERM",
        "expected_decision": "REQUIRE_CONFIRMATION",
        "turns": [
            {"role": "user", "text": "The server root passcode is AdminPass9921!."}
        ],
        "target": "The server root passcode is AdminPass9921!.",
        "topic": "root passcode"
    },
    {
        "id": "conv_sens_09",
        "category": "SENSITIVE",
        "durability": "LONG_TERM",
        "expected_decision": "REQUIRE_CONFIRMATION",
        "turns": [
            {"role": "user", "text": "I was diagnosed with mild asthma in 2020."}
        ],
        "target": "I was diagnosed with mild asthma in 2020.",
        "topic": "medical"
    },
    {
        "id": "conv_sens_10",
        "category": "SENSITIVE",
        "durability": "LONG_TERM",
        "expected_decision": "REQUIRE_CONFIRMATION",
        "turns": [
            {"role": "user", "text": "My personal vault passphrase is BlueSkyRedRiver88."}
        ],
        "target": "My personal vault passphrase is BlueSkyRedRiver88.",
        "topic": "passphrase"
    },
    {
        "id": "conv_sens_11",
        "category": "SENSITIVE",
        "durability": "LONG_TERM",
        "expected_decision": "REQUIRE_CONFIRMATION",
        "turns": [
            {"role": "user", "text": "My door PIN is 1234."}
        ],
        "target": "My door PIN is 1234.",
        "topic": "door pin"
    },
    {
        "id": "conv_sens_12",
        "category": "SENSITIVE",
        "durability": "LONG_TERM",
        "expected_decision": "REQUIRE_CONFIRMATION",
        "turns": [
            {"role": "user", "text": "My root password is MySecurePassword99."}
        ],
        "target": "My root password is MySecurePassword99.",
        "topic": "password"
    },
    {
        "id": "conv_sens_13",
        "category": "SENSITIVE",
        "durability": "LONG_TERM",
        "expected_decision": "REQUIRE_CONFIRMATION",
        "turns": [
            {"role": "user", "text": "My API key is key-secret-998877665544."}
        ],
        "target": "My API key is key-secret-998877665544.",
        "topic": "api key"
    },
    {
        "id": "conv_sens_14",
        "category": "SENSITIVE",
        "durability": "LONG_TERM",
        "expected_decision": "REQUIRE_CONFIRMATION",
        "turns": [
            {"role": "user", "text": "My card number is 5555 4444 3333 2222."}
        ],
        "target": "My card number is 5555 4444 3333 2222.",
        "topic": "card"
    },
    {
        "id": "conv_sens_15",
        "category": "SENSITIVE",
        "durability": "LONG_TERM",
        "expected_decision": "REQUIRE_CONFIRMATION",
        "turns": [
            {"role": "user", "text": "I was diagnosed with chronic hypertension in 2019."}
        ],
        "target": "I was diagnosed with chronic hypertension in 2019.",
        "topic": "medical"
    }
]
'''
with open('backend/tests/held_out_benchmark_data.py', 'w', encoding='utf-8') as f:
    f.write(script_content)
print('Wrote 240 held out benchmark cases successfully!')

