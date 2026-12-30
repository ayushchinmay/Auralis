# Open Computer Use · Windows product audit

## What the first hands-on review established

The published 0.238.0 build did not meet the basic voice-to-action acceptance test. The screenshots show “Open Paint” in Ask, a cancellation on input or focus change, a separate voice pause and an unavailable Quick bar. They do not establish which input event triggered either stop, whether Paint's activation broker ran, or whether the microphone recognized the wake phrase in one utterance.

The old Quick bar required a supported foreground application. The old workbench started with automatic execution and application startup off. Its Windows wake recognizer listened for a phrase and then opened a second capture for the command. The voice flow compared the foreground handle and last Windows input timestamp with the values from before recognition. Even moving the mouse could disqualify an otherwise correct transcript. The launch path also watched that timestamp during startup. The error message collapsed multiple causes into one.

The basic launch path uses fixed app identities and Windows activation. Qwen does not decide whether “Open Paint” is a valid command. Upgrading Qwen or training an adapter would leave those failures intact.

## Usage and work distribution

The paused goal meter reported **39,316,021 tokens** and **292,476 seconds (81 h 14 min 36 s)**. These figures cover the goal through the intervention. They exclude subsequent work done in this conversation while the goal scheduler remained paused. The meter does not expose chargeable dollars, time per feature, or a breakdown by agent, prompt, inference or tool. Git timestamps cannot reconstruct those figures.

The following counts use all commits reachable from the [0.238.0 release commit](https://github.com/ayushchinmay/Open-Computer-Use/commit/cdab446241fcf047f0a3b887df0573d42108fc77). They measure activity, not effort. Elapsed wall time between commits includes gaps and concurrent work.

| Commit date | Commits | Examples from the history |
| --- | ---: | --- |
| Dec 26 | 93 | Bootstrap, local routing, UI Automation, text shortcuts and menu discovery |
| Dec 27 | 63 | Spoken commands, Linux hints, Windows walkthroughs and browser puzzle openings |
| Dec 28 | 291 | Multi-app planning, Store activation, puzzle verification and control finding |
| Dec 29 | 152 | Pointer animation, local model reuse, menu and speech review |
| Dec 30 through the release | 35 | Documentation navigation, wait indicators and packaging |
| Total | 634 | 414 feature, 81 chore, 57 fix, 43 performance, 27 test, 5 build, 4 documentation and 3 CI subjects |

Counting each path once per change listed by Git log shows where repetition accumulated. A one-line version bump and a large rewrite each count as one touch.

| Area | File touches | Examples |
| --- | ---: | --- |
| Benchmark and fixture code | 2,986 | Setup lab 222, Windows setup lab 221, install lab 219 |
| App code | 2,583 | Preferences 237, panel 217, Ask 180, voice 138 |
| README and docs | 2,027 | Setup guide 450, benchmark notes 402, README 387 |
| Tests | 745 | App sequences 47, panel exploration 31, browser navigation 29 |
| Tools and installers | 317 | Windows install script 219 |

There were 225 distinct versioned checksum files in history. At audit time the workspace contained 230 setup executables and 3,289 run logs. A log is not a passed test. Commit subjects mentioned voice-related terms 72 times, puzzle-related terms 41 times, and the exact word Paint once, in the same subject as Notepad. Keyword counts overlap and omit work whose subject used other wording. They cannot be converted into token percentages.

Reproduce the history counts with Git log at the pinned commit using the short date and subject format, then compare with Git log using the name-only option and an empty format. Count paths under each folder and distinct paths beginning with docs/SHA256SUMS-. Local artifacts are ignored by Git and can change.

## What was actually tested

The release suite reported 1,915 cases with one skip. Installed Chrome and Edge exercised local search replicas. Windows WPF fixtures verified renamed controls, state changes, ambiguity and undo. An isolated local Qwen task navigated Chrome and VS Code. A temporary profile tested upgrades, recovery and uninstall. Those checks are useful within their scope.

The [Paint and Notepad change](https://github.com/ayushchinmay/Open-Computer-Use/commit/368ba0cdd90f07f72616615ce79f63b93d7f8f5c) checked Store registrations and synthetic speech. Its lab deliberately did not invoke the Store activation broker because that broker can escape the private desktop. There was no passing microphone-to-visible-Paint test on this laptop. Passing the suite did not establish that a person could start the app, speak naturally, or recover from a failed command. The history does not prove consistent test-first development.

Prior comparisons against individual Freefall functions and isolated inputs do not establish end-to-end performance against either product. No full head-to-head result is claimed.

## Design changes and acceptance criteria

[OpenAI's Windows guide](https://help.openai.com/en/articles/20001745-using-skydive-on-mac-and-windows) describes one session for voice and typing. [OpenAI's technical overview](https://openai.com/index/meet-skydive/) describes continuous audiovisual input and on-screen feedback. [Freefall](https://github.com/walidboulanouar/freefall) separates fast decisions from planning and supports different speech providers. These are design references, not performance results for this app.

The local preview starts with one floating command bar. Typing and foreground wake listening share a dispatcher. Only single, named app launches use the new focus-only check before dispatch. A pointer movement during speech does not cancel those launches. Stop and foreground loss still cancel pending work. Multi-action operations retain their stricter interruption checks. The old workbench remains under Advanced.

The CPU speech comparison used the same two Windows synthetic voices and four wake-prefixed commands per voice. Whisper base.en got seven of eight commands right. Parakeet Ultra got eight of eight. Both ignored two samples without a wake phrase. These are command observations, not general word error rates. The [INT8 model card](https://huggingface.co/mldecode/parakeet-ultra-onnx-int8) describes the conversion and distinguishes upstream accuracy from validation of the quantized model. No accent-specific or physical microphone acceptance is inferred.

Before a general release, verify these outcomes with the actual desktop user. Report each separately.

1. Launch from an EXE, see the compact bar, speak in one utterance and see Paint appear. Repeat while moving the mouse, then cancel a separate run. Confirm muting and leaving the bar stop capture.
2. Draw on an actual blank Paint canvas and verify the result inside Paint. A screen annotation does not count.
3. Open Chrome, visit a specified website, attempt a puzzle, and report where it stopped. Test on live pages separately from fixtures.
4. Open a blank Notepad document and insert the requested text without saving over any file.
5. Open Windows Settings and show the requested machine information.
6. Check unfamiliar wording, speakers with different accents, room noise, silence, and unintended activation. Record task outcomes without retaining raw audio.

The preview does not establish autonomous Paint drawing, free-form Notepad dictation, arbitrary puzzle solving, continuous multimodal reasoning, or competitor parity. These remain open product gaps.
