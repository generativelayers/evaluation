# tic-tac-toe LLM agents

These are basic LLM agents that play Tic-Tac-Toe


## How to Run


## Sample Logs

### Run 1 on 20/05/2025

Neither LLM is able to win...

```
[Scheduler] Processors: 10
SLF4J(W): No SLF4J providers were found.
SLF4J(W): Defaulting to no-operation (NOP) logger implementation
SLF4J(W): See https://www.slf4j.org/codes.html#noProviders for further details.
Web Server started at 9000
[main]Setting up game...
[main]Creating board...
[main]POSTing to: http://localhost:8080/boards
[main]Created Board: http://localhost:8080/boards/game1
SENDING: inform from: main to: [p1] with: configure("X","p2","http://localhost:8080/boards/game1")
[p1]Received Configuration Message
SENDING: inform from: main to: [p2] with: configure("O","p1","http://localhost:8080/boards/game1")
[p2]Received Configuration Message
[p2]creating: p2-base
[p1]creating: p1-base
Creating base artifact: p2
Creating base artifact: p1
Exposing Agent @ Base Uri: http://127.0.0.1:9000/p2
Exposing Agent @ Base Uri: http://127.0.0.1:9000/p1
SENDING: inform from: p1 to: [main] with: configured("X","http://localhost:8080/boards/game1")
SENDING: inform from: p2 to: [main] with: configured("O","http://localhost:8080/boards/game1")
[main]Ready to play....
SENDING: request from: main to: [p1] with: move()
[p1]Connecting to: http://localhost:8080/boards/game1
[p1]board: {"board":[["","",""],["","",""],["","",""]]}
[p1]Thinking...
[p1]Selection: (1/1)


SENDING: request from: p1 to: [p2] with: move()
[p2]Connecting to: http://localhost:8080/boards/game1
[p2]board: {"board":[["","",""],["","X",""],["","",""]]}
[p2]Thinking...
[p2]Selection: (1/2)


SENDING: request from: p2 to: [p1] with: move()
[p1]Connecting to: http://localhost:8080/boards/game1
[p1]board: {"board":[["","",""],["","X","O"],["","",""]]}
[p1]Thinking...
[p1]Selection: (0/0)


SENDING: request from: p1 to: [p2] with: move()
[p2]Connecting to: http://localhost:8080/boards/game1
[p2]board: {"board":[["X","",""],["","X","O"],["","",""]]}
[p2]Thinking...
[p2]Selection: (0/1)


SENDING: request from: p2 to: [p1] with: move()
[p1]Connecting to: http://localhost:8080/boards/game1
[p1]board: {"board":[["X","O",""],["","X","O"],["","",""]]}
[p1]Thinking...
[p1]Selection: (2/0)


SENDING: request from: p1 to: [p2] with: move()
[p2]Connecting to: http://localhost:8080/boards/game1
[p2]board: {"board":[["X","O",""],["","X","O"],["X","",""]]}
[p2]Thinking...
[p2]Selection: (2/1)


SENDING: request from: p2 to: [p1] with: move()
[p1]Connecting to: http://localhost:8080/boards/game1
[p1]board: {"board":[["X","O",""],["","X","O"],["X","O",""]]}
[p1]Thinking...
[p1]Selection: (1/0)


SENDING: request from: p1 to: [p2] with: move()
[p2]Connecting to: http://localhost:8080/boards/game1
[p2]board: {"board":[["X","O",""],["X","X","O"],["X","O",""]]}
[p2]Winner: X
CLOSED
```