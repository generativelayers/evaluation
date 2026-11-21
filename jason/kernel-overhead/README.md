# Evaluation: kernel overhead - Jason

## Question
How much time and heap memory does a governed GL lifecycle cost a Jason agent, compared with
adopting an answer directly as a belief, excluding the time of the LLM itself?

## Design
One Jason agent (`src/main/asl/main.asl`, MAS `kernel_overhead.mas2j`) bound to GL 0.2.2's
built-in offline provider `fake` (`gl.bind("overhead", "fake", "", "", Bid)`), which returns a
fixed reply (`label=test`, `confidence=1.0`) at once, with no network access. Only GL's and the
agent's own work is measured. The prompt is the real prompt of GSM8K test problem 1 from the
acceptance-pattern evaluations (about 380 characters).

Per lifecycle the agent does, through its plans:

| Condition | Operations |
|---|---|
| Direct adoption | `+adopted(Tag, I, "test")` |
| Governed | `gl.call` > `gl.candidate` > `gl.get` > `gl.judge` (APPROVE, 0.9) > `gl.decide` > `gl.accept` > `+adopted_gl(Tag, I, Label)` |

- **Time:** after a warm-up of 10,000 lifecycles of each kind, 5 rounds; in each round the agent
  times 10,000 direct adoptions and then 10,000 governed lifecycles with `.nano_time`, and prints
  `round(R, lifecycles(K), direct_us_per_lifecycle(...), governed_us_per_lifecycle(...))`.
  The time includes the agent's own plan execution (each lifecycle is a recursive subgoal, like a
  loop over problems in the other evaluations).
- **Memory:** the agent prints `phase(memory_start, ...)`, adopts 20,000 answers directly, prints
  `phase(memory_direct, ...)`, runs 20,000 governed lifecycles, prints
  `phase(memory_governed, ...)`, and waits 15 s after each mark. `run.sh` reads the used heap after
  a full garbage collection at each mark (`jcmd <pid> GC.run`, twice, then `GC.heap_info`) and
  divides the growth by 20,000. GL 0.2.2 keeps every record (prompt and output blobs, result,
  candidate, trace, assessment, decision) in memory and never deletes them.
- JVM: `-Xms2g -Xmx2g` (fixed heap size).

## How to reproduce
From the repository root, install GL 0.2.2 once (see the root README), then, in Bash (Git Bash on
Windows):
```
cd jason/kernel-overhead
bash run.sh
```
It takes about 2 minutes and writes `results/run.log` (everything the agent printed) and
`results/memory.txt`. No API key and no network access are needed. Absolute numbers depend on the
machine; the run used here is described in `results/environment.txt`. Integrity:
`sha256sum -c SHA256SUMS`.

The agent also runs without `run.sh` (`mvn -q clean compile exec:java`); it then prints the time
rounds and the phase marks, but no memory is measured.

## Results
Run of 21 November 2026, 02:40 UTC (`results/run.log`, `results/memory.txt`; machine in
`results/environment.txt`).

Time per lifecycle (microseconds), 10,000 lifecycles of each kind per round:

| Round | Direct adoption | Governed (GL) |
|---|---|---|
| 1 | 2.41 | 34.23 |
| 2 | 2.60 | 31.07 |
| 3 | 2.41 | 39.92 |
| 4 | 2.66 | 41.06 |
| 5 | 4.46 | 50.00 |
| **Median** | **2.60** | **39.92** |

Heap per lifecycle (used heap after full garbage collection, 20,000 lifecycles of each kind):

| | Bytes per lifecycle |
|---|---|
| Direct adoption | 397 |
| Governed (GL) | 3,384 |
| **GL extra** | **2,987** (about 3 KB) |

Interpretation:
- A governed lifecycle (call, candidate, get, judge, decide, accept, belief) costs the agent about
  **40 µs** against about 3 µs for adopting the answer directly: about **37 µs more**. The median
  governed LLM call in the acceptance-pattern evaluations took about 700 ms on Groq, so GL's own
  work is about **0.005%** of a lifecycle with a real model.
- GL 0.2.2 keeps about **3 KB** per lifecycle in memory (all records are kept, none deleted):
  about 3 MB per 1,000 lifecycles, 300 MB per 100,000, with these short prompts and replies.
- The governed time rose over the rounds (31 to 50 µs, after 10,000 warm-up and up to 50,000
  timed lifecycles stored); round 5 was also slower for direct adoption, so part of it is noise
  on the machine. The cause was not investigated; with records never deleted, long-running
  agents should expect both time and memory per lifecycle to grow.

## Limits
Single machine and JVM; the offline reply is short (longer prompts and replies make GL's stored
records larger); heap measured after garbage collection, which is approximate; network and
model time excluded by design.
