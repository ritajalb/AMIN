# AMIN | أمين

**Team:** [رتاج البقمي](https://github.com/ritajalb), [ريناد الحربي](https://github.com/cwoib)

**SDAIA Academy:** https://github.com/SDAIAAcademy

AMIN is a local Arabic CSV assistant. It calculates summaries, blocks raw data sharing and prepares prompts with column aliases for manual review. The app never calls an external model.

Open [AMIN.ipynb](AMIN.ipynb) to see the saved outputs. For the full DPO model, follow [setup](SETUP.md) and run all cells from the repo root. For the policy-only demo, install `pandas>=2,<3` and `langgraph>=1,<2`, set `USE_MLX = False` and run all cells. See [agent documentation](AGENT.md), the [policy guide](POLICY.md) and [examples](demo/).
