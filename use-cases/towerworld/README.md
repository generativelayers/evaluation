# Towerworld with Generative Layers

- [`astra-langchain4j/`](astra-langchain4j): the original by Rem Collier, unchanged, from [towerworld](https://gitlab.com/astra-language/examples/llm-examples/towerworld), commit `4142392`.
- [`gl/`](gl): the same agent with Generative Layers (GL), `generative-layers-core` 0.2.7.

The GL version does the same as the original. Only the call to the LLM goes through GL. All differences are listed below. In the code, `-` is the original and `+` is the version with GL.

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

**3. New beliefs**

```diff
+         formula binding(string);
+         formula accepted(string);
```

**4. Set up the LLM**

```diff
-         OpenAIAgent::!initialize("../api.key",[temperature(0.0)]);
+         +binding(gl.bind("main", "openai", "gpt-4o-mini", "temperature=0.0"));
```

**5. The rule needs the binding**

```diff
-     rule +!tower(list L) : template(CompositeTemplate template) {
+     rule +!tower(list L) : template(CompositeTemplate template) & binding(string bid) {
```

**6. Ask for a plan**

```diff
-         model.chat(template, string reply);
-
-         C.println(reply);
-
-         ResponseTemplate response = templater.createResponseTemplate("```json${json}```");
-         templater.inferBindings(response, reply);
-         string X = templater.getBinding(response, "json");
+         !deliberated(gl.call(bid, "tower", "llm.answer", "ANSWER",
+             question.text(template), "actions", ""));
+         ?accepted(string cid);
+
+         // GL drops the quotes inside a list, so they are put back
+         string X = strings.replaceAll(gl.get(cid, "actions"), "[a-zA-Z0-9]+", "\"$0\"");
+         C.println(X);
```

**7. Accept or reject the answer (new rules)**

GL holds the answer as a candidate and checks only that the requested fields are there. The agent uses the answer only if it has accepted it.

```diff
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

**Rejected answer.** A plan without the field `actions` is rejected and not carried out. This includes a correct plan that is sent only as a list, `[...]`.

**Bad plans.** GL does not check whether a plan is good. A bad plan that has the field `actions` is still carried out, as in the original.

**Printed text.** The original prints the whole reply of the LLM. The GL version prints only the plan and a `[TRACE]` line.

**Retries.** The original uses the default of its library, at most 2 retries. GL tries again only when the service answers "too many requests" (HTTP 429), up to 4 times, after 15, 30, 45 and 60 seconds.

**Connection.** The original waits up to 15 seconds to connect, GL up to 30. Both wait up to 60 seconds for the answer.

## Licence

The files copied from the original are under the MIT licence of their author, see [`LICENSE`](astra-langchain4j/LICENSE).
