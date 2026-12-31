# Tic-Tac-Toe with Generative Layers

- [`astra-langchain4j/`](astra-langchain4j): the original by Rem Collier, unchanged, from [tic-tac-toe](https://gitlab.com/astra-language/examples/llm-examples/tic-tac-toe), commit `4c4e606`.
- [`gl/`](gl): the same agent with Generative Layers (GL), `generative-layers-core` 0.2.7.

The GL version does the same as the original. Only the call to the LLM goes through GL. All differences in the code are listed below. In the code, `-` is the original and `+` is the version with GL.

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
+         +binding(gl.bind("p2", "openai", "gpt-4o-mini", "temperature=1.0"));
```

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
| **What the LLM receives** | Only the prompt<br>[DefensiveOpenAIPlayer.astra#L45](astra-langchain4j/2llms/src/main/astra/DefensiveOpenAIPlayer.astra#L45)<br>[OpenAI.java#L120-L123](https://gitlab.com/astra-language/astra-core/-/blob/release-2.0.7/astra-langchain4j/src/main/java/astra/langchain4j/OpenAI.java#L120-123) | The prompt and GL's instructions to answer in JSON<br>[DefensiveOpenAIPlayer.astra#L46-L47](gl/src/main/astra/DefensiveOpenAIPlayer.astra#L46-L47)<br>[AbstractHttpProvider.java#L76-L80](https://github.com/generativelayers/framework/blob/538d3f9d246c35ee12ed9a8e8d67821b2f2e5fc9/core/src/main/java/gl/provider/AbstractHttpProvider.java#L76-L80)<br>[AbstractHttpProvider.java#L136-L143](https://github.com/generativelayers/framework/blob/538d3f9d246c35ee12ed9a8e8d67821b2f2e5fc9/core/src/main/java/gl/provider/AbstractHttpProvider.java#L136-L143)<br>[ChatCompletionsProvider.java#L57-L61](https://github.com/generativelayers/framework/blob/538d3f9d246c35ee12ed9a8e8d67821b2f2e5fc9/core/src/main/java/gl/provider/ChatCompletionsProvider.java#L57-L61) | Yes, the LLM may choose another move |
| **Answer format it can read** | `**Play O at 1, 2**`<br>[DefensiveOpenAIPlayer.astra#L50-L54](astra-langchain4j/2llms/src/main/astra/DefensiveOpenAIPlayer.astra#L50-L54)<br>[ResponseTemplate.java#L45-L75](https://gitlab.com/astra-language/astra-core/-/blob/release-2.0.7/astra-langchain4j/src/main/java/astra/langchain4j/ResponseTemplate.java#L45-75) | JSON with `x` and `y`<br>[DefensiveOpenAIPlayer.astra#L46-L51](gl/src/main/astra/DefensiveOpenAIPlayer.astra#L46-L51)<br>[KernelDefaults.java#L42-L46](https://github.com/generativelayers/framework/blob/538d3f9d246c35ee12ed9a8e8d67821b2f2e5fc9/core/src/main/java/gl/KernelDefaults.java#L42-L46) | Yes, an answer that one version can read may be unusable for the other |
| **"Can I lose the game?"** | Takes the `NO` out of `**Result NO**`<br>[DefensiveOpenAIPlayer.astra#L70-L74](astra-langchain4j/2llms/src/main/astra/DefensiveOpenAIPlayer.astra#L70-L74) | Needs exactly `NO`<br>[DefensiveOpenAIPlayer.astra#L65-L71](gl/src/main/astra/DefensiveOpenAIPlayer.astra#L65-L71) | Yes, it can lead to a different next question |
| **Service is busy** | At most 2 retries<br>[OpenAiChatModel.java#L73](https://github.com/langchain4j/langchain4j/blob/1.0.0-rc1/langchain4j-open-ai/src/main/java/dev/langchain4j/model/openai/OpenAiChatModel.java#L73) | Up to 4, with long waits<br>[AbstractHttpProvider.java#L146-L164](https://github.com/generativelayers/framework/blob/538d3f9d246c35ee12ed9a8e8d67821b2f2e5fc9/core/src/main/java/gl/provider/AbstractHttpProvider.java#L146-L164)<br>[ProviderConfig.java#L49-L52](https://github.com/generativelayers/framework/blob/538d3f9d246c35ee12ed9a8e8d67821b2f2e5fc9/core/src/main/java/gl/provider/ProviderConfig.java#L49-L52) | Mostly the time |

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

**Missing fields.** A move without `x` or `y` is not accepted and not played, and the game stops there. If the answer to "Can I lose the game?" is not accepted, the agent goes on as if it was `NO`.

**Bad moves.** GL does not check whether a move is good. A bad move that has `x` and `y` is still played, as in the original.

**Retries.** The original uses the default of its library, at most 2 retries. GL tries again only when the service answers "too many requests" (HTTP 429), up to 4 times, after 15, 30, 45 and 60 seconds.

**Connection.** The original waits up to 15 seconds to connect, GL up to 30. Both wait up to 60 seconds for the answer.
