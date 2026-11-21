// Pipeline: start > !bound > !warmed_up > !timed(1..5) > !memory_measured > !shutdown
/**
 * Kernel overhead - Jason (evaluation)
 *
 * Measures, from inside a Jason agent, what a governed lifecycle costs compared with adopting an
 * answer directly as a belief.
 *   direct adoption: +adopted(...)
 *   governed:        gl.call, gl.candidate, gl.get, gl.judge, gl.decide, gl.accept, +adopted_gl(...)
 * GL's built-in offline provider ("fake") returns a fixed reply at once, so no network or model
 * time is included: only GL and the agent's own work are measured.
 *
 * Time: rounds of K direct adoptions followed by K governed lifecycles, timed with .nano_time.
 * Memory: the agent prints phase(...) marks and waits; run.sh reads the used heap after a full
 * garbage collection at each mark (jcmd).
 */

// SETTINGS
warmup_lifecycles(10000).
lifecycles_per_round(10000).
rounds(5).
memory_lifecycles(20000).
phase_wait_ms(15000).

// The prompt of experiment pattern-7-majority-voting for GSM8K test problem 1 (realistic size).
prompt("Solve the following grade-school maths problem. Give only the final numerical answer in the field \"answer\".\n\nProblem: Janet’s ducks lay 16 eggs per day. She eats three for breakfast every morning and bakes muffins for her friends every day with four. She sells the remainder at the farmers' market daily for $2 per fresh duck egg. How much in dollars does she make every day at the farmers' market?").

!start.

// DECOMPOSITION: start only adopts subgoals
+!start
   <- !bound;
      !warmed_up;
      !timed(1);
      !memory_measured;
      !shutdown.

// ACHIEVEMENT: clean exit
+!shutdown
   <- .println(done(kernel_overhead));
      .stopMAS.

// ACHIEVEMENT: bind to GL's offline provider
+!bound
   <- gl.bind("overhead", "fake", "", "", Bid);
      +binding(Bid).

// DECOMPOSITION: warm up the JVM before measuring
+!warmed_up
   :  warmup_lifecycles(K)
   <- !adopted_directly(warmup, 1, K);
      !governed(warmup, 1, K).

// ACHIEVEMENT: all rounds timed
+!timed(R)
   :  rounds(N) & R > N
   <- true.

// ACHIEVEMENT: time one round of direct adoptions and governed lifecycles
+!timed(R)
   :  lifecycles_per_round(K)
   <- .nano_time(T0);
      !adopted_directly(R, 1, K);
      .nano_time(T1);
      !governed(R, 1, K);
      .nano_time(T2);
      .println(round(R, lifecycles(K),
                     direct_us_per_lifecycle((T1 - T0) / K / 1000),
                     governed_us_per_lifecycle((T2 - T1) / K / 1000)));
      !timed(R + 1).

// ACHIEVEMENT: memory marks; run.sh measures the heap at each phase(...) line
+!memory_measured
   :  memory_lifecycles(K) & phase_wait_ms(W)
   <- .println(phase(memory_start, lifecycles(K)));
      .wait(W);
      !adopted_directly(memory, 1, K);
      .println(phase(memory_direct, lifecycles(K)));
      .wait(W);
      !governed(memory, 1, K);
      .println(phase(memory_governed, lifecycles(K)));
      .wait(W).

// ACHIEVEMENT: K direct adoptions done
+!adopted_directly(Tag, I, K)
   :  I > K
   <- true.

// ACHIEVEMENT: adopt the answer as a belief, then the next
+!adopted_directly(Tag, I, K)
   <- +adopted(Tag, I, "test");
      !adopted_directly(Tag, I + 1, K).

// ACHIEVEMENT: K governed lifecycles done
+!governed(Tag, I, K)
   :  I > K
   <- true.

// DECOMPOSITION: governed call, then judge, decide, accept and adopt, then the next
+!governed(Tag, I, K)
   :  binding(Bid) & prompt(Prompt)
   <- .concat(Tag, "-", I, Goal);
      gl.call(Bid, Goal, "llm.answer", "ANSWER", Prompt, "label", "", Rid);
      !candidate_judged(Tag, I, Rid);
      !governed(Tag, I + 1, K).

// ACHIEVEMENT: read the candidate and record an assessment
+!candidate_judged(Tag, I, Rid)
   :  gl.candidate(Rid, Cid) & gl.get(Cid, "label", Label)
   <- gl.judge(Cid, "overhead-assessor", "APPROVE", 0.9, "measurement", _);
      !candidate_accepted(Tag, I, Cid, Label).

// ACHIEVEMENT: admissible > accept and adopt
+!candidate_accepted(Tag, I, Cid, Label)
   :  gl.decide(Cid, "ADMISSIBLE")
   <- gl.accept(Cid, "measurement", _);
      +adopted_gl(Tag, I, Label).

// RECOVERY
-!governed(Tag, I, K)
   <- .println(failed(governed, Tag, I)).
