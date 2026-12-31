# AMIN Model Card
Base: Qwen/Qwen2.5-1.5B-Instruct; PEFT original DPO adapter restored from V8. SHA256 ea9b592abc0e5dfc9f0d12b40e7fb60b4eb37d89eaf56b639194400fcd8b7e0d. No new training here.
Intended use: local planning for supported CSV analysis tasks, with role/intent confirmation and independent policy enforcement, or local execution. External generation only after approval; judge only for synthetic evaluation.
Not intended for unrestricted prompt sanitization, automated employment decisions, public or multi-tenant serving, transmitting real sensitive rows, or autonomously running generated code.
Evaluation: see reports/evaluation_report.md, integration_cases.csv and historical/; raw and confirmed metrics are separate. Real Gemini evaluation status: scored.
Risk: misclassified intent/roles, correlated statistical information, prompt injection, misconfigured policy, untrusted external response, and evaluation bias. Fail closed and require human review.
Base model license/details: https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct . Verify applicable licenses, data provenance and organizational requirements before redistribution.
