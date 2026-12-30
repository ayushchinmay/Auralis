# Open Computer Use for Windows

## Windows preview

Double-click **Open Computer Use Preview.pyw** on the configured Windows laptop. The preview starts local microphone capture when the speech pack is present. Wait for **Say “Hey cursor”**, then say the wake phrase and your request together or separately. Clicking the mic skips the wake phrase. You can also type and press Enter.

You have 30 seconds after a spoken task for a follow-up without repeating the wake phrase. Then the bar returns to wake listening. Parakeet transcribes speech on the CPU even during wake listening. Use **Settings → Stop listening** to turn off capture or close the bar with **×**. The native capture helper has a one-hour session limit. If it stops, use the mic button to restart it.

Try a request with a visible outcome.

- “Open Calculator and add eight plus nine.”
- “Go to the next tab.” Then try “Now close it.” Use a browser window with at least two tabs.
- “Solve this.” Try a multiple-choice page with visible labeled buttons.
- “Show network settings.”
- “Open Notepad and type hello world.” Start with a blank document.

Speak up to three follow-up requests while the current request runs. A failure or cancellation clears the queue. The floating bar runs supported requests immediately without an approval dialog. A web search uses the query you supplied, even if it contains words such as “password” or “install”. A sketch can add strokes to an existing drawing. If a target cannot be verified or an action is blocked, the bar shows the reason and stops. Use the square, say “stop” while listening or press Esc twice to interrupt a task. Windows can finish an operation it has already received. Closing a window leaves any save dialog for you.

The pointer with mint sparkles rests beside the bar between actions and moves to accessibility targets. The physical pointer moves when the drawing tool makes strokes. Use an empty canvas. Checking for changed pixels cannot establish that the sketch resembles the requested subject. The preview can make mistakes and does not support arbitrary tasks.

The bar keeps up to three recent requests in memory for 90 seconds to interpret follow-ups on the same window, process and selected browser tab. A change of target invalidates the reference. Selecting a tab and closing it use Windows controls belonging to that tab. The preview refuses to close the last tab.

### How the preview sees the screen

Local Qwen plans with thinking disabled. For an on-screen decision it can use the visible document image and accessibility labels without another prompt. It chooses from live buttons, checks the label at the proposed point, moves the AI pointer, rechecks the label and then invokes the control. A task can take up to eight such steps. A page change alone does not prove a correct answer. Say “stop” to interrupt.

When a named button is missing the preview can pass an image of the foreground window to local Holo. **Settings → Double-check named buttons visually** also enables this check when a native button exists. The models take separate turns on the GPU. A missing or conflicting label blocks the action. Browser requests and searches use your browser’s internet connection.

See the [voice and visual trial](docs/windows-session-trial.md) and [real desktop checks and remaining gaps](docs/windows-desktop-check.md). The standard launcher and older public download do not include these changes.

## Standard build

This local development branch has two working paths. The **floating bar** opens installed apps, switches between them and accepts explicit HTTPS links. The **experimental command-line agent** uses local Qwen to choose and verify multiple actions. The broader agent is separate from the bar pending the remaining Windows checks.

## Try the bar

Double-click **Open Computer Use.pyw** from a trusted checkout with 64-bit Python 3.14 and Tk. Type **Open Calculator** and press Enter. To speak, click the microphone once and say **Open Notepad**. You can ask to open another app without clicking again or repeating a wake phrase. After 30 seconds of idle time the microphone switches off.

The gear opens voice settings. Esc stops listening when settings are closed. The square stops a pending launch. Hover over the bar to reveal ×. Opening an app sends an instruction to Windows that cannot always be recalled. A failed typed request stays editable.

To visit a site, type **Open https://example.org**. The bar checks the foreground browser’s toolbar for the requested address. It accepts a plain hostname with an optional simple path after HTTPS. Leave out login details, ports, queries and fragments. Visiting a site makes a normal network request in your default browser.

The bar uses the Windows app catalog. A request has to name one installed application or one full HTTPS web address. General multi-step requests, drawing and puzzles are not enabled in this bar. Speech runs on the CPU and requires the checksum-pinned Parakeet files in `artifacts/runs/parakeet-cpu`. A new source checkout has to prepare them separately. The bar never downloads them in the background.

## Engine testing

Run `python -m skyfall do "Open Notepad and type hello world"` with local Ollama and an installed candidate from `config.yaml`. Use an empty document. In this branch text entry is limited to short, single-line input in an empty field. Button presses need an explicit interactive confirmation. The agent sends bounded window metadata to the local model. The experimental loop is for supervised use.

For a read-only question, run `python -m skyfall ask --app "Calculator" "Which button erases the last digit?"` with the app already visible. A local model chooses a control number. Windows rechecks the name, role, position and available state before answering. This command cannot press the control. It locates controls and does not explain arbitrary screen contents.

[Windows feature coverage and workflow tests](docs/windows-feature-coverage.md) · [Desktop results and failures](docs/windows-desktop-check.md) · [Reference study](docs/windows-rebuild.md) · [Earlier Windows preview](https://github.com/ayushchinmay/Open-Computer-Use/tree/f3f555c)

Run `python -m unittest discover -s tests` on Windows. Run `python -m benchmarks.bar_smoke` for an isolated Windows bar check that does not open the microphone. [Archived preview tests](archive/f3f555c) belong to the original checkout.

[Previous public releases](https://github.com/ayushchinmay/Open-Computer-Use/releases) belong to the earlier preview. No installer has been released from this branch.
