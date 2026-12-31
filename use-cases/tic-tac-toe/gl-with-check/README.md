# Tic-Tac-Toe with Generative Layers and a check

For the installation and everything general, see [`gl`](../gl). To run this version, follow the same steps, but write `cd gl-with-check` instead of `cd gl`.

This version is the same as `gl`, and it also has a check: the agent checks each move of the LLM against its own beliefs about the board before it plays it. These beliefs come from the board that it reads from the game server at the start of its turn, as in the original.

- **The cell is empty:** the agent accepts the answer and plays the move.
- **The cell is taken:** the agent rejects the answer and asks the LLM again. It has at most 3 tries for each move. After that, nothing is played and the game stops.

Only `DefensiveOpenAIPlayer.astra` is different from `gl`. Here, `-` is `gl` and `+` is `gl-with-check`.

**1. New belief**

```diff
+         formula selected(int, int); // the cell that was accepted
```

**2. Check the move**

```diff
-         string cid = gl.candidate(gl.call(bid, "location", "llm.answer", "ANSWER",
-             templater.toString(template), "x,y", ""));
-         gl.accept(cid, "admissible output");
-
-         row = M.intValue(gl.get(cid, "x"));
-         column = M.intValue(gl.get(cid, "y"));
+         !selected(templater.toString(template), 3); // ask the LLM for an empty cell, up to 3 times
+         ?selected(row, column);                     // read the accepted cell
+         -selected(row, column);                     // forget it, for the next turn
+     }
+
+     // Ask the LLM and inspect its answer
+     rule +!selected(string prompt, int tries) : binding(string bid) {
+         !inspected(prompt, tries, gl.call(bid, "location", "llm.answer", "ANSWER", prompt, "x,y", ""));
+     }
+
+     // The answer has x and y: check the cell
+     // M.intValue turns the text "1" into the number 1, because the board uses numbers
+     rule +!inspected(string prompt, int tries, string rid) : gl.decide(gl.candidate(rid)) == "ADMISSIBLE" {
+         !empty_cell(prompt, tries, gl.candidate(rid),
+             M.intValue(gl.get(gl.candidate(rid), "x")), M.intValue(gl.get(gl.candidate(rid), "y")));
+     }
+
+     // x or y is missing
+     rule +!inspected(string prompt, int tries, string rid) {
+         gl.reject(gl.candidate(rid), "output not admissible"); // reject the answer
+     }
+
+     // The cell is empty
+     rule +!empty_cell(string prompt, int tries, string cid, int x, int y) : location(x, y, "") {
+         gl.accept(cid, "the cell is empty"); // accept the answer
+         +selected(x, y);                     // remember the cell
+     }
+
+     // The cell is taken and there are tries left
+     rule +!empty_cell(string prompt, int tries, string cid, int x, int y) : ~location(x, y, "") & tries > 1 {
+         gl.reject(cid, "the cell is taken"); // reject the answer
+         !selected(prompt, tries - 1);        // ask the LLM again, one try less
+     }
+
+     // The cell is taken and it was the last try
+     rule +!empty_cell(string prompt, int tries, string cid, int x, int y) : ~location(x, y, "") {
+         gl.reject(cid, "the cell is taken"); // reject the answer
```
