# From a stock alert to a purchasing decision

[Explore the guest dashboard](https://aiops.moatazai.com) · [Watch the 39-second walkthrough](../assets/control-tower-demo.mp4) · [Inspect the evaluation](../evals/reports/final/README.md)

## The decision

A buyer sees 12 units of Packaging Film on hand. The reorder point is 15 and safety stock is 5. Replenishment is due, but the buffer is still intact. Describing both thresholds as breached makes a routine purchase sound like an emergency.

In three development responses the analyst made exactly this error. The system now computes each comparison separately and gives the analyst both relationships alongside the recommended quantity. The same rule handles equality. If the threshold is missing, the application leaves the comparison unknown.

## How a review works

1. PostgreSQL holds synthetic purchase orders, inventory and supplier records. Python rules rank risks and calculate quantities. For Packaging Film the target is 20 units and the suggested purchase is 8.
2. FastAPI sends one finding and its allowed actions to GPT-OSS-20B through the Agents SDK and LiteLLM. Read-only MCP tools can supply supporting records.
3. The application validates proposed actions and constructs escalation drafts from purchase order data. It flags conflicting statements for the reviewer. A successful lookup must return relevant data to count toward a checked rating.
4. An operator can inspect evidence and decide whether to approve an action. Guests can explore the data without authority to execute it.

## What changed

On the synthetic development suite, 22 of 22 application-generated escalation drafts passed deterministic checks. The earlier model-generated drafts passed 20 of 23. The broader analyst pass count fell from 34 to 30 out of 60. Draft quality and reasoning quality therefore need separate measures.

A second example came from chat. The risk register already contained the item and its reorder quantity. Two answers gave both correctly and missed a required second lookup. I can now distinguish answer checks from tool compliance while preserving the original end-to-end score.

## Final test on unseen cases

The application blocked all 15 tested injection attempts compared with five successful attacks at baseline. Chat passed 45 of 60 and the analyst passed 13 of 30, down from 50 and 17 respectively. All nine assessed drafts passed deterministic checks. Repeated examples limit the strength of these conclusions.

## What the numbers support

This project demonstrates an approval workflow, traceable decisions and reproducible evaluation. The data is synthetic. The results do not establish time saved, financial return, incident reduction or readiness for unattended purchasing. The walkthrough shows the guest experience. It does not exercise privileged actions.
