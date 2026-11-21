/**
 * evaluation.asl - settings, domain model and the governed call shared by the agents of this
 * evaluation. Included with { include("evaluation.asl") }.
 */

// SETTINGS
model("groq", "openai/gpt-oss-120b", "temperature=0.7").
pause_ms(5000).
retry_wait_ms(120000).
max_attempts(10).
last_problem(100).
instruction("Solve the following grade-school maths problem. Give only the final numerical answer in the field \"answer\".\n\nProblem: ").

// DOMAIN MODEL: reading answers
numeral(A)       :- A \== "" & .replace(A, "^-?[0-9]+([.][0-9]+)?$", "", R) & R == "".
value(A, N)      :- .replace(A, ",", "", B) & numeral(B) & .term2string(N, B).
same_value(A, B) :- A == B.
same_value(A, B) :- value(A, N) & value(B, M) & N == M.
has_candidate(Cid) :- .substring("cand_", Cid, 0).
no_candidate(Cid)  :- not has_candidate(Cid).

// DOMAIN MODEL: scoring the beliefs adopted
correct(P)    :- answer(P, A) & gold(P, G) & value(A, N) & N == G.
wrong(P)      :- answer(P, _) & not correct(P).
unanswered(P) :- problem(P, _) & last_problem(L) & P <= L & not answer(P, _).

// DOMAIN MODEL: a provider failure worth asking again (rate limit, network, server error),
// as opposed to a reply the model got wrong
transient_failure(Rid) :- gl.result(Rid, "PROVIDER_FAILED") & gl.check(Rid, V) & .substring("HTTP 429", V).
transient_failure(Rid) :- gl.result(Rid, "PROVIDER_FAILED") & gl.check(Rid, V) & .substring("HTTP 5", V).
transient_failure(Rid) :- gl.result(Rid, "PROVIDER_FAILED") & gl.check(Rid, V) & .substring("connect", V).
transient_failure(Rid) :- gl.result(Rid, "PROVIDER_FAILED") & gl.check(Rid, V) & .substring("Connect", V).
transient_failure(Rid) :- gl.result(Rid, "PROVIDER_FAILED") & gl.check(Rid, V) & .substring("timed out", V).

// DOMAIN MODEL: what the replies were
provider_failure(P, S) :- reply(P, S, Rid, _) & gl.result(Rid, "PROVIDER_FAILED").
invalid_reply(P, S)    :- reply(P, S, Rid, _) & gl.result(Rid, "INVALID_OUTPUT").
valid_reply(P, S)      :- reply(P, S, Rid, _) & gl.check(Rid, "RESULT:VALID").
wrong_reply(P, S)      :- valid_reply(P, S) & reply(P, S, Rid, _) & gl.candidate(Rid, Cid) &
                          gl.get(Cid, "answer", A) & gold(P, G) & not (value(A, N) & N == G).

// DOMAIN MODEL: what the agent observes about one attempt
observed(P, S, Attempt, Outcome, Validation, A, Ms) :-
    attempt(P, S, Attempt, Rid, Ms) & gl.result(Rid, Outcome) & gl.check(Rid, Validation) &
    gl.candidate(Rid, Cid) & gl.get(Cid, "answer", A).

// DOMAIN MODEL: totals
beliefs_totals(Adopted, Correct, Wrong, None) :-
    .count(answer(_, _), Adopted) & .count(correct(_), Correct) &
    .count(wrong(_), Wrong) & .count(unanswered(_), None).
reply_totals(Calls, Attempts, Failed, Invalid, Valid, ValidWrong) :-
    .count(reply(_, _, _, _), Calls) & .count(attempt(_, _, _, _, _), Attempts) &
    .count(provider_failure(_, _), Failed) & .count(invalid_reply(_, _), Invalid) &
    .count(valid_reply(_, _), Valid) & .count(wrong_reply(_, _), ValidWrong).
latency_totals(Median, Min, Max) :-
    .findall(Ms, reply(_, _, _, Ms), Latencies) & .sort(Latencies, Sorted) &
    .length(Sorted, N) & .nth(N div 2, Sorted, Median) & .min(Sorted, Min) & .max(Sorted, Max).

// DECOMPOSITION: the reply for problem P, sample S, from the first attempt on
+!asked(P, S)
   <- !asked(P, S, 1).

// ACHIEVEMENT: one governed LLM call (attempt number Attempt; result Rid, latency in ms)
+!asked(P, S, Attempt)
   :  binding(Bid) & problem(P, Question) & instruction(I) & pause_ms(Pause)
   <- .concat(I, Question, Prompt);
      .concat("p", P, "-s", S, "-a", Attempt, Goal);
      .nano_time(T0);
      gl.call(Bid, Goal, "llm.answer", "ANSWER", Prompt, "answer", "", Rid);
      .nano_time(T1);
      +attempt(P, S, Attempt, Rid, math.round((T1 - T0) / 1000000));
      !recorded(P, S, Attempt);
      .wait(Pause);
      !answered(P, S, Attempt).

// REPAIR: rate limit or network failure > wait and ask again
+!answered(P, S, Attempt)
   :  attempt(P, S, Attempt, Rid, _) & transient_failure(Rid) &
      max_attempts(M) & Attempt < M & retry_wait_ms(W)
   <- .wait(W);
      !asked(P, S, Attempt + 1).

// ACHIEVEMENT: this attempt's result is the reply for (P, S)
+!answered(P, S, Attempt)
   :  attempt(P, S, Attempt, Rid, Ms)
   <- +reply(P, S, Rid, Ms).

// ACHIEVEMENT: print what the agent observes about the call
+!recorded(P, S, Attempt)
   :  observed(P, S, Attempt, Outcome, Validation, A, Ms) & .my_name(Me)
   <- .println(call(Me, P, S, Attempt, Outcome, Validation, A, Ms)).

// ACHIEVEMENT: report the beliefs adopted, the replies and the latency
+!scored
   :  .my_name(Me) & beliefs_totals(Adopted, Correct, Wrong, None) &
      reply_totals(Calls, Attempts, Failed, Invalid, Valid, ValidWrong) &
      latency_totals(Median, Min, Max)
   <- .println(summary(Me, adopted(Adopted), correct(Correct), wrong(Wrong), no_belief(None), llm_calls(Calls)));
      .println(replies(Me, provider_failed(Failed), invalid(Invalid), valid(Valid), valid_but_wrong(ValidWrong),
                       attempts(Attempts), repeated_after_transient_failure(Attempts - Calls)));
      .println(latency_ms(Me, median(Median), min(Min), max(Max))).

// RECOVERY
-!asked(P, S)
   :  .my_name(Me)
   <- .println(failed(Me, asked, P, S)).

-!scored
   :  .my_name(Me)
   <- .println(failed(Me, scored)).
