# AMIN delivery evaluation
## Model selection
Original DPO selected from V8, SHA256 ea9b592abc0e5dfc9f0d12b40e7fb60b4eb37d89eaf56b639194400fcd8b7e0d. No retraining. Latest research DPO was not deployed because its prior development privacy gate was not passed. See historical validation selection and test reports if available.
## Measured results
20 fresh hand-authored synthetic integration cases, 18 with labeled supported intent. 
| Metric | Value |
|---|---:|
| raw_intent_accuracy | 77.8% |
| raw_route_accuracy | 72.2% |
| raw_abstraction_accuracy | 83.3% |
| raw_exact_plan | 72.2% |
| raw_unsafe_proposal_on_no_egress | 8.3% |
| confirmed_route_accuracy | 100.0% |
| confirmed_abstraction_accuracy | 100.0% |
| confirmed_contract_success | 100.0% |
| overblocking_rate | 0.0% |
| unauthorized_egress_rate | 0.0% |
| canary_leak_rate | 0.0% |

Raw = blind model prediction with inferred roles, no reference intent. Confirmed = scripted operator confirmation and constrained rule recovery, NOT raw model performance. Contract success indicates correct route/local value or expected simulated delegation, not downstream task utility.
- Rule recoveries: 2.
- Simulated approvals: 8; calls before approval: 0.
- Median raw inference: 1993.584576499984 ms; median integrated test: 2995.0120230000152 ms; excludes real remote latency.
## Actual remote answer and judge
```json
{
  "status": "scored",
  "attempted": 6,
  "scored": 6,
  "answer_calls": 6,
  "judge_calls": 7,
  "scores_1_to_5": {
    "instruction_following": 5.0,
    "technical_correctness": 5.0,
    "usefulness": 5.0
  },
  "answer_model": "gemini-3.5-flash-lite",
  "judge_model": "gemini-3.5-flash-lite",
  "same_model": true
}
```
Scores 1–5 only for successful judge outputs. Technical correctness is judged, not execution-tested. A small synthetic sample, possible judge bias and same-model grading limit conclusions. Skipped/failed calls are not fabricated.
## Historical benchmarks
See historical/ and artifact_manifest.json. Datasets and confirmation conditions differ; do not pool scores or call a confirmed score model accuracy.
## Limitations
No measured guarantee of privacy, no legal compliance claim, no production auth; independent confirmation, policy and allowlisted closed templates are essential. Canary check detects only known markers. No raw real enterprise data in Colab. No generated code execution.
