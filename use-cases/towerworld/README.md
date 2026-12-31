# Towerworld with Generative Layers

- [`astra-langchain4j/`](astra-langchain4j): the original by Rem Collier, from [towerworld](https://gitlab.com/astra-language/examples/llm-examples/towerworld), commit `4142392`. We added only the `//` lines for the other models.
- [`gl/`](gl): the same agent with Generative Layers (GL), `generative-layers-core` 0.2.7.

Only the call to the LLM goes through GL. All differences in the code are listed below. In the code, `-` is the original and `+` is the version with GL.

## Files

| File | In the GL version |
|---|---|
| `Main.astra` | Changed |
| `pom.xml` | Changed |
| `Question.java` | New |
| `Lowercase.java` | Exact copy |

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
-         // model.loadApiKeyFromFile("../api.key"); model.initialize("gpt-5.4-mini",[temperature(0.0)]);
-         // model.loadApiKeyFromFile("../gem.key"); model.initialize("gemini-2.5-flash-lite");
-         // model.loadApiKeyFromFile("../gem.key"); model.initialize("gemini-3.5-flash-lite");
+         +binding(gl.bind("main", "openai", "gpt-4o-mini", "temperature=0.0"));
+         // +binding(gl.bind("main", "openai", "gpt-5.4-mini", "temperature=0.0"));
+         // +binding(gl.bind("main", "gemini", "gemini-2.5-flash-lite", "temperature=1.0"));
+         // +binding(gl.bind("main", "gemini", "gemini-3.5-flash-lite", "temperature=1.0"));
```

**Temperature.** The default of GL is 0.2 ([ProviderConfig.java#L40](https://github.com/generativelayers/framework/blob/538d3f9d246c35ee12ed9a8e8d67821b2f2e5fc9/core/src/main/java/gl/provider/ProviderConfig.java#L40)). The original sets 0.0 for OpenAI, so `gl.bind` sets 0.0 too. The Gemini class of the original cannot set it, so the default of Gemini applies, which is 1.0, and `gl.bind` sets 1.0.

The original does not name `gpt-4o-mini`, because it is the default of its library ([OpenAI.java#L17](https://gitlab.com/astra-language/astra-core/-/blob/release-2.0.6/astra-langchain4j/src/main/java/astra/langchain4j/OpenAI.java#L17)).

**5. The rule needs the binding** \*

```diff
-     rule +!tower(list L) : template(CompositeTemplate template) {
+     rule +!tower(list L) : template(CompositeTemplate template) & binding(string bid) {
```

\* The agent keeps the id of the LLM, which `gl.bind` returns, as the belief `binding`. This rule reads the id from that belief and passes it to `gl.call`, so that GL knows which LLM to ask. The original does not need this, because its agent extends `OpenAIAgent`, whose module `model` remembers the LLM.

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

This file is new. GL needs the prompt as text, while the original gives the template to `model.chat`.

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
| **1. What the LLM receives** \* | Only the prompt<br>[Main.astra#L107](astra-langchain4j/src/main/astra/Main.astra#L107)<br>[OpenAI.java#L120-L123](https://gitlab.com/astra-language/astra-core/-/blob/release-2.0.6/astra-langchain4j/src/main/java/astra/langchain4j/OpenAI.java#L120-123) | The prompt and GL's instructions to answer in JSON<br>[Main.astra#L108-L109](gl/src/main/astra/Main.astra#L108-L109)<br>[AbstractHttpProvider.java#L76-L80](https://github.com/generativelayers/framework/blob/538d3f9d246c35ee12ed9a8e8d67821b2f2e5fc9/core/src/main/java/gl/provider/AbstractHttpProvider.java#L76-L80)<br>[AbstractHttpProvider.java#L136-L143](https://github.com/generativelayers/framework/blob/538d3f9d246c35ee12ed9a8e8d67821b2f2e5fc9/core/src/main/java/gl/provider/AbstractHttpProvider.java#L136-L143)<br>[ChatCompletionsProvider.java#L57-L61](https://github.com/generativelayers/framework/blob/538d3f9d246c35ee12ed9a8e8d67821b2f2e5fc9/core/src/main/java/gl/provider/ChatCompletionsProvider.java#L57-L61) | Yes, the LLM may choose another plan |
| **2. Answer format it can read** \* | The text between ```` ```json ```` and ```` ``` ````<br>[Main.astra#L111-L113](astra-langchain4j/src/main/astra/Main.astra#L111-L113)<br>[ResponseTemplate.java#L45-L75](https://gitlab.com/astra-language/astra-core/-/blob/release-2.0.6/astra-langchain4j/src/main/java/astra/langchain4j/ResponseTemplate.java#L45-75) | JSON with `actions`<br>[Main.astra#L108-L112](gl/src/main/astra/Main.astra#L108-L112)<br>[KernelDefaults.java#L42-L46](https://github.com/generativelayers/framework/blob/538d3f9d246c35ee12ed9a8e8d67821b2f2e5fc9/core/src/main/java/gl/KernelDefaults.java#L42-L46) | Yes, an answer that one version can read may be unusable for the other |
| **3. Service is busy** \* | At most 2 retries<br>[OpenAiChatModel.java#L73](https://github.com/langchain4j/langchain4j/blob/1.0.0-rc1/langchain4j-open-ai/src/main/java/dev/langchain4j/model/openai/OpenAiChatModel.java#L73) | Up to 4, with long waits<br>[AbstractHttpProvider.java#L146-L164](https://github.com/generativelayers/framework/blob/538d3f9d246c35ee12ed9a8e8d67821b2f2e5fc9/core/src/main/java/gl/provider/AbstractHttpProvider.java#L146-L164)<br>[ProviderConfig.java#L49-L52](https://github.com/generativelayers/framework/blob/538d3f9d246c35ee12ed9a8e8d67821b2f2e5fc9/core/src/main/java/gl/provider/ProviderConfig.java#L49-L52) | Mostly the time |

The links show the OpenAI classes. The same differences apply with Gemini.

Why there are differences:

\* **1.** GL checks the answer by the names of its fields. So it adds instructions to every prompt that ask the LLM for JSON with these fields. The original has no such check, so its library sends the prompt as it is.

\* **2.** The original takes the answer out of the text of the LLM with a text template. GL reads the fields of the JSON that it asked for.

\* **3.** Neither agent sets the number of retries. Each version uses the default of its library, `langchain4j` in the original and GL 0.2.7 in the version with GL.

**API key.** The original reads it from a file, GL from an environment variable. See [How to run](#how-to-run).

**Quotes.** GL 0.2.7 drops the quotes inside a list, so the agent puts them back:

```text
[{action:pickup,args:[b]}]   →   [{"action":"pickup","args":["b"]}]
```

**Missing field.** A correct plan that is sent only as a list, `[...]`, is not accepted, because it has no field `actions`.

**Bad plans.** A bad plan that has the field `actions` is still carried out, as in the original.

**Connection.** The original waits up to 15 seconds to connect to OpenAI and up to 60 to Gemini, GL up to 30 to both. Both wait up to 60 seconds for the answer, except the original with Gemini, which has no limit.

## How to run

**What you need**

- JDK 17. It does not work with Java 21 or newer: the agent never asks the LLM and shows no error. `mvn -v` shows which Java Maven uses. If it is another one, set `JAVA_HOME` to your JDK 17.
- Maven
- An OpenAI API key, and a Gemini API key only for the Gemini models

**1. Get the code.** All paths below start from this folder.

```bash
git clone https://github.com/generativelayers/evaluation.git
cd evaluation/use-cases/towerworld
```

**2. Set the key.** The two versions read it from different places:

| Version | OpenAI key | Gemini key |
|---|---|---|
| `astra-langchain4j` | File `astra-langchain4j/api.key` | File `astra-langchain4j/gem.key` |
| `gl` | Environment variable `OPENAI_API_KEY` | Environment variable `GEMINI_API_KEY` |

For `astra-langchain4j`, create the file and write only the key in its first line. Git ignores `*.key` files.

For `gl`, set the variable in the same terminal that will start the agent:

```powershell
# Windows PowerShell
$env:OPENAI_API_KEY = "your-key"
```

```bash
# Linux and macOS
export OPENAI_API_KEY="your-key"
```

**3. Start the agent.** There is no server.

`astra-langchain4j`:

```bash
cd astra-langchain4j
mvn
```

`gl`:

```bash
cd gl
mvn
```

**4. Add the blocks.** In the window that opens, press `New Block` three times, for the blocks a, b and c. After the third block, the agent asks the LLM for a plan and builds the tower.

**5. Read the output.**

| Output | Meaning |
|---|---|
| `[main]` and a list of actions | The plan of the LLM |
| `[main] action:` | The action that the agent carries out now |
| `Failed to read file: ../api.key` | `astra-langchain4j` did not find the key file |
| `API key not set for openai` | `gl` did not find the environment variable |
| `[GL] Provider error: openai HTTP 401` | `gl` has a wrong key |

The program ends when the tower is built. To build again, repeat steps 3 and 4.

## Models

Each version will be tested with these four models:

1. `gpt-4o-mini` (OpenAI), the default and the model of the original. OpenAI shuts this model down on 14 January 2027 ([deprecations](https://developers.openai.com/api/docs/deprecations)). After that date, use another one.
2. `gpt-5.4-mini` (OpenAI)
3. `gemini-2.5-flash-lite` (Google)
4. `gemini-3.5-flash-lite` (Google)

In the code, the lines for models 2 to 4 start with `//`. To use another model, put `//` before the active line and remove it from the line you want:

| Version | Models | File and line |
|---|---|---|
| `astra-langchain4j` | OpenAI | `Main.astra`: the `initialize` lines |
| `astra-langchain4j` | Gemini | `Main.astra`: the `import`, `agent Main` and `initialize` lines |
| `gl` | All | `Main.astra`: the `gl.bind` lines |
