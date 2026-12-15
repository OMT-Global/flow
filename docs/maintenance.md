# Three-subscription maintenance

[Coordinator](../skills/omt-maintainer/SKILL.md) · [Author](../skills/omt-author/SKILL.md) · [Independent reviewer](../skills/omt-independent-review/SKILL.md)

This opt-in profile complements [Flow](../FLOW.md). It borrows the separation of coordination, bounded work and serialized publication from [Peter Steinberger's maintainer example](https://github.com/steipete/agent-scripts/tree/ee5f5226/skills/maintainer-orchestrator). Original OMT procedures; no upstream setup, permissions or quota assumptions. Use the reviewed checkout, not a mutable remote skill at dispatch time.

## Try it offline

From the repository root with Python 3.12, timestamp only the synthetic example:

```sh
python3 -c 'import json,time; s=json.load(open("docs/examples/maintenance.json")); s["observed"]=int(time.time()); print(json.dumps(s))' | python3 scripts/flow/plan_maintenance.py
```

Expect Astra to verify demo#8, Qwen to repair other#7 and Claude to review example#12. Nothing is sent. Test with `python3 -B -m unittest discover -s tests -p test_maintenance.py`. The CLI reads JSON on stdin and returns JSON proposals and deferred reasons. Invalid snapshots exit nonzero without proposals. It cannot merge, close issues, change settings, buy usage or discover credentials.

## Build a private snapshot

Use the [example](examples/maintenance.json) as the exact field layout. Never commit live input or receipts. The trusted coordinator supplies evidence; the planner does not authenticate claims, measure provider quota, or query GitHub.

- **observed**: oldest observation in Unix seconds, no future dates or data over 300 seconds old. Never refresh a stale timestamp without fetching new evidence. **complete**: true only after reconciling the scoped inventory, holds, active work and budgets. Include each item once. Fold a linked issue into its active PR so it cannot be assigned twice.
- **reservations**: item IDs with active, uncertain or unreconciled receipts. Include those items in the snapshot; unresolved reservations lock their repository even if a new head appears. Also mark the occupied lane busy. Resolve completed receipts before removing the lock.
- **lanes**: astra, qwen, claude. One active task each. Set busy for a running or uncertain assignment. Use nonnegative integer **remaining** and **reserve** in bounded task slots, not tokens or provider percentages. Set remaining to null when no reliable allowance exists. A slot covers one bounded task, not unlimited continuation. Use conservative local caps per subscription window; subtract reservations and completed work, and reduce the cap for provider limits. Never infer a reset from time alone. Example: 3 slots left with 1 reserved allows two serial assignments, not three. Reserve Astra capacity for landing checks and Claude capacity for re-review. No automatic fallback or overage.
- **id**: OMT-Global/repository#number. **head** and **base**: full lowercase commit IDs from live refs, not historical PR base metadata. For an issue use the target tip twice. **state**: issue for an enabled, unclaimed implementation; pr for an eligible review candidate; failed for a confirmed repair; pending for in-flight work or unresolved receipt; hold for everything out of scope, disputed, draft, stacked, blocked or unsafe. Mark unresolved activity pending even if the worker has disconnected. Do not send unknown authorship for implementation without checking custody.
- **writer**: qwen by default; astra only by explicit allocation. **authors**: complete contributing family set (qwen, astra, human, bot; claude or unknown prevents approval). **principals**: contributing GitHub logins including PR opener. Empty lists for new issues. **ci**: green only for proven applicable success, red for an actionable failure, waiting or none otherwise.
- **vote**: null if absent, else a verified effective review with status approved or changes, login, actual model family, head and base. Use only a native vote with authenticated model evidence. Hold unresolved threads or ambiguous/stale blocking reviews. A fix needs new validation; stale approvals trigger fresh review. The only approval eligible for coordinator verification is independent athena-omt on Claude.
- Resolve holds before classification. Proposals sort by verification, repair, review and then new issues. One proposal per repository; pending items lock their repository. Independent repositories may progress together. A verify proposal means inspect the gate, never merge automatically.

## Operate without duplicate work

Run on a changed queue, worker completion, or verified capacity change. One coordinator must reserve the returned receipt and budget in private durable storage before dispatch; the planner itself is stateless. Treat a repeated key as reconciliation, not another send. Store the task ID, owner, timestamps, pins, model provenance and artifact hashes. Correlate a completed reply and verify the actual artifact. If a distinct failure recurs at identical refs, require a recorded disposition before starting a new attempt. Preserve checks and deployment holds even when capacity is available. If Claude is unavailable or contributed, wait for an authorized independent reviewer; do not lower the bar.
