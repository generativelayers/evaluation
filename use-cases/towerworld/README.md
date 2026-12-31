# Towerworld with Generative Layers

The Towerworld example of `astra-langchain4j` with **Generative Layers (GL)**, `generative-layers-core` 0.2.7.

The original is in [`astra-langchain4j/`](astra-langchain4j), unchanged. It is by Rem Collier: [towerworld](https://gitlab.com/astra-language/examples/llm-examples/towerworld), commit `4142392`.

The version with GL is in [`gl/`](gl). It does the same as the original. Only the call to the LLM goes through GL. The prompt texts in the agent are identical.

## Differences

Changed file: `Main.astra`. New file: `Question.java`.

**Ask for a plan**

```
// astra-langchain4j
model.chat(template, string reply);
C.println(reply);
ResponseTemplate response = templater.createResponseTemplate("```json${json}```");
templater.inferBindings(response, reply);
string X = templater.getBinding(response, "json");

// with GL
string cid = gl.candidate(gl.call(bid, "tower", "llm.answer", "ANSWER", question.text(template), "actions", ""));
!deliberated(cid);
string X = strings.replaceAll(gl.get(cid, "actions"), "[a-zA-Z0-9]+", "\"$0\"");
C.println(X);
```

**Quotes.** GL 0.2.7 drops the quotes inside a list. `strings.replaceAll` puts them back, so that the plan can be read as JSON. For example:

```
[{action:pickup,args:[b]}]   →   [{"action":"pickup","args":["b"]}]
```

**`Question.java`.** It has one method, which returns the prompt as text. GL needs the prompt as text, while the original gives the template to `model.chat`.

**Temperature.** The same as in the original, 0.0.

**Set up the LLM.** The agent no longer extends `OpenAIAgent`. It uses the module `gl.astra.GL` and keeps the binding as a belief.

```
// astra-langchain4j
OpenAIAgent::!initialize("../api.key",[temperature(0.0)]);

// with GL
+binding(gl.bind("main", "openai", "gpt-4o-mini", "temperature=0.0"));
```

**Accept or reject the answer.** GL holds the answer as a candidate and checks that the requested fields are there. The agent uses the answer only after it has accepted it. These two rules are new:

```
rule +!deliberated(string cid) : gl.decide(cid) == "ADMISSIBLE" {
    gl.accept(cid, "admissible output");
    C.println("[TRACE] " + gl.explain(cid));
}

rule +!deliberated(string cid) {
    gl.reject(cid, "failed validation");
    C.println("[TRACE] " + gl.explain(cid));
    S.fail();
}
```

GL does not check here whether a plan is good. A bad plan that has the field `actions` is still carried out, as in the original.

**What GL adds to the prompt.** GL sends its own instructions before the prompt, which ask for the answer as JSON with the requested fields. It also puts `Input:` before the prompt and `JSON Response:` after it.

**Busy service.** If the LLM service answers "too many requests", GL tries again up to 4 times, after 15, 30, 45 and 60 seconds. The original uses the retries of its own library.

**Build.** `pom.xml` has one more dependency, `generative-layers-core` 0.2.7.

## Licence

The files copied from the original are under the MIT licence of their author, see [`LICENSE`](astra-langchain4j/LICENSE).
