# SAKI — GRAPHIFY LOCAL-ONLY SETUP REPORT (PHASE 4)

## 1. Installation & Prerequisites

- **Package Manager**: `uv.exe` (`C:\Users\gurus\.local\bin\uv.exe`)
- **CLI Package Installed**: `graphifyy==0.9.123` (`uv tool install graphifyy`) + `networkx==3.7`, `tree-sitter==0.25.2` (Python, TypeScript, TSX, JavaScript, PowerShell, etc.)
- **Antigravity Integration**: Executed `graphify antigravity install`
  - Skill installed: `C:\Users\gurus\.gemini\config\skills\graphify\SKILL.md`
  - Project rule written: [.agents/rules/graphify.md](file:///c:/Users/gurus/work/saki/.agents/rules/graphify.md)
  - Project workflow written: [.agents/workflows/graphify.md](file:///c:/Users/gurus/work/saki/.agents/workflows/graphify.md)

## 2. Privacy & Exclusion Guardrails

Strict local-only AST extraction was enforced via [.graphifyignore](file:///c:/Users/gurus/work/saki/.graphifyignore), excluding:
- `node_modules/`, `frontend/node_modules/`, `.next/`, `frontend/.next/`
- `venv/`, `.venv/`, `__pycache__/`, `.pytest_cache/`
- `models/`, `data/`, `*.glb`, `*.blend*`, `*.fbx`, `*.onnx`, `*.ort`, `*.pt`, `*.bin`, `*.dll`, `*.pyd`, `*.exe`
- `*.log`, `renders/`, `recovery_renders/`, `working/`, `references/`, `phase14C_*`, `backups/`, `original_backup/`, `BACKUP_PRE_*/`, `audit_runs/`, `scratch/`
- `.env`, `.env.*`, `*.key`, `*.pem`, `*.db`, `*.sqlite*`

Zero files were uploaded to Graphify Cloud, hosted MCP was not enabled, and **0 LLM tokens (`0 input / 0 output`)** were spent.

## 3. Generated Local Artifacts & Verification

Executed `graphify update .` (100% AST-based, offline):
- **Files Scanned**: `487` source/doc files (`~489,352` words)
- **Graph Size**: `6,261` nodes, `13,599` edges, `330` communities
- **Generated Outputs**:
  - [graphify-out/graph.json](file:///c:/Users/gurus/work/saki/graphify-out/graph.json)
  - [graphify-out/GRAPH_REPORT.md](file:///c:/Users/gurus/work/saki/graphify-out/GRAPH_REPORT.md)
  - [graphify-out/graph.html](file:///c:/Users/gurus/work/saki/graphify-out/graph.html) (aggregated `330` community nodes, `912` cross-community edges)

### CLI Query Verification
- `graphify explain "UnifiedTurnPipeline"` -> returned `UnifiedTurnPipeline` (`backend/services/conversation/pipeline.py:L137`, degree `60`) and exact method/dependency edges (`.execute_stream()`, `WebIntelligenceController`, `SakiModelOrchestrator`, `BrowserController`, `ResearchPlanner`, etc.).
- `graphify path "VoiceOrchestrator" "GeminiProvider"` -> traced exact 6-hop dependency chain (`VoiceOrchestrator` -> `voice_orchestrator.py` -> `routes/chat.py` -> `ai_service.py` -> `providers/__init__.py` -> `LLMProviderManager` -> `GeminiProvider`) without scanning any binary/render assets.
