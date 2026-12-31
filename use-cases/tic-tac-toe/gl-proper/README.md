# Tic-Tac-Toe with Generative Layers and its own questions

For the installation and everything general, see [`gl`](../gl). To run this version, follow the same steps, but write `cd gl-proper` instead of `cd gl`.

This version is the same as `gl`, but its questions are written for Generative Layers (GL). `gl` asks exactly the questions of the original, which want the answer as `**Play O at <X>, <Y>**`. Here, the question names the fields of the answer, and GL returns these fields.

- **The cell is empty:** the agent accepts the answer and plays the move.
- **The cell is taken, or `x` or `y` is missing:** the agent rejects the answer and plays nothing. It does not ask the LLM again, so the game stops there.

## Acceptance patterns

This version uses these [acceptance patterns](https://github.com/generativelayers/examples/tree/main/astra/acceptance-patterns) of Generative Layers:

| Pattern | What it checks | Where in the code |
|---|---|---|
| [1. Simple validation](https://github.com/generativelayers/examples/tree/main/astra/acceptance-patterns/pattern-1-simple-validation) | Are `x` and `y` there? | `gl.decide(...) == "ADMISSIBLE"` in `!inspected` |
| [2. Content inspection](https://github.com/generativelayers/examples/tree/main/astra/acceptance-patterns/pattern-2-content-inspection) | Is the cell empty? | `location(x, y, "")` in `!empty_cell`: the beliefs of the agent about the board |

## Differences from `gl`

Only `DefensiveOpenAIPlayer.astra` is different from `gl`. Here, `-` is `gl` and `+` is `gl-proper`.

**1. The last line of the questions**

```diff
  Ask for a move, in both questions
-                 Answer in the form '**Play ${player} at <X>, <Y>**'
+                 Return x and y.

  Ask "Can I lose the game?"
-             Answer YES or NO only using the template '**Result <answer>**'
+             Return answer: YES or NO.
```

**2. The agent does not need the moves as text**

```diff
-         formula move(string, int, int);
-     // The moves that the agent knows
-     initial move("Play O at 0, 0", 0, 0), move("Play O at 0, 1", 0, 1), move("Play O at 0, 2", 0, 2);
-     initial move("Play O at 1, 0", 1, 0), move("Play O at 1, 1", 1, 1), move("Play O at 1, 2", 1, 2);
-     initial move("Play O at 2, 0", 2, 0), move("Play O at 2, 1", 2, 1), move("Play O at 2, 2", 2, 2);
-     module Strings strings;
```

**3. Ask for the fields `x` and `y`**

```diff
-         !inspected(gl.call(bid, "location", "llm.answer", "ANSWER", prompt, "answer", ""));
+         !inspected(gl.call(bid, "location", "llm.answer", "ANSWER", prompt, "x,y", ""));
```

**4. Are `x` and `y` there?**

```diff
-     // The answer is a move that the agent knows: check the cell
-     rule +!inspected(string rid) : gl.decide(gl.candidate(rid)) == "ADMISSIBLE"
-             & move(string text, int x, int y) & strings.contains(gl.get(gl.candidate(rid), "answer"), text) {
-         !empty_cell(gl.candidate(rid), x, y);
+     // x and y are there: check the cell
+     // M.intValue turns the text "1" into the number 1, because the board uses numbers
+     rule +!inspected(string rid) : gl.decide(gl.candidate(rid)) == "ADMISSIBLE" {
+         !empty_cell(gl.candidate(rid),
+             M.intValue(gl.get(gl.candidate(rid), "x")), M.intValue(gl.get(gl.candidate(rid), "y")));
      }

-     // There is no move in the answer: reject it
+     // x or y is missing: reject the answer
      rule +!inspected(string rid) {
-         gl.reject(gl.candidate(rid), "no move in the answer");
+         gl.reject(gl.candidate(rid), "x or y is missing");
          +rejected(gl.candidate(rid));
-         C.println("No move in the answer - REJECTED");
+         C.println("x or y is missing - REJECTED");
      }
```

The two rules that accept or reject the cell are the same in both versions.

**5. "Can I lose the game?"**

```diff
-         !answered(gl.call(bid, "loosable", "llm.answer", "ANSWER", templater.toString(template), "answer", ""));
-     }
-
-     // YES: accept the answer
-     rule +!answered(string rid) : strings.contains(gl.get(gl.candidate(rid), "answer"), "Result YES") {
-         gl.accept(gl.candidate(rid), "the answer is YES");
-         +accepted(gl.candidate(rid));
-         C.println("Losable? YES");
-     }
-
-     // NO: accept the answer, and fail as the original does
-     rule +!answered(string rid) : strings.contains(gl.get(gl.candidate(rid), "answer"), "Result NO") {
-         gl.accept(gl.candidate(rid), "the answer is NO");
-         +accepted(gl.candidate(rid));
-         C.println("Losable? NO");
-         S.fail();
-     }
-
-     // Not YES or NO: reject the answer
-     rule +!answered(string rid) {
-         gl.reject(gl.candidate(rid), "not YES or NO");
-         +rejected(gl.candidate(rid));
-         C.println("Not YES or NO - REJECTED");
-         S.fail();
+         string cid = gl.candidate(gl.call(bid, "loosable", "llm.answer", "ANSWER",
+             templater.toString(template), "answer", ""));
+         gl.accept(cid, "admissible output");
+
+         string answer = gl.get(cid, "answer");
+         C.println("Losable? " + answer);
+         if (answer == "NO") S.fail();
      }
```

If the field `answer` is missing, the agent goes on as if it was `NO`.
