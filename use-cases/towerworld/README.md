# Towerworld with Generative Layers

- [`astra-langchain4j/`](astra-langchain4j): the original by Rem Collier, unchanged, from [towerworld](https://gitlab.com/astra-language/examples/llm-examples/towerworld), commit `4142392`.
- [`gl/`](gl): the same agent with Generative Layers (GL), `generative-layers-core` 0.2.7.

The GL version does the same as the original. Only the call to the LLM goes through GL. All differences in the code are listed below. In the code, `-` is the original and `+` is the version with GL.

## Files

| File | In the GL version |
|---|---|
| `Main.astra` | Changed |
| `pom.xml` | Changed |
| `Question.java` | New |
| `Lowercase.java` | Exact copy |

## `Main.astra`

These are all the changed lines. Every other line is identical, including the prompts.

**1. Import of the original LLM agent**

```diff
- import astra.langchain4j.OpenAIAgent;
```

**2. The agent does not extend `OpenAIAgent`, and has three more modules**

```diff
- agent Main extends OpenAIAgent {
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
+         +binding(gl.bind("main", "openai", "gpt-4o-mini", "temperature=0.0"));
```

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
| **What the LLM receives** | Only the prompt<br>[Main.astra#L102](astra-langchain4j/src/main/astra/Main.astra#L102)<br>[OpenAI.java#L120-L123](https://gitlab.com/astra-language/astra-core/-/blob/release-2.0.6/astra-langchain4j/src/main/java/astra/langchain4j/OpenAI.java#L120-123) | The prompt and GL's instructions to answer in JSON<br>[Main.astra#L105-L106](gl/src/main/astra/Main.astra#L105-L106)<br>[AbstractHttpProvider.java#L76-L80](https://github.com/generativelayers/framework/blob/538d3f9d246c35ee12ed9a8e8d67821b2f2e5fc9/core/src/main/java/gl/provider/AbstractHttpProvider.java#L76-L80)<br>[AbstractHttpProvider.java#L136-L143](https://github.com/generativelayers/framework/blob/538d3f9d246c35ee12ed9a8e8d67821b2f2e5fc9/core/src/main/java/gl/provider/AbstractHttpProvider.java#L136-L143)<br>[ChatCompletionsProvider.java#L57-L61](https://github.com/generativelayers/framework/blob/538d3f9d246c35ee12ed9a8e8d67821b2f2e5fc9/core/src/main/java/gl/provider/ChatCompletionsProvider.java#L57-L61) | Yes, the LLM may choose another plan |
| **Answer format it can read** | The text between ```` ```json ```` and ```` ``` ````<br>[Main.astra#L106-L108](astra-langchain4j/src/main/astra/Main.astra#L106-L108)<br>[ResponseTemplate.java#L45-L75](https://gitlab.com/astra-language/astra-core/-/blob/release-2.0.6/astra-langchain4j/src/main/java/astra/langchain4j/ResponseTemplate.java#L45-75) | JSON with `actions`<br>[Main.astra#L105-L109](gl/src/main/astra/Main.astra#L105-L109)<br>[KernelDefaults.java#L42-L46](https://github.com/generativelayers/framework/blob/538d3f9d246c35ee12ed9a8e8d67821b2f2e5fc9/core/src/main/java/gl/KernelDefaults.java#L42-L46) | Yes, an answer that one version can read may be unusable for the other |
| **Service is busy** | At most 2 retries<br>[OpenAiChatModel.java#L73](https://github.com/langchain4j/langchain4j/blob/1.0.0-rc1/langchain4j-open-ai/src/main/java/dev/langchain4j/model/openai/OpenAiChatModel.java#L73) | Up to 4, with long waits<br>[AbstractHttpProvider.java#L146-L164](https://github.com/generativelayers/framework/blob/538d3f9d246c35ee12ed9a8e8d67821b2f2e5fc9/core/src/main/java/gl/provider/AbstractHttpProvider.java#L146-L164)<br>[ProviderConfig.java#L49-L52](https://github.com/generativelayers/framework/blob/538d3f9d246c35ee12ed9a8e8d67821b2f2e5fc9/core/src/main/java/gl/provider/ProviderConfig.java#L49-L52) | Mostly the time |

**Prompt.** The original sends the prompt alone, as one message. GL sends this message before it:

````text
You are a structured data extraction tool for a BDI agent system. You MUST respond strictly in valid JSON format. Do NOT include any conversational introduction, explanation, or markdown formatting (do not wrap in ```json). Output ONLY the raw JSON string. Always keep the exact same keys as the JSON schema.

JSON schema: { "actions": null }
````

It also puts `Input: ` before the prompt and `JSON Response:` after it.

**API key.** The original reads it from the file `../api.key`. GL reads it from the environment variable `OPENAI_API_KEY`.

**Temperature.** The same in both, 0.0.

**Reading the answer.** The original takes the text between ```` ```json ```` and ```` ``` ````. GL reads the JSON field `actions`. GL 0.2.7 drops the quotes inside a list, so the agent puts them back:

```text
[{action:pickup,args:[b]}]   →   [{"action":"pickup","args":["b"]}]
```

**Missing field.** A plan without the field `actions` is not accepted and not carried out. This includes a correct plan that is sent only as a list, `[...]`.

**Bad plans.** GL does not check whether a plan is good. A bad plan that has the field `actions` is still carried out, as in the original.

**Printed text.** The original prints the whole reply of the LLM. The GL version prints only the plan.

**Retries.** The original uses the default of its library, at most 2 retries. GL tries again only when the service answers "too many requests" (HTTP 429), up to 4 times, after 15, 30, 45 and 60 seconds.

**Connection.** The original waits up to 15 seconds to connect, GL up to 30. Both wait up to 60 seconds for the answer.
