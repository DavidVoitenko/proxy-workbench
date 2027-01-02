# Look, language, reading aids
[Русский](look-and-reading.ru.md)

You can pick which page opens first, show more or fewer controls, switch the theme or language, and use the app in a narrow window, with a keyboard, or with a screen reader.

In **Internet**, press **Simple view** to keep one large button and safety messages. **Full view** brings back the other controls. This choice is separate from advanced mode.

## Open the page I use most at startup

1. On the very first launch, the screen **What would you like to do?** appears with two choices.
2. Choose **Open blocked sites** to start on **Internet**, or **Find proxies** to start on **Check** (called **Scan** in advanced mode).
3. To change this later in a wide window, find **Open at start** at the bottom of the window and switch between **Internet** and **Check** (or **Scan** in advanced mode).
4. In a narrow window (under 768 pixels wide), press the gear button **Settings** at the top and press **Open at start** to switch between them.

Your browser remembers this choice for the app's local address. If the desktop **Internet** tab is not available on your setup (for example, in Docker), the **Open at start** control stays hidden and the app opens **Check** (or **Scan**).

## Show more settings or go back to the simple view

1. Open Proxy Workbench. The simple view shows **Internet**, **Check**, **Proxies**, **Gateway**, **Sources**, and **Tools**, with extra options folded under **More settings**.
2. In a wide window, press **Advanced mode** at the top to show every section: **Internet**, **Scan**, **Results**, **Rotating Gateway**, **Mobile & Clients**, **Sources**, **Tools**, **Pools & Schedules**, **API Keys**, and **How it works**, along with full tables and extra controls.
3. Press **Advanced mode** again whenever you want to return to the simple view.
4. In a narrow window (under 768 pixels wide), press the gear button **Settings** at the top and press **Interface** to switch between **Simple** and **Advanced**. Extra sections appear inside the **Settings** sheet.

Opening an advanced-only tile from [The Tools page](all-tools.md) turns on the advanced view only for that visit and switches back when you leave. Choosing an advanced section from **Find a tool** asks **Enable advanced mode?** first.

## Switch between dark and light themes

1. Open Proxy Workbench. It starts in the dark theme by default, whatever your system color setting is.
2. In a wide window, press **Light theme** at the top to switch to light colors, or **Dark theme** to return.
3. In a narrow window (under 768 pixels wide), press the gear button **Settings** at the top and press **Theme** to switch between **Dark** and **Light**.

Your choice applies across all pages and is remembered in the browser for this local address.

## Change the language of the app

1. Open Proxy Workbench. Choose from 24 languages. Arabic, Persian and Urdu use a right-to-left layout.
2. In a wide window, press the two-letter button at the top (for example **EN** or **RU**) or the language button at the bottom of the left panel (for example **English** or **Русский язык**).
3. In a narrow window (under 768 pixels wide), press the gear button **Settings** at the top and press **Language**.
4. Choose a language from the list.

Pages, error messages, and the desktop tray menu all switch to the chosen language. All language packs live inside the app, so no internet connection is needed. If a pack is missing a phrase, the app shows it in English.

## Use the app in a narrow window or on a phone screen

1. Resize the browser window below 768 pixels wide, or open the local page on a small screen. The narrow layout turns on automatically with no switch needed.
2. Use the bottom bar to move between **Internet**, **Check**, **Proxies**, **Gateway**, and **Sources**. Press the **Tools** icon beside the gear at the top to open all tools.
3. Press the gear button **Settings** at the top to open the bottom sheet with **Language**, **Theme**, **Interface**, **Open at start**, **Updates** (when available), **It did not work? Write to us**, **About the project**, **Find a tool**, **Getting started**, and any advanced sections when **Advanced** mode is on.
4. On **Proxies**, tap a compact proxy card to open its details in a bottom sheet, or press **Filters and export** to open search, filters, downloads, and **More** in a bottom sheet. Below 600 pixels wide, cards show only the country flag without the country name text.
5. Close any bottom sheet by swiping its top handle down, pressing **Close**, tapping outside the sheet, or pressing `Escape`.

