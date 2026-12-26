# Install Open Computer Use 0.33.0

## Automatic setup

Verify the ZIP against the SHA-256 published separately for this release, then extract everything into a new folder.
Run these commands from that folder. Keep the scripts with their original setup files.

| Bundle | Install or update | Install without opening the app |
| --- | --- | --- |
| Open-Computer-Use-0.33.0-Windows-x64.zip | `.\Install.ps1` in PowerShell | `.\Install.ps1 -NoLaunch` |
| Open-Computer-Use-0.33.0-Linux.zip | `sh ./install.sh` | `sh ./install.sh --no-launch` |

Windows checks for 64-bit Python 3.11+ with Tk. When found, use that interpreter to run
`Open Computer Use.pyw` in the installed app folder. Otherwise setup installs private Python
and creates the EXE listed below. Existing private installs keep private Python.
If execution policy blocks the script, use the verified EXE. Leave policy unchanged.

On Linux run as your desktop user. When dependencies are missing the script shows the
apt, dnf or apk command and asks for confirmation before using sudo or doas. Package installation
may need the network. On older distributions check that Python is at least 3.11.
Close the app before running a newer bundle. An existing SkyFall installation can keep its
original profile in `%LOCALAPPDATA%\SkyFall` or `~/.skyfall-desktop` including saved settings.
The first launch does not install Ollama or download models.

## Manual setup requirements

Choose the installer for your system. Both work offline without
administrator rights, Git, pip, Docker or model downloads.

- On 64-bit Windows use Open-Computer-Use-0.33.0-Windows-x64-Setup.exe. It includes
  a private Python 3.14.11 runtime with Tk. You need .NET Framework 4.8.
  Open Computer Use does not require Python on PATH or change another installation.
  The build is unsigned. Only use a file from a trusted source and
  verify its checksum before running. Keep Windows security enabled.
- On Linux extract the Setup ZIP and use Python 3.11+ with Tk. Check it with
  `python3 -m tkinter`. For desktop integration install the distribution
  packages for PyGObject, GTK 3, AT-SPI, Cairo and Python Xlib. Enable
  accessibility in the target application. Use a local X11 session for
  click-through guidance. Wayland has limited preview support.

## Install

Compare the file's SHA-256 with the digest supplied by the trusted
distributor. The embedded check alone cannot authenticate a download.

| Platform | Check file | Start Setup |
| --- | --- | --- |
| Windows PowerShell | `Get-FileHash .\Open-Computer-Use-0.33.0-Windows-x64-Setup.exe` | `.\Open-Computer-Use-0.33.0-Windows-x64-Setup.exe` |
| Linux terminal | `sha256sum Open-Computer-Use-0.33.0-Setup.pyw` | `python3 -I Open-Computer-Use-0.33.0-Setup.pyw` |

On Windows you can double-click the EXE. Choose **Install**, then
**Launch**. Existing users should close the panel and choose
**Update** in the new installer. Keep Setup for maintenance. No startup
service, desktop shortcut or system PATH entry is created.

## First session

1. Start in **Practice** and enter `next tab`. Preview the destination.
   Press Escape to discard it. No external app is connected.
2. On Windows try `circle tab 3`. Open **Draw on screen** to draw
   temporary arrows, doodles or captions. Escape cancels a stroke.
3. Open **Settings**. In **Connection**, choose the loopback address.
   In **Models**, order tags by role. Under **Limits & safety**, set the router
   context, idle time, double-Escape interval and maximum steps.
   Under **Cursor & overlays**, choose Slow, Standard, Fast or Instant.
   **Preview** draws only inside Settings. Instant skips the motion entirely.
   Choose **Save settings**, close Open Computer Use and open it again.
4. Optional local AI needs a trusted Ollama installation. For the
   6 GB configuration, start with a single compact candidate. For
   example, `ollama pull qwen3.5:4b` uses the network and disk space.
   Skip this if you already have a compatible candidate. The application
   does not pull models at installation. Keep the GPU free of other
   inference jobs and configure a dedicated loopback server with
   `OLLAMA_MAX_LOADED_MODELS=1`, `OLLAMA_NUM_PARALLEL=1` and
   `OLLAMA_NO_CLOUD=1`. Choose **Prepare AI** in the panel. The panel
   still requires separate approval for sharing labels or an image
   with the local model. Choose **Release** when finished.
5. Connect only to a trusted window. Start with a read-only hint such
   as `circle the Print button`. A Possible match never activates it.

On Windows, use **Find controls** with a trusted app and ask `Where is the Zoom In menu item?`
Use the exact item name. For standard menus the panel shows the path and any recognized
shortcut. It does not open submenus, type the shortcut or activate the command.

## Reopen and diagnose

| Platform | Installed launcher |
| --- | --- |
| Windows with private Python | `%LOCALAPPDATA%\Open Computer Use\app\Open Computer Use.exe` |
| Windows with existing Python | `python -I -B -S "$env:LOCALAPPDATA\Open Computer Use\app\Open Computer Use.pyw"` in PowerShell |
| Linux | `python3 -I "$HOME/.open-computer-use/app/Open Computer Use.pyw"` |

Close the panel before running diagnostics. With existing Python append `doctor` to the launcher command.
For a model inventory with private Python, use
`& "$env:LOCALAPPDATA\Open Computer Use\app\runtime\python.exe" -I -B -S "$env:LOCALAPPDATA\Open Computer Use\app\Open Computer Use.pyw" doctor` in
PowerShell or `python3 -I "$HOME/.open-computer-use/app/Open Computer Use.pyw" doctor` on
Linux. Add `--probe` for synthetic tests of fit, latency and structured
replies. A missing off-loop planner can produce a degraded result even
when routing is ready. Confirm which roles passed.

## Update or uninstall

Close Open Computer Use. Open a newer verified Setup file and choose **Update**.
Use the EXE edition for Windows runtime updates. It can upgrade the
0.29.0 Python-based installation. The Python-only maintenance script
cannot replace a bundled Windows runtime.
Updates refuse equal or older releases. The installer checks the existing
application files, stages the new build and retains the previous build
in a recovery folder. If the switch fails, it attempts to restore the
previous app. If an installation is damaged or contains unexpected
files, inspect it before proceeding. Do not remove the whole profile.

To uninstall, open Setup, choose **Uninstall** and confirm. This moves
the managed app into a recovery folder and removes its active launcher.
It keeps the data folder, prior app copies, separately installed Python,
Ollama and model weights. It does not reclaim their disk space. Reinstall
to reuse the retained settings. Files saved elsewhere remain untouched.

The profile is `%LOCALAPPDATA%\Open Computer Use` on Windows and
`~/.open-computer-use` on Linux. Its `data` folder holds config.yaml,
config.local.yaml, previous settings copies and local artifacts.
If local settings are invalid, close Open Computer Use and rename config.local.yaml
to a unique backup name in the same folder to use defaults again.
Keep these files private.

For terminal maintenance, append exactly one of `status`, `install`,
`update` or `uninstall` to the Start Setup command above. These commands
act directly. Only the graphical uninstaller asks for confirmation.
