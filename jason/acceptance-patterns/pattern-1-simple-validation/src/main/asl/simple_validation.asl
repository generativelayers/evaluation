// Pipeline: start > !bound > !solved(1..100) > !asked > !deliberated > !accepted_candidate | !rejected_candidate > !scored
/**
 * Pattern 1: Simple Validation - Jason (evaluation)
 *
 * Asks the LLM once per problem. An admissible candidate (one that passed GL's structural
 * validation) is accepted and its answer adopted as the belief answer(P, A); any other
 * candidate is rejected and no belief is adopted. The content is not checked. Starts when the
 * direct-adoption agent has finished.
 */

{ include("gsm8k_first100.asl") }
{ include("evaluation.asl") }

// DECOMPOSITION: start only adopts subgoals
+!start
   <- !bound;
      !solved(1);
      !scored;
      !shutdown.

// ACHIEVEMENT: clean exit
+!shutdown
   <- .stopMAS.

// ACHIEVEMENT: bind to the model
+!bound
   :  model(Provider, Model, Config)
   <- gl.bind("simple_validation", Provider, Model, Config, Bid);
      +binding(Bid).

// ACHIEVEMENT: all problems solved
+!solved(P)
   :  last_problem(L) & P > L
   <- .println(done(simple_validation)).

// DECOMPOSITION: one call, deliberate, next problem
+!solved(P)
   <- !asked(P, 1);
      !deliberated(P);
      !solved(P + 1).

// DECOMPOSITION: admissible > accept
+!deliberated(P)
   :  reply(P, 1, Rid, _) & gl.candidate(Rid, Cid) & gl.decide(Cid, "ADMISSIBLE")
   <- !accepted_candidate(P, Cid).

// DECOMPOSITION: not admissible > reject
+!deliberated(P)
   :  reply(P, 1, Rid, _) & gl.candidate(Rid, Cid)
   <- !rejected_candidate(P, Cid).

// ACHIEVEMENT: accept and adopt the answer
+!accepted_candidate(P, Cid)
   :  gl.get(Cid, "answer", A) & gold(P, G)
   <- gl.accept(Cid, "valid answer", _);
      +answer(P, A);
      .println(belief(simple_validation, P, G, A)).

// ACHIEVEMENT: reject, adopt nothing - candidate exists
+!rejected_candidate(P, Cid)
   :  has_candidate(Cid) & gold(P, G)
   <- gl.reject(Cid, "failed validation", _);
      .println(no_belief(simple_validation, P, G)).

// ACHIEVEMENT: adopt nothing - no candidate (the provider call failed)
+!rejected_candidate(P, Cid)
   :  no_candidate(Cid) & gold(P, G)
   <- .println(no_belief(simple_validation, P, G)).

// RECOVERY
-!solved(P)
   :  last_problem(L) & P <= L
   <- .println(failed(simple_validation, P));
      !solved(P + 1).
