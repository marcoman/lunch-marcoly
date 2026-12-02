# Python (web)

Web grid navigator for [15-guarded-rollout](../application.md).

Shared evaluation lives in [`../highlight_eval.py`](../highlight_eval.py).

## Run

```bash
python 15-guarded-rollout.py
```

Open http://localhost:8080/. The drawer shows the guarded-rollout stage and this session's guardrails. The flag poll is every 500 ms. The stage poll is every 5 seconds and needs `LD_API_ACCESS_TOKEN`, `LD_PROJECT_KEY`, and `LD_ENVIRONMENT_KEY`.

```bash
python 15-guarded-rollout.py --evaluate-once alice
```
