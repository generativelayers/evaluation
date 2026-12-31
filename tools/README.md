# Measuring the two games

| File | What it does |
|---|---|
| `run.py` | Plays the games with all versions and saves each run |
| `record.py` | Stands between the agents and the LLM, and saves every question and answer. The agents are not changed |
| `results.py` | Makes the tables from the saved runs |
| `cost.py`, `GlCost.java` | GL's own time and memory, with the saved questions and answers. The LLM is not asked again |
| `GlRecords.java` | Starts the two GL versions and saves what `gl.explain` says about every answer. The agents and GL are not changed |
| `TowerHarness.java` | Presses `New Block` three times and reads where the blocks are at the end |
| `results/` | The real runs, one line for each run |
| `test/` | Test runs with made-up answers. Never use these as results |

## Install

Needs Windows, Python 3.10, Maven and JDK 17. In this folder:

```powershell
python -m venv .venv
.venv\Scripts\pip install mitmproxy==11.0.2 psutil==7.2.2 requests
```

## Test, without a key and without cost

```powershell
.venv\Scripts\python run.py tower gpt-4o-mini --runs 1 --test
.venv\Scripts\python results.py --test
.venv\Scripts\python cost.py --test
```

## Real runs

```powershell
$env:OPENAI_API_KEY = "your-key"
.venv\Scripts\python run.py ttt gpt-4o-mini --runs 200
.venv\Scripts\python run.py tower gpt-4o-mini --runs 200
.venv\Scripts\python results.py
.venv\Scripts\python cost.py
```

`--runs 200` means 200 runs with each of the three versions. Finished runs are not repeated: after a stop, use the same command to continue.
For Gemini, the key goes in `GEMINI_API_KEY`.

## What is measured

- **Tic-Tac-Toe:** good and bad answers of the LLM, bad moves that were played, games won, drawn, lost and stopped. The test compares the games with a bad move played. An answer is good if its move is to an empty cell, also if the agent could not read its form
- **Towerworld:** good and bad plans, bad plans that were carried out, towers built, and whether the check made a bad plan good or a good plan bad. The test compares the towers built
- **Both:** LLM calls, tokens, time (also only the LLM), memory, 95% confidence intervals, and Fisher's exact test between the versions
- **Erroneous adoption:** a bad answer was used. **False rejection:** a good answer was not used
- **Different first moves / plans:** how many different first answers the LLM gave to the same first question
- **GL's records:** answers accepted, rejected and not decided, and answers without a full record (goal, model, and for a decision who made it and why)
- **GL's own time:** everything GL does for one answer, without the sending to the LLM: the first answer in a new program, and the later ones
- **GL's own memory:** what GL still keeps after one answer

A run is repeated only when the LLM service itself did not answer. This is counted under "Service errors".
Time and memory are comparable only when one command runs at a time.
