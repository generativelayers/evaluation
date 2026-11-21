// Pipeline: start > !bound > !solved(1..100) > !voted(1..3) > !vote_recorded > !consensus_reached > !scored
/**
 * Pattern 7: Majority Voting - Jason (evaluation)
 *
 * Asks the LLM three times per problem. Each admissible candidate is a vote. The candidates
 * that form a majority (at least two votes with the same answer) are accepted, the others are
 * rejected, and the majority answer is adopted as the belief answer(P, A). With no majority all
 * candidates are rejected and no belief is adopted. Starts when the direct-adoption agent has
 * finished.
 */

{ include("gsm8k_first100.asl") }
{ include("evaluation.asl") }

// DOMAIN MODEL
agree(A, B) :- A \== "INVALID" & B \== "INVALID" & same_value(A, B).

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
   <- gl.bind("majority_voting", Provider, Model, Config, Bid);
      +binding(Bid).

// ACHIEVEMENT: all problems solved
+!solved(P)
   :  last_problem(L) & P > L
   <- .println(done(majority_voting)).

// DECOMPOSITION: three votes, consensus, next problem
+!solved(P)
   <- !voted(P, 1);
      !voted(P, 2);
      !voted(P, 3);
      !consensus_reached(P);
      !solved(P + 1).

// DECOMPOSITION: cast vote
+!voted(P, S)
   <- !asked(P, S);
      !vote_recorded(P, S).

// ACHIEVEMENT: admissible candidate > its answer is the vote
+!vote_recorded(P, S)
   :  reply(P, S, Rid, _) & gl.candidate(Rid, Cid) & gl.decide(Cid, "ADMISSIBLE") & gl.get(Cid, "answer", A)
   <- +vote(P, S, Cid, A).

// ACHIEVEMENT: not admissible > invalid vote
+!vote_recorded(P, S)
   :  reply(P, S, Rid, _) & gl.candidate(Rid, Cid)
   <- +vote(P, S, Cid, "INVALID").

// ACHIEVEMENT: all three votes agree
+!consensus_reached(P)
   :  vote(P, 1, C1, A1) & vote(P, 2, C2, A2) & vote(P, 3, C3, A3) &
      agree(A1, A2) & agree(A1, A3)
   <- gl.accept(C1, "majority vote", _);
      gl.accept(C2, "majority vote", _);
      gl.accept(C3, "majority vote", _);
      !majority_adopted(P, A1).

// ACHIEVEMENT: votes 1 & 2 match
+!consensus_reached(P)
   :  vote(P, 1, C1, A1) & vote(P, 2, C2, A2) & vote(P, 3, C3, _) &
      agree(A1, A2)
   <- gl.accept(C1, "majority vote", _);
      gl.accept(C2, "majority vote", _);
      !minority_rejected(C3);
      !majority_adopted(P, A1).

// ACHIEVEMENT: votes 1 & 3 match
+!consensus_reached(P)
   :  vote(P, 1, C1, A1) & vote(P, 2, C2, _) & vote(P, 3, C3, A3) &
      agree(A1, A3)
   <- gl.accept(C1, "majority vote", _);
      gl.accept(C3, "majority vote", _);
      !minority_rejected(C2);
      !majority_adopted(P, A1).

// ACHIEVEMENT: votes 2 & 3 match
+!consensus_reached(P)
   :  vote(P, 1, C1, _) & vote(P, 2, C2, A2) & vote(P, 3, C3, A3) &
      agree(A2, A3)
   <- gl.accept(C2, "majority vote", _);
      gl.accept(C3, "majority vote", _);
      !minority_rejected(C1);
      !majority_adopted(P, A2).

// ACHIEVEMENT: no majority consensus
+!consensus_reached(P)
   :  vote(P, 1, C1, _) & vote(P, 2, C2, _) & vote(P, 3, C3, _) & gold(P, G)
   <- !no_majority_rejected(C1);
      !no_majority_rejected(C2);
      !no_majority_rejected(C3);
      .println(no_belief(majority_voting, P, G)).

// ACHIEVEMENT: adopt the majority answer
+!majority_adopted(P, A)
   :  gold(P, G)
   <- +answer(P, A);
      .println(belief(majority_voting, P, G, A)).

// ACHIEVEMENT: reject the vote outside the majority
+!minority_rejected(Cid)
   :  has_candidate(Cid)
   <- gl.reject(Cid, "not the majority answer", _).

// SERENDIPITY: no candidate to reject (the provider call failed)
+!minority_rejected(Cid)
   :  no_candidate(Cid).

// ACHIEVEMENT: reject when there is no majority
+!no_majority_rejected(Cid)
   :  has_candidate(Cid)
   <- gl.reject(Cid, "no majority consensus", _).

// SERENDIPITY: no candidate to reject (the provider call failed)
+!no_majority_rejected(Cid)
   :  no_candidate(Cid).

// RECOVERY
-!solved(P)
   :  last_problem(L) & P <= L
   <- .println(failed(majority_voting, P));
      !solved(P + 1).
