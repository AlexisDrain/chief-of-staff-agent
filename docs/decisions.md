# Decisions

What was tried, what was learned and what changed. Checkpoint IDs can be opened with
`entire checkpoint explain <id>`.

Entire linked the first three Chief of Staff commits (`982375c`, `5f4d3c3`, `4406d9d`) to a
Pattern Coach session that was open at the same time. The session that made them is in checkpoint
`01M9XRYEWBWJYKWBYZ6MGX2W3Y`, so the entries below name that one.

## Switch from a coding coach to a Chief of Staff (2026-12-15)

- **Tried:** Pattern Coach, a coding tutor that recalls a learner's attempts. It had a working
  memory core and a page. It continues in its own repo,
  [pattern-coach](https://github.com/AlexisDrain/pattern-coach).
- **Learned:** the memory core did not depend on the subject. Loading two sources, saving something
  new and recalling it in a new process carried over. The [one-pager](chief-of-staff-one-pager.md)
  describes a moment where the answer needs two sources and a correction together, and without
  memory there is no clash to find.
- **Changed:** this repo became the Chief of Staff, narrowed to one moment: prepare a day and catch
  a clash between work and family. The coach's data and prototype were removed here, and the app
  uses its own memory folder. Checkpoint `01M9XRYEWBWJYKWBYZ6MGX2W3Y`.
- **Why this one first:** we finished the Chief of Staff before the coach because it can't work without
  memory. The clash only appears when a work note, a family message and a correction are recalled
  together.

## Let code find the clash, not the model (2026-12-15)

- **Tried:** the model lists commitments with exact quotes. Code looks each quote up in the stored
  text and accepts a time only if the quote contains it.
- **Learned:** the first real run after the correction still reported no clash. Cognee had recalled
  the correction, but our check refused its time and said nothing about it. The likely cause is
  that the model copied "Correction from me:" in front of the words. Our check did not expect that.
- **Changed:** quotes may include the speaker, and the app now says when it refuses a time. The
  clash was found in every run since then. Checkpoint `01M9XRYEWBWJYKWBYZ6MGX2W3Y`.

## Make the live demo faster (2026-12-15)

- **Tried:** each step in a new process, with the model's default effort. A prep took 19 to 21
  seconds, and 26 to 39 with a draft.
- **Learned:** about half of a prep was opening the memory. With memory open, low effort found the
  same commitments and the same clash in about 7 seconds instead of 9 to 12 (two runs of each).
- **Changed:** the page opens the memory before it starts, recall uses low effort, and the clash is
  shown before the draft is written. Checkpoint `01M9XRYEWBWJYKWBYZ6MGX2W3Y`.

## Put sources and the message on the agenda itself (2026-12-15)

- **Tried:** work and family in two lanes beside one line of time, with the stored words in a
  separate list further down.
- **Learned:** two lanes leave no place for a third part of life. Our teammate could not see which
  agenda item the stored words and the message belonged to.
- **Changed:** there is one line of time, and each source's part of life has its own color. A card
  opens its own stored words. A clash is open from the start, with both sources and the message.
- **Also tried:** time running left to right on desktop. Cards of different heights looked uneven, so
  the day runs top to bottom on every screen.

## Open the same memory to Cognee's MCP server (2026-12-15)

- **Tried:** only our own MCP server, which asks the running page.
- **Learned:** Cognee's official server can open our memory folder too. Over standard input it hung
  for a minute on Windows, until its databases ran inside the server process. It also saves to
  Cognee's default dataset, while we used one with our own name.
- **Changed:** we use the default dataset, and `cognee-mcp` starts the official server with our
  settings. An item saved there has no date stamp or domain, so it counts as told by the user. In a
  real run, a dentist visit saved that way clashed with Friday's team lunch. Our own server stays,
  because only it returns checked times and clashes.

## Show the clash in Cognee's graph, and mark what Cognee did not link (2026-12-15)

- **Tried:** reading the day straight from Cognee's graph, expecting the call and the pickup to meet at 3pm.
- **Learned:** the call was linked to 3:00pm. The pickup was linked only to the date, because "always 3pm
  on Thursdays" names no date that Cognee could link. The clash came from our own time check.
- **Changed:** the page draws Cognee's links as they are, adds the missing one dashed, and says that it is
  ours. It uses three columns in order of time, so it also reads on a phone.
  Checkpoint `01M9XZ70RGGEBQ7SHHQQ87XRJ7`.

The entries below are from the coding coach. The first two still apply to this app.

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
  `record feedback`
  (in this app: `correct`). Checkpoint `01M9XMHZ2WEXFP0Q25CCEJPFFE`.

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

## Ask which day "next Friday" means instead of refusing it (2026-12-15)

- **Tried:** every "next <weekday>" was refused, because people mean different days by it. The
  note was saved without a date and never showed on any day.
- **Learned:** people type it all the time ("Dentist next Monday at 3pm" was the first thing tried
  on the page). It is only unclear for a day later in the current week: on a Tuesday, "next Monday"
  is 2026-12-21 either way, but "next Friday" is 2026-12-18 or 2026-12-25.
- **Changed:** code works out both readings (the coming one, and that day in next week, with weeks
  starting on Monday). When they agree, the date is used. When they differ, nothing is saved: the
  page asks "Did you mean Fri, Dec 18 or Fri, Dec 25?" and saves the note with the chosen date, and
  the MCP tool names both dates. "Last <weekday>" is still refused.
  Checkpoint `01M9XXAVBWHJ2DW9G8AJ5GG1TF`.

## Choose an added note's part of life once, when it is saved (2026-12-15)

- **Tried:** added notes were stored only as "correction". At every prep the model chose work,
  family or other for a commitment that only an added note backed up.
- **Learned:** the same note, such as a dentist appointment for a child, could change color between
  preps, and the user never saw what was assumed.
- **Changed:** one short model call chooses the part of life when the note is added (other if it
  fails), and it is stored next to "correction" in the note's node set. Prep uses it for commitments
  backed only by added notes; a source file's part of life still wins. The page and the MCP tool say
  "saved as family". Notes from other apps still fall back to the model's choice at prep.
  Checkpoint `01M9XYBCQW0FW0AWAXKZF0HS6W`.

## Warn when a deadline falls during an event (2026-12-15)

- **Tried:** only two events could clash. A task "by 5pm" needs the user before 5pm, so it was left
  out of the comparison.
- **Learned:** on Wednesday a reply was due at 5pm and an interview started at 5pm, and the page said
  "No clash". That is right, but the user expected a warning: they can't send the reply from the
  interview.
- **Changed:** code finds each task due at an event's start, or inside an event with a known end,
  and the page, the MCP tool and the calendar file give a heads-up. It is not a clash: no red, no
  draft, and the graph is unchanged.
  Checkpoint `01M9Y067HCHQDY3S0WX4FAKA59`.

## Show the user as one node in the day graph (2026-12-15)

- **Tried:** the graph card drew Cognee's graph as stored.
- **Learned:** the user appeared twice, as "me" (from "Me: ..." in the sources) and as "user"
  (often from notes added on the page, "Me to my assistant: ...").
- **Changed:** when the card is drawn, entities named exactly me, i, myself, user or the user become
  one node called You, with all their links and parts of life. Duplicate links and links to itself are
  dropped. Memory is unchanged. The cleaner fix is at the source: the same voice for added notes, or
  a Cognee ontology with one Person "Me".
  Checkpoint `01M9Y09F5YSSJJPE0KZXCDZ9AD`.

## Show everything about one person across days (2026-12-15)

- **Tried:** the graph card showed one day at a time.
- **Learned:** a founder keeps up with people more than with days: investors, hires, customers,
  team and family. Cognee's graph already links people to plans and plans to dates, so one person's
  plans on every day can be read from it without a model.
- **Changed:** choosing a person in the day's graph offers "Everything about" them: their plans on
  any day, the dates, who else is involved, and a summary line, from the graph only. The day view
  works as before. Added after the hackathon submission.
  Checkpoint `01M9Y3KGKAAXSJSXT7PHYZS0WK`.
