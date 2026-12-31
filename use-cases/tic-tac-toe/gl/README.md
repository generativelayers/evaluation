# Tic-Tac-Toe with Generative Layers

- [`astra-langchain4j/`](../astra-langchain4j): the original by Rem Collier, from [tic-tac-toe](https://gitlab.com/astra-language/examples/llm-examples/tic-tac-toe), commit `4c4e606`. We added only the `//` lines for the other models and the empty files `api.key` and `gem.key`.
- [`gl/`](../gl): the same agent with Generative Layers (GL), `generative-layers-core` 0.2.7.

The call to the LLM goes through GL, and the agent checks each move before it plays it. All differences in the code are listed below. In the code, `-` is the original and `+` is the version with GL.

## Files

| File | In the GL version |
|---|---|
| `DefensiveOpenAIPlayer.astra` | Changed |
| `pom.xml` | Changed |
| `Main.astra` | One `//` line less |
| `AbstractPlayer`, `BasicPlayer`, `Shared` | Exact copies |

`gl/` is made from the folder `astra-langchain4j/2llms/`. Both versions play on the game server of the original, `astra-langchain4j/server/`.

## Acceptance patterns

This version uses these [acceptance patterns](https://github.com/generativelayers/examples/tree/main/astra/acceptance-patterns) of Generative Layers:

| Pattern | What it checks | Where in the code |
|---|---|---|
| [1. Simple validation](https://github.com/generativelayers/examples/tree/main/astra/acceptance-patterns/pattern-1-simple-validation) | Are `x` and `y` there? | `gl.decide(...) == "ADMISSIBLE"` in `!inspected` |
| [2. Content inspection](https://github.com/generativelayers/examples/tree/main/astra/acceptance-patterns/pattern-2-content-inspection) | Is the cell empty? | `location(x, y, "")` in `!empty_cell`: the beliefs of the agent about the board |

If both are true, the agent accepts the answer and plays the move. If not, it rejects the answer and plays nothing. It remembers its decision with the belief `accepted` or `rejected`. It does not ask the LLM again, so the game stops there.

## `DefensiveOpenAIPlayer.astra`

All lines not shown here are identical.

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
+         formula selected(int, int); // the move that was accepted
+         formula accepted(string);   // the answers that the agent accepted
+         formula rejected(string);   // the answers that the agent rejected
```

**4. GL module**

```diff
+     module gl.astra.GL gl;
```

**5. Set up the LLM**

```diff
  DefensiveOpenAIPlayer.astra
-         OpenAIAgent::!initialize("../api.key");
-         // model.loadApiKeyFromFile("../api.key"); model.initialize("gpt-5.4-mini");

  DefensiveGeminiPlayer.astra
-         GeminiAgent::!initialize("../gem.key");
-         // model.loadApiKeyFromFile("../gem.key"); model.initialize("gemini-2.5-flash-lite");
-         // model.loadApiKeyFromFile("../gem.key"); model.initialize("gemini-3.5-flash-lite");

  GL, one file for both
+         +binding(gl.bind("p2", "openai", "gpt-4o-mini", "temperature=1.0"));
+         // +binding(gl.bind("p2", "openai", "gpt-5.4-mini", "temperature=1.0"));
+         // +binding(gl.bind("p2", "gemini", "gemini-2.5-flash-lite", "temperature=1.0"));
+         // +binding(gl.bind("p2", "gemini", "gemini-3.5-flash-lite", "temperature=1.0"));
```

**Temperature.** The default of GL is 0.2 ([ProviderConfig.java#L40](https://github.com/generativelayers/framework/blob/538d3f9d246c35ee12ed9a8e8d67821b2f2e5fc9/core/src/main/java/gl/provider/ProviderConfig.java#L40)). The original sends none, so the default of OpenAI and Gemini applies, which is 1.0. So `gl.bind` sets 1.0 too.

The default model of the original is `gpt-4o-mini` ([OpenAI.java#L17](https://gitlab.com/astra-language/astra-core/-/blob/release-2.0.7/astra-langchain4j/src/main/java/astra/langchain4j/OpenAI.java#L17)).

**6. The form of the answer**

```diff
  Ask for a move, in both prompts
-                 Answer in the form '**Play ${player} at <X>, <Y>**'
+                 Return x and y.

  Ask "Can I lose the game?"
-             Answer YES or NO only using the template '**Result <answer>**'
+             Return answer: YES or NO.
```

The questions are the same. Only the last line is different, because GL asks for the answer in JSON, with the fields `x` and `y`, or `answer`.

**7. Ask for a move and check it**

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
+         !selected(templater.toString(template)); // ask the LLM for a move and check it
+         ?selected(row, column);                  // read the accepted move
+         -selected(row, column);                  // forget it, for the next turn
+     }
+
+     // Ask the LLM for a move
+     rule +!selected(string prompt) : binding(string bid) {
+         !inspected(gl.call(bid, "location", "llm.answer", "ANSWER", prompt, "x,y", ""));
+     }
+
+     // x and y are there: check the cell
+     // M.intValue turns the text "1" into the number 1, because the board uses numbers
+     rule +!inspected(string rid) : gl.decide(gl.candidate(rid)) == "ADMISSIBLE" {
+         !empty_cell(gl.candidate(rid),
+             M.intValue(gl.get(gl.candidate(rid), "x")), M.intValue(gl.get(gl.candidate(rid), "y")));
+     }
+
+     // x or y is missing: reject the answer
+     rule +!inspected(string rid) {
+         gl.reject(gl.candidate(rid), "x or y is missing");
+         +rejected(gl.candidate(rid));
+         C.println("x or y is missing - REJECTED");
+     }
+
+     // The cell is empty: accept the answer and remember the move
+     rule +!empty_cell(string cid, int x, int y) : location(x, y, "") {
+         gl.accept(cid, "the cell is empty");
+         +accepted(cid);
+         +selected(x, y);
+     }
+
+     // The cell is taken: reject the answer
+     rule +!empty_cell(string cid, int x, int y) : ~location(x, y, "") {
+         gl.reject(cid, "the cell is taken");
+         +rejected(cid);
+         C.println("The cell (" + x + "/" + y + ") is taken - REJECTED");
+     }
```

**8. The rule needs the binding**

```diff
-     rule +?loosable(JsonNode board, string token) {
+     rule +?loosable(JsonNode board, string token) : binding(string bid) {
```

`gl.call` needs the id that `gl.bind` returns.

**9. Ask "Can I lose the game?"**

```diff
-         model.chat(template, string reply);
-
-         ResponseTemplate response = templater.createResponseTemplate("**Result ${answer}**");
-         templater.inferBindings(response, reply);
-         string answer = templater.getBinding(response, "answer");
+         string cid = gl.candidate(gl.call(bid, "loosable", "llm.answer", "ANSWER",
+             templater.toString(template), "answer", ""));
+         gl.accept(cid, "admissible output");
+
+         string answer = gl.get(cid, "answer");
```

## `Main.astra`

```diff
-         // system.createAgent(o, "DefensiveGeminiPlayer");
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

| | astra-langchain4j | With GL | Can it change the result? |
|---|---|---|---|
| **1. What the LLM receives** | Only the prompt<br>[DefensiveOpenAIPlayer.astra#L46](../astra-langchain4j/2llms/src/main/astra/DefensiveOpenAIPlayer.astra#L46)<br>[OpenAI.java#L120-L123](https://gitlab.com/astra-language/astra-core/-/blob/release-2.0.7/astra-langchain4j/src/main/java/astra/langchain4j/OpenAI.java#L120-123) | The prompt with another last line, and GL's instructions to answer in JSON<br>[DefensiveOpenAIPlayer.astra#L33-L59](src/main/astra/DefensiveOpenAIPlayer.astra#L33-L59)<br>[AbstractHttpProvider.java#L76-L80](https://github.com/generativelayers/framework/blob/538d3f9d246c35ee12ed9a8e8d67821b2f2e5fc9/core/src/main/java/gl/provider/AbstractHttpProvider.java#L76-L80)<br>[AbstractHttpProvider.java#L136-L143](https://github.com/generativelayers/framework/blob/538d3f9d246c35ee12ed9a8e8d67821b2f2e5fc9/core/src/main/java/gl/provider/AbstractHttpProvider.java#L136-L143)<br>[ChatCompletionsProvider.java#L57-L61](https://github.com/generativelayers/framework/blob/538d3f9d246c35ee12ed9a8e8d67821b2f2e5fc9/core/src/main/java/gl/provider/ChatCompletionsProvider.java#L57-L61) | Yes, the LLM may choose another move |
| **2. Answer format it can read** | `**Play O at 1, 2**`<br>[DefensiveOpenAIPlayer.astra#L51-L55](../astra-langchain4j/2llms/src/main/astra/DefensiveOpenAIPlayer.astra#L51-L55)<br>[ResponseTemplate.java#L45-L75](https://gitlab.com/astra-language/astra-core/-/blob/release-2.0.7/astra-langchain4j/src/main/java/astra/langchain4j/ResponseTemplate.java#L45-75) | JSON with `x` and `y`<br>[DefensiveOpenAIPlayer.astra#L57-L74](src/main/astra/DefensiveOpenAIPlayer.astra#L57-L74)<br>[KernelDefaults.java#L42-L46](https://github.com/generativelayers/framework/blob/538d3f9d246c35ee12ed9a8e8d67821b2f2e5fc9/core/src/main/java/gl/KernelDefaults.java#L42-L46) | Yes, an answer that one version can read may be unusable for the other |
| **3. Service is busy** | At most 2 retries<br>[OpenAiChatModel.java#L73](https://github.com/langchain4j/langchain4j/blob/1.0.0-rc1/langchain4j-open-ai/src/main/java/dev/langchain4j/model/openai/OpenAiChatModel.java#L73) | Up to 4, with long waits<br>[AbstractHttpProvider.java#L146-L164](https://github.com/generativelayers/framework/blob/538d3f9d246c35ee12ed9a8e8d67821b2f2e5fc9/core/src/main/java/gl/provider/AbstractHttpProvider.java#L146-L164)<br>[ProviderConfig.java#L49-L52](https://github.com/generativelayers/framework/blob/538d3f9d246c35ee12ed9a8e8d67821b2f2e5fc9/core/src/main/java/gl/provider/ProviderConfig.java#L49-L52) | Mostly the time |

**Missing field.** If the answer to "Can I lose the game?" is not accepted, the agent goes on as if it was `NO`.

**Bad moves.** A move to a taken cell is rejected and not played. The original sends it to the game server, which refuses it. A move to an empty cell is always played, even if it is a weak move.

## How to run

You need Git, Maven, JDK 17 or newer and an OpenAI API key. Replace `your-key` with your key.

**1. Download the project**

```bash
git clone https://github.com/generativelayers/evaluation.git
cd evaluation/use-cases/tic-tac-toe
```

**2. Start the game server** and leave it running

```bash
cd astra-langchain4j/server
mvn compile spring-boot:run
```

**3. Start one of the two versions.** Open a second terminal in the folder `evaluation/use-cases/tic-tac-toe`.

### `astra-langchain4j`

The key goes in the file `astra-langchain4j/2llms/api.key`, which is empty. The commands below write it there, as one line with only the key, without quotes:

```text
sk-...
```

Windows (PowerShell):

```powershell
cd astra-langchain4j/2llms
Set-Content api.key "your-key"
mvn compile astra:deploy
```

Linux and macOS:

```bash
cd astra-langchain4j/2llms
echo "your-key" > api.key
mvn compile astra:deploy
```

### `gl`

Windows (PowerShell):

```powershell
cd gl
$env:OPENAI_API_KEY = "your-key"
mvn compile astra:deploy
```

Linux and macOS:

```bash
cd gl
export OPENAI_API_KEY="your-key"
mvn compile astra:deploy
```

The game ends with `Winner: X`, `Winner: O` or `Draw!`. In `gl`, it also stops after `REJECTED`. Press `Ctrl+C` before you start the other version.

## Models

Each version will be tested with these four models:

1. `gpt-4o-mini` (OpenAI), the model of the original
2. `gpt-5.4-mini` (OpenAI)
3. `gemini-2.5-flash-lite` (Google)
4. `gemini-3.5-flash-lite` (Google)

To use another model, put `//` before the active line and remove `//` from the line of the model:

- `astra-langchain4j`: `DefensiveOpenAIPlayer.astra`. For Gemini: `Main.astra` (the `createAgent(o, ...)` lines) and `DefensiveGeminiPlayer.astra`
- `gl`: `DefensiveOpenAIPlayer.astra`

For Gemini, the key goes in the file `gem.key`, in the same folder and form as `api.key`. For `gl`, it goes in the variable `GEMINI_API_KEY`.
