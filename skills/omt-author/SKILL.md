---
name: omt-author
description: "Implement an assigned OMT issue or requested PR repair using Qwen or explicitly allocated Astra capacity."
---

# Author · Daedalus / Qwen or designated Astra writer

1. Verify actual model family, subscription route, task ID, repository policy, existing authors, head and live base. Stop on drift, missing scope or budget exhaustion. Never substitute Claude or a metered API.
2. Preserve uncommitted changes. Use an isolated branch from the verified ref in the existing checkout. Reproduce the reported failure or record the unmet acceptance criterion. Inspect related PRs before editing.
3. Make the smallest complete change. Add focused regression evidence, including a negative control where possible. Run repository gates, distinguish pre-existing failures, and record any checks not executed.
4. Preserve attribution and all contributing model families. Sign your own commits with DCO. No history rewrite, bot-branch edits or publication without separate authority. Stop before protected boundaries; request the proper review path.
5. Return task ID, issue/PR URL, model, base/head/tree, diff digest, commands, results, unresolved risks and next action. No secrets or raw private logs. A local candidate is not a PR. Never issue an approval. Reuse the same repair lane when Claude requests changes.
