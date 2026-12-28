# A request, from the words to the answer

Everything in this page is in `guest/ask.py`, unless it says otherwise.

```mermaid
sequenceDiagram
  actor U as User
  participant D as deck.py
  participant A as ask.py
  participant C as Claude Code
  participant M as MCP servers
  U->>D: types a request
  D->>A: hands it over
  alt Claude is busy
    A->>A: puts it in queue.json
  else free
    A->>C: pastes it into tmux, presses Enter
  end
  C->>A: hook UserPromptSubmit
  A-->>C: time, open windows, notes about the user, open questions
  loop each step
    C->>A: hook PreToolUse
    A-->>C: go on, or: not without a yes
    C->>M: uses the tool
    A->>D: writes the step into the state file
  end
  C->>A: hook Stop, with the answer
  A->>D: status "complete", and a line in the log
  D->>U: shows the answer
```

## Why it is typed into a terminal
Claude Code runs as it does for anyone: interactive, with its own conversation, tools, compaction and sign-in. `ask.py` pastes the text with `tmux load-buffer` and
`paste-buffer`. All that comes back comes through [hooks](https://code.claude.com/docs/en/hooks): Claude Code runs `ask --hook` at each event and passes it JSON. Nothing reads the terminal's picture.

A paste can get lost, for example while Claude is just starting. So `send()` waits until the hook reports the request, types it a second time if nothing comes, and
then puts it back at the head of the line. `arrived()` recognises a second copy and blocks it, so that nothing is done twice. A routine that can't be
seen to start is stopped and reported, not repeated: it may have written to someone already.

## The state
`furball-state` in `$XDG_RUNTIME_DIR` is the one file that says what is going on. Every change goes through `change()`, which holds a lock: hooks of parallel tool calls run at the same time.

| Field | Meaning |
|---|---|
| `flight` | The number of the request. A finished one is a line in `~/.local/state/furball/flights.jsonl` |
| `status` | `flying`, `complete`, `aborted`, `moved` (goes on after a restart) or `erased` |
| `question`, `title`, `reply`, `files` | What was asked, its short name, the answer, the files handed over |
| `events`, `step` | The steps with their times, and the one now |
| `waiting` | The question Claude asked: its text, the choices, and which of them is the yes |
| `left` | Up to four earlier questions that are still open |
| `approved` | A yes that is not used yet |
| `talk` | Which of the two conversations it belongs to |

The deck looks at this file about three times a second and draws what it says. It can be restarted at any moment without losing anything.

## The queue
What is asked while Claude works, waits in `queue.json`. Once a second, `pump()` in `face/state.py` starts the next one if Claude is free and the user isn't typing.
An open question holds the queue up for a short time only. A routine waits until mouse and keyboard have been still for 45 seconds (for at most half an hour), so it doesn't take the mouse from someone.

Something added to a request under way goes to Claude at once and joins it. Claude can put it in the queue itself with the tool `later`, if it is a separate job.

## A yes
Claude asks with the tool `ask_user`: one question, up to four choices, and in `approves` the one choice that counts as the yes. It then ends its turn.
The next message from the user is checked by `agreed()`:

- a click on that choice is a yes, a click on another is not;
- typed words count only if they are short, begin with a yes, and hold no condition, no negation and no question ("yes, but change the date" is not a yes);
- a request that started by itself is never an answer.

A yes sets `approved`, which `held()` and `use_up()` spend on **one** action. Which tools need it is described in [Security](security.md#the-yes).

## Two conversations
The user's conversation is long and knows a lot, and every step reads it again. Routines would make it longer and pay for all of it, so they run in a second Claude Code, in the tmux session `routine`.

- It is started when needed. Several messages for the same routine shortly after one another share a conversation; otherwise each run begins a new one.
- After 15 minutes of rest it is put away. If the user answers a question it asked, that same conversation is opened again.
- Only one of the two works at a time.
- Each is told in a few lines what the other did lately (`elsewhere()`), and can read a whole answer with `ask --flight NUMBER`.

## Keeping the context small
- Claude Code compacts the conversation at 150,000 tokens. A hook adds what must survive that: open questions, approvals, names, dates and prices.
- The finer rules are in three guides (`guest/guides/`). A conversation gets each one once, when the work calls for it, and again after compacting.
- Connected accounts with more than 60 tools that were never used are left out (`lighten()`).
- Their tools are loaded only when Claude looks for them; Furball's own are always there.

## After a crash or restart
`furball-agent` starts Claude Code again with the same conversation. `recover()` finds a request that was cut off and puts it first in line, once, with a note to check what
was done already.
