# Antigravity Browser Manager

**Version:** 1.0.0  
**Platform:** Windows 10/11 (x64)  
**UI:** PySide6  
**Distribution:** Portable EXE (PyInstaller)

A desktop utility for starting and managing a dedicated Google Chrome instance with Chrome DevTools Protocol (CDP) enabled for Antigravity browser automation.

## Compatibility

| Antigravity surface | Browser Manager role |
|---|---|
| Antigravity IDE 2.6.0+ | Starts Chrome for `/browser` via Chrome DevTools MCP |
| Antigravity CLI | Starts Chrome for `/browser` via Chrome DevTools MCP |
| Antigravity App, business/enterprise | Starts Chrome where Chrome DevTools MCP is used |
| Antigravity App, personal Google account 2.30.0+ | Usually uses its built-in browser; this utility is not required |

Antigravity's Chrome-based browser workflow requires Chrome 144+ on the same machine. For IDE/CLI, Node.js with `npx` available on PATH is also required. Antigravity starts its Chrome DevTools MCP server when `/browser` is invoked; this utility does not install or configure that MCP server.

Official references:
- https://antigravity.google/docs/commands/browser/
- https://antigravity.google/docs/ide/browser/
- https://antigravity.google/docs/ide/separate-chrome-profile/
- https://developer.chrome.com/docs/devtools/remote-debugging/local-server/

## Features

- Detects common Chrome installation paths and reads the executable version directly via Windows WinAPI.
- Starts Chrome with a dedicated, isolated profile (never the user's default profile).
- Discovers existing isolated profiles under `%LOCALAPPDATA%\\AntigravityBrowserManager\\ChromeProfiles`.
- Supports configuring a validated start URL (`chrome://`, `http://`, `https://`, `about:`).
- Enables CDP on a configurable local port, bound only to `127.0.0.1`, with pre-launch port-conflict detection.
- Polls Chrome's `/json/version` endpoint asynchronously (non-blocking UI) and validates Chrome identity, protocol version, payload size and `webSocketDebuggerUrl`.
- Displays live `Node.js` / `npx` availability and color-coded CDP status badges (including external CDP sessions).
- Provides quick actions to copy the CDP URL, open the profiles folder, open `manager.log`, and open Chrome remote-debugging settings safely.
- Stops only the Chrome process tree started by this application (graceful shutdown first, forceful fallback if needed).
- Saves settings atomically in `%LOCALAPPDATA%\\AntigravityBrowserManager`.
- Uses `PySide6-Essentials` and a lean PyInstaller spec for fast, compact portable Windows builds.
- Includes unit tests for configuration, Chrome discovery, argument generation, CDP checks, process shutdown and Node/npx detection.

## Security notes

CDP is effectively remote control of the browser. An attached agent may read page content, interact with authenticated sessions, submit forms and access data visible in Chrome. Use a dedicated profile and sign in only to accounts/sites you intend the agent to access.

The CDP listener is explicitly bound to `127.0.0.1`; do not expose the port through Windows Firewall, router forwarding, tunnels or a LAN bind address.

Chrome may show a confirmation prompt when remote debugging is enabled. Approve it yourself in Chrome. The app intentionally does not bypass this user-consent step.

The first launch creates a separate Chrome profile. It will not inherit cookies or passwords from your regular Chrome profile. Sign in to the isolated profile manually if the workflow needs authentication.

## Run from source

1. Install 64-bit Python 3.11 or newer (tested with Python 3.11–3.14).
2. Open PowerShell in the project directory.
3. Create and activate a virtual environment:

   ```powershell
   py -3 -m venv .venv
   .\\.venv\\Scripts\\Activate.ps1
   ```

4. Install dependencies:

   ```powershell
   python -m pip install --upgrade pip
   pip install -r requirements.txt
   ```

5. Run:

   ```powershell
   python -m abm
   ```

## Run tests

```powershell
pip install -r requirements-dev.txt
python -m unittest discover -s tests -v
```

Tests are designed to run without Chrome installed. The CDP client is tested with a mocked HTTP response.

## Build portable EXE

On Windows x64, run the helper script (supports `--no-pause` for non-interactive runs):

```powershell
.\\build_portable.bat
```

Or manually:

```powershell
pip install -r requirements-dev.txt
pyinstaller --noconfirm --clean AntigravityBrowserManager.spec
```

Output: `dist\\AntigravityBrowserManager.exe`.

The EXE is portable in the sense that Python and project dependencies are bundled. Settings, logs and Chrome profile data remain under the current Windows user's `%LOCALAPPDATA%` directory. Chrome itself must be installed separately.

## First-use workflow

1. Launch `AntigravityBrowserManager.exe`.
2. Confirm that Chrome 144+ is detected.
3. Keep the default profile or create/select a dedicated profile.
4. Choose a free local port (default `9222`).
5. Click **Start Chrome**.
6. If Chrome displays a remote-debugging permission prompt, review and approve it.
7. Wait for the CDP status to show **Connected**.
8. In Antigravity IDE/CLI, run `/browser` followed by a task.
9. When finished, return to the utility and click **Stop Chrome**.

For Antigravity IDE, make sure Node.js is installed and `npx` works in the same environment in which Antigravity runs.

## Troubleshooting: `Unexpected server response: 404` / `DevToolsActivePort`

If Chrome DevTools MCP uses `--autoConnect`, it reads the default Chrome profile's `%LOCALAPPDATA%\Google\Chrome\User Data\DevToolsActivePort`. When this utility launches an **isolated** profile on the same port (default `9222`) while a stale `DevToolsActivePort` points to another browser UUID, MCP connects to the wrong UUID and receives HTTP `404`.

The utility detects this mismatch automatically (read-only) and shows a warning in Diagnostics. To resolve it:

- Configure Chrome DevTools MCP with `--browser-url=http://127.0.0.1:9222` so it queries `/json/version` directly, **or**
- Move the isolated profile to a different port (e.g. `9223`) and enable remote debugging in your regular Chrome via `chrome://inspect/#remote-debugging` if you want `--autoConnect`.

## Limitations of 1.0.0

- Does not install Chrome, Node.js, Antigravity or the Chrome DevTools MCP package.
- Does not automate Chrome's remote-debugging consent prompt.
- Does not configure Antigravity permissions/allowlists.
- Does not claim to detect whether Antigravity itself has attached to CDP. It verifies that Chrome's local CDP endpoint responds.
- Does not support macOS or Linux in this release.
