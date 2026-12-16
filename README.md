# Chief of Staff

Your work tools don't know you promised school pickup, and your family chat doesn't know about
your investor call. Chief of Staff remembers both and finds the clash before it happens. Memory is
built with [Cognee](https://www.cognee.ai/), and the repo is built with [Entire](https://entire.io/).

All people, meetings and messages in this repo are made up.

## Set up

Needs Python 3.12 and [uv](https://docs.astral.sh/uv/). Copy `.env.example` to `.env` and fill it in.
On Windows, set `PYTHONUTF8=1` first (in PowerShell: `$env:PYTHONUTF8 = "1"`).

```
uv sync
uv run python -m chief_of_staff load
```

`load` remembers two sources: `data/meeting_notes.md` (work) and `data/family_chat.md` (family). It
took about a minute. Memory is kept in `.chief_memory/`, so it survives restarts.

## The demo

The sample data is set in the week of Tuesday 2026-12-15.

1. Start the page with `uv run python -m chief_of_staff web` and open http://127.0.0.1:8000
   (`--port` changes the number).
2. Choose Thursday and press **Prep me**. The school pickup has no time in memory, so the app says
   that it can't check it, and finds no clash.
3. Under **Add something**, save "School pickup is always 3pm on Thursdays".
4. Stop the page with Ctrl+C and start it again. Only the stored memory is left.
5. Prep Thursday again. Now the pickup clashes with the 3pm investor call. The page shows both
   sources, your correction and a message to copy. Nothing is ever sent.
   **How your memory connects this day** shows the same clash in Cognee's graph, in red.
   Choose **Show source** on any other card to see the stored words behind it.

To rehearse again, stop the page and run `uv run python -m chief_of_staff forget`. It removes
everything you added and keeps the two sources. On the page, **Forget** removes one thing you added.

You can also add something new, such as "Pick up my child at 10 pm tomorrow". It is saved with its
date, and the page shows that day right away. "Next Monday" works when it can only mean one day.
When it could mean two, such as "next Friday" on a Tuesday (this week's or next week's), the page
asks which one before saving. Say which day you mean: without one, the page says it will not appear
on any agenda.

The same steps work without the page:

```
uv run python -m chief_of_staff prep thursday
uv run python -m chief_of_staff add "School pickup is always 3pm on Thursdays"
uv run python -m chief_of_staff prep thursday
```

## Use it from other apps

- **Calendar:** after a prep, **Save this day to my calendar** downloads an `.ics` file, which most
  calendar apps can import. Clashes, sources and unknown times are in the notes of each entry.
- **Messages:** copy the suggested message, or use **Share** where the browser offers it and pick your
  messaging app there. You send it yourself.
- **AI apps:** any app that can start a local MCP server can prep a day, add to memory and get the
  suggested message. Keep the page running and give the app this command (`--port` as for the page):

```json
{
  "mcpServers": {
    "chief-of-staff": {
      "command": "uv",
      "args": ["--directory", "/path/to/this/folder", "run", "python", "-m", "chief_of_staff", "mcp"]
    }
  }
}
```

Try it: open the page, then tell the AI app "Add to my Chief of Staff: dentist appointment for Mia
this Friday at 12:30 PM". Within a few seconds the open page moves to Friday and shows the new entry.
Prep Friday, and the dentist clashes with the team lunch. This worked with Claude in a real run. In
Claude Desktop the JSON goes into `claude_desktop_config.json`, and the app has to be restarted.

### Cognee's own MCP server

Cognee's official MCP server can work on the same memory, so any MCP app can save to it and search it
directly. Use the JSON above with `"cognee-mcp"` in place of `"mcp"`. uv downloads the server on
its first start, which is large, and keeps it apart from this project.

Try it: stop the page, and have the app remember "I take Mia to the dentist on Friday 2026-12-18 at
12:30pm". Close the app, start the page and prep Friday. The dentist clashes with the team lunch.

| | `mcp` | `cognee-mcp` |
|---|---|---|
| Made by | this project | Cognee, unchanged |
| Gives | checked days, clashes, a message | `remember`, `recall`, `forget` on all of memory |
| The page | must be running | must be stopped, because one program opens the memory at a time |

Full dates work best there, because "tomorrow" is stored as it was said. Its `forget` tool can delete
everything, so let your app ask you before it uses that one.

## Everything about a person

After a prep, choose a person (or a place) in the "How your memory connects this day" card, then
**Everything about** them. The card shows every plan Cognee linked to them on any day, the times of
those plans with their dates, and who else is involved. A line above it gives how many plans, the
first and last day they are mentioned, and their parts of life. If someone in the last prep is waiting
on you, that is listed too. **Back to** returns to the day.

It reads Cognee's graph directly, with no model call, so it opens at once. It is also at
`/api/person?name=Priya`. "You", "me" and "user" all mean you.

## How it works

1. `prep` asks Cognee's `recall` for the day's commitments. The model lists them with the exact
   sentences that show them.
2. Ordinary code in `chief_of_staff/day.py` checks the list. A commitment without matching stored
   words is left out. A time that is not in those words counts as unknown.
3. The same code compares the times. The model never decides whether there is a clash. Only two
   events can clash. A task due while you are at an event, such as a reply due at 5pm during a 5pm
   interview, gets a heads-up instead: no red and no draft.
4. If there is one, a second `recall` writes a message. Code checks the time it suggests against the
   rest of the day.

The graph card reads Cognee's graph directly, without a model: the times of the day, what Cognee linked
to them, and what those are linked to. Cognee can't link "always 3pm on Thursdays" to a date. When the
clash depends on such a time, the page adds that one link itself and draws it dashed.

Something you add gets its part of life (work, family or other) once, when it is saved: one short
model call chooses it, and it is stored with the note. A commitment from a source file takes that
file's part of life; one backed only by added notes takes the stored one, so its color stays the same
on every prep. Notes saved by another app have none, and the model's choice is used for them.

To add another part of life, put its file in `data/` and add one line to `SOURCES` in
`chief_of_staff/memory.py`. Files use the same layout as the two sample sources.

The tests need no key or network: `uv run python -m unittest discover -s tests`

## Known weak points

- An event without a known end counts only as its starting moment. A pickup at 2:50pm would not
  clash with a call at 3:00pm. The app warns when less than 30 minutes lie between two events, but it
  doesn't know how long any way takes.
- The model still decides what counts as a commitment and on which day it falls. Code checks the
  words and the times, but it can't notice a commitment that the model missed.
- Times written as words, such as "half past three", can't be confirmed and count as unknown.
- An added note's part of life is a model's choice and can't be changed on the page. When unsure, or
  when the model can't be reached, it is saved as other.
- Only plain day words are understood: today, tomorrow, a weekday, "next" with a weekday, or a date
  like 2026-12-31. "Last Friday", "in two weeks" or "the 18th" are saved without a day.
- Only the first clash of a day gets a draft.
- The dots in the calendar and the list shown before a prep come from stored messages and note lines
  that name a day. They are a quick look without a model, so a remark counts as much as a promise,
  and a message without a date is left out.
- Only one program can open the memory at a time, so stop the page before using the other commands.
- With an Opus model, a prep took 7 to 11 seconds on the page, a draft 3 to 5 more, and
  saving a correction 7 to 26.
- The page has no sign-in, so it only answers on this computer.

- The graph shows what Cognee's model extracted, so names can differ from the agenda. The red links are
  matched by words the two have in common.
- On Windows, keep this folder's path short. With a very long one, Cognee's database can't write its
  files and `load` fails.

## Security

- The page answers only on this computer, refuses other host names and other websites' requests, and
  limits the size of everything sent to it.
- Everything from memory or a model is shown as plain text, never as HTML, and the browser is told to run
  only the page's own script.
- The app can't send messages. It only shows a draft. Errors on the page never include settings or keys.
- The key is only in `.env`, which git ignores. Your notes go to the model provider you choose, and
  Cognee's telemetry is off.

We scanned the code and the locked packages with [Snyk](https://snyk.io/) on 2026-12-15:

- **Our code: one warning**, a possible script injection in `page/app.js`, where the page asks which day
  you mean. We checked it: that line adds a button and a space as plain text.
- **Packages: 17 known issues** (2 critical, 5 high, 9 medium, 1 low). All are in packages that Cognee, our
  only direct dependency, brings in. Both critical ones are in `orjson`, and Snyk listed no fixed version.
  `gunicorn` has one, but Cognee 1.6.13 needs an older version.

Choices we made and why are in [docs/decisions.md](docs/decisions.md). The idea is described in
[docs/chief-of-staff-one-pager.md](docs/chief-of-staff-one-pager.md).
