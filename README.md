# Generative Layers Evaluation

Comparative evaluation workspace for **Generative Layers (GL)** (`generative-layers-core` 0.2.7) against `astra-langchain4j` across two ASTRA applications: **Tic-Tac-Toe** and **Towerworld**.

## Repository Structure

```text
evaluation/
├── use-cases/
│   ├── tic-tac-toe/
│   │   ├── astra-langchain4j/    # The original with Groq support, without GL
│   │   └── gl/                   # The same player with GL
│   └── towerworld/
│       ├── astra-langchain4j/    # The original with Groq support, without GL
│       └── gl/                   # The same agent with GL
├── benchmark/                    # Shared benchmark task sets, initial states, and ground-truth/validity specs
├── tools/                        # The comparison script and the rules that judge the answers
├── results/                      # The LLM answers of each run
├── LICENSE
└── README.md
```

## Baselines

- **Tic-Tac-Toe (`use-cases/tic-tac-toe/astra-langchain4j/`)**: Imported from `https://gitlab.com/astra-language/examples/llm-examples/tic-tac-toe` (`main` branch). Contains the Spring Boot board server (`server/`), basic agents (`agents/`), single-LLM example (`llm-agents/`), and multi-strategy LLM players (`2llms/`), defaulting to `DefensiveOpenAIPlayer`. Small changes were made to this copy: see [Changes to the original](use-cases/tic-tac-toe/astra-langchain4j/README.md#changes-to-the-original).
- **Towerworld (`use-cases/towerworld/astra-langchain4j/`)**: Imported from `https://gitlab.com/astra-language/examples/llm-examples/towerworld` (`main` branch). Uses ASTRA + EIS (`eishub:tower:1.4.0`) with `BelRAG`, and `CompositeTemplate` action-sequence generation. Small changes were made to this copy: see [Changes to the original](use-cases/towerworld/astra-langchain4j/README.md#changes-to-the-original).

## GL Versions

Each `gl/` folder is the original with GL added. It asks the LLM the same questions in the same words, with the same model and temperature. The only change to the questions is the last line about the answer format, because GL asks for named fields.

- **Tic-Tac-Toe (`use-cases/tic-tac-toe/gl/`)**: `GLPlayer` is `DefensiveOpenAIPlayer` with GL. The generated move is held as a candidate and must be an empty cell. A second agent, `Reviewer`, checks with plain rules (no LLM) whether the move misses a necessary block. `GLPlayer` records the review with `gl.judge` and plays the move only if it accepts it. `AbstractPlayer`, `BasicPlayer` and `Shared` are exact copies of the original files.
- **Towerworld (`use-cases/towerworld/gl/`)**: the generated plan is held as a candidate. `PlanCheck` simulates it from the agent's beliefs, and the agent executes the plan only if every action is possible and it builds the tower.

## Measurement Tools & Benchmarks

- **Benchmarks (`benchmark/`)**:
  - [benchmark/tic_tac_toe_tasks.json](benchmark/tic_tac_toe_tasks.json): 15 categorised board states (`opening`, `immediate_win`, `must_block`, `near_full`) plus full-game specification (`BasicPlayer` `X` vs. candidate `O`).
  - [benchmark/towerworld_tasks.json](benchmark/towerworld_tasks.json): 12 blocks-world tasks (`3-block-flat`, `3-block-unstack`, `3-block-holding`, `4-block`).
- **Tools (`tools/`)**:
  - `tools/validators.py`: Independent domain rule checkers for Tic-Tac-Toe moves/tactics and Towerworld blocks-world preconditions/goals.
  - `tools/TowerHarness.java`: External Swing/EIS launcher for Towerworld that clicks `New Block` headlessly, detects intention completion/failure, and prints `[EVAL_FINAL_STATE]`.
  - `tools/compare.py`: Runs the original and the GL version side by side on the same tasks. Each version asks the LLM itself. Prints one table: which answers were played and which were rejected, and a second one with the time (without the LLM) and peak memory of each version. Needs Python with `requests` and `psutil`. The key is read from `GROQ_API_KEY`.
  - `tools/test_tools.py`: Unit tests (`python -m unittest discover -s tools -p "test_*.py" -v`).

### Quick Commands

```powershell
# Test the rules
python -m unittest discover -s tools -p "test_*.py" -v

# Run each original and its GL version side by side on the same tasks. Each asks the LLM itself.
# The answers are stored in results/, so a finished comparison can be shown again without the LLM.
python tools/compare.py ttt --runs 5
python tools/compare.py tower --runs 5
```

## First Results

**These are not final results.** Each task was run only once, on 29 December 2026, with `openai/gpt-oss-120b` on Groq. Each version asked the LLM itself, so the two versions did not get the same answers.

| Game | Version | Good answers | Wrong answers | Wrong answers acted on |
|---|---|---:|---:|---:|
| Tic-Tac-Toe (15 boards) | original | 14 | 1 | 1 |
| Tic-Tac-Toe (15 boards) | with GL | 14 | 1 | 0 |
| Towerworld (1 task) | original | 0 | 1 | 1 |
| Towerworld (1 task) | with GL | 1 | 0 | 0 |

The wrong answers were a missed win (original) and a missed block (with GL) in Tic-Tac-Toe, and an impossible plan (original) in Towerworld. The reviewer of the GL version checks for missed blocks, but not for missed wins.

To show the tables again from the stored answers, without an API key, run the two commands above without `--runs`.

## Status

- [x] Directory structure (`use-cases/`, `benchmark/`, `tools/`, `results/`)
- [x] `astra-langchain4j` originals with Groq support, and one GL version of each
- [x] Shared benchmark specifications (`benchmark/`)
- [x] Evaluation & analysis scripts (`tools/`)
- [x] First run, one per task (`results/`)
- [ ] Repeated runs and more tasks

## Licence

[Apache License 2.0](LICENSE), except the two originals in `use-cases/*/astra-langchain4j/`, which are under the MIT licence of their author (see the `LICENSE` file in each folder). The files copied from them into the `gl/` folders are under the same MIT licence.