- **Pinned copy button.** On **Proxies**, **Copy all** stays anchored above the bottom bar so it stays reachable while you scroll.
- **Android VPN app.** This layout is for the local web interface; for the phone VPN app, see [Workbench VPN](../start/phone-android.md).

## Try the app offline with sample data

1. Without installing anything, open [the demo page on the project site](https://proxyworkbench.com/try.html), or open `docs/demo.html` in your browser with `demo.js` and `demo.css` in the same folder.
2. Inside a running app, open `/demo.html` on the app's local address, or press `Ctrl+K` (on macOS `⌘K`) and pick **Interactive demo ↗** in **Find a tool**.
3. When **Advanced mode** is on (or inside the **Settings** sheet in a narrow window), you can also press **Interactive demo ↗** in the **Getting started** bar.
4. Explore **Internet**, **Check**, **Proxies**, **Gateway**, and **Sources**. A banner at the top reads **This is a demo: there is no real connection, and all data is made up.**

The demo runs in memory with 20 sample proxies on documentation addresses such as `192.0.2.x`, `198.51.100.x`, and `203.0.113.x`. It makes no network requests and does not change your saved settings. Saved check history is empty and report comparison is not available. On **Proxies**, search, country, and sort fields do not filter the sample list, while **Check speed and cleanliness** with **Only clean**, **Only fast**, and **Fastest first** work on those sample rows.

## Use the app with a keyboard or a screen reader

1. Open Proxy Workbench and press `Tab` or `Shift+Tab` to move across tabs, fields, and buttons. A visible focus frame follows the keyboard and hides when you click with a mouse.
2. Press `Enter` on a sidebar tab to switch pages. Focus moves directly to the heading of the new page.
3. Press `Ctrl+K` (on macOS `⌘K`) or choose **Find a tool** to jump to a section or tool. Type a word, move with `ArrowDown` and `ArrowUp`, and press `Enter`.
4. Inside menus and pickers such as the language list or country list, move with the arrow keys (`Home` and `End` also work in the language menu), toggle options with `Space`, and confirm with `Enter`.
5. Press `Escape` to close any menu, bottom sheet, or dialog; focus returns to the button that opened it. In scrollable quality and comparison tables in advanced mode, focus the table area with `Tab` and scroll left or right with the arrow keys.

- **Named landmarks and controls.** Navigation, main content, dialogs, and icon buttons such as **Settings**, **Close**, and copy buttons carry localized labels. Decorative icons are hidden from speech.
- **Status updates without table noise.** Notifications, scan progress, and connection status announce updates politely. The results table, jobs list, and connection timer stay quiet so background refreshes do not interrupt reading.

## Turn off animations

1. Open your operating system's accessibility or display settings outside Proxy Workbench. There is no separate animation switch inside the app.
2. Turn on the option to reduce motion or turn off visual animation effects.
3. Open or return to Proxy Workbench.

Transitions and animations become instant, smooth scrolling turns into instant jumps, rolling numbers and progress lines stop animating, and the keyboard focus frame jumps directly to the next control without gliding.

## If it did not work

- **This language pack failed to load.** Keep Proxy Workbench running locally and check that its program files were not moved or deleted, then pick the language again. English and Russian are built in and work without separate pack files.
- **Open at start is not shown.** This setting appears only when the desktop **Internet** tab is available. Without the desktop app (for example, in Docker), the interface always starts on **Check** (or **Scan** in advanced mode).
- **Language, theme, or start page reset after a restart.** Your browser keeps these choices for the app's local address. Clearing site data, opening a private window, or running the app on another port clears them, so choose them again.
- **No matching tools or sections.** Try a shorter everyday word, or press `Escape` and open **Tools** on the left. `Ctrl+K` (`⌘K`) does not open while the first-run screen or another dialog is open.
- **Animations are still playing.** The app reads your system's reduced-motion setting through the browser. Check that it is turned on in system settings and not overridden by browser privacy settings, then reload the page.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
