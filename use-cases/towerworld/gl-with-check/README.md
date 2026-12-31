# Towerworld with Generative Layers and a check

For the installation and everything general, see [`gl`](../gl). To run this version, follow the same steps, but write `cd gl-with-check` instead of `cd gl`.

This version is the same as `gl`, and it also has a check: the LLM checks its own plan and improves it before the agent moves any block. The agent calls the LLM three times:

| | What the LLM gets | What it gives |
|---|---|---|
| **1. Draft** | The prompt of the original | A plan |
| **2. Check** | "Does this plan build the tower?", the plan and the prompt of the original | A review |
| **3. Revise** | The prompt of the original, the plan and the review | The final plan |

Only the final plan is carried out. The LLM can be wrong in its review, so the final plan can still be bad.

The temperature is the same as in `gl`. At temperature 0.0 the answer can still change, because the three questions are different.

## Acceptance patterns

This version uses these [acceptance patterns](https://github.com/generativelayers/examples/tree/main/astra/acceptance-patterns) of Generative Layers:

| Pattern | Used | Where in the code |
|---|---|---|
| [1. Simple validation](https://github.com/generativelayers/examples/tree/main/astra/acceptance-patterns/pattern-1-simple-validation) | Yes | `gl.accept` in `!accepted_final`: it fails if the final plan has no `actions` |
| [8. Iterative refinement](https://github.com/generativelayers/examples/tree/main/astra/acceptance-patterns/pattern-8-iterative-refinement) | Yes, the main one | `!drafted`, `!checked`, `!revised` and `!accepted_final` |

## Differences from `gl`

Only `Main.astra` is different from `gl`. Here, `-` is `gl` and `+` is `gl-with-check`.

**1. New belief**

```diff
+         formula refined(string); // the plan that was accepted
```

**2. The rule does not need the binding**

```diff
-     rule +!tower(list L) : template(CompositeTemplate template) & binding(string bid) {
+     rule +!tower(list L) : template(CompositeTemplate template) {
```

The new rules read it.

**3. Draft, check and revise the plan**

```diff
-         string cid = gl.candidate(gl.call(bid, "tower", "llm.answer", "ANSWER",
-             question.text(template), "actions", ""));
-         gl.accept(cid, "admissible output");
+         !drafted(question.text(template)); // goal: draft a plan, check it and revise it
+         ?refined(string cid);              // read the accepted plan from the beliefs
```

**4. New rules**

```diff
+     // Draft: the LLM gives a plan
+     rule +!drafted(string prompt) : binding(string bid) {
+         !checked(prompt, gl.call(bid, "tower", "llm.answer", "ANSWER", prompt, "actions", ""));
+     }
+
+     // Check: the LLM says if the plan builds the tower
+     // gl.get reads the actions of the first plan
+     rule +!checked(string prompt, string draftRid) : binding(string bid) {
+         !revised(prompt, draftRid, gl.call(bid, "check", "llm.answer", "ANSWER",
+             "Does this plan build the tower? " + gl.get(gl.candidate(draftRid), "actions"), "review", prompt));
+     }
+
+     // Revise: the LLM gives the plan again, knowing the first plan and the review
+     rule +!revised(string prompt, string draftRid, string checkRid) : binding(string bid) {
+         !accepted_final(gl.call(bid, "tower", "llm.answer", "ANSWER", prompt, "actions",
+             "Plan: " + gl.get(gl.candidate(draftRid), "actions") + " Review: " + gl.get(gl.candidate(checkRid), "review")));
+     }
+
+     // Accept the revised plan
+     rule +!accepted_final(string finalRid) {
+         gl.accept(gl.candidate(finalRid), "final refined plan"); // fails if the actions are missing, and no block is moved
+         +refined(gl.candidate(finalRid));                        // remember the plan
+     }
```
