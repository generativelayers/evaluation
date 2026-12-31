# Tic-Tac-Toe with Generative Layers

- [`astra-langchain4j/`](astra-langchain4j): the original by Rem Collier, unchanged, from [tic-tac-toe](https://gitlab.com/astra-language/examples/llm-examples/tic-tac-toe), commit `4c4e606`.
- [`gl/`](gl): the same agent with Generative Layers (GL), `generative-layers-core` 0.2.7.

The GL version does the same as the original. Only the call to the LLM goes through GL. All differences are listed below. In the code, `-` is the original and `+` is the version with GL.

## Files

| File | In the GL version |
|---|---|
| `DefensiveOpenAIPlayer.astra` | Changed |
| `pom.xml` | Changed |
| `Main`, `AbstractPlayer`, `BasicPlayer`, `Shared` | Exact copies |
| `OpenAIPlayer`, `ReflectiveOpenAIPlayer`, `GeminiPlayer`, `DefensiveGeminiPlayer`, `ReflectiveGeminiPlayer`, `CoTPlayer`, `Dockerfile` | Not copied, because the game does not use them |

`gl/` is made from the folder `astra-langchain4j/2llms/`. Both versions play on the game server of the original, `astra-langchain4j/server/`.

## `DefensiveOpenAIPlayer.astra`

These are all the changed lines. Every other line is identical, including the prompts.

**1. Import of the original LLM agent**

```diff
- import astra.langchain4j.OpenAIAgent;
```

**2. The agent does not extend `OpenAIAgent`**

```diff
- agent DefensiveOpenAIPlayer extends OpenAIAgent, AbstractPlayer {
+ agent DefensiveOpenAIPlayer extends AbstractPlayer {
```

**3. New beliefs**

```diff
+         formula binding(string);
+         formula accepted(string);
```

**4. GL module**

```diff
+     module gl.astra.GL gl;
```

**5. Set up the LLM**

```diff
-         OpenAIAgent::!initialize("../api.key");
+         +binding(gl.bind("p2", "openai", "gpt-4o-mini", "temperature=1.0"));
```

**6. The rule needs the binding**

```diff
-     rule +?location(int row, int column) : token(string token) & board(JsonNode board) {
+     rule +?location(int row, int column) : token(string token) & board(JsonNode board) & binding(string bid) {
```

**7. Ask for a move**

```diff
-         model.chat(template, string reply);
-         // C.println("++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++");
-         // C.println(reply);
-
-         // C.println("++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++");
-         ResponseTemplate response = templater.createResponseTemplate("**Play ${player} at ${x}, ${y}**");
-         templater.addBinding(response, "player", token);
-         templater.inferBindings(response, reply);
-         row = M.intValue(templater.getBinding(response, "x"));
-         column = M.intValue(templater.getBinding(response, "y"));
+         !deliberated(gl.call(bid, "location", "llm.answer", "ANSWER",
+             templater.toString(template), "x,y", ""));
+         ?accepted(string cid);
+
+         row = M.intValue(gl.get(cid, "x"));
+         column = M.intValue(gl.get(cid, "y"));
```

**8. The rule needs the binding**

```diff
-     rule +?loosable(JsonNode board, string token) {
+     rule +?loosable(JsonNode board, string token) : binding(string bid) {
```

**9. Ask "Can I lose the game?"**

```diff
-         model.chat(template, string reply);
-
-         ResponseTemplate response = templater.createResponseTemplate("**Result ${answer}**");
-         templater.inferBindings(response, reply);
-         string answer = templater.getBinding(response, "answer");
+         !deliberated(gl.call(bid, "loosable", "llm.answer", "ANSWER",
+             templater.toString(template), "answer", ""));
+         ?accepted(string cid);
+
+         string answer = gl.get(cid, "answer");
```

**10. Accept or reject the answer (new rules)**

GL holds the answer as a candidate and checks only that the requested fields are there. The agent uses the answer only if it has accepted it.

```diff
+
+     // DECOMPOSITION: admissible > accept + trace
+     rule +!deliberated(string rid) : gl.decide(gl.candidate(rid)) == "ADMISSIBLE" {
+         !accepted_candidate(gl.candidate(rid));
+         !print_trace(rid);
+     }
+
+     // DECOMPOSITION: not admissible > reject + trace, so the answer is not used
+     rule +!deliberated(string rid) {
+         !rejected_candidate(gl.candidate(rid));
+         !print_trace(rid);
+         S.fail();
+     }
+
+     // ACHIEVEMENT: accept (actions only)
+     rule +!accepted_candidate(string cid) {
+         gl.accept(cid, "admissible output");
+         -+accepted(cid);
+     }
+
+     // ACHIEVEMENT: reject (actions only)
+     rule +!rejected_candidate(string cid) {
+         gl.reject(cid, "failed validation");
+     }
+
+     // ACHIEVEMENT: print trace
+     rule +!print_trace(string rid) {
+         C.println("[TRACE] " + gl.explain(rid));
+     }
```

## `pom.xml`

```diff
+         <dependency>
+             <groupId>com.generativelayers</groupId>
+             <artifactId>generative-layers-core</artifactId>
+             <version>0.2.7</version>
+         </dependency>
```

## Differences inside GL

**Prompt.** The original sends the prompt alone, as one message. GL sends this message before it:

````text
You are a structured data extraction tool for a BDI agent system. You MUST respond strictly in valid JSON format. Do NOT include any conversational introduction, explanation, or markdown formatting (do not wrap in ```json). Output ONLY the raw JSON string. Always keep the exact same keys as the JSON schema.

JSON schema: { "x": null, "y": null }
````

It also puts `Input: ` before the prompt and `JSON Response:` after it.

For the question "Can I lose the game?" the schema is `{ "answer": null }`.

**API key.** The original reads it from the file `../api.key`. GL reads it from the environment variable `OPENAI_API_KEY`.

**Temperature.** The original sends none, so the default of OpenAI applies. GL always sends one, so it is set to 1.0.

**Reading the answer.** The original finds the move in the text `**Play O at 1, 2**` and the answer in `**Result YES**`. GL reads them from the JSON fields `x`, `y` and `answer`. If `answer` holds the whole text `**Result NO**`, the agent does not see it as `NO`.

**Rejected answer.** A move without `x` or `y` is rejected and not played, and the game stops there. If the answer to "Can I lose the game?" is rejected, the agent goes on as if it was `NO`.

**Bad moves.** GL does not check whether a move is good. A bad move that has `x` and `y` is still played, as in the original.

**Printed text.** The GL version also prints a `[TRACE]` line for every answer.

**Retries.** The original uses the default of its library, at most 2 retries. GL tries again only when the service answers "too many requests" (HTTP 429), up to 4 times, after 15, 30, 45 and 60 seconds.

**Connection.** The original waits up to 15 seconds to connect, GL up to 30. Both wait up to 60 seconds for the answer.

## Licence

The files copied from the original are under the MIT licence of their author, see [`LICENSE`](astra-langchain4j/LICENSE).
