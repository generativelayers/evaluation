# Evaluation: Pattern 1 (Simple Validation) against direct adoption - Jason

## Question
When a Jason agent adopts LLM answers as beliefs, how many **wrong beliefs** does it adopt
(a) when it adopts every answer directly, and (b) when it uses acceptance Pattern 1 (Simple
Validation) built from GL operations, and what does Pattern 1 cost in unanswered problems?

## Design
One Jason MAS (`pattern_1_simple_validation_evaluation.mas2j`) with two agents that run one after
the other on the same 100 problems:

| Agent | File | What it does for each problem |
|---|---|---|
| `direct_adoption` (baseline) | `src/main/asl/direct_adoption.asl` | one governed call; adopts the returned `answer` field as the belief `answer(P, A)` as it is, without consulting GL's validation, admissibility or acceptance decision |
| `simple_validation` | `src/main/asl/simple_validation.asl` | one governed call; if `gl.decide` finds the candidate ADMISSIBLE (it passed GL's structural validation) it is accepted with `gl.accept` and its answer adopted as `answer(P, A)`; otherwise it is rejected with `gl.reject` and no belief is adopted; the content is not checked |

`direct_adoption` starts on its own; when it has finished it sends `achieve start` to
`simple_validation`, which ends the MAS when done. Both agents include
`src/main/asl/evaluation.asl` (settings, scoring rules and the plan that makes and records a
call) and `src/main/asl/gsm8k_first100.asl` (the problems). The agent code follows the style of
the GL Jason examples (the `simple_validation` agent mirrors the Pattern 1 example): plans selected
by context, GL operations in plan contexts, domain-model rules, recovery plans; no if/else.

The baseline uses GL only to make the call, so that both agents send identical requests with
identical settings; it ignores everything GL reports about the reply.

Each agent makes its own calls, so the two agents receive different samples from the model
(temperature 0.7). The comparison is between the two strategies, each on its own replies.

## Data
- GSM8K test set (Cobbe et al., 2021), MIT licence (`data/GSM8K-LICENSE`).
- The first 100 problems in file order, no selection: `data/gsm8k-test-first100.jsonl`;
  source URL, download date and the sha256 of the full test file in `data/SOURCE.txt`.
- Converted to Jason beliefs `problem(N, "question")` and `gold(N, number)` by
  `data/gsm8k_to_asl.py`, giving `src/main/asl/gsm8k_first100.asl`. The question text is
  unchanged; the gold answer is the number after `####` in the reference solution.

## Model, prompt and settings (`src/main/asl/evaluation.asl`)
- Provider and model: Groq, `openai/gpt-oss-120b` (the model of the GL examples), through GL
  0.2.2's own Chat Completions provider
  (`gl.bind(..., "groq", "openai/gpt-oss-120b", "temperature=0.7", Bid)`); `max_tokens` 1024
  (GL default). The free tier allows 200,000 tokens per day per model, about 540 calls of this
  evaluation.
- Prompt (`gl.call` input), built with `.concat` from the belief `instruction(...)` and the question:
  ```
  Solve the following grade-school maths problem. Give only the final numerical answer in the field "answer".

  Problem: <GSM8K question>
  ```
  GL 0.2.2 sends it as `Input: <prompt>\nJSON Response:` after its own system message asking for
  JSON with the schema `{ "answer": null }`. Required field: `answer`.
- A pause of 5 s after each call (`pause_ms(5000)`) keeps the run within the free tier's
  8,000 tokens per minute. GL itself retries rate-limited calls (HTTP 429) up to four times.
- Repair: if a call still fails for a transient reason (HTTP 429 or 5xx, connection error or
  timeout: rule `transient_failure`), the agent waits 2 minutes and asks again, up to 10 attempts
  (`retry_wait_ms`, `max_attempts`); the reply of the last attempt counts. Every attempt is
  printed. Other provider failures (for example HTTP 400 when Groq cannot parse the model's
  output as JSON) are not repeated: they are the model's reply failing, and count as a provider
  failure without a candidate.

## Scoring (rules in `evaluation.asl`)
- An adopted answer is **correct** if it is a plain number (`^-?[0-9]+([.][0-9]+)?$`, after
  removing thousands separators) equal in value to the gold answer (so "26.0" equals 26).
  Anything else adopted (for example `ERROR:missing_field`, the text GL returns for a reply
  without the field) is a **wrong** belief.
- Reported per agent: beliefs adopted, correct, wrong, problems with no belief, LLM calls; replies
  that failed at the provider, were structurally invalid (GL validation failed), were valid, and
  were valid but wrong; attempts, and attempts repeated after a transient failure; median,
  minimum and maximum latency of the governed call that gave the reply (the upper median for an
  even number of calls).

## How to reproduce
From the repository root, install GL 0.2.2 once (see the root README), then:
```
cd jason/acceptance-patterns/pattern-1-simple-validation
export GROQ_API_KEY=...            # PowerShell: $env:GROQ_API_KEY = "..."
mvn -q clean compile exec:java > results/run.log 2>&1
```
This makes 200 LLM calls (100 + 100) and takes about 20 minutes. Every line the agents print is
in `results/run.log`:
- `call(Agent, Problem, Sample, Attempt, Outcome, Validation, Answer, LatencyMs)`: one per LLM
  call, as the agent observes it through `gl.result`, `gl.check` and `gl.get`;
- `belief(Agent, Problem, Gold, Answer)` / `no_belief(Agent, Problem, Gold)`: what was adopted;
- `summary(...)`, `replies(...)`, `latency_ms(...)`: the totals.

Provider error messages in the log contain the Groq organisation id of the account used; it was
replaced by `org_REDACTED` after the run (`sed -i 's/org_[a-z0-9]*/org_REDACTED/g' results/run.log`).
Nothing else in the log was changed.

A rerun gives counts of the same order, not identical ones: the model is sampled at temperature
0.7, the Groq API takes no seed, and the hosted model may change. To check the code without API
calls, set `model("fake", "", "")` in `evaluation.asl`: GL's offline provider then returns
replies without an `answer` field, which exercises the invalid-reply paths.

Run used here: see `results/environment.txt`. Integrity: `sha256sum -c SHA256SUMS`.

## Results
Run of 21 November 2026, started 02:21 UTC (`results/run.log`, exit code 0). All 200 calls
succeeded at the first attempt; no reply was structurally invalid.

| | `direct_adoption` | `simple_validation` |
|---|---|---|
| Beliefs adopted | 100 | 100 |
| Correct | 98 | 97 |
| **Wrong** | **2** (problems 63, 94) | **3** (problems 13, 63, 94) |
| No belief | 0 | 0 |
| LLM calls | 100 | 100 |
| Replies: provider failed / invalid / valid | 0 / 0 / 100 | 0 / 0 / 100 |
| Valid replies with a wrong answer | 2 | 3 |
| Latency per call, median (min-max) | 697 ms (298-6,869) | 722 ms (350-4,755) |

The wrong beliefs:

| Problem | Gold | `direct_adoption` | `simple_validation` |
|---|---|---|---|
| 13 | 13 | 13 | 12 |
| 63 | 25000 | 75000 | 75000 |
| 94 | 36 | 36.36 | 36.36 |

Interpretation:
- In this run Pattern 1 made **no difference**: `gpt-oss-120b` returned a well-formed `answer`
  field in all 200 replies, so there was nothing for structural validation to reject, and every
  wrong answer was a well-formed wrong number, which Pattern 1 accepts by design. The difference
  of one wrong belief (problem 13) comes from separate samples (see Design).
- Pattern 1 protects against malformed replies (missing field, unparsable output, provider
  failure). The offline check with the `fake` provider (see How to reproduce) shows that
  behaviour: `direct_adoption` adopts `ERROR:missing_field` as a belief, `simple_validation`
  adopts nothing. With this model on these problems such replies did not occur.

A first run of this evaluation (started 00:13 UTC on the same account as the Pattern 7 run) hit
Groq's daily token limit from problem 35 on; the agent's repair plan asked again after each
refusal, and every refused call succeeded at the second attempt. That run was stopped at
problem 59 and the evaluation was run again from the start on a different Groq account, so that
the reported run is complete and uninterrupted. The stopped run is not included.

## Limits
- Pattern 1 checks structure only: a well-formed wrong number passes it by design.
- 100 problems, one run, separate samples for each agent: indicative counts, no significance
  claim.
- GL 0.2.2 does not expose the raw provider reply to agents, so the record holds what the agent
  observes (outcome, validation result, answer field), not the verbatim reply.
- Any reduction in wrong beliefs comes from the acceptance strategy, not from GL itself. GL's
  contribution is that the strategy is written as ordinary agent plans over the same lifecycle
  operations, with every decision recorded and admissibility and finality enforced by the kernel.
