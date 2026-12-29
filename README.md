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

## What Is Run

Only what the originals do, repeated because the LLM can answer differently each time:

- **Tic-Tac-Toe**: whole games on the original game server. X is the original `BasicPlayer`, which takes the first empty cell, and O is the LLM player.
- **Towerworld**: the original task, which is to build the tower a, b, c from three blocks on the table.

Each version asks the LLM itself. There are no made-up boards, tasks or answers.

A move is counted as wrong if it is not an empty cell, misses an immediate win, or misses a necessary block. A plan is counted as wrong if one of its actions is impossible or if it does not build the tower.

## Tools

- `tools/compare.py`: runs both versions and prints one table: right and wrong answers, which were acted on or rejected, how the games ended, time (without waiting for the LLM) and peak memory. It passes the LLM calls on to Groq and stores the answers in `results/`. Needs Python with `requests` and `psutil`, and JDK 17.
- `tools/validators.py`: the rules that decide whether a move or a plan is wrong. They do not use an LLM.
- `tools/TowerHarness.java`: clicks the `New Block` button of Towerworld three times, as a user would, and prints where the blocks are at the end.
- `tools/test_tools.py`: tests of the rules.

### Commands

```powershell
$env:GROQ_API_KEY = "..."
python tools/compare.py ttt --runs 10
python tools/compare.py tower --runs 10

# Test the rules
python -m unittest discover -s tools -p "test_*.py"
```

Finished runs are shown again from the stored answers, without calling the LLM.

## Status

The repeated runs have not been done yet, so there are no results to report. `results/` holds one trial run per version.

## Licence

[Apache License 2.0](LICENSE), except the two originals in `use-cases/*/astra-langchain4j/`, which are under the MIT licence of their author (see the `LICENSE` file in each folder). The files copied from them into the `gl/` folders are under the same MIT licence.
