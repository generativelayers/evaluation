# Towerworld with Generative Layers

- [`astra-langchain4j/`](../astra-langchain4j): the original by Rem Collier, from [towerworld](https://gitlab.com/astra-language/examples/llm-examples/towerworld), commit `4142392`. We added the `//` lines for the other models and the empty files `api.key` and `gem.key`, and changed the [ASTRA version](#astra-version).
- [`gl/`](../gl): the same agent with Generative Layers (GL), `generative-layers-core` 0.2.7. It is made from the folder `astra-langchain4j/` above, with the same ASTRA version.

Only the call to the LLM goes through GL. All differences in the code are listed below. In the code, `-` is `astra-langchain4j/` and `+` is `gl/`.

## Files

| File | In the GL version |
|---|---|
| `Main.astra` | Changed |
| `pom.xml` | Changed |
| `Question.java` | New |
| `Lowercase.java` | Exact copy |

## ASTRA version

The original uses ASTRA 2.0.6. Both versions here use 2.8.13 (two lines in each `pom.xml`).

With 2.0.6 the names of the blocks do not reach the LLM ([RAGInput.java#L52-L54](https://gitlab.com/astra-language/astra-core/-/blob/release-2.0.6/astra-langchain4j/src/main/java/astra/langchain4j/RAGInput.java#L52-54)), so it cannot know where the blocks are. This is fixed in 2.8.13:

```text
2.0.6:   block {A} is on top of {B}.
2.8.13:  block a is on top of table.
```

## `Main.astra`

All lines not shown here are identical, including the prompts.

**1. Import of the original LLM agent**

```diff
- import astra.langchain4j.OpenAIAgent;
- // import astra.langchain4j.GeminiAgent;
```

**2. The agent does not extend `OpenAIAgent`, and has three more modules**

```diff
- agent Main extends OpenAIAgent {
- // agent Main extends GeminiAgent {
+ agent Main {
+     module gl.astra.GL gl;
+     module Question question;
+     module Strings strings;
```

**3. New belief**

```diff
+         formula binding(string);
```

**4. Set up the LLM**

```diff
-         OpenAIAgent::!initialize("../api.key",[temperature(0.0)]);
-         // model.loadApiKeyFromFile("../api.key"); model.initialize("gpt-5.4-mini","astra.langchain4j.configuration.OpenAiConfiguration",[temperature(0.0)]);
-         // model.loadApiKeyFromFile("../gem.key"); model.initialize("gemini-2.5-flash-lite","astra.langchain4j.configuration.GeminiConfiguration");
-         // model.loadApiKeyFromFile("../gem.key"); model.initialize("gemini-3.5-flash-lite","astra.langchain4j.configuration.GeminiConfiguration");
+         +binding(gl.bind("main", "openai", "gpt-4o-mini", "temperature=0.0"));
+         // +binding(gl.bind("main", "openai", "gpt-5.4-mini", "temperature=0.0"));
+         // +binding(gl.bind("main", "gemini", "gemini-2.5-flash-lite", "temperature=1.0"));
+         // +binding(gl.bind("main", "gemini", "gemini-3.5-flash-lite", "temperature=1.0"));
```

**Temperature.** The default of GL is 0.2 ([ProviderConfig.java#L40](https://github.com/generativelayers/framework/blob/538d3f9d246c35ee12ed9a8e8d67821b2f2e5fc9/core/src/main/java/gl/provider/ProviderConfig.java#L40)). The original sets 0.0 for OpenAI, so `gl.bind` sets 0.0 too. The Gemini lines of `astra-langchain4j` do not set it, so the default of Gemini applies, which is 1.0, and `gl.bind` sets 1.0.

The default model of the original is `gpt-4o-mini` ([OpenAIAgent.astra#L4](https://gitlab.com/astra-language/astra-core/-/blob/release-2.8.13/astra-langchain4j/src/main/astra/astra/langchain4j/OpenAIAgent.astra#L4)).

**5. The rule needs the binding**

```diff
-     rule +!tower(list L) : template(CompositeTemplate template) {
+     rule +!tower(list L) : template(CompositeTemplate template) & binding(string bid) {
```

`gl.call` needs the id that `gl.bind` returns.

**6. Ask for a plan**

```diff
-         model.chat(template, string reply);
-
-         C.println(reply);
-
-         ResponseTemplate response = templater.createResponseTemplate("```json${json}```");
-         templater.inferBindings(response, reply);
-         string X = templater.getBinding(response, "json");
+         string cid = gl.candidate(gl.call(bid, "tower", "llm.answer", "ANSWER",
+             question.text(template), "actions", ""));
+         gl.accept(cid, "admissible output");
+
+         string X = strings.replaceAll(gl.get(cid, "actions"), "[a-zA-Z0-9]+", "\"$0\"");
+         C.println(X);
```

GL holds the answer as a candidate and checks only that the requested fields are there. If a field is missing, `gl.accept` fails and the agent does not use the answer.

## `Question.java`

GL needs the prompt as text, while the original gives the template to `model.chat`.

```java
import astra.core.Module;
import astra.langchain4j.Template;

public class Question extends Module {
    @TERM public String text(Template template) { return template.toMessage(agent); }
}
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
| **1. What the LLM receives** | Only the prompt<br>[Main.astra#L107](../astra-langchain4j/src/main/astra/Main.astra#L107)<br>[LLMModel.java#L173](https://gitlab.com/astra-language/astra-core/-/blob/release-2.8.13/astra-langchain4j/src/main/java/astra/langchain4j/LLMModel.java#L173) | The prompt and GL's instructions to answer in JSON<br>[Main.astra#L108-L109](src/main/astra/Main.astra#L108-L109)<br>[AbstractHttpProvider.java#L76-L80](https://github.com/generativelayers/framework/blob/538d3f9d246c35ee12ed9a8e8d67821b2f2e5fc9/core/src/main/java/gl/provider/AbstractHttpProvider.java#L76-L80)<br>[AbstractHttpProvider.java#L136-L143](https://github.com/generativelayers/framework/blob/538d3f9d246c35ee12ed9a8e8d67821b2f2e5fc9/core/src/main/java/gl/provider/AbstractHttpProvider.java#L136-L143)<br>[ChatCompletionsProvider.java#L57-L61](https://github.com/generativelayers/framework/blob/538d3f9d246c35ee12ed9a8e8d67821b2f2e5fc9/core/src/main/java/gl/provider/ChatCompletionsProvider.java#L57-L61) | Yes, the LLM may choose another plan |
| **2. Answer format it can read** | The text between ```` ```json ```` and ```` ``` ````<br>[Main.astra#L111-L113](../astra-langchain4j/src/main/astra/Main.astra#L111-L113)<br>[ResponseTemplate.java#L37-L67](https://gitlab.com/astra-language/astra-core/-/blob/release-2.8.13/astra-langchain4j/src/main/java/astra/langchain4j/ResponseTemplate.java#L37-67) | JSON with `actions`<br>[Main.astra#L108-L112](src/main/astra/Main.astra#L108-L112)<br>[KernelDefaults.java#L42-L46](https://github.com/generativelayers/framework/blob/538d3f9d246c35ee12ed9a8e8d67821b2f2e5fc9/core/src/main/java/gl/KernelDefaults.java#L42-L46) | Yes, an answer that one version can read may be unusable for the other |
| **3. Service is busy** | At most 2 retries<br>[OpenAiChatModel.java#L80](https://github.com/langchain4j/langchain4j/blob/1.11.0/langchain4j-open-ai/src/main/java/dev/langchain4j/model/openai/OpenAiChatModel.java#L80) | Up to 4, with long waits<br>[AbstractHttpProvider.java#L146-L164](https://github.com/generativelayers/framework/blob/538d3f9d246c35ee12ed9a8e8d67821b2f2e5fc9/core/src/main/java/gl/provider/AbstractHttpProvider.java#L146-L164)<br>[ProviderConfig.java#L49-L52](https://github.com/generativelayers/framework/blob/538d3f9d246c35ee12ed9a8e8d67821b2f2e5fc9/core/src/main/java/gl/provider/ProviderConfig.java#L49-L52) | Mostly the time |

**Quotes.** GL 0.2.7 drops the quotes inside a list, so the agent puts them back:

```text
[{action:pickup,args:[b]}]   →   [{"action":"pickup","args":["b"]}]
```

**Missing field.** A correct plan that is sent only as a list, `[...]`, is not accepted, because it has no field `actions`.

**Bad plans.** A bad plan that has the field `actions` is still carried out, as in the original.

## How to run

You need Git, Maven, JDK 17 or newer and an OpenAI API key. Replace `your-key` with your key.

**1. Download the project**

```bash
git clone https://github.com/generativelayers/evaluation.git
cd evaluation/use-cases/towerworld
```

**2. Start one of the two versions** from the folder `evaluation/use-cases/towerworld`

### `astra-langchain4j`

The key goes in the file `astra-langchain4j/api.key`, which is empty. The commands below write it there, as one line with only the key, without quotes:

```text
sk-...
```

Windows (PowerShell):

```powershell
cd astra-langchain4j
Set-Content api.key "your-key"
mvn
```

Linux and macOS:

```bash
cd astra-langchain4j
echo "your-key" > api.key
mvn
```

### `gl`

Windows (PowerShell):

```powershell
cd gl
$env:OPENAI_API_KEY = "your-key"
mvn
```

Linux and macOS:

```bash
cd gl
export OPENAI_API_KEY="your-key"
mvn
```

**3. Press `New Block` three times** in the window that opens. The agent then builds the tower.

## Models

Each version will be tested with these four models:

1. `gpt-4o-mini` (OpenAI), the model of the original
2. `gpt-5.4-mini` (OpenAI)
3. `gemini-2.5-flash-lite` (Google)
4. `gemini-3.5-flash-lite` (Google)

To use another model, put `//` before the active line and remove `//` from the line of the model:

- `astra-langchain4j`: `Main.astra`. For Gemini, also the `import` and `agent Main` lines
- `gl`: `Main.astra`

For Gemini, the key goes in the file `gem.key`, in the same folder and form as `api.key`. For `gl`, it goes in the variable `GEMINI_API_KEY`.
