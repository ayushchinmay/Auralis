# Auralis | Proposed recovery plan

The goal is a local Windows assistant that acts on short conversational requests, preserves context across turns and stops safely. Show the action and its verified outcome. Avoid narrating a plan while the desktop stays unchanged.

## What the user should be able to do

| Request sequence | Required observable outcome |
| --- | --- |
| Open Calculator. Multiply 9 by 7. Then multiply that by 8. | The same Calculator displays 63 and then 504. A changed display or different window invalidates the follow-up. |
| Open Chrome and search for YouTube. Open the right result. Search for chill lofi beats. | The first search is on the web. The follow-up uses YouTube's own field in the existing tab. No second unrelated search tab. |
| Go back. Go forward. | The original tab visits the expected prior and next destinations once each. |
| Close Chrome window. | Exactly the intended window closes. Other apps and browser windows survive. If the target is ambiguous, stop. |

## Architecture to review

1. Convert speech or text into a goal with an explicit target, arguments and observable completion condition. Retain a short-lived reference to the last verified object. Clarify only when ambiguity affects the action.
2. Resolve the active application, window, tab and relevant controls. Prefer Windows UI Automation for native controls. Compare it against an opt-in browser extension using a narrow, permissioned interface to the active tab for web actions. Measure both on the same tasks before committing to a second browser stack.
3. Use one executor for deterministic commands and planner proposals. Recheck scope and observation freshness before each side effect. Never grant broad keyboard, close or launch authority to a model. Treat page text as untrusted data.
4. Dispatch once. Observe independently until the expected state is visible, the target changes, cancellation arrives or a deadline expires. Report uncertainty explicitly. Never repeat input to resolve an uncertain result.
5. For unresolved controls, benchmark small screenshots and one crop against accessible ground truth. A model point is a hint. Keep it disabled unless it improves accuracy and latency on unseen screens.

## Order of work

- First build a repeatable VM runner that isolates its own windows, records per-step timing and distinguishes setup failure, wrong action, missing evidence and actual success. Eliminate manual focus recovery during scoring.
- Next run the full Chrome sequence above and a second unrelated live site. Include rephrased requests, loaded search fields, delayed results, tab switches and interruption. Freeze expected outcomes before running.
- Then exercise real voice segmentation and the overlay within VirtualBox. Compare transcript, intended action, dispatched action and actual result. Record only consented, redacted evidence.
- Report successes over all attempts, setup failures separately, completion latency, wrong-window actions and false positive completions. Any wrong-window action blocks release. Preserve a known-good checkpoint. Stop iterating on a failing approach unless the next experiment distinguishes competing causes.

## Training decision

First measure whether failures occur in understanding, locating a control, dispatch or verification. Fine-tuning only targets some of those. If intent selection remains the bottleneck, compare a small LoRA adapter with the unchanged model on held-out tasks and sites. Use consented examples, keep private recordings out of hosted notebooks and verify the exported model locally. [Unsloth's Qwen3.5 guide](https://unsloth.ai/docs/models/qwen3.5/fine-tune) provides a starting point. [Colab capacity varies](https://research.google.com/colaboratory/faq.html).
