# Recover the local rotating gateway

Open **Rotating Gateway** to see the current address. If another application holds the requested port, Workbench shows the port number. It does not stop that application or silently change the port.

- Choose **Retry** after freeing the port. Workbench tries the same port again.
- Choose **Choose an available port** to let the operating system allocate a port on loopback. Copy the new address into your clients. Workbench keeps this choice for the current session. A later launch uses the usual startup settings.

The desktop host restarts a running gateway after wake or a network change. It combines closely spaced wake and network signals. A gateway you stopped stays off. If you restart it or choose a free port while a signal is waiting, that signal leaves the new local listener running. Missed schedule intervals use the existing wake dispatcher.

The GUI checks that its gateway thread still runs and that its event loop responds. These checks do not contact any proxy or website. A blocked event loop must respond before Workbench can safely close its connections. If a replacement fails immediately, the GUI waits for a manual retry.

If the worker exits while Workbench is waiting for it to acknowledge a stop, Workbench finishes closing the old listener before processing queued wake and network signals. A manual stop stays in effect. During automatic recovery, a failed attempt to reclaim the port reports the port conflict immediately. If the worker is still running and cannot finish closing, Workbench keeps the old listener under observation and does not start another one.

Restarting interrupts current connections. Recovery revokes LAN sharing even if you enabled it while the network signal was waiting. If the local port is busy, sharing stays off after a retry. Review the current network and confirm LAN access again if you want to share it. The personal gateway and system proxy settings are separate.

These controls change the local rotating gateway only. Existing PAC and Clash exports describe upstream proxies. The browser interface and the API have their own ports.

## When the browser interface cannot open

The interface normally asks the operating system for an available loopback port. If you selected a fixed port and another program holds it, retry after freeing that port or explicitly select an available one. Windows uses **Try Again** and **Continue**. The second choice asks the system for an available port. macOS and Linux desktops with Zenity offer **Retry** and **Choose an available port**. Cancelling leaves the port unchanged.

When no dialog is available, or with `--no-browser`, the startup message gives the requested number. Run the same command with `--port 0` to choose an available port, or keep the original `--port` value to retry it. For example, `proxy-workbench gui --port 0` starts the browser interface alone.

A second desktop launch first contacts the running application through its local control channel. If it has to use the saved browser address, Workbench checks the data-folder lock and the running interface’s public launch identifier. If verification fails, wait for the other instance to finish starting or close it before retrying. Changing ports does not bypass the data-folder lock.
