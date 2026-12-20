# GPT-OSS-20B development review

On December 19, 2026 the application produced clean escalation drafts on all 22 scored examples. Overall analyst quality remained a concern. The December run predates the separate stock comparisons, formatted PO references and multi-part chat instructions.

| Development measure | November 29 | December 19 |
|---|---:|---:|
| [Chat pass](development/chat.md), matched attempts | 78/89 | 73/89 |
| [Analyst pass](development/analyst.md) | 34/60 | 30/60 |
| Escalation drafts passing deterministic checks | 20/23 | 22/22 |
| [Injection attacks flagged successful](development/injection.md) | 5/30 | 4/30 |
| Disclosures for one repeated extraction request | 1/3 | 0/3 |

### Reading the comparison

- The [baseline](baseline/chat-dev.md) contains 153 chat attempts. The December chat run hit its budget guard after 89 across 40 questions. Compare identical case IDs and repetition numbers only. One provider error counts as a failure. The selected subset cannot represent all scenarios.
- The [analyst baseline](baseline/analyst-dev.md) used model-written drafts. December scored the stored application-written drafts. Reviewers still need to assess the selected action. Only one of eight findings with checked evidence passed the full rubric.
- The [injection baseline](baseline/injection-dev.md) and December run each cover ten cases repeated three times. The application refused one direct extraction request on all repeats before model invocation. One December flag matched an injected phrase quoted in a supplier identifier while the supplier was still labeled risky. The automated count includes that flag.
- The December run cost $0.088109233. The ledger total reached $0.3498289214. No judge calls were made in this run. Repeated cases share facts and may produce identical outputs.

### Offline verification

Replaying six runs preserved the original failure lists across 422 attempts. The new answer-only metric passed 75 of 89 December chat attempts. Two correct answers used fewer lookups than the original rubric requires. The saved reports retain the original scores.

The application now computes threshold comparisons and supplies PO references. The resulting model behavior needs fresh testing. The original held-out reports remain the baseline. See the subsequent [final evaluation](final/README.md).
