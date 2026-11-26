# Claude Code Messaging

A Codex skill and optional local MCP interface for talking to existing Claude Code sessions on the same machine. It discovers sessions, sends messages through Claude's native inbox sockets, and dispatches persistent replies into the owning Codex chat.

[Forgejo](https://git.samhuri.net/sjs/claude-code-messaging) is the primary repository. [GitHub](https://github.com/samsonjs/claude-code-messaging) is an automatic push mirror.

## Install

Requires macOS or Linux, Python 3.10+, and a running Claude Code session with cross-session messaging available. The helper has no third-party Python dependencies.

```sh
jj git clone https://git.samhuri.net/sjs/claude-code-messaging.git \
  "$HOME/Developer/claude-code-messaging"
mkdir -p "$HOME/.codex/skills"
ln -s "$HOME/Developer/claude-code-messaging" \
  "$HOME/.codex/skills/claude-code-messaging"
```

If an older copy is already installed at the destination, move it aside before creating the link. Keeping the installed skill linked to the checkout makes edits available without copying files between directories.

Ask Codex:

> Use $claude-code-messaging to ask the Claude session working on the build for a status update.

The full workflow is in [SKILL.md](SKILL.md). For stable per-chat addresses, Claude-side discovery, MCP tools, lifecycle hooks, and idle-notification limits, see [local integration](references/integration.md). Run `python3 scripts/install.py` to configure the integration; it preserves your existing completion notifier and requires normal hook review.

Claude's `ListAgents` and the CLI's `/peers` command list Claude sessions. This bridge does not register Codex chats there: Codex can start an exchange, and Claude replies with native `SendMessage` by copying the incoming message's `from` address into `to`. Registered chats send their label as `from-name` and their short Codex chat ID as `from-chat`. Claude's current tool instructions describe this reply workflow, and Claude can use its existing messaging tools without installing the Codex skill. The installed Claude-side `codex-chat-messaging` skill lets Claude discover and initiate messages to participating Codex chats.

## Reply lifetime

`send --wait 30` waits in the foreground for up to 30 seconds. Its detached reply receiver stays open after that wait expires, after the first reply, and after the foreground command is interrupted. `--wait 0` returns immediately while retaining a return address.

The send result includes an inbox UUID. Use `read --inbox UUID --unread` to collect later replies without resending the request. Once handled, use `ack --inbox UUID --through SEQ` to save your place across turns. Reading and sending do not acknowledge messages, so a follow-up cannot hide an unread backlog. `read --after CURSOR` remains available for replay.

While collaborating, Codex keeps the active turn open for unfinished work, continues independent work between replies, and uses bounded inbox waits when waiting on Claude. An acknowledgement or a foreground timeout does not finish the exchange. Scheduled polling is an explicit fallback, never an automatic consequence of asking Codex to collaborate or stay awake.

New inboxes automatically start a detached dispatcher when `CODEX_THREAD_ID` and a Codex CLI with the `queue` command are available. It queues replies into the owning chat: idle chats wake promptly. A tracked active turn has up to two minutes from receipt to handle replies. Completion or interruption releases any outstanding wake-up. An owner reading without hooks also gets a bounded handling window for the batch it reads. `receiver_wakes_agent` and `dispatch_status` report whether dispatch is running. `send --no-dispatch` creates a storage-only inbox. Use `dispatch --inbox UUID` from the owning chat to enable an existing inbox without changing its return address. After updating the helper, add `--restart` to replace a running dispatcher and load the new notification format while preserving its address and cursors. Notifications already queued stay in the chat.

Queueing and handling have separate durable journals. A queued reply stays unread until explicitly acknowledged, and restarting dispatch does not queue it again. Replayed frames are deduplicated. Queue errors and uncertain interrupted attempts stop dispatch with their saved messages intact; handle and acknowledge the pending reply before restarting. Bursts are combined into one queued notice for the highest new sequence. Notifications contain only the inbox and sequence reference; `read --unread` returns the complete frames. Codex reports substantive results or blockers and silently ignores notifications for replies already handled. Local acknowledgements do not send courtesy messages back to Claude.

Keep the inbox open for later replies. Close it with `close --inbox UUID` when the person explicitly ends the exchange; this stops both receiver and dispatcher. They remain running until explicitly closed, forcibly terminated, or the machine restarts. Saved messages and acknowledgement positions survive closure. State and logs are kept under `~/.claude-scratchpad/claude-peer-bridge/`, outside the checkout. Set `CLAUDE_PEER_DATA_DIR` to isolate them elsewhere.

Claude replies to the raw `uds:` return address; “Codex” is a display name, not a registered Claude session. Native idle subscriptions are unavailable in both directions: a live test with Claude Code 2.1.299 on 2026-10-15 found its namespace checks refuse subscriptions to the bridge's addresses. The bridge's control handler passes isolated wire tests, but native Claude does not send the subscription. Ordinary messages, discovery, and waking a Codex chat with a reply still work.

Dispatch uses the supported `codex queue` CLI, without a scheduled automation, another chat, or a private desktop socket. Verify automatic consumption on each host with a live peer reply arriving after a final response, without another human message. A running dispatcher alone does not prove host consumption.

Live acceptance passed in Codex desktop on 2026-10-01 with Claude session “Skill fix with Codex” [7a7e6c]. Codex finished at 11:07:12 Vancouver time; Claude's native reply arrived at 11:08:20 and resumed the same chat at 11:08:28 without human input. A separate probe also verified queueing while a turn was active.

## Development

This checkout uses jj. Run the integration tests with:

```sh
python3 scripts/test_claude_peer.py
python3 scripts/test_install.py
uv run --with mcp==2.3.0 python scripts/test_mcp.py
```

Tests exercise real local sockets and CLI processes with isolated session and queue fixtures. They cover reply lifetimes, unread tracking, dispatch routing, deduplication, restarts, uncertain delivery, failures, blocking, closure, notification size, and inbox migration. They never message live Claude or Codex sessions; real host consumption needs the separate live checks above. Forgejo CI runs the same suite.

Push changes to `origin` on Forgejo. Forgejo mirrors updates to GitHub automatically, with an eight-hour fallback sync. The mirror copies repository refs and code; issues and pull requests remain on their respective hosts.

## Protocol references

A round trip using the helper and Claude's native `SendMessage` was verified with Claude Code 2.1.299 on macOS on 2026-10-15. Claude received both messages and replied to the persistent inbox, while confirming Codex was absent from `ListAgents`. The wire format remains an implementation detail that may change with Claude updates.

Live acceptance on 2026-10-15 also verified the MCP path after switching Codex to Approve for me: the next real prompt updated the sender declaration to `prompting`, Claude's Auto session received a fresh token without a hold, and its native replies returned the token and two separate burst messages to the same inbox. Claude independently confirmed discovery contained only the six intentionally registered chats, with distinct identifiers and declared modes in `chats --all`. Reading preserved unread replies; acknowledgement cleared only the handled sequences.

The delayed-reply check also passed: Claude observed this Codex chat become idle at 19:19:28 PDT, sent its one native test message at 19:19:32, and the owning chat resumed at 19:19:34 without human input. Claude used a bounded discovery check to observe idle; this verifies reply-triggered wakeup, not native idle subscriptions.

- [Anthropic's cross-session messaging documentation](https://code.claude.com/docs/en/cross-session-messaging)
- [Independent Go implementation of the socket transport](https://github.com/PeterSR/claude-code-socket-transport)
