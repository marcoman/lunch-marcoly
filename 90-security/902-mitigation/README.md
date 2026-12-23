# 902-mitigation

ResilienceBank from [901-base](../901-base/), operated with LaunchDarkly. During
an incident you degrade the services at risk, keep the rest open, and bring each
one back gradually, with no deployment.

Keywords: **feature flags** · **string variations** · **prerequisites** ·
**contexts** · **segments** · **percentage rollouts** · **progressive rollouts**

Docs: [Progressive rollouts](https://launchdarkly.com/docs/home/releases/progressive-rollouts)
· [Flag prerequisites](https://launchdarkly.com/docs/home/flags/prereqs)
· Spec: [application.md](../application.md)

## Run it

Set these in your shell. Never commit them.

| Variable | Used for |
|----------|----------|
| `LD_SDK_KEY` | Reading flags (server-side SDK key) |
| `LD_API_ACCESS_TOKEN`, `LD_PROJECT_KEY`, `LD_ENVIRONMENT_KEY` | Changing flags from the Controls tab and `rest/`. Use the environment key, not its id |

```bash
rest/create-all.sh                       # writes to LaunchDarkly; safe to repeat
cd python
python app.py                            # http://127.0.0.1:8920 (with .venv active)
```

`rest/get-status.sh` prints what each flag serves. `rest/delete-all.sh --yes`
permanently deletes the flags from **every** environment in the project.
Running `create-all.sh` again also returns the flags to the baseline.

## What to look at

| File | LaunchDarkly surface |
|------|----------------------|
| `python/ld_policy.py` | Start here. Evaluates each flag for a `customer` context |
| `python/ld_api.py` | Semantic patches, percentage rollouts, and the progressive rollout |
| `python/ld_events.py` | Flag change listener. Fills the **LD** feed filter, the **Flag tree** tab, and the last-change strip |
| `python/app.py` | Connects them to the bank and follows the `XFER` rollout |

Everything else is imported from `901-base/python`.

## The message to show

The page is a Security Operations Center (SOC): it shows real-time status.
LaunchDarkly is the control plane that changes that status, with no redeploy.

The page opens on a short screen that says this. **Reset** brings it back.
Refreshing the page does not.

1. Start an incident and run the automated reaction. The strip under the top
   panels counts the flag changes. Redeploys stays at 0.
2. Have somebody change `xfer-service-mode` in the LaunchDarkly UI. A line runs
   from the control plane bar to `XFER`, and the strip says "changed in
   LaunchDarkly". The app's start time does not move.
3. Finish the recovery. Redeploys goes to 1 when `LOG` is patched. Flags contain
   the problem in seconds, and the permanent fix still has to ship.

The start time is real. The redeploy is simulated. The counts restart when a new
vulnerability is detected.

## Resources

- `auth-`, `xfer-`, `acct-`, `rpt-`, `ai-`, and `log-service-mode`: `normal`,
  `degraded`, or `emergency`. The off variation must be `emergency`.
- `bank-operations-enabled`: prerequisite of all six. Turn it **off** for the
  emergency stop, and each flag serves its off variation.
- `transfer-approval-limit`: 1000, or 500 for the `large-customers` segment
  (`tier` is `large` or `vip`).

## Recovery

`AUTH` and the last stage are percentage rollouts that the app raises itself, in
about 20 and 10 seconds. `XFER` is a LaunchDarkly progressive rollout: 25, 50,
then 100%, one minute each. It was chosen because it moves the money, and the
restricted transaction count visibly falls.

No LaunchDarkly metric is attached to it. In both cases the app rolls back if the
emergency stop is engaged, or if more than 10% of transfers failed in the last 60
seconds. That needs at least 20 transfers, so traffic rises to 120 events a
minute during recovery. Starting the `XFER` rollout uses a beta API.

## When LaunchDarkly is unreachable

- **Connection lost:** the SDK keeps the last values, so restrictions stay.
- **Never connected:** every service falls back to `degraded`.
- **A restriction cannot be written:** the app holds it locally and says so in
  the Controls tab and the event feed.

## Tests

```bash
cd python && python -m unittest test_app
```

The tests use the real SDK with `fake_launchdarkly.py` in place of the service,
so they need no account. They cannot prove that the live API accepts each call.
