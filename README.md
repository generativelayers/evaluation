# Generative Layers Evaluation

Comparative evaluation workspace for **Generative Layers (GL)** (`generative-layers-core` 0.2.7) against `astra-langchain4j` across two ASTRA applications: **Tic-Tac-Toe** and **Towerworld**.

## Repository Structure

```text
evaluation/
├── use-cases/
│   ├── tic-tac-toe/
│   │   ├── astra-langchain4j/    # The unmodified original, without GL
│   │   └── gl/                   # The same player with GL
│   └── towerworld/
│       ├── astra-langchain4j/    # The unmodified original, without GL
│       └── gl/                   # The same agent with GL
├── benchmark/                    # Shared benchmark task sets, initial states, and ground-truth/validity specs
├── tools/                        # Shared Python runner, validator, fault-injection, analysis, and reporting scripts
├── results/                      # Raw execution logs, metrics, and aggregated comparison tables
├── formal-verification/          # Formal semantics / lifecycle verification artifacts
└── README.md
```

## Baselines

- **Tic-Tac-Toe (`use-cases/tic-tac-toe/astra-langchain4j/`)**: Imported unmodified from `https://gitlab.com/astra-language/examples/llm-examples/tic-tac-toe` (`main` branch). Contains the Spring Boot board server (`server/`), basic agents (`agents/`), single-LLM example (`llm-agents/`), and multi-strategy LLM players (`2llms/`), defaulting to `DefensiveOpenAIPlayer` on `gpt-4o-mini` (reading `use-cases/tic-tac-toe/astra-langchain4j/api.key`).
- **Towerworld (`use-cases/towerworld/astra-langchain4j/`)**: Imported unmodified from `https://gitlab.com/astra-language/examples/llm-examples/towerworld` (`main` branch). Uses ASTRA + EIS (`eishub:tower:1.4.0`) with `OpenAIAgent` (`gpt-4o-mini` at `temperature(0.0)`, reading `use-cases/towerworld/astra-langchain4j/api.key`), `BelRAG`, and `CompositeTemplate` action-sequence generation.

## GL Versions

Each `gl/` folder is the original with GL added. It asks the LLM the same questions in the same words, with the same model and temperature. The only change to the questions is the last line about the answer format, because GL asks for named fields.

- **Tic-Tac-Toe (`use-cases/tic-tac-toe/gl/`)**: `GLPlayer` is `DefensiveOpenAIPlayer` with GL. The generated move is held as a candidate and must be an empty cell. A second agent, `Reviewer`, checks with plain rules (no LLM) whether the move misses a necessary block. `GLPlayer` records the review with `gl.judge` and plays the move only if it accepts it. `AbstractPlayer`, `BasicPlayer` and `Shared` are exact copies of the original files.
- **Towerworld (`use-cases/towerworld/gl/`)**: the generated plan is held as a candidate. `PlanCheck` simulates it from the agent's beliefs, and the agent executes the plan only if every action is possible and it builds the tower.

## Measurement Tools & Benchmarks

- **Benchmarks (`benchmark/`)**:
  - [benchmark/tic_tac_toe_tasks.json](benchmark/tic_tac_toe_tasks.json): 15 categorised board states (`opening`, `immediate_win`, `must_block`, `near_full`) plus full-game specification (`BasicPlayer` `X` vs. candidate `O`).
  - [benchmark/towerworld_tasks.json](benchmark/towerworld_tasks.json): 12 blocks-world tasks (`3-block-flat`, `3-block-unstack`, `3-block-holding`, `4-block`).
- **Tools (`tools/`)**:
  - `tools/proxy.py`: OpenAI-compatible `aiohttp` pass-through logger, replay server, and optional fault injector (`http_429`, `http_500`, `malformed_json`, `raw_no_fence`, `occupied_cell`, `out_of_bounds`, `illegal_tower_action`, `timeout`, plus `--wrap-json-fence`). Used for GL runs and replay/fault tests.
  - `tools/validators.py`: Independent domain rule checkers for Tic-Tac-Toe moves/tactics and Towerworld blocks-world preconditions/goals.
  - `tools/TowerHarness.java`: External Swing/EIS launcher for Towerworld that clicks `New Block` headlessly, detects intention completion/failure, and prints `[EVAL_FINAL_STATE]`.
  - `tools/measure.py`: `run-ttt` and `run-tower` runners (supports both `--no-proxy` stdout scoring for unmodified `astra-langchain4j` baselines and proxy-backed GL runs), wall-clock & `psutil` peak RSS profiler, JSONL logger, and Markdown/LaTeX table aggregator.
  - `tools/compare.py`: Runs the original and the GL version side by side on the same tasks. Each version asks the LLM itself. Prints one table: which answers were played and which were rejected. `tools/redirect/` only sends the original's LLM calls to this script; the original's own files are not changed.
  - `tools/test_tools.py`: Unit tests (`python -m unittest discover -s tools -p "test_*.py" -v`).

### Quick Commands

```powershell
# Verify measurement tools
python -m unittest discover -s tools -p "test_*.py" -v

# Run each original and its GL version side by side on the same tasks. Each asks the LLM itself.
# The answers are stored in results/, so a finished comparison can be shown again without the LLM.
python tools/compare.py ttt --runs 5
python tools/compare.py tower --runs 5
```

## Status

- [x] Directory structure (`use-cases/`, `benchmark/`, `tools/`, `results/`, `formal-verification/`)
- [x] Unmodified `astra-langchain4j` originals and one GL version of each (`gpt-4o-mini`)
- [x] Shared benchmark specifications (`benchmark/`)
- [x] Evaluation & analysis scripts (`tools/`)
- [ ] Experimental runs (`$n=100$`) and consolidated results (`results/`)
