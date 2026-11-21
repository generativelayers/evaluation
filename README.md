# Generative Layers evaluations

Evaluations of Generative Layers (GL) **0.2.2**, the version submitted with the paper
*Implementing Generative Resource Layers for BDI Agent Systems*.

Each evaluation is a self-contained folder: its own Jason project (agents, `.mas2j`, `pom.xml`),
its own data, its own results and a `README.md` with the question, the design, the exact steps to
reproduce it and the results. The folders follow the layout of the GL Jason examples
(`jason/acceptance-patterns/pattern-N-.../`).

| Evaluation | Folder | Question |
|---|---|---|
| Kernel overhead | [jason/kernel-overhead](jason/kernel-overhead/) | What time and memory does a governed lifecycle cost a Jason agent, compared with adopting an answer directly? |
| Pattern 1: Simple Validation | [jason/acceptance-patterns/pattern-1-simple-validation](jason/acceptance-patterns/pattern-1-simple-validation/) | How many wrong beliefs does a Jason agent adopt with Pattern 1, compared with adopting LLM answers directly? |
| Pattern 7: Majority Voting | [jason/acceptance-patterns/pattern-7-majority-voting](jason/acceptance-patterns/pattern-7-majority-voting/) | How many wrong beliefs does a Jason agent adopt with Pattern 7, compared with adopting LLM answers directly? |

## Common requirements
- JDK 17 or later and Maven 3.9 or later (the runs used Java 25.0.5 and Maven 3.9.9).
- Internet access for Maven (Jason 3.2.0) and, for the acceptance-pattern evaluations, a Groq API
  key (`GROQ_API_KEY`; the free tier is enough).
- GL 0.2.2 in the local Maven repository. It is included here as `lib/gl-core-0.2.2.jar`
  (sha256 `bd802456b97a23e1892f7a55bb94233ffa393ce456813edc742bb26b8bbc0c9c`, identical to the
  jar built with `mvn clean install` in the supplementary material's `framework/core` folder):

```
mvn install:install-file -Dfile=lib/gl-core-0.2.2.jar -DpomFile=lib/gl-core-0.2.2.pom
```

Then follow the README of the evaluation you want to reproduce.
