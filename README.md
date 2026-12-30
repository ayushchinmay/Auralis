# Open Computer Use for Windows

This branch is a local rebuild from [the Windows preview at f3f555c](https://github.com/ayushchinmay/Open-Computer-Use/tree/f3f555c). It is an input preview. It does not yet perform desktop tasks. No installer has been released from this branch.

Double-click **Open Computer Use.pyw** from a trusted checkout on Windows with 64-bit Python 3.14 and Tk installed. The only window is a dark command bar. Type a request or click the microphone to speak English. The mic starts off, listens without a wake phrase when clicked and switches off after 30 seconds of idle time. Esc clears the input and stops voice when the settings pane is closed. The gear opens voice settings. Hover over the bar to reveal ×.

Speech runs on the CPU. A source checkout needs the verified Parakeet pack in `artifacts/runs/parakeet-cpu`. The bar never downloads speech files in the background. Without the pack, typing remains available.

[Previous public releases](https://github.com/ayushchinmay/Open-Computer-Use/releases) belong to the earlier preview. [Design notes](docs/windows-rebuild.md) describe the reference implementation and what remains unverified.

## Development

Run `python -m unittest discover -s tests` on Windows. Run `python -m benchmarks.bar_smoke` to open a real bar on a temporary, inactive Windows desktop, check the window and settings, and capture only the test bar. The check does not open the microphone.

Older fixtures, tests, and checksums are in [the preview archive](archive/f3f555c). Use the original commit for a coherent copy of that test environment.
