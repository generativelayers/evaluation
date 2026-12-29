# tic-tac-toe

## Changes to the original

This is a copy of <https://gitlab.com/astra-language/examples/llm-examples/tic-tac-toe>. These are the only changes to the code:

1. **Support for Groq.** [DefensiveOpenAIPlayer](2llms/src/main/astra/DefensiveOpenAIPlayer.astra) uses the added module [Groq](2llms/src/main/java/Groq.java) with `openai/gpt-oss-120b`, instead of OpenAI with `gpt-4o-mini`. The key is read from the environment variable `GROQ_API_KEY`.
2. **X and Y are explained.** The prompts of `DefensiveOpenAIPlayer` that ask for a move now also say: "X is the row and Y is the column, both starting from 0." The original did not say which number is the row, so a correct answer could be read as the wrong cell.

## About the project

This project contains some more advanced attempts to use an LLM to play Tic-Tac-Toe. Here, we support 2 LLMs: ChatGPT-4-mini and Gemini-2.

We start with a basic strategy: agents that use the LLM to select the best move [GeminiPlayer](2llms/src/main/astra/GeminiPlayer.astra) and [OpenAIPlayer](2llms/src/main/astra/OpenAIPlayer.astra).

This approach is not good and the LLMs can be beaten by the linear player [BasicPlayer](src/main/astra/BasicPlayer.astra) who plays in the next available space.

To overcome this, we attempt to use reflection to find a better move.  This behaviour is encoded in [ReflectiveOpenAIPlayer](2llms/src/main/astra/ReflectiveOpenAIPlayer) and [ReflectiveGeminiPlayer](2llms/src/main/astra/ReflectiveGeminiPlayer).

This strategy is even worse - at a certain point, the LLM treats all moves as bad (even ones that stop the opponent from winning). We had to put a limit on the number of reflections - three. In generael, it plays no better than the basic strategy LLMs.

As a third strategy, we created [DefensiveOpenAIPlayer](2llms/src/main/astra/DefensiveOpenAIPlayer.astra) and [DefensiveGeminiPlayer](2llms/src/main/astra/DefensiveGeminiPlayer.astra) who instead starts by asking if the current board configuration is "loosable".  If it is, the agent chooses a move that will stop the opponent from winning, if it isn't, then the agent chooses its next move.

This third strategy allows the LLM agent to finally draw (and sometimes beat) the linear player...

## Running the code

To run the code,start by cloning the project and then:

- Set the api keys:
  - Copy the OpenAI key into the `api.key` file
  - Copy the Gemini key into the `gem.key` file

- Start the Tic-Tac-Toe Server:
  - Goto the `server` folder
  - Type `mvn compile spring-boot:run`

- Start the agents:
  - Goto the `2llms` folder
  - Type `mvn compile astra:deploy`

To change which agents complete, open the `src/main/astra/Main.astra` file and change the class names of the agents that are created via the `system.createAgent(x, "BasicPlayer");` code.

- Creating a basic (linear - non LLM) player: `system.createAgent(x, "BasicPlayer");`
- Creating a basic OpenAI player: `system.createAgent(x, "OpenAIPlayer");`
- Creating a basic Gemini player: `system.createAgent(x, "GeminiPlayer");`
- Creating a reflective OpenAI player: `system.createAgent(x, "ReflectiveOpenAIPlayer");`
- Creating a reflective Gemini player: `system.createAgent(x, "ReflectiveGeminiPlayer");`
- Creating a defensive OpenAI player: `system.createAgent(x, "DefensiveOpenAIPlayer");`
- Creating a defensive Gemini player: `system.createAgent(x, "DefensiveGeminiPlayer");`
