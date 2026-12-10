# 802-classification

**Status: calibrated twice, on December 8, 2026, against `marcoman/lunch-privately` pull requests #8–#11. Refactor, greeting, and low-overhead greeting gave the same verdict both times. The flagged greeting gave `suggested` on the first run and `already gated` on the second, with the flag absent both times. Nothing was approved, so no flag was created. The monitor table is still unbuilt.**

Release Autopilot reads a pull request and decides whether the change needs a
feature flag. The decision is one of four outcomes: `suggested`,
`reuse-existing`, `already-flagged`, or `not-suited`. Each comes with a
confidence, a risk, and reasons. The GitHub app also has `ask_human`, for when
it needs to ask you a question first. You cannot force that one.

[801-hello-app](../801-hello-app/) already showed `suggested`: a new settings
page that writes data. This lesson shows what Release Autopilot says about a
refactor, a small copy change, that same copy change under different guidance,
and that copy change already wrapped in a flag check. It stops at the verdict.

Keywords: **Release Autopilot** · **auto-flagging** · **flag recommendation** ·
**repository guidance** · **release posture**

Docs: [Release Autopilot FAQ](https://launchdarkly.com/docs/home/release-autopilot/faq)
(see "What drives a recommendation", "Where Release Autopilot looks for guidance", and "What guidance can set")

## Intended aha

Release Autopilot does not flag everything. A move of unchanged code gets no
flag. A one-line change to the Hello heading also got no flag, on both runs.

The low-overhead guidance was the part we hoped would change the answer. On
both runs it did not. The FAQ says two analyses of a borderline change can
differ, so one flip would not have been a surprise either.

The flag check was the surprise. The diff checks a flag, `time-of-day-greeting`,
that does not exist in LaunchDarkly. The first run recommended creating it. The
second run called the change already gated. The flag was absent both times, so
the verdict on this diff is not stable.

## The four pull requests

All four run against the 801 baseline app. They are independent branches.
Nothing is merged or approved. B1 and B2 apply `patches/greeting.patch`, the
same diff as `802-greeting`.

| PR | Branch | The diff | What we hoped, and why | First run (Dec 8) | Second run (Dec 8) |
|---|---|---|---|---|---|
| A #8 | `802-refactor` | The nav builder moves out of `page()`. No behavior change | `not-suited`. Nothing a user can see changes | `not-suited`. "runtime behavior is identical" | `not-suited` |
| B1 #9 | `802-greeting` | A time-of-day greeting on `/hello`, under the default guidance | `not-suited`. A heading change, with no new page and no saved data | `not-suited`. "a visible copy change" | `not-suited` |
| B2 #11 | `802-greeting-low-overhead` | The same diff as `802-greeting`, opened after the low-overhead guidance was on the default branch | `suggested`. The guidance asks for a flag on any small customer-visible change | `not-suited`. "Copy-only change". The comment does not mention the guidance | `not-suited` |
| C #10 | `802-greeting-flagged` | The same greeting as `802-greeting`, already wrapped in a check for `time-of-day-greeting` | `already-flagged`. The diff already checks a flag | `suggested`. "Feature flag recommended: `time-of-day-greeting`" | `already gated` by the existing flag, `time-of-day-greeting`. The flag was absent |

Against our hopes, A and B1 matched on both runs. B2 missed on both. C missed on
the first run and matched on the second.

Left out: `reuse-existing`. It needs an unreleased flag that already guards the
same feature in LaunchDarkly. `ask_human` cannot be forced.

## Posture

**Posture** is LaunchDarkly's word for how readily this repository wants
feature flags. The FAQ section "What guidance can set" uses it. The default
posture is conservative: recommend a flag when a change is risky enough to need
one. **Low-overhead** is the other leaning: recommend a flag for any balanced,
customer-visible change, including a small one.

`classify.sh posture low-overhead` does one thing. It copies
`guidance/801-hello-app-low-overhead.md` over `.launchdarkly/801-hello-app.md`
on the default branch, commits that, and pushes. The git fetch you see is the
script making sure the default branch is current before that commit. If the
file is already the low-overhead one, it commits nothing and says so.

Release Autopilot reads guidance when it analyzes a pull request. A pull
request that is already open is not analyzed again, so the posture has to be on
the default branch **before** `open greeting-low-overhead`. On both runs the
default branch and the new branch contained the low-overhead file, and the
verdict still came back `not-suited`.

## Run it

From your private repo clone, after the 801 `preflight` and `baseline` steps.
`$LAB` in this lab points at `801-hello-app`, so the script is one directory up.
Each `open` creates a real pull request.

```bash
S="$LAB/../802-classification/scripts/classify.sh"

$S list
$S open refactor               # A. Hope: not-suited
$S open greeting               # B1. Hope: not-suited. The diff the next PR repeats
$S open greeting-flagged       # C. Hope: already-flagged
$S posture low-overhead        # commits the guidance on the default branch
$S open greeting-low-overhead  # B2. The same diff as 802-greeting. Hope: suggested
$S verify <variant>
$S verdicts
```

`open greeting-low-overhead` exists to hold the code change still and change
only the guidance. It applies `patches/greeting.patch` on a branch cut from the
default branch after the posture commit. The pull request body says "the same
diff as 802-greeting" for that reason.

`open` refuses when the guidance posture does not match the variant.
`prove-setup.sh reset` closes every `802-` PR and deletes those branches. Do
not approve any of them. `classify.sh` has no approve command, on purpose.

`verify` then says what the two GitHub replies mean. `@launchdarkly approve flag`
creates the flag a plan recommended, and it is how 801 continues. A `not-suited`
verdict recommended none, so there is nothing to approve, and `verify` does not
print the 801 merge and install steps. To ask for a flag anyway, comment
`@launchdarkly replan` with a reason. That starts a new analysis. It does not
create a flag. This lesson stops at the verdict either way.

## What the comments looked like

The headline we can parse is either "LaunchDarkly suggests no changes" or
"Feature flag recommended". Confidence and risk were not in the visible
comment. On the suggested comment, "Review Details" was collapsed, so those
labels may be in there or only on the LaunchDarkly review page. Open that
before writing the monitor parser.

Every "suggests no changes" comment also says auto-releasing is off, so
LaunchDarkly can't propose a release "for a flag the PR already uses". That
sentence appears even when the diff uses no flag. It is LaunchDarkly's
boilerplate.

The second run's flagged comment was read on GitHub, not captured as a
screenshot or fixture. `outcome_of` matches it on "already gated" (or "already
flagged"). Capture it before anyone depends on that wording.

![Pull requests 8, 9, and 10 open, checks green](images/pr-list-8-9-10.png)

![PR 8, the refactor: suggests no changes, runtime behavior is identical](images/pr-8-refactor.png)

![PR 9, the greeting: suggests no changes, a visible copy change](images/pr-9-greeting.png)

![PR 10, the flagged greeting, first run: Feature flag recommended, time-of-day-greeting](images/pr-10-greeting-flagged.png)

![PR 11, the same diff as 802-greeting under low-overhead guidance: suggests no changes](images/pr-11-greeting-low-overhead.png)

## Files

- `patches/refactor.patch`, `greeting.patch`, `greeting-flagged.patch`. B1 and B2 share `greeting.patch`.
- `guidance/801-hello-app-low-overhead.md`: the baseline guidance plus a "Release posture" section.
- `scripts/classify.sh`: the runner.
- `scripts/test_patches.py`: every patch applies to the baseline and the app's tests pass. Run it with `python3 -m unittest test_patches`.
- `images/`: the first run's comments, from December 8, 2026.

## Still to do

1. **Monitor.** Read the outcome from the plan comment and show it on the Plan card. Follow pull requests by the `802-` branch prefix. Add a "this run" table. Poll only unfinished PRs. A verdict arriving pulses. Confidence and risk wait until we can see them in a comment or on the review page.
2. **Capture the second-run comment.** The `already gated` wording exists only as a GitHub reading so far. Save it as a fixture.
3. **Measure the flagged greeting, only if we want to.** Run `greeting-flagged` again with the flag still absent. If the verdict flips again, the flag check is not a reliable signal for `already-flagged`. Posture is the tie-break only when Release Autopilot judges a change equally likely to need a flag or not, and that does not explain this flip.

## When implementing

- Reuse the 801 baseline app (`:18010`). Start from `reset` and `baseline`, then apply this example's patches. The example has no app and no port of its own.
- Each PR is non-draft, so Release Autopilot runs on open.

## Implementation

| Language | Directory | Status |
|----------|-----------|--------|
| Shell + patches (runs on the 801 Python app) | `scripts/`, `patches/`, `guidance/` | Calibrated twice, December 8, 2026 |
