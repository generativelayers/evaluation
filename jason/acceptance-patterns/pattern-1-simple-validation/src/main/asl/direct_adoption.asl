// Pipeline: start > !bound > !solved(1..100) > !asked > !answer_adopted > !scored > !handed_over
/**
 * Direct adoption (baseline) - Jason
 *
 * Asks the LLM once per problem and adopts the returned answer field as the belief
 * answer(P, A), as it is: no use of GL's validation, no admissibility check, no acceptance
 * decision. GL is used only to make the call, so that both agents send identical requests.
 */

{ include("gsm8k_first100.asl") }
{ include("evaluation.asl") }

!start.

// DECOMPOSITION: start only adopts subgoals
+!start
   <- !bound;
      !solved(1);
      !scored;
      !handed_over.

// ACHIEVEMENT: bind to the model
+!bound
   :  model(Provider, Model, Config)
   <- gl.bind("direct_adoption", Provider, Model, Config, Bid);
      +binding(Bid).

// ACHIEVEMENT: all problems solved
+!solved(P)
   :  last_problem(L) & P > L
   <- .println(done(direct_adoption)).

// DECOMPOSITION: one call, adopt, next problem
+!solved(P)
   <- !asked(P, 1);
      !answer_adopted(P);
      !solved(P + 1).

// ACHIEVEMENT: adopt the answer field as it is
+!answer_adopted(P)
   :  reply(P, 1, Rid, _) & gl.candidate(Rid, Cid) & gl.get(Cid, "answer", A) & gold(P, G)
   <- +answer(P, A);
      .println(belief(direct_adoption, P, G, A)).

// ACHIEVEMENT: let the Pattern 1 agent start
+!handed_over
   <- .send(simple_validation, achieve, start).

// RECOVERY
-!solved(P)
   :  last_problem(L) & P <= L
   <- .println(failed(direct_adoption, P));
      !solved(P + 1).
