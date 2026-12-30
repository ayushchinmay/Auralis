# Open Computer Use for Windows

This local development branch has two working paths. The **floating bar** opens installed applications and switches between them. The **experimental command-line agent** uses local Qwen to choose and verify multiple actions. The broader agent is separate from the bar pending the remaining Windows checks.

## Try the bar

Double-click **Open Computer Use.pyw** from a trusted checkout with 64-bit Python 3.14 and Tk. Type **Open Calculator** and press Enter. To speak, click the microphone once and say **Open Notepad**. You can ask to open another app without clicking again or repeating a wake phrase. After 30 seconds of idle time the microphone switches off.

The gear opens voice settings. Esc stops listening when settings are closed. The square stops a pending launch. Hover over the bar to reveal ×. Opening an app sends an instruction to Windows that cannot always be recalled. A failed typed request stays editable.

The bar uses the Windows app catalog. A request has to name one installed application. Multi-step requests, websites, drawing and puzzles are not enabled in this bar. Speech runs on the CPU and requires the checksum-pinned Parakeet files in `artifacts/runs/parakeet-cpu`. A new source checkout has to prepare them separately. The bar never downloads them in the background.

## Engine testing

Run `python -m skyfall do "Open Notepad and type hello world"` with local Ollama and an installed candidate from `config.yaml`. Use an empty document. In this branch text entry is limited to short, single-line input in an empty field. Button presses need an explicit interactive confirmation. The agent sends bounded window metadata to the local model. The experimental loop is for supervised use.

[Desktop results and failures](docs/windows-desktop-check.md) · [Reference study](docs/windows-rebuild.md) · [Earlier Windows preview](https://github.com/ayushchinmay/Open-Computer-Use/tree/f3f555c)

Run `python -m unittest discover -s tests` on Windows. Run `python -m benchmarks.bar_smoke` for an isolated Windows bar check that does not open the microphone. [Archived preview tests](archive/f3f555c) belong to the original checkout.

[Previous public releases](https://github.com/ayushchinmay/Open-Computer-Use/releases) belong to the earlier preview. No installer has been released from this branch.
