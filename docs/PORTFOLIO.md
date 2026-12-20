# Procurement control tower portfolio notes

## Résumé bullets

- Built a procurement decision-support application with FastAPI, PostgreSQL, Next.js and MCP, combining deterministic risk ranking with AI investigations and human approval.
- Evaluated GPT-OSS-20B across chat, risk analysis and prompt injection, then replayed 422 saved development outcomes to verify scoring changes preserved historical failures.
- Implemented purchase-order-based email drafting and evidence checks. All 22 scored application-generated drafts passed deterministic checks in one synthetic development run, compared with 20 of 23 earlier model-generated drafts.

## Interview walkthrough

**What problem did you choose?** A buyer needs to know whether to reorder, follow up with a supplier or investigate an inconsistency. I gave the buyer a ranked list, access to the underlying records and a decision point before action.

**What did you keep in code?** Risk ranking, quantity calculations, action validation and email construction. The model explains the risk and proposes an allowed next step. I kept the purchase order and supplier details tied to source records.

**What failed?** The analyst confused the reorder point with safety stock. For Packaging Film, 12 was below 15 but above 5. I computed those two relationships independently and added tests for equal and missing values. A prompt can still be ignored, so I retain claim checks and human review.

**How did you evaluate the change?** I separated draft accuracy, explanation quality and tool use. In one development run, just one of eight checked findings passed the full analyst rubric. A relevant lookup alone cannot certify the conclusion. I track failures by case and repetition and used the final held-out run to measure the changes. Successful attacks fell from five to zero in 15 attempts while both overall pass counts declined.

**What would you monitor after launch?** Approval and rejection reasons, false alarms, tool errors, unsupported claims, latency and cost per review. I would measure time to decision with buyers before claiming a productivity gain.
