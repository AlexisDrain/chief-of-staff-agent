# Decisions

What was tried, what was learned and what changed. Checkpoint IDs can be opened with
`entire checkpoint explain <id>`.

## Give each question its own session (2026-12-15)

- **Tried:** `ask` called Cognee's `recall` without a session ID. Checkpoint `01M9XM458KG55B8FAWVSC2AD1F`.
- **Learned:** during the restart test, a new process answered "Earlier I said you had no
  Subsets attempt". Cognee saves every question and answer in one shared default session and
  adds them to later questions. The right answer could have come from that chat history, so
  the test did not prove that the stored attempts were being recalled.
- **Changed:** every question now gets a session ID of its own. The restart test was run again
  with a new attempt (Permutations): unknown before `record`, recalled by a new process after it.
  Checkpoint `01M9XMHZ2WEXFP0Q25CCEJPFFE`.

## Turn off Cognee's automatic feedback detection (2026-12-15)

- **Tried:** Cognee's default settings. Checkpoint `01M9XM458KG55B8FAWVSC2AD1F`.
- **Learned:** every `ask` made two extra model calls that failed. Anthropic rejected the
  answer format Cognee asked for ("'discriminator' is not supported"). Answers still came back,
  so only a vague LiteLLM notice showed.
- **Changed:** `AUTO_FEEDBACK` is off, and the learner's feedback is saved with
  `record feedback`. Checkpoint `01M9XMHZ2WEXFP0Q25CCEJPFFE`.

## Name attempts instead of counting them (2026-12-15)

- **Tried:** a coaching prompt that said nothing about totals.
- **Learned:** the coach said "all four" binary search problems were solved alone. The sample
  data has three.
- **Changed:** the prompt asks for attempts by name, not totals. The answers checked since then
  gave no totals, but a prompt does not guarantee it. Checkpoint `01M9XMHZ2WEXFP0Q25CCEJPFFE`.

## Show what the answer names, not only what Cognee cites (2026-12-15)

- **Tried:** the page listed only the stored items Cognee gave as evidence for an answer.
  Checkpoint `01M9XQRC1G7SBZ3R1ZKV4AT7MZ`.
- **Learned:** Cognee picks at most five items, by the words they share with the answer. With six
  items stored, an answer used the learner's feedback ("drawings help") and the list left it out.
  Every recorded attempt is one more item, so more would go missing over time.
- **Changed:** a stored attempt or topic note is also shown when the answer names its title.
  Feedback has no title to look for, so it can still be missing from the list.
