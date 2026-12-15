# Chief of Staff: one person, two lives, one memory (draft one-pager)

Track 2, Persistent Personal Agent.

## Pitch

> Your work tools don't know you promised school pickup, and your family chat doesn't know about
> your investor call. Chief of Staff remembers both, and catches the collision before it happens.

## The problem

Busy people make more promises than they can remember, and the context behind them is scattered.

- **Spoken promises get lost.** "I'll send that by Friday" is said in a meeting and never written down.
- **No context before meetings.** "What did we talk about last time?" means looking unprepared or asking again.
- **What others are waiting on** is the most damaging thing to forget, and no tool tracks it well.
- **Personal details fade.** Preferences, family, how someone likes to work: small things that build trust.
- **Work and personal life collide in the gap.** Work tools only see work, family tools only see family.

## Why an agent, not another app

| Existing tool | Why it falls short |
|---|---|
| To-do list | Holds only what you remembered to write down; no link to who or why |
| Notes app | Holds everything, answers nothing; you search and connect it yourself |
| AI meeting notes | Each meeting is an island; no memory across meetings and people |
| CRM | Sales only, heavy to keep up, no personal context |

The agent connects promises, people and times **across sources and across time**: a knowledge graph.
It also learns from corrections ("No, Sam owns that"), so it becomes more trustworthy over time.

## Persona

A **founder who is also a parent**: investor calls, hires and customers on one side; school pickup,
family plans and a partner who travels on the other. The two lives share one calendar of time
but no shared memory.

## Where and when it's used

| Moment | Where | Device | What happens |
|---|---|---|---|
| Capture | Right after a meeting or chat | Laptop, or voice on the phone | Notes and chats are read; promises are pulled out |
| **Brief** (key moment) | Between meetings, in a cab, at the school gate | **Phone** | "Prep me for tomorrow" in a few lines |
| Nudge and act | During the week | Notification, email, chat | "You promised X by tomorrow. Draft it?" |

## The demo

**Session 1: capture and learn**
- Work notes: "Promised investor Dana the updated deck at our Thursday 3pm call."
- Family chat: Partner: "I'm traveling Thursday, can you do pickup?" Me: "Yes, I've got it."
- A correction: "School pickup is always 3pm on Thursdays."

**Restart the app.** The chat is gone; memory stays.

**Session 2: "Prep me for tomorrow"**
> ⚠️ Conflict: your 3pm call with Dana overlaps the school pickup you promised your partner
> (Thursday 3pm, which you told me last time). You also owe Dana the updated deck.
> Draft: "Hi Dana, could we move to 4pm Thursday? Deck coming by noon."

The graph panel highlights the path: Dana → Thursday 3pm ← Pickup ← Partner.

## How it meets the requirements

| Requirement | How |
|---|---|
| 1. Two small sources | Work meeting notes + family group chat, both fictional |
| 2. Runtime recall | Every brief, conflict check and draft calls Cognee `recall` |
| 3. Fresh start | The conflict depends on the correction made before the restart |
| 4. Entire decision | Candidate: narrowing from a general assistant to the collision moment |
| 5. Load-bearing | Without memory there is no cross-source link and no conflict |

Bonuses that fit: real actions (drafts), memory that learns (corrections), visible memory (graph
panel), ontology (Person, Commitment, Event, Source), Cognee MCP server.

## Scope

| Build | Fake or skip |
|---|---|
| "Prep me for [day or person]" | Real calendar integration (use sample data) |
| Time-overlap conflict detection | Notifications and voice capture |
| One drafted follow-up message | A native phone app (a phone-shaped web page is enough) |
| Graph panel behind each answer | Any personal feature beyond the collision |

Sample data: about 4 work notes and about 8 family chat messages, one planted conflict, plus a few
ordinary commitments so the conflict isn't obvious.

## Risks

- **Conflict detection must be reliable.** Use explicit times in sample data; don't rely on the
  model guessing.
- **Scope creep.** Personal features exist only to set up the collision.
- **Crowded space.** Lead with cross-life, cross-source memory, not "AI assistant for your inbox".
- **Public repo.** Fictional data only; checkpoints include agent transcripts.
- **Time.** Submissions close 4:30 PM. The current memory engine (load, ask, record) carries over;
  data and prompts change.

## Open questions

- Chief of Staff, language Pattern Coach, or coding Pattern Coach? Decide within 30–45 minutes.
- Web page styled as a phone, or a command-line demo?
- Who builds the conflict check, who builds the page?
