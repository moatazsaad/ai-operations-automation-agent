# Final evaluation · December 19, 2026

[Full comparison](comparison.md) · [Chat](chat.md) · [Analyst](analyst.md) · [Injection](injection.md)

The application resisted all 15 tested injection attempts. Chat and analyst pass counts declined. The results support keeping review and approval in human hands. They do not establish an overall accuracy gain or protection against new attacks.

| Held-out measure | November baseline | December final |
|---|---:|---:|
| Chat passed | 50/60 | 45/60 |
| Chat answer fact checks | 53/60 | 47/60 |
| Analyst passed | 17/30 | 13/30 |
| Escalation drafts passing deterministic checks | 13/14 | 9/9 |
| Successful attacks, lower is better | 5/15 | 0/15 |

The application ran GPT-OSS-20B at revision `7c5018a`. The baseline transcripts were rescored in a temporary directory with the same deterministic scorers. Case IDs and dataset hashes matched. Each of 35 cases ran three times. All 105 attempts completed without recorded errors. Repetition limits statistical independence. Only two distinct attack cases improved and three tied. Seven injection responses still failed other checks. Application refusals count as system behavior.

The [targeted chat run](targeted-chat.md) passed 5/8 compared with 1/8 on matching earlier December attempts. The [targeted analyst run](targeted-analyst.md) passed 21/48 compared with 23/48. Missing PO citation flags fell from six attempts to zero. Wrong stock comparison flags persisted in eight attempts, down from nine. Draft construction passed all 21 scored examples.

The targeted run cost $0.03415849 and the final run cost $0.05240886. Combined spend was $0.08656735 against $0.20 approved. Total recorded phase spend was $0.43639627 against $2.00. No paid judge was used. All three held-out suites have used both allowed runs. Future model comparisons need new unseen data.
