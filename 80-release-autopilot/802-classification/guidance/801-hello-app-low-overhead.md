# LaunchDarkly flagging guidance for 801-hello-app

Release Autopilot reads this file as repository guidance. It lives in a `.launchdarkly` directory so Release Autopilot finds it.
Docs: https://launchdarkly.com/docs/home/release-autopilot/faq (see "Change Release Autopilot behavior for your repository").

## Flag SDK usage

The app in `801-hello-app/` uses the LaunchDarkly Python server SDK (`launchdarkly-server-sdk`, imported as `ldclient`).

- Read the server-side SDK key from the environment variable `LD_SDK_KEY`. Do not use any other variable name for the SDK key, and never hardcode the key.
- Evaluate boolean flags with `variation(flag_key, context, False)`. Build a user context keyed by the logged-in username.
- When `LD_SDK_KEY` is not set, or the SDK is not installed, every flag falls back to off.
- The SDK is listed in `801-hello-app/requirements.txt`.
- `801-hello-app/ld_debug.py` already logs SDK startup, flag evaluations, and flag changes. Leave it as it is, and do not add other logging for the SDK.

## Release posture

Our posture is low-overhead. We add flags readily, so recommend a flag for any balanced, customer-visible change, including a small one. Keep recommending against a flag for refactors, tests, documentation, and tooling.
