# Measuring the two games

| File | What it does |
|---|---|
| `run.py` | Plays the games with all versions and saves each run |
| `record.py` | Stands between the agents and the LLM, and saves every question and answer. The agents are not changed |
| `results.py` | Makes the tables from the saved runs |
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
```

## Real runs

```powershell
$env:OPENAI_API_KEY = "your-key"
.venv\Scripts\python run.py ttt gpt-4o-mini --runs 200
.venv\Scripts\python run.py tower gpt-4o-mini --runs 200
.venv\Scripts\python results.py
```

`--runs 200` means 200 runs with each of the three versions. Finished runs are not repeated: after a stop, use the same command to continue.
For Gemini, the key goes in `GEMINI_API_KEY`.

## What is measured

- **Tic-Tac-Toe:** how the games ended: won by the LLM (O), lost, drawn, stopped, or rejected (the agent refused the move). Each game is counted once. Also the moves the LLM was asked for, the wrong moves it gave, the wrong moves the agent played, and the good moves rejected by mistake. The test compares the games with a wrong move played. A move is wrong if its cell is taken or not on the board, or if there is no move in the answer. It is good if its cell is empty, also if the agent could not read its form
- **Towerworld:** good and bad plans, bad plans that were carried out, towers built, and whether the check made a bad plan good or a good plan bad. The test compares the towers built
- **Both:** LLM calls, tokens, time (also only the LLM), memory, 95% confidence intervals, and Fisher's exact test between every two versions
- **Erroneous adoption:** a bad answer was used. **False rejection:** a good answer was not used
- **Different first plans:** how many different first answers the LLM gave to the same first question
- **Time of each call:** how long the LLM took for each answer, and how long the agent took from the answer until it printed what it did with it (YES or NO, its move, its first action or `REJECTED`). Noted when it happens, during the game.

Everything is measured for each run on its own, in the same way for all versions. The table shows the counts of all runs, and for tokens, time and memory the average of the runs. More runs can be added later: `--runs 100` today and `--runs 200` tomorrow plays 100 more.

A run is repeated only when the LLM service itself did not answer. This is counted under "Service errors".
Time and memory are comparable only when one command runs at a time.
