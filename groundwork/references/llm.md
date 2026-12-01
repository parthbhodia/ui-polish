# LLM features: count what can be counted, check the rest

A model will state things about your users' data that are not true, with full
confidence, and a well-built UI will display them faithfully. Every rule here
comes from a report a real user saw.

## Count in code, tell the model the count

If a number can be computed from the input, compute it. Do not ask the model.

- A report kept saying a 56-word summary was "78 words, too long". Over 90 days
  the stated count was within 3 words of the real one in 2 of 26 reports. The
  fix: count the words in code, send the count to the model as a fact ("56
  words, inside the 75-word limit. It is NOT too long"), and correct the report
  after the model answers.
- A résumé score read off the model moved by about 5 points on byte-identical
  input. The score is now 19 fixed checks counted from the text: same text, same
  score. The model still writes the advice. Keep the model's own number beside
  the counted one if you like, labelled, and let nothing read it.
- **Never compare two numbers produced by different methods.** Stamp each stored
  score with how it was made (`scoreMethod`), and compare or rank only within one
  method. A percentile built over scores from two methods means nothing.

## An example in a prompt is an answer key

The prompt above had shown "78 words: condense to 25-75" as an example issue.
The model wrote 78 in 12 of 27 real reports. Remove examples that contain the
answer's own values. If you need to show the format, use a value that cannot be
mistaken for data, or describe the format in words.

## Providers do not speak the same schema

- One provider takes a strict JSON schema wrapped as `{"name", "schema"}`;
  passing the bare schema got a 400 on every call, which a "graceful" fallback
  hid by moving the work to a vision model that ignored the schema entirely.
  The output came back empty, every time, silently.
- Another provider rejects `additionalProperties` in a response schema. Strip it
  before sending, and test the sanitizer against the schemas you actually ship.
- A provider leg that cannot honour a schema must never be the fallback for a
  call that needs one.
- If a provider is not given the schema at all, put the shape in the prompt in
  words.

## Timeouts and fallbacks

- **One bounded attempt per provider.** A 45 s timeout plus the SDK's default
  retry was 90 s of dead air before the fallback started, the whole latency
  budget. Set `max_retries=0`; the fallback chain is the retry.
- **Make a total failure loud.** When every provider fails, return a distinct
  reason (`no_llm_output`), not the same empty list a model returns when it has
  nothing to say. Otherwise the UI tells users "nothing honest to write about
  your experience" during an outage.
- Separate "the model proposed nothing" from "every proposal was filtered out".
  The second means a validator is too tight; you will want to know which.

## Validators on everything the model writes

- A rewrite must keep the original's numbers and names; reject it if it drops
  them. Read numbers as measurements: a version number ("ASP.NET 6") is not a
  metric, and a name spelled differently ("CAC BANK" vs "CAC Bank") is not
  dropped.
- Drop a rewrite identical to the original after normalizing.
- A tag must match the evidence: "needs a number" is stripped when the line
  already has numbers.
- An issue that contradicts the input ("no metrics" on a résumé with 12) is
  dropped.
- **Validate against what the rule is for, not what is easy to count.** A
  sentence counter rejected compliant rewrites because "U.S." contains periods,
  and an exact two-sentence cap took a whole feature to zero output. Measure the
  drop rate of every validator on real output.

## A model as a judge

- Score, do not veto: a 0-100 score with an anchored rubric lets you ship the
  clean ones and promote the best near-miss with a visible "review" badge, where
  a yes/no killed six of ten useful answers.
- **Fail open.** If the judge is down, ship what the deterministic validators
  passed. A judge outage must not become a product outage.
- **Precision first.** Only a verdict that names an item may drop it; an item
  the judge did not mention ships.
- Keep an environment switch to turn the judge off.

## When the model adds facts

If the product lets a model add figures the user never gave (a "fix all" that
writes "cut costs by 25%"), list every figure the model wrote, each in an edit
box, before the user downloads anything. Mark them in the data (`estimated`), so
a client that cannot show the list never receives them. Models reach for round
percentages (15%, 20%, 25%, 40%); a reader will recognise them.

## Measure before you build on a model's number

Before shipping "your score went up 61 → 84", re-run the same input a few times.
If the spread on unchanged input is as large as the deltas you want to show, the
feature reports noise.

## Evals

Write an eval's checks separately from the product's functions. An eval that
calls the product's own credential detector scored the product's credential bugs
as clean. Use deliberately blunt, independent lists in the eval and accept some
false alarms.

## Log every call

Tool name, user id, model, tokens. Without it a bill cannot be attributed, and
"which feature costs this" becomes a guess.
