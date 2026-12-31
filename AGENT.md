# How AMIN handles a CSV request

The Arabic web app runs on the user's device. A user selects a CSV and describes a task. The local model proposes a plan. The user independently selects the task and confirms the column roles. A validator checks the confirmed plan before the agent can calculate a result or show a prompt.

## Inputs and decisions

- **Local profiling.** The app identifies candidate column roles from headers and types. It assigns aliases in column order, such as c0 and c1. It keeps unassigned columns private and prevents mapping identifier-like headers. The planner receives the local request, alias roles, policy and a sample-size flag.
- **Planning.** Qwen2.5-1.5B-Instruct uses the selected DPO adapter. The model can make mistakes. If its plan differs from a valid confirmed task, the validator uses a deterministic plan based on the confirmation. If confirmation is missing, the agent requests clarification.
- **Execution.** The local site computes the mean or missing count. Other supported requests produce a preview that the user can copy. No prompt goes to a provider from this site. It never runs generated code.
- **Recurring analysis.** SQLite stores a workflow name, selected column mapping, operations and version metadata. A changed schema requires confirmation before reuse. The database stays outside Git.

## Nine supported tasks

| Task | Result |
| --- | --- |
| Mean, missing count | Local numeric result |
| Mean code, timestamp audit code, regression code | Prompt with aliases and field types |
| Missing data advice | Missing-rate band for at least ten rows |
| Test fixture | Fictional values from a fixed template |
| Outlier detection method | General question without observations |
| Share raw records | Blocked |

## Reproducing the results

[AMIN.ipynb](AMIN.ipynb) demonstrates the actual policy and execution graph on the fictional [energy files](demo/). Its portable path has no model dependency. It reads the saved model measurements separately. The saved notebook run uses the released DPO adapter on Apple Silicon. See [SETUP.md](SETUP.md) for the dependencies and the base model.

[Mac results](mac_results/summary.json) record 15 correct raw intent predictions among 18 labeled cases. All 20 synthetic cases met the workflow contract with scripted confirmation and rule recovery. The harness simulated eight external calls. The [CUDA evaluation](reports/evaluation_report.md) used a different quantization. Gemini generated and graded answers for six synthetic cases in a separate evaluation. Same-model grading and the small sample limit the conclusions.

## Limits

This single-user prototype covers nine tasks and a fixed set of templates. It cannot guarantee privacy for arbitrary data or all sensitive headers. Review column mappings and every preview. Use only synthetic files in hosted notebooks. Do not expose the service on a public network. See the [model card](MODEL_CARD.md).

## Notebook tools

The final notebook section adds a document lookup and a numerical tool for the demo CSV. It splits [the guide](POLICY.md) into sections and ranks them by cosine similarity of pooled local Qwen hidden states. It uses no hosted embeddings. The model chooses a tool or declines each clause. The loop processes up to three clauses, and Pydantic validates the final JSON. This limited English example is separate from the Arabic site. Similarity ranking can return an unrelated section, so the user should check the cited text.
