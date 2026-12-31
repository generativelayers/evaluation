# Tic-Tac-Toe with Generative Layers

- [`astra-langchain4j/`](astra-langchain4j): the original by Rem Collier, from [tic-tac-toe](https://gitlab.com/astra-language/examples/llm-examples/tic-tac-toe), commit `4c4e606`. We added only the `//` lines for the other models.
- [`gl/`](gl): the same agent with Generative Layers (GL), `generative-layers-core` 0.2.7.

Only the call to the LLM goes through GL. All differences in the code are listed below. In the code, `-` is the original and `+` is the version with GL.

## Files

| File | In the GL version |
|---|---|
| `DefensiveOpenAIPlayer.astra` | Changed |
| `pom.xml` | Changed |
| `Main.astra` | One `//` line less |
| `AbstractPlayer`, `BasicPlayer`, `Shared` | Exact copies |
| `OpenAIPlayer`, `ReflectiveOpenAIPlayer`, `GeminiPlayer`, `ReflectiveGeminiPlayer`, `CoTPlayer`, `Dockerfile` | Not copied, because the game does not use them |
| `DefensiveGeminiPlayer.astra` | Not needed, see part 5 below |

`gl/` is made from the folder `astra-langchain4j/2llms/`. Both versions play on the game server of the original, `astra-langchain4j/server/`.

## `DefensiveOpenAIPlayer.astra`

All lines not shown here are identical, including the prompts.

**1. Import of the original LLM agent**

```diff
- import astra.langchain4j.OpenAIAgent;
```

**2. The agent does not extend `OpenAIAgent`**

```diff
- agent DefensiveOpenAIPlayer extends OpenAIAgent, AbstractPlayer {
+ agent DefensiveOpenAIPlayer extends AbstractPlayer {
```

**3. New belief**

```diff
+         formula binding(string);
```

**4. GL module**

```diff
+     module gl.astra.GL gl;
```

**5. Set up the LLM**

```diff
-         OpenAIAgent::!initialize("../api.key");
-         // model.loadApiKeyFromFile("../api.key"); model.initialize("gpt-5.4-mini");
+         +binding(gl.bind("p2", "openai", "gpt-4o-mini", "temperature=1.0"));
+         // +binding(gl.bind("p2", "openai", "gpt-5.4-mini", "temperature=1.0"));
+         // +binding(gl.bind("p2", "gemini", "gemini-2.5-flash-lite", "temperature=1.0"));
+         // +binding(gl.bind("p2", "gemini", "gemini-3.5-flash-lite", "temperature=1.0"));
```

**Temperature.** The default of GL is 0.2 ([ProviderConfig.java#L40](https://github.com/generativelayers/framework/blob/538d3f9d246c35ee12ed9a8e8d67821b2f2e5fc9/core/src/main/java/gl/provider/ProviderConfig.java#L40)). The original sends none, so the default of OpenAI and Gemini applies, which is 1.0. So `gl.bind` sets 1.0 too.

The original does not name `gpt-4o-mini`, because it is the default of its library ([OpenAI.java#L17](https://gitlab.com/astra-language/astra-core/-/blob/release-2.0.7/astra-langchain4j/src/main/java/astra/langchain4j/OpenAI.java#L17)).

The original uses Gemini in a separate player, `DefensiveGeminiPlayer.astra`, because an agent that extends `OpenAIAgent` can only use OpenAI. It asks the same questions, but also prints the prompt:

```diff
-         GeminiAgent::!initialize("../gem.key");
-         // model.loadApiKeyFromFile("../gem.key"); model.initialize("gemini-2.5-flash-lite");
-         // model.loadApiKeyFromFile("../gem.key"); model.initialize("gemini-3.5-flash-lite");
```

The GL version does not need a second player, because the provider is set in `gl.bind`.

**6. The rule needs the binding** \*

```diff
-     rule +?location(int row, int column) : token(string token) & board(JsonNode board) {
+     rule +?location(int row, int column) : token(string token) & board(JsonNode board) & binding(string bid) {
```

\* The agent keeps the id of the LLM, which `gl.bind` returns, as the belief `binding`. This rule reads the id from that belief and passes it to `gl.call`, so that GL knows which LLM to ask. The original does not need this, because its agent extends `OpenAIAgent`, whose module `model` remembers the LLM.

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
+         string cid = gl.candidate(gl.call(bid, "location", "llm.answer", "ANSWER",
+             templater.toString(template), "x,y", ""));
+         gl.accept(cid, "admissible output");
+
+         row = M.intValue(gl.get(cid, "x"));
+         column = M.intValue(gl.get(cid, "y"));
```

GL holds the answer as a candidate and checks only that the requested fields are there. If a field is missing, `gl.accept` fails and the agent does not use the answer.

**8. The rule needs the binding** \*

```diff
-     rule +?loosable(JsonNode board, string token) {
+     rule +?loosable(JsonNode board, string token) : binding(string bid) {
```

\* The agent keeps the id of the LLM, which `gl.bind` returns, as the belief `binding`. This rule reads the id from that belief and passes it to `gl.call`, so that GL knows which LLM to ask. The original does not need this, because its agent extends `OpenAIAgent`, whose module `model` remembers the LLM.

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

This line starts the Gemini player of the original.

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
| **1. What the LLM receives** \* | Only the prompt<br>[DefensiveOpenAIPlayer.astra#L46](astra-langchain4j/2llms/src/main/astra/DefensiveOpenAIPlayer.astra#L46)<br>[OpenAI.java#L120-L123](https://gitlab.com/astra-language/astra-core/-/blob/release-2.0.7/astra-langchain4j/src/main/java/astra/langchain4j/OpenAI.java#L120-123) | The prompt and GL's instructions to answer in JSON<br>[DefensiveOpenAIPlayer.astra#L49-L50](gl/src/main/astra/DefensiveOpenAIPlayer.astra#L49-L50)<br>[AbstractHttpProvider.java#L76-L80](https://github.com/generativelayers/framework/blob/538d3f9d246c35ee12ed9a8e8d67821b2f2e5fc9/core/src/main/java/gl/provider/AbstractHttpProvider.java#L76-L80)<br>[AbstractHttpProvider.java#L136-L143](https://github.com/generativelayers/framework/blob/538d3f9d246c35ee12ed9a8e8d67821b2f2e5fc9/core/src/main/java/gl/provider/AbstractHttpProvider.java#L136-L143)<br>[ChatCompletionsProvider.java#L57-L61](https://github.com/generativelayers/framework/blob/538d3f9d246c35ee12ed9a8e8d67821b2f2e5fc9/core/src/main/java/gl/provider/ChatCompletionsProvider.java#L57-L61) | Yes, the LLM may choose another move |
| **2. Answer format it can read** \* | `**Play O at 1, 2**`<br>[DefensiveOpenAIPlayer.astra#L51-L55](astra-langchain4j/2llms/src/main/astra/DefensiveOpenAIPlayer.astra#L51-L55)<br>[ResponseTemplate.java#L45-L75](https://gitlab.com/astra-language/astra-core/-/blob/release-2.0.7/astra-langchain4j/src/main/java/astra/langchain4j/ResponseTemplate.java#L45-75) | JSON with `x` and `y`<br>[DefensiveOpenAIPlayer.astra#L49-L54](gl/src/main/astra/DefensiveOpenAIPlayer.astra#L49-L54)<br>[KernelDefaults.java#L42-L46](https://github.com/generativelayers/framework/blob/538d3f9d246c35ee12ed9a8e8d67821b2f2e5fc9/core/src/main/java/gl/KernelDefaults.java#L42-L46) | Yes, an answer that one version can read may be unusable for the other |
| **3. "Can I lose the game?"** \* | Takes the `NO` out of `**Result NO**`<br>[DefensiveOpenAIPlayer.astra#L71-L75](astra-langchain4j/2llms/src/main/astra/DefensiveOpenAIPlayer.astra#L71-L75) | Needs exactly `NO`<br>[DefensiveOpenAIPlayer.astra#L68-L74](gl/src/main/astra/DefensiveOpenAIPlayer.astra#L68-L74) | Yes, it can lead to a different next question |
| **4. Service is busy** \* | At most 2 retries<br>[OpenAiChatModel.java#L73](https://github.com/langchain4j/langchain4j/blob/1.0.0-rc1/langchain4j-open-ai/src/main/java/dev/langchain4j/model/openai/OpenAiChatModel.java#L73) | Up to 4, with long waits<br>[AbstractHttpProvider.java#L146-L164](https://github.com/generativelayers/framework/blob/538d3f9d246c35ee12ed9a8e8d67821b2f2e5fc9/core/src/main/java/gl/provider/AbstractHttpProvider.java#L146-L164)<br>[ProviderConfig.java#L49-L52](https://github.com/generativelayers/framework/blob/538d3f9d246c35ee12ed9a8e8d67821b2f2e5fc9/core/src/main/java/gl/provider/ProviderConfig.java#L49-L52) | Mostly the time |

The links show the OpenAI classes. The same differences apply with Gemini.

Why there are differences:

\* **1.** GL checks the answer by the names of its fields. So it adds instructions to every prompt that ask the LLM for JSON with these fields. The original has no such check, so its library sends the prompt as it is.

\* **2.** The original takes the answer out of the text of the LLM with a text template. GL reads the fields of the JSON that it asked for.

\* **3.** The template of the original takes only the word out of `**Result NO**`. GL gives the agent the whole field `answer`. The prompt is kept from the original and still asks for `**Result <answer>**`, while GL asks for JSON. So the LLM may put the whole text `**Result NO**` in the field.

\* **4.** Neither agent sets the number of retries. Each version uses the default of its library, `langchain4j` in the original and GL 0.2.7 in the version with GL.

**API key.** The original reads it from a file, GL from an environment variable. See [How to run](#how-to-run).

**Missing field.** If the answer to "Can I lose the game?" is not accepted, the agent goes on as if it was `NO`.

**Bad moves.** A bad move that has `x` and `y` is still played, as in the original.

**Connection.** The original waits up to 15 seconds to connect to OpenAI and up to 60 to Gemini, GL up to 30 to both. Both wait up to 60 seconds for the answer, except the original with Gemini, which has no limit.

## How to run

**What you need**

- JDK 17 or newer (tested with 17 and 25)
- Maven
- An OpenAI API key, and a Gemini API key only for the Gemini models

**1. Get the code.** All paths below start from this folder.

```bash
git clone https://github.com/generativelayers/evaluation.git
cd evaluation/use-cases/tic-tac-toe
```

**2. Set the key.** The two versions read it from different places:

| Version | OpenAI key | Gemini key |
|---|---|---|
| `astra-langchain4j` | File `astra-langchain4j/2llms/api.key` | File `astra-langchain4j/2llms/gem.key` |
| `gl` | Environment variable `OPENAI_API_KEY` | Environment variable `GEMINI_API_KEY` |

For `astra-langchain4j`, create the file and write only the key in its first line. Git ignores `*.key` files.

For `gl`, set the variable in the same terminal that will start the agents:

```powershell
# Windows PowerShell
$env:OPENAI_API_KEY = "your-key"
```

```bash
# Linux and macOS
export OPENAI_API_KEY="your-key"
```

**3. Start the game server** in a first terminal and leave it open. Both versions use the same server, on port 8080. It is ready when it prints `Started Application`.

```bash
cd astra-langchain4j/server
mvn compile spring-boot:run
```

**4. Start the agents** in a second terminal. Run one version at a time, because both use port 9000.

`astra-langchain4j`:

```bash
cd astra-langchain4j/2llms
mvn compile astra:deploy
```

`gl`:

```bash
cd gl
mvn compile astra:deploy
```

**5. Read the output.** `p1` plays X and always takes the first empty cell, without an LLM. `p2` plays O and asks the LLM.

| Output | Meaning |
|---|---|
| `[p2] Losable? YES` | The answer of the LLM to "Can I lose the game?" |
| `[p2] Selection: (1/1)` | The move, as row/column, starting from 0 |
| `Winner: X`, `Winner: O` or `Draw!` | The end of the game |
| `Failed to read file: ../api.key` | `astra-langchain4j` did not find the key file |
| `API key not set for openai` | `gl` did not find the environment variable |
| `[GL] Provider error: openai HTTP 401` | `gl` has a wrong key |
| `FAILED:` and a number | The server refused the move, for example because the cell is taken |

Stop the agents with `Ctrl+C`. To play again, repeat only step 4.

## Models

Each version will be tested with these four models:

1. `gpt-4o-mini` (OpenAI), the default and the model of the original. OpenAI shuts this model down on 14 January 2027 ([deprecations](https://developers.openai.com/api/docs/deprecations)). After that date, use another one.
2. `gpt-5.4-mini` (OpenAI)
3. `gemini-2.5-flash-lite` (Google)
4. `gemini-3.5-flash-lite` (Google)

In the code, the lines for models 2 to 4 start with `//`. To use another model, put `//` before the active line and remove it from the line you want:

| Version | Models | File and line |
|---|---|---|
| `astra-langchain4j` | OpenAI | `DefensiveOpenAIPlayer.astra`: the `initialize` lines |
| `astra-langchain4j` | Gemini | `Main.astra`: the `createAgent(o, ...)` lines, and `DefensiveGeminiPlayer.astra`: the `initialize` lines |
| `gl` | All | `DefensiveOpenAIPlayer.astra`: the `gl.bind` lines |
