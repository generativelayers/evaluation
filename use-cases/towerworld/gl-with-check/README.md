# Towerworld with Generative Layers and a check

For the installation and everything general, see [`gl`](../gl). To run this version, follow the same steps, but write `cd gl-with-check` instead of `cd gl`.

This version is the same as `gl`, and it also has a check: the agent checks the plan of the LLM against its own beliefs about the blocks before it moves any block. It follows the plan step by step in its beliefs.

- **The plan is good:** every step can be done and the tower is built. The agent accepts the plan and moves the blocks.
- **The plan is bad:** the agent rejects the plan, tells the LLM what was wrong and asks again. It has at most 3 tries. After that, no block is moved.

The first question is the same as in the original. Only the second and the third also have the rejected plans and the reasons.

## Acceptance patterns

This version uses these [acceptance patterns](https://github.com/generativelayers/examples/tree/main/astra/acceptance-patterns) of Generative Layers:

| Pattern | Used | Where in the code |
|---|---|---|
| [1. Simple validation](https://github.com/generativelayers/examples/tree/main/astra/acceptance-patterns/pattern-1-simple-validation) | Yes | `gl.decide(...) == "ADMISSIBLE"` in `!inspected`: is there a plan? If not, `gl.reject` |
| [6. Belief consistency](https://github.com/generativelayers/examples/tree/main/astra/acceptance-patterns/pattern-6-belief-consistency) | Yes, the main one | `!followed`: the agent follows the plan in its beliefs |
| [8. Iterative refinement](https://github.com/generativelayers/examples/tree/main/astra/acceptance-patterns/pattern-8-iterative-refinement) | Yes | `!planned(prompt + ...)` in `!decided`: the agent tells the LLM what was wrong and asks again |

## Differences from `gl`

Only `Main.astra` is different from `gl`. Here, `-` is `gl` and `+` is `gl-with-check`.

**1. New beliefs**

```diff
+         formula plan(string);               // the plan that was accepted
+         formula at(string, string, string); // where a block would be, if the plan was followed
+         formula clear(string, string);      // a block can be put here
+         formula built(string, string, list); // the plan builds the tower
+         formula problem(string, string);    // what is wrong with the plan
```

**2. New inferences**

```diff
+     // The table is always clear. A block is clear if it is not held and nothing is on it
+     inference clear(string cid, TABLE) :- true;
+     inference clear(string cid, string A) :- at(cid, A, string B) & B ~= GRIPPER & ~at(cid, string C, A);
+
+     // The first block is on B, and each next block is on the one before it
+     inference built(string cid, string B, [string A]) :- at(cid, A, B);
+     inference built(string cid, string B, [string A|list T]) :- at(cid, A, B) & built(cid, A, T);
```

**3. Ask for the plan**

```diff
-         string cid = gl.candidate(gl.call(bid, "tower", "llm.answer", "ANSWER",
-             question.text(template), "actions", ""));
-         gl.accept(cid, "admissible output");
-
-         string X = strings.replaceAll(gl.get(cid, "actions"), "[a-zA-Z0-9]+", "\"$0\"");
+         // question.text turns the template into the text of the question
+         !planned(question.text(template), L, 3); // ask the LLM for a plan, up to 3 times
+         ?plan(string X);                         // read the accepted plan
```

**4. Check the plan**

```diff
+     // Ask the LLM and inspect its answer
+     rule +!planned(string prompt, list L, int tries) : binding(string bid) {
+         !inspected(prompt, L, tries, gl.call(bid, "tower", "llm.answer", "ANSWER", prompt, "actions", ""));
+     }
+
+     // The answer has actions: check the plan
+     // gl.get gives the plan without quotes: [{action: pickup, args: [b]}]
+     // strings.replaceAll puts them back:    [{"action": "pickup", "args": ["b"]}]
+     rule +!inspected(string prompt, list L, int tries, string rid) : gl.decide(gl.candidate(rid)) == "ADMISSIBLE" {
+         !checked(prompt, L, tries, gl.candidate(rid),
+             strings.replaceAll(gl.get(gl.candidate(rid), "actions"), "[a-zA-Z0-9]+", "\"$0\""));
+     }
+
+     // actions is missing
+     rule +!inspected(string prompt, list L, int tries, string rid) {
+         gl.reject(gl.candidate(rid), "output not admissible"); // reject the answer
+     }
+
+     // Check the plan, then decide
+     rule +!checked(string prompt, list L, int tries, string cid, string X) {
+         !followed(cid, converter.parse(X)); // converter.parse turns the text into a list of steps
+         !finished(cid, L);                  // is the tower built?
+         !decided(prompt, L, tries, cid, X); // accept or reject
+     }
+
+     // Follow the plan step by step in the beliefs, no block is moved
+     rule +!followed(string cid, JsonNode node) {
+         foreach (on(string A, string B)) { +at(cid, A, B); } // start from where the blocks are now
+
+         int i = 0;
+         while (i < converter.length(node, "/")) {            // converter.length: how many steps
+             !step(cid, converter.getNode(node, "/["+i+"]")); // converter.getNode: step number i
+             i=i+1;
+         }
+     }
+
+     // There is already a problem: skip the rest
+     rule +!step(string cid, JsonNode node) : problem(cid, string reason) {}
+
+     // converter.compare: is the action of this step "pickup"?
+     // converter.valueAsString reads the block, args/[0] is the first one
+     // lc.lower makes it lowercase: "B" becomes "b"
+     rule +!step(string cid, JsonNode node) : converter.compare(node, "action", "pickup") {
+         !picked(cid, lc.lower(converter.valueAsString(node, "args/[0]")));
+     }
+
+     // The action is "putdown": args/[0] is the block, args/[1] is the place
+     rule +!step(string cid, JsonNode node) : converter.compare(node, "action", "putdown") {
+         !put(cid, lc.lower(converter.valueAsString(node, "args/[0]")), lc.lower(converter.valueAsString(node, "args/[1]")));
+     }
+
+     // Any other action
+     rule +!step(string cid, JsonNode node) {
+         +problem(cid, "a step is not pickup or putdown");
+     }
+
+     // The block is clear and the gripper is empty
+     rule +!picked(string cid, string A) : at(cid, A, string B) & clear(cid, A) & ~at(cid, string C, GRIPPER) {
+         -at(cid, A, B);       // the block is not there any more
+         +at(cid, A, GRIPPER); // it is in the gripper
+     }
+
+     // The block can't be picked up
+     rule +!picked(string cid, string A) {
+         +problem(cid, A + " can't be picked up, because it is not clear or the gripper is not empty");
+     }
+
+     // The block is held and the place is clear
+     rule +!put(string cid, string A, string B) : at(cid, A, GRIPPER) & clear(cid, B) {
+         -at(cid, A, GRIPPER); // the block is not in the gripper any more
+         +at(cid, A, B);       // it is on B
+     }
+
+     // The block can't be put there
+     rule +!put(string cid, string A, string B) {
+         +problem(cid, A + " can't be put on " + B + ", because " + A + " is not held or " + B + " is not clear");
+     }
+
+     // All steps can be done, but the tower is not built
+     rule +!finished(string cid, list L) : ~problem(cid, string reason) & ~built(cid, TABLE, L) {
+         +problem(cid, "the steps do not build the tower");
+     }
+
+     // The tower is built, or there is already a problem
+     rule +!finished(string cid, list L) {}
+
+     // The plan is good
+     rule +!decided(string prompt, list L, int tries, string cid, string X) : ~problem(cid, string reason) {
+         gl.accept(cid, "the plan builds the tower"); // accept the plan
+         +plan(X);                                    // remember it
+     }
+
+     // The plan is bad and there are tries left
+     rule +!decided(string prompt, list L, int tries, string cid, string X) : problem(cid, string reason) & tries > 1 {
+         gl.reject(cid, reason); // reject the plan
+
+         // ask again: the same question, the rejected plan and the reason, one try less
+         !planned(prompt + " This plan was rejected: " + X + " Reason: " + reason + ". Correct the plan.", L, tries - 1);
+     }
+
+     // The plan is bad and it was the last try
+     rule +!decided(string prompt, list L, int tries, string cid, string X) : problem(cid, string reason) {
+         gl.reject(cid, reason); // reject the plan
+     }
```
