# Tic-Tac-Toe with Generative Layers

The Tic-Tac-Toe example of `astra-langchain4j` with **Generative Layers (GL)**, `generative-layers-core` 0.2.7.

The original is in [`astra-langchain4j/`](astra-langchain4j), unchanged. It is by Rem Collier: [tic-tac-toe](https://gitlab.com/astra-language/examples/llm-examples/tic-tac-toe), commit `4c4e606`.

The version with GL is in [`gl/`](gl). It does the same as the original. Only the call to the LLM goes through GL. The prompt texts in the agent are identical.

## Differences

Changed file: `DefensiveOpenAIPlayer.astra`. `Main`, `AbstractPlayer`, `BasicPlayer` and `Shared` are exact copies. The other players of the original are not copied, because `Main` does not start them.

**Ask for a move**

```
// astra-langchain4j
model.chat(template, string reply);
ResponseTemplate response = templater.createResponseTemplate("**Play ${player} at ${x}, ${y}**");
templater.addBinding(response, "player", token);
templater.inferBindings(response, reply);
row = M.intValue(templater.getBinding(response, "x"));
column = M.intValue(templater.getBinding(response, "y"));

// with GL
string cid = gl.candidate(gl.call(bid, "location", "llm.answer", "ANSWER", templater.toString(template), "x,y", ""));
!deliberated(cid);
row = M.intValue(gl.get(cid, "x"));
column = M.intValue(gl.get(cid, "y"));
```

**Ask "Can I lose the game?"**

```
// astra-langchain4j
model.chat(template, string reply);
ResponseTemplate response = templater.createResponseTemplate("**Result ${answer}**");
templater.inferBindings(response, reply);
string answer = templater.getBinding(response, "answer");

// with GL
string cid = gl.candidate(gl.call(bid, "loosable", "llm.answer", "ANSWER", templater.toString(template), "answer", ""));
!deliberated(cid);
string answer = gl.get(cid, "answer");
```

**Temperature.** The original sets none, so the default of OpenAI applies. GL always sends one, so it is set to that default, 1.0.

**Set up the LLM.** The agent no longer extends `OpenAIAgent`. It uses the module `gl.astra.GL` and keeps the binding as a belief.

```
// astra-langchain4j
OpenAIAgent::!initialize("../api.key");

// with GL
+binding(gl.bind("p2", "openai", "gpt-4o-mini", "temperature=1.0"));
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

GL does not check here whether a move is good. A bad move that has `x` and `y` is still played, as in the original.

**What GL adds to the prompt.** GL sends its own instructions before the prompt, which ask for the answer as JSON with the requested fields. It also puts `Input:` before the prompt and `JSON Response:` after it.

**Busy service.** If the LLM service answers "too many requests", GL tries again up to 4 times, after 15, 30, 45 and 60 seconds. The original uses the retries of its own library.

**Build.** `pom.xml` has one more dependency, `generative-layers-core` 0.2.7.

## Licence

The files copied from the original are under the MIT licence of their author, see [`LICENSE`](astra-langchain4j/LICENSE).
