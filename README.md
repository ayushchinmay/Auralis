# Open Computer Use for Windows

## Supervised preview

Double-click **Open Computer Use Preview.pyw** on the configured laptop. This is a separate test launcher for a limited subset of the local engine. The bar starts with the microphone off. Click once and speak, or type and press Enter. The gear shows the active local model. Try these requests one at a time.

- “Can you open up Calculator please?”
- “What windows do I have open?”
- “Open Notepad and type hello world” with a blank document ready.

The preview allows app launches and switching, window titles, explicit HTTPS links through the existing launcher and short text in a focused empty document after the app is named in the same request. It does not enable model-directed web navigation or button presses. Stop with the square, spoken “stop” while listening, or double Esc during a request. An action already sent to Windows may still finish. The × closes the preview. The microphone times out after 30 idle seconds. Speech testing used synthetic samples. The laptop microphone still needs hands-on review.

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
