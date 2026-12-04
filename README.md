# Generative Layers Evaluation

Comparative evaluation workspace for **Generative Layers (GL)** (`generative-layers-core` 0.2.7) against `astra-langchain4j` across two ASTRA applications: **Tic-Tac-Toe** and **Towerworld**.

## Repository Structure

```text
evaluation/
├── use-cases/
│   ├── tic-tac-toe/
│   │   ├── astra-langchain4j/    # Unmodified upstream baseline (gpt-4o-mini)
│   │   ├── gl-strategy-a/        # GL Pattern 2 (content inspection) + Pattern 6 (belief consistency)
│   │   └── gl-strategy-b/        # GL Pattern 8 (draft -> check -> revise) + Pattern 2+6 checks
│   └── towerworld/
│       ├── astra-langchain4j/    # Unmodified upstream baseline (gpt-4o-mini)
│       ├── gl-strategy-a/        # GL Pattern 2 + Pattern 6 blocks-world symbolic validator
│       └── gl-strategy-b/        # GL Pattern 8 iterative revision + symbolic plan validation
├── benchmark/                    # Shared benchmark task sets, initial states, and ground-truth/validity specs
├── tools/                        # Shared Python runner, validator, fault-injection, analysis, and reporting scripts
├── results/                      # Raw execution logs, metrics, and aggregated comparison tables
├── formal-verification/          # Formal semantics / lifecycle verification artifacts
└── README.md
```

## Baselines

- **Tic-Tac-Toe (`use-cases/tic-tac-toe/astra-langchain4j/`)**: Imported unmodified from `https://gitlab.com/astra-language/examples/llm-examples/tic-tac-toe` (`main` branch). Contains the Spring Boot board server (`server/`), basic agents (`agents/`), single-LLM example (`llm-agents/`), and multi-strategy LLM players (`2llms/`), defaulting to `DefensiveOpenAIPlayer` on `gpt-4o-mini` (reading `use-cases/tic-tac-toe/astra-langchain4j/api.key`).
- **Towerworld (`use-cases/towerworld/astra-langchain4j/`)**: Imported unmodified from `https://gitlab.com/astra-language/examples/llm-examples/towerworld` (`main` branch). Uses ASTRA + EIS (`eishub:tower:1.4.0`) with `OpenAIAgent` (`gpt-4o-mini` at `temperature(0.0)`, reading `use-cases/towerworld/astra-langchain4j/api.key`), `BelRAG`, and `CompositeTemplate` action-sequence generation.

## Measurement Tools & Benchmarks

- **Benchmarks (`benchmark/`)**:
  - [benchmark/tic_tac_toe_tasks.json](benchmark/tic_tac_toe_tasks.json): 15 categorised board states (`opening`, `immediate_win`, `must_block`, `near_full`) plus full-game specification (`BasicPlayer` `X` vs. candidate `O`).
  - [benchmark/towerworld_tasks.json](benchmark/towerworld_tasks.json): 12 blocks-world tasks (`3-block-flat`, `3-block-unstack`, `3-block-holding`, `4-block`).
- **Tools (`tools/`)**:
  - `tools/proxy.py`: OpenAI-compatible `aiohttp` pass-through logger, replay server, and optional fault injector (`http_429`, `http_500`, `malformed_json`, `raw_no_fence`, `occupied_cell`, `out_of_bounds`, `illegal_tower_action`, `timeout`, plus `--wrap-json-fence`). Used for GL runs and replay/fault tests.
  - `tools/validators.py`: Independent domain rule checkers for Tic-Tac-Toe moves/tactics and Towerworld blocks-world preconditions/goals.
  - `tools/TowerHarness.java`: External Swing/EIS launcher for Towerworld that clicks `New Block` headlessly, detects intention completion/failure, and prints `[EVAL_FINAL_STATE]`.
  - `tools/measure.py`: `run-ttt` and `run-tower` runners (supports both `--no-proxy` stdout scoring for unmodified `astra-langchain4j` baselines and proxy-backed GL runs), wall-clock & `psutil` peak RSS profiler, JSONL logger, and Markdown/LaTeX table aggregator.
  - `tools/test_tools.py`: Unit tests (`python -m unittest discover -s tools -p "test_*.py" -v`).

### Quick Commands

```powershell
# Verify measurement tools
python -m unittest discover -s tools -p "test_*.py" -v

# Run unmodified Tic-Tac-Toe baseline against OpenAI gpt-4o-mini (requires ../api.key)
python tools/measure.py run-ttt --config astra-langchain4j --no-proxy --runs 100

# Run Tic-Tac-Toe GL Strategy A and Strategy B (uses OPENAI_API_KEY via proxy.py logger)
python tools/measure.py run-ttt --config gl-strategy-a --runs 100
python tools/measure.py run-ttt --config gl-strategy-b --runs 100

# Run unmodified Towerworld baseline headlessly via TowerHarness (auto-selects JDK 17; requires api.key)
python tools/measure.py run-tower --config astra-langchain4j --no-proxy --runs 100

# Run Towerworld GL Strategy A and Strategy B
python tools/measure.py run-tower --config gl-strategy-a --runs 100
python tools/measure.py run-tower --config gl-strategy-b --runs 100

# Aggregate JSONL results into Markdown + LaTeX rows
python tools/measure.py aggregate results/*.jsonl --latex
```

## Status

- [x] Directory structure (`use-cases/`, `benchmark/`, `tools/`, `results/`, `formal-verification/`)
- [x] Unmodified `astra-langchain4j` baselines + GL Strategy A & B (`gpt-4o-mini`)
- [x] Shared benchmark specifications (`benchmark/`)
- [x] Evaluation & analysis scripts (`tools/`)
- [ ] Experimental runs (`$n=100$`) and consolidated results (`results/`)
