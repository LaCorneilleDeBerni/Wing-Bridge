# Changelog

All notable changes to Wing Bridge are recorded here.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and
the project aims for [semantic versioning](https://semver.org/).

## [Unreleased]

## [1.2.0] — 2026-12-11

Build **#304** on both platforms. A minor release: it fixes what a user found after
downloading 1.1.0 on Windows and launching it several times, and adds new features (an icon
that shows the app is running, a dedicated window on Windows, in-app problem reporting;
see below).
**Verified on real machines.** Windows 11 PC (build 299, Opera): the page opens in 1 to 2
seconds instead of 12 to 28; three launches within a few milliseconds leave a single copy
listening; a second launch with a tab open does nothing; closing the tab and reloading
never stops the app; 🔄 restarts the bridge without a second window; ⏻ Quit shows the
"stopped" notice and leaves nothing listening; the taskbar button brings the window forward
(32 ms when the tab is shown) and, when the tab is hidden behind others or the window is
minimized or the page is asleep, selects it without opening a new window (about 1 to 1.5 s,
three tries on a minimized window; two windows: the most recently active one; double click:
one search); with the tab closed it opens a new dedicated window; the unplugged-wing pill is
orange without a stale rate; with build 304 (final): version shown, report dialog (copy, GitHub page opened with the report copied, file, personal-data search on a real report: none found), cold starts with Opera closed (3 of 3 normal; over all cold starts of builds 302 to 304, one page out of nine stayed blank with "…" and its cause was not found — a safety net now reloads such a page once after 10 s, forced on purpose and seen reloading once, without loop), hidden-tab click, 🔄, ⏻ Quit. Mac (Safari, macOS 27, build 294 for the pill and 🔄 with the
wing plugged in, ~31 Hz): Dock icon with its dot (it stays after 🔄), click and Cmd+Tab
bring the page back, Quit shows the "stopped" notice, the Mac can sleep. The **bug / idea
report** (builds 300 to 302) was seen on a Mac by the author (dialog, buttons, appearance); the
anonymisation was checked with the real user and machine names of that Mac. **Not verified**:
a report e-mail actually received (the Windows PC has no mail client); the safety net's automatic test (needs Node.js, absent on the Windows test PC, so run on the Mac only);
the dedicated window with Edge, Chrome, Firefox, Brave and Vivaldi; the first activation of
the hidden-tab search on a browser that had never been queried (Chromium turns on its
accessibility mode, the cost was not measured; Opera's load after a click was under 1 % of the
machine); the Mac with the final build and the wing plugged in beyond the checks above; Intel Mac.

### Added

- **Report a bug / suggest an improvement from the app.** *Settings → Report a bug or suggest an idea* prepares a report (version, build, system, wing and grandMA3 state, end of the log) that you read in full and send yourself: **Open on GitHub** (your default browser, a new issue with a summary already filled in), **Copy the report** (to e-mail it, no GitHub account needed) or **Create a file**. Folder, user and machine names, API tokens, e-mail and MAC addresses and private IP addresses are removed first (127.x is kept). **The app sends nothing by itself** and holds no token or secret: it only opens your browser when you click. Issue templates for bugs and ideas were added to the repository. The e-mail address for reports is not set yet.
- **On Windows, Wing Bridge opens in its own window, without tabs.** It always uses your default browser: Edge, Chrome, Brave and Vivaldi open in app mode (`--app`, no tabs; Brave and Vivaldi not tested on real hardware), while Opera and Firefox open a separate window (`--new-window` / `-new-window`: Opera ignores `--app` when it is already running, so it keeps its tab bar). If the window never loads the page (30 s without a heartbeat — a browser started cold restores its whole session first), an ordinary tab is opened instead. Any other default browser, or an unreadable setting, keeps the previous behaviour (a tab in the default browser) and says so in the log. The taskbar button now brings that window back instead of opening a new tab; if the page sits in a background tab of a window full of other tabs (Opera started cold restores its whole session into one window), the tab is found through UI Automation, selected and its window brought to the front (PowerShell is started for this, about 1 s, only on a click of the button; checked by hand on Opera only, the code itself has not run on a real Windows machine; Edge, Chrome, Firefox, a minimised window and the extra processor load Chromium may show once its accessibility is switched on are not verified). Not tested on a real Windows machine at the time of writing.
- **An icon shows that Wing Bridge is running, and lets you reopen or quit it.** On macOS the app now has its icon in the Dock, with the white dot under it while it runs; a click brings the page back, and right-click → **Quit** stops it cleanly (the wing is handed back first). On Windows the same role is played by a **button in the taskbar** with the usual underline while the app runs and nothing once it is stopped (no icon hidden under the “^” arrow): clicking it opens the page, and right-click on the button → *Close window* stops the app cleanly. It goes with the change below: since closing the tab no longer stops the app, you need somewhere to see that it is still running. If the icon cannot be shown for any reason, the app starts without it as before (`WING_SANS_ICONE=1` turns it off). **Verified on a Mac (macOS 27, Safari)**: icon and dot, click, right-click menu, Quit removes the dot. **Verified on a real Windows 11 PC (Opera)**: the button with its underline, nothing under the "^" arrow, click, "Close window" = clean stop. The Windows taskbar button is the second design (the first, a notification-area icon, was dropped at the author's request).
- **Cmd+Tab brings the page back on macOS.** The app has no window of its own, so switching to it did nothing; it now reopens the page (not within the first seconds after launch, and never twice in a row).
- **The page says when Wing Bridge has stopped.** After ⏻ Quit (or a crash) the open tab looked as if nothing had happened until you reloaded it; it now shows a full-page "Wing Bridge has stopped" notice after a few failed checks, and reloads by itself when the app is started again.

### Changed

- **Closing the browser tab no longer stops Wing Bridge; only ⏻ Quit does.** The signal the page sent when closing could not be relied on: Safari drops it (measured on macOS 27; known WebKit bugs), so on Safari the app almost never stopped, while on other browsers a reload or a slowed background tab could stop it in the middle of a show. One behaviour on every browser is safer. The Bridge tab says so, and the browser's generic "leave this page?" box is gone. Relaunching the app or typing the address again brings the page back.
- **README: a worn or generic USB hub or adapter can stop the wing from starting** (it stays in its bootloader). Seen on a Mac where the failures stopped after changing the adapter; plug the wing directly or through a good adapter. Wear is the author's hypothesis, not measured.

### Fixed

- **A page that never finishes starting at cold start now reloads itself once, and the language catalogues have a timeout.** Seen once in six cold starts on a Windows PC (Opera): the page was displayed but its script never started (indicators stuck on "…", nothing polling the engine), and nothing restarted it. If the page has not started after 10 seconds it now reloads once (at most once a minute, never when the "stopped" notice is showing or when the browser storage is unavailable), and each catalogue fetch gives up after 5 seconds and falls back to the text in the page. **The cause is not established**: this is a safety net, not a fix for a known bug, and it has not been seen working in a real browser.
- **The app no longer keeps the Mac awake:** only App Nap is disabled, system idle sleep stays allowed (the activity options wrongly included the "idle system sleep disabled" flag).
- Bridge pill now also says "waiting for the wing" on the Windows unplug path that goes through an automatic reconnection (mode idle with the bridge expected), instead of "stopped".
- **The Bridge indicator no longer shows a stale rate when the wing is unplugged.** With the wing unplugged it stayed green "active · 31.5 Hz" (or "stopped · 14.9 Hz"): the last measured loop rate was still displayed. It now turns orange "waiting for the wing — resumes by itself as soon as it is plugged back in", and no rate, "slow" flag or error counter is shown while no wing is connected. The same code was probably already in 1.1.0 (read from the code, not re-checked on that version).
- **Windows: clicking the taskbar button brings the browser window forward instead of opening one more tab each time** when the page is already open.
- **Quitting from the app icon is written to the log** (it left no line before).
- **One single "stopped" message, and it stays.** Quitting from the page used to replace it with its own text while the new "Wing Bridge has stopped" veil piled up on top, and the veil could vanish for a second and come back (the engine still answers a moment after the quit is confirmed). Now ⏻ Quit shows the veil at once, as the only message, and a successful poll no longer removes it; 🔄 (engine restart) never shows it. Verified on macOS (quit from the Dock: veil; relaunch: the open tab reloads by itself).
- **No second browser tab when the app is relaunched with the old tab still open.** The startup now waits 3 s before opening the browser and skips it if the old tab has reconnected meanwhile (log line "An already-open tab reconnected: no second tab is opened").
- **A page left open from before an engine restart reloads itself.** Its token was out of date, so its clicks were refused while it still looked alive.
- **"Restart the engine" (🔄) brings the bridge back.** The confirmation text promised that everything would resume, but the bridge stayed stopped. If it was running, the new engine starts it again as soon as the wing is connected.
- **The shortcuts are sent to grandMA3 again by themselves when it no longer holds them.** grandMA3 only keeps the shortcuts the app sets between two sessions if the show is saved (otherwise it gets its default ones back; seen on Windows, where the wing's *Go-* key did nothing after restarting grandMA3 until you clicked the amber dot). While the bridge is running and the plugin answers, the app now notices and sends them again (at most 3 times in 10 minutes, never when a shortcut collides). *Settings → Launch* has a switch for it (on by default).
- **No second browser tab after an engine restart.** The open tab reloads by itself; the new engine used to open another one.
- **The app no longer waits for the grandMA3 manual before opening its page.** At launch it read the ~360 keyword pages of the installed manual to fix the capitalisation of the profile's commands, *before* opening its port. With a cold disk cache and an antivirus scanning each page that took 12 to 60 seconds on a Windows PC: the app looked dead and people launched it again. The manual is now read in the background right after startup, and the loaded profile's commands are corrected as soon as it is read.
- **Windows: launching the app several times in a row no longer starts several copies.** The first launch of a freshly downloaded, unsigned `.exe` can take half a minute (the antivirus scans it); with no sign of life, a second and a third double-click started two more copies, all listening on the same port. The keyboard helper then reached a copy that did not know its token and refused to type into grandMA3. The app now takes a system-level lock before anything else; a second launch shows a message (“already starting”) and stops. The temporary file used to publish the API token also has a unique name now, so two copies can no longer collide on it.

## [1.1.0] — 2026-12-07

Build **#276** on both platforms. Verified between 2026-12-05 and 2026-12-07 on a real
Windows 11 PC (AZERTY keyboard, wing, grandMA3 2.5.1.0) and on a Mac (macOS 27, wing,
grandMA3 2.4.2, 2.5.0 and 2.5.1): the network-access card and the firewall prompt, the
update check, the Desktop shortcut, the setup cards, the plugin v14 and closing grandMA3
with it running (no crash on any of the three versions), the automatic bridge start,
unplugging and replugging the wing (the bridge resumes by itself), the new Go+, Go- and
Pause keys on both platforms, the two shortcut dots and the setup card that read
grandMA3's real shortcut table, and a firewall Block rule not cutting the DMX of a
grandMA3 on the same PC. Updating the macOS app from 1.0.3 to 1.1.0 was tested as a user
would do it: the keyboard helper's permission was kept. **Not verified**: the Desktop
shortcut on a OneDrive-synced desktop, DMX coming from another computer through the
firewall, the DMX output on the wing's XLR sockets with a real fixture (everything points to it working: sACN from a real grandMA3 was received and decoded, but no fixture was driven), the LTC outputs, MIDI (not handled), the green state of the DMX dot (it needs incoming DMX), the plugin on
grandMA3 1.9.3 (it installs and does not crash, but reads the console poorly), and the
integrated firmware capture on the PCs where it was reported to fail (cause not
established).

### Added

- **Two new status dots.** At the top of the window, a **DMX** dot appears next to *Keyboard* only when the DMX output is switched on (*Settings → DMX*): green = DMX is being received and broadcast, red = nothing is broadcasting. In the *Keys* tab, next to “Assigned keys”, a dot says whether grandMA3 really holds the app's keyboard shortcuts (green), some must be sent again (amber, click to resend), or it cannot be checked because the plugin is not answering (grey).
- **The setup's “Keyboard shortcuts” card now reflects grandMA3's real table.** It used to turn green once a send had succeeded at any time; it now turns amber (“send them again”, never blocking) when the plugin sees that grandMA3 no longer holds our shortcuts (show or version change, or an edit inside grandMA3). Without the plugin it keeps the previous rule.
- **Optional “Start the bridge automatically” setting** (*Settings → Launch*, off by default). When on, the bridge is armed at every launch and starts by itself as soon as the wing is connected (same mechanism as the automatic resume after a cable is pulled). Before, an app launched from the Desktop shortcut connected the wing but left the bridge stopped until you clicked *Start*.
- **Windows: the firewall question now comes at the right moment.** Wing Bridge receives grandMA3's DMX (sACN, Art-Net) on UDP ports 6454 and 5568, which makes Windows ask “Allow Wing Bridge to access the network?”. It used to pop up at launch, unexplained (and “Cancel” leaves a lasting *Block* rule). Now, in the Windows app, those ports stay closed until you have read a new optional **“Network access” card** in the guided setup (right after Firmware) and clicked *Continue*; Windows then asks its question, right after the explanation. The card says why the app needs the network (sACN and Art-Net; it also notes that the update check does not need this permission and can be stopped any time in *Settings → Updates*). You can skip it: network DMX simply stays off until you ask from *Settings → DMX*. Existing installations (a settings file already present) are not affected: their DMX keeps working. The app cannot see your answer to Windows, only that it asked. macOS and running from source: unchanged.
- **Update check** (*Settings → Updates*, on by default, can be turned off). At launch and then once a day, Wing Bridge asks GitHub whether a newer release exists and, if so, shows a banner with a *View the release* button (and *Later*). It never downloads or installs anything. It is the only outgoing connection of the app: only your IP address is visible to GitHub, nothing else is sent, and any failure (no Internet, timeout, odd reply) is silent and has no effect on the bridge or the wing. The page it opens is always inside this repository's releases.
- **Windows: a “Desktop shortcut” button** (*Settings*) creates a `Wing Bridge` shortcut on the Desktop (OneDrive-redirected Desktops included). Uninstalling removes it. Not shown on macOS, where `Wing Bridge.app` already launches like any app.
- **Windows: optional “Desktop shortcut” card in the guided setup**, right after Firmware (the setup has 9 cards on Windows with this card alone, 10 with the network card below; macOS unchanged). It is orange until the shortcut exists, never blocks “Next”, and the setup opens on it right after a successful firmware capture.

### Fixed

- **“Send shortcuts” now repairs a shortcut that grandMA3 emptied.** grandMA3 can end up holding no keystroke at all for an entry (seen on a Mac: Go+ lost its `Space`); the app compared only entries that held a keystroke, said “up to date” and left it empty. An empty entry is now reported as not applied and sent again.
- **Go+, Go- and Pause now use grandMA3's large keys.** The defaults pointed at the small keys (`Ctrl+G`, `Ctrl+Alt+G`, `Ctrl+P`), which only type the keyword into the command line: “Go+” appeared in the bar but nothing ran. The wing's Go+ button now sends `Space` (grandMA3's *Go+ [large]*, immediate Go+ on the selected executor), Pause sends `Alt+Space`, and Go- sends `Alt+B` (grandMA3's default `Ctrl+Space` is taken by macOS, and `Shift+Space` makes grandMA3 show its Shift options). Existing profiles that still hold the old defaults are migrated; a shortcut you chose yourself is left alone. Measured on a Mac (Space, Alt+Space with the keyboard); not yet measured with the wing on Mac and on Windows (where `Alt+Space` opens the window menu).
- **A click made in an old browser tab no longer gets lost.** After the app was relaunched, the first click (for example *Start*) was refused (stale API token) and the page just reloaded. The page now reads the new token and replays the click once.
- **Desktop-shortcut card says it was not tested with a OneDrive-synced Desktop**, and the “Wing not initialized” log line no longer starts with a red cross (the wing usually finishes starting by itself). The OSC help no longer assumes a fixed name for the Windows loopback entry: it is the entry whose address is 127.0.0.1, and its name varies.
- **Windows: after the wing's cable is pulled and plugged back, the bridge now resumes by itself.** Windows reports the pull as an I/O error (errno 5) rather than a disconnection, so the automatic reconnection brought the wing back but left the bridge stopped. The reconnection now arms the same resume as a detected disconnection (not after a learning session).
- **Windows: the log no longer claims files were “reassigned to your account” at every launch.** Windows reports every file owner as 0, so the check counted all settings files as repaired. It now counts only files whose owner really changed.
- **Windows: a browser that drops a request no longer writes a false “Error … 500” line in the log** (`ConnectionAbortedError`).
- **The MA3 probe state is no longer reported active for a few seconds after launch from a days-old file** when grandMA3 was already running (the freshness is judged on the file date alone).
- **Setup cards no longer claim more than the app knows:** the OSC card says plainly that *Receive Command* cannot be seen until the plugin answers, and the Save card says “nothing to save” instead of “saved” when no profile was ever saved.
- **Plugin: no more `HasActivePlayback` deprecation warnings** (4 per second in the grandMA3 2.5 System Monitor).
- **OSC help names the Windows loopback interface** (“Loopback Pseudo-Interface 1”) and says the *Prefix* field must be empty.
- **grandMA3 crashed when closed while the Wing Bridge plugin was running** (reproduced 5 times out of 5 on macOS, grandMA3 2.5.1.0; no crash with the plugin missing, installed but not started, or stopped first). The plugin (now v14) loops with `coroutine.yield` instead of chained `Timer()` calls, and closes cleanly in our tests. The underlying cause is not established. Verified on macOS only; not yet verified on Windows.

### Changed

- **Builds now bundle TLS certificates (`certifi`)** for the update check, and every build script refuses a bundle or zip that lacks `certifi/cacert.pem` (a frozen macOS app has no system certificates: without them the check would fail silently). Building from source needs `pip install certifi`.
- Documentation: figures and cross-references brought up to date (83 checks, 8 setup cards), `HARDWARE.md` describes the 7-card capture flow, the known firmware-capture issue now says “cause not established”.
- Internal: three unused code items removed (no behaviour change); the local-files ignore rule now covers the whole `.claude/` folder.

## [1.0.3] — 2026-12-04

Build **#270** on both platforms. Verified on 2026-12-03/04 on a real Windows 11
PC (AZERTY keyboard, wing, grandMA3 2.5.1.0) and on a Mac (AZERTY, grandMA3,
wing): full integrated firmware capture runs (USBPcap absent, and already
installed), the capture rescue button, every wing key including long presses on
the Mac, and the one-click plugin install. Highlights: **one unified “Setup”
assistant (8 cards)**, **keyboard shortcuts that follow grandMA3's real reading
rules** (Windows fixed, macOS confirmed), and **a firmware capture that never
overwrites or removes an USBPcap it did not install**.
Not verified: keyboard layouts other than AZERTY, upper-case letters as
shortcuts. Known issue, under analysis: on some PCs the integrated firmware
capture did not work; the cause is not established (a USB-level problem is suspected).

### Fixed

- Firmware capture on Windows no longer installs over, or later removes, a
  USBPcap it did not put there. “Already present” used to mean only
  `USBPcapCMD.exe` under `Program Files\USBPcap` (or x86); a USBPcap installed
  elsewhere (Wireshark installer, custom folder) or half-removed (service or
  driver left, exe missing) looked absent. The exe is now also looked up in the
  folder of the `Uninstall\USBPcap` registry entry, and when no exe is found
  but the service key, `USBPcap.sys`, the class `UpperFilters` entry or the
  Uninstall entry exists, the capture refuses before any elevation or installer
  run, with a message (fr/en) asking to restart Windows or remove it by hand.
  A pending removal of our own install (`DeleteFlag=1`) keeps its dedicated
  message. The elevated script re-checks before the installer. Not run on
  Windows yet; the behaviour of the NSIS installer over an existing install is
  not established.
- Firmware capture on Windows: the final “USBPcap removed” verdict
  (`uninstall_ok`) is now computed after the NSIS uninstaller has finished and
  the final sweep has run, from the real state of the machine (USBPcapCMD.exe,
  the `Program Files\USBPcap` folder, `USBPcap.sys` and the USBPcap service),
  and, if something remains, the error names exactly what. Before, it was
  computed right after `Uninstall.exe /S`, so two real captures on Windows 11
  (03/12/2026) reported “not removed” although the machine was clean. Same fix
  in the “Remove the capture component” rescue script. To be confirmed on a
  real capture (not run on Windows when fixed).
- Firmware capture assistant (after a real capture on Windows, 03/12/2026): a
  card whose detection is green and that only waits for the “Next” click now
  reads “done ✓” instead of “in progress”, and shows a neutral “Step done —
  click Next” instruction instead of stale prohibitions (“leave it plugged in”,
  “do not replug yet”). At the end of a successful capture all seven cards read
  “done”, and the Setup window that opens next now shows a short transition
  banner and starts on the first step that is not green, instead of looking like
  the whole procedure restarted on step 1.
- Windows keyboard helper: a long press of a lone lowercase letter (a–z), a lone
  digit (0–9) or “+” is now really held (key down on press, key up on release)
  instead of being typed as a plain tap. Measured on Windows 11 / AZERTY /
  grandMA3 2.5.1.0 (03/12/2026): holding Oops (Ctrl+Z) worked, holding Store
  (letter “s”) did not, and the log said “appui long impossible ... tap normal”.
  The down and up events are exactly those of the tap (layout virtual key, no
  Shift; “+” as the Equal key, US scancode 0x0D, no Shift). Tap, capital letters,
  named punctuation, combos and macOS are unchanged.
  NOT verified: that grandMA3 reacts to a held Store like on a console; Windows
  key auto-repeat during a hold; non-AZERTY layouts; macOS (not touched).

- Windows keyboard helper: the base key of a combo with at least one modifier
  (Ctrl, Alt, Shift) and a letter a–z or digit 0–9 is again injected by US
  physical-position scancode (`KEYEVENTF_SCANCODE`), modifiers stay virtual keys;
  a lone letter or digit still goes by the layout's virtual key. Measured on
  Windows 11 / AZERTY / grandMA3 2.5.1.0: the Move button set to “Ctrl+M” did
  nothing with the virtual-key base (grandMA3 received “Ctrl+Semicolon”) and
  worked with US scancode 0x32, so with a modifier grandMA3 reads the physical
  US position. Press, release, tap and long press share one pure function.
  NOT verified: combos other than Ctrl+M (Ctrl+Z, Alt+S…), non-AZERTY layouts,
  capital letters. macOS not changed.

- Windows keyboard helper: punctuation keys (`minus`, `equal`, `semicolon`,
  `apostrophe`, `grave`, `comma`, `period`, `slash`, brackets, `backslash`) are
  now injected by the scancode of their US physical position
  (`KEYEVENTF_SCANCODE`) instead of a layout-dependent virtual key. Measured on
  Windows 11 / AZERTY: `minus` (VK 0xBD) maps to scancode 0 and `semicolon`
  (VK 0xBA) to the US position of “]”, so the wing's “-” button did nothing in
  grandMA3; with the scancode, “-” appears in the command line (measured
  2026-12-03). Modifiers still go by virtual key; other characters (“é”…) keep
  the previous path. NOT verified on Windows: the other punctuation keys,
  and non-AZERTY layouts. macOS not changed.

- Windows keyboard helper: letters a–z and top-row digits 0–9 go back to the
  layout's virtual key (an earlier unreleased change sent them by US-position
  scancode). Measured on Windows 11 / AZERTY / grandMA3 2.5.1.0: “a” sent as
  US scancode 0x1E did nothing useful, and US scancode 0x10 (the key labelled A
  on AZERTY) produced “At” — for letters grandMA3 reads the letter the user's
  layout produces, not the physical position (the wing's “At” button worked
  before that change). Digits again use the top-row virtual key without Shift.
  NOT verified: digits, the “+” button (sent as “=” without Shift), Ctrl+letter
  combos, capital letters, QWERTZ and other layouts. macOS not changed.

- Keyboard shortcuts: a lone punctuation character typed by hand (“-”, “.”,
  “/”…) is now stored under its key name (`minus`, `period`, `slash`…), like
  the default table, and sent to MA3 under the name its table uses (`Minus`,
  `Period`, `Slash`, `Comma`, `Equal`, `LeftBracket`, `RightBracket`). Before,
  “-” was sent as-is and grandMA3 refused it (“Illegal value: Set
  KeyboardShortcut … Property "Shortcut"”), so the wing's “-” button did
  nothing. The field shows the converted value; “-” and “minus” count as the
  same keystroke for the duplicate check. The shortcut help now says to write
  the key name for punctuation. A keystroke sent to MA3 can no longer be empty.
  Whether the physical “-” key of an AZERTY layout matches MA3's `Minus`:
  not verified on the console.

### Added

- The LGPL-2.1 license text of **libusb** is now shipped inside the app (`licences/`)
  and checked in both release zips, and `THIRD_PARTY.md` now lists the three
  vendored binaries (USBPcap installer, libusb dylib for macOS, libusb DLL for
  Windows), with where to get the source and how to replace the library.

- A keystroke can only carry one function: assigning a keyboard shortcut that
  another key already uses now asks “This key is already set on X. Replace it?
  X will no longer have a shortcut.” instead of silently creating a duplicate.
  Yes unassigns X and applies the new shortcut in one step; No keeps the old
  value. Same keystroke written differently (Ctrl/Control, Cmd/Command,
  Alt/Option, modifier order, case) counts as the same. Applies to both entry
  points (key table and “Other shortcuts”). A profile import or a migration can
  still bring a duplicate in (not covered by this prompt).

- Single setup assistant (first pass): a “Setup” button in Settings opens one
  blurred window with cards, same layout as the firmware capture assistant.
  It covers Firmware, OSC, Plugin and Check. Every step is always shown: green
  when already in place, red with the action to do it otherwise. “Next” only
  turns on when the card is green. On Windows the firmware card starts the
  existing capture assistant; on Mac and Linux it offers the `.bin` and
  `.pcapng` imports. The Check card starts the existing guided setup and can
  be skipped (orange). After a successful capture the assistant opens instead
  of the old where-will-you-use-it question.
- Setup assistant (second pass, part 1): two more cards after Check. “Keyboard
  shortcuts” is green only when the shortcuts were sent to grandMA3 and the
  keyboard helper has the Accessibility permission (not needed on Windows); its
  button is the same send as the Keys tab. A note says that turning ShCuts on in
  grandMA3 cannot be checked by the app. “Save and start” is green when the
  bridge is running; it offers “Save the configuration” and “Start the bridge”.
- Setup assistant (final shape): 8 cards — Firmware, OSC, Plugin, Check, Keyboard
  shortcuts, Save, Start, and a closing “Good to go 🎉” card. Save and Start are
  separate cards, Start keeps the window open, and “Finish” opens the Bridge tab.

### Removed

- Old five-step setup flow (pills A to E: OSC, Plugin, Check, Shortcuts, Done)
  in Settings → Firmware, now fully replaced by the single “Setup” assistant:
  its pill bar, the OSC and Plugin step panels, the “Personalise your wing”,
  “Pass to the next step” and shortcuts panels, the “Bridge started —
  configuration finished” banner, and the hidden “where will you use it?”
  question after a Windows capture (the assistant opens instead). Nothing is
  lost: every action lives in a Setup card. The “installing saves your
  grandMA3 show” warning moved to the Plugin card. The Firmware card keeps its
  description, capture block, the Setup / Export buttons and the manual
  fallback.

### Changed

- Remaining “Configure the firmware” wording aligned on the single “Setup”
  assistant (Settings → Setup, the main path; capture and import only as a
  fallback): engine log `journal.init.bootloader_fw_absent` and
  `journal.init.fw_empreinte` (fr + en, placeholders unchanged), the Bridge
  warning banner button (`ui.bridge.fw_banniere.bouton`, now “Setup” / « Mise en
  route »; its behaviour is unchanged: it opens Settings and highlights the
  Firmware card, where the Setup button is) and the two banner texts that said
  “imported” (“in place” instead), code comments, build script comments and
  `docs/HARDWARE.md`. Covered by check (5e) of the firmware smoke test.

- Engine log, “firmware not configured” message (`journal.init.fw_non_configure`,
  fr + en): it now points to “Settings → Setup” (the main path) and mentions
  capture from grandMA2 onPC (Windows) and import of a .pcapng / .bin only as a
  fallback, instead of the former “Configure the firmware” wording. No
  placeholders. Covered by check (5e) of the firmware smoke test.

- Windows firmware-capture assistant: while a card is in an AUTOMATIC phase
  (current card, capture running, no click expected: USBPcap install or removal,
  waiting), a small waiting ring is shown next to the card's status text, so it
  is visible that the app is working. It disappears when the card turns green
  (waiting for the click), on failure and when the capture ends. Plain ring in
  theme colours (no new vivid colour); no animation under
  `prefers-reduced-motion`. Covered by check (4) of the firmware smoke test.
  NOT verified on a real Windows capture (only the pure decision, run in node,
  and a source audit).

- Setup assistant: the hint “Next turns on when the step is in place.” is now
  hidden on the last card (“Good to go”), where the button is called “Finish”.
  It stays on the other cards. Covered by check (6h), folded into the existing
  setup-assistant check of the firmware smoke test.

- Settings, Firmware card: the description at the top is now one or two
  sentences; the detail (direct capture on Windows x64, import of a capture or
  a .bin on Mac, why) moved behind a “?” (help topic `firmware`). When the
  firmware is already in place, “Capture from grandMA2 onPC” is a secondary
  button (no longer a second yellow button next to “Setup”); it stays the
  primary button while the firmware is missing. Covered by the existing check
  (5c) of the firmware smoke test. NOT verified in a real browser on Windows.

- Firmware card: the manual `.pcapng` import now lives in a single
  collapsible “Manual fallback” block, closed by default and placed last in the
  card, on every system. The old discreet “Manual fallback” link and its
  show/hide logic are gone. The capture button is unchanged. The `.bin` import is
  only available from the Setup assistant's Firmware card.
- Plugin location in the grandMA3 Plugins pool: the default is now 1 (was 3),
  and the setup assistant's Plugin card shows the field before “Install the
  plugin”, with a note that grandMA3 asks Overwrite, Merge or Cancel when the
  slot is taken. A new “?” help topic explains it.
- The “settings to make in grandMA3” help is rewritten for a new user, in the
  order they are needed: an open session with the network on (Menu → Network),
  then OSC, then the plugin, then the keyboard shortcuts. A short version opens
  from the “?”, the full one is in the Help tab; the dated note about one
  machine's case is gone.
- Keys tab, “Keyboard shortcuts to MA3” card: trimmed down. No more key counts
  (they meant nothing from one wing or machine to another) and shorter status
  messages. The “?” windows of this tab (shortcuts, Accessibility, shortcut
  conflict) now show a short summary with a “More details in Help” link that
  opens the matching section of the Help page, where the full text lives.
- Faders and Encoders tabs: the large introduction boxes and the two collapsible
  help blocks are gone. Their text now lives behind a “?” button (short summary
  plus a “More details in Help” link to the Help page). The link itself now uses
  the app's muted colors instead of the default underlined blue.
- Keys tab: the long introduction block (which described the app's former
  behaviour) is gone. Each mode (learning, guided setup) now has a small “?”
  button that unfolds a short summary of what it does.
- Reloading the page while the learning mode is active no longer leaves you on
  the Bridge tab with the wing silently not sending to MA3: the Touches tab
  opens, where the “Stop learning” button is.
- The LED of an executor button now goes fully off when the slot is empty, as on
  a real wing. “Empty” is only concluded when the MA3 probe is alive, reports a
  current page and lists other executors but not this one; without a probe, with
  an empty list or for any listed executor, behaviour is unchanged (pilot light
  or the usual levels).
- The bridge now restarts by itself when a guided setup (or learn mode) that
  was started while the bridge was running ends, whether it finished or was
  stopped. It never restarts if the wing is unplugged, and a new
  “Guided setup” checkbox in Settings (checked by default, saved in
  `settings.json`) turns this off to get the previous behaviour.
- “Learning mode” and “Guided setup” (Keys tab) are now mutually exclusive:
  starting one greys out the other, and the running one's own button becomes its
  stop button (“Stop learning” / “Stop guided setup”), so neither can be started
  or stopped from the other any more.

## [1.0.2] — 2026-11-16

Build **#254** on both platforms. Windows verified on 2026-11-16 on a real PC
with a wing and grandMA3 onPC: integrated firmware capture end to end in the
new 7-card guided flow (identical firmware, USBPcap removed), refused-write
warning, firmware indicator, cancel. macOS: same source, 83-control smoke test.
Highlight: **the firmware capture assistant is now guided** — one card per
step, you press “Next”, and nothing automatic starts before you do.

### Changed

- **Firmware capture assistant is now semi-automatic: 7 cards confirmed by
  you.** The two known failures (Dell, Asus 2026-11-12) came from an assistant
  that moved on by itself on a false or premature detection. Each card now
  shows its detection dots (green / red / orange) and waits for a **Next**
  click, enabled only when the detections are green; the automatic parts
  (Windows permission + USBPcap install, extraction, USBPcap removal) only
  start on that click, and a click arriving while a detection is red is
  ignored and logged. Timeouts are safety nets behind the click, not
  drivers. Not yet tested on a Windows machine (superseded: verified on
  2026-11-16, see above).
- **Capture assistant, UI pass after the first real test (Windows x64).** The
  assistant now opens as a modal panel ("Step N/7") over a blurred page while
  it runs; the "Capture from grandMA2 onPC" button is hidden during the
  capture; the panel closes by itself after a success or a cancel (it used to
  stay, Cancel included, until F5) and stays only after a failure (red dot +
  Retry). The manual .pcapng/.bin import is tucked behind a discreet "Manual
  fallback" link where the integrated capture exists; on macOS/Linux it stays
  visible, being the only path. "Firmware not configured" messages point to
  "Capture" on Windows x64, to the import elsewhere. Only one accented
  (yellow) button per step. Not yet tested on a Windows machine.
- Help and diagnostic texts about grandMA3's OSC page no longer say just
  “`Interface` ≠ `<None>`”: `Interface` must be consistent with `Preferred IP`
  and the destination (local MA3: `lo0 (127.0.0.1)` + `127.0.0.0/8` +
  `127.0.0.1`), and an output line must not share port 8000. Seen on
  2026-11-12: `en0` + `127.0.0.0/8` opened no port at all, with no message.

### Fixed

- Disabled buttons now look disabled (a general `.btn:disabled` rule: greyed,
  no hover): "Next" was blocked but still plain yellow. A deliberate cancel of
  the firmware capture is now logged as "cancelled by the user", not as a
  failure.
- A request refused for a bad API token or a foreign Origin was answered
  (403) **before its body was read**, so the server closed the connection with
  unread bytes and the client could see “connection aborted” (WinError 10053)
  instead of the 403 — seen on Windows, 1 time in 4, in the smoke test; in the
  real interface a stale token became “engine unreachable” instead of the
  page reload the 403 triggers. The body is now drained before refusing.
- **Firmware capture, step 2 (“Unplug your wing”) could move on without an
  unplug**: a single “not on the bus” sample was taken as an unplug, while a
  wing re-enumerating (firmware pushed by grandMA2 onPC) or rebooting in
  bootloader drops off the bus by itself for a moment. The step now requires
  the wing to be absent for 5 s in a row (the same threshold the USB loop
  uses), and step 1 now says to unplug the wing **before** launching grandMA2
  onPC. Not yet tested on a Windows machine.
- Firmware capture log no longer says “no usable transfer — stopping the
  capture” right before a successful extraction; the “no transfer” failure
  message now names the likely cause first (wing not unplugged / transfer
  before the recording started), and “Wing in bootloader … unplug” now says
  the wing may still finish starting on its own (~30 s) before asking to
  unplug. Text only.
- The Bridge dot's “N DMX/LED write(s) refused by the wing” warning was never
  reset: after a firmware capture it kept showing `[Errno 19] No such device`
  while the wing was back and healthy, until the engine was restarted (known
  issue of 1.0.1). The counter and its last error are now cleared on every
  successful (re)connection, on the same path that logs “Wing connected”.
- **“Wing USB” indicator and Bridge banner lied when no firmware file was
  imported but the wing was running** (firmware kept in RAM by its power-only
  USB plug; seen on 2026-11-12 on Windows: 30 Hz loop, “operational … no
  reset”, yet “the wing can't start until a firmware is imported”). Both now
  look at the wing's real state: connected → “running on the firmware kept in
  its memory, import one before the next unplug or restart”; not connected →
  the “can't start” alert is kept. Display only, no change to the connection
  logic. Guarded by smoke check 23 (f), which runs the decision in node for
  both states.

## [1.0.1] — 2026-11-12

Maintenance release: same features as 1.0.0, 15 fixes from a full code audit,
known issues documented. Build **#253** on both platforms. Verified on
2026-11-12 on a Windows x64 PC with a real wing and grandMA3 onPC (USB loop,
faders, held executor across a page change, LED feedback, profiles, firmware
capture); the macOS build is the same source, checked by the 83-control smoke
test.

### Fixed

- **Executor held down while MA3 changes state** (page turned with the other
  hand, probe stale): the “Off” was recomputed on release and could be lost,
  leaving the executor **stuck on**. The Off is now decided at press time and
  replayed as is on release.
- Button LED could stay frozen if LED feedback or the chaser was toggled
  between press and release.
- *Save as…* with a reserved name (`__reference__`, `__autosave__`, the
  shipped fallback profile) silently overwrote the safe config; now refused
  (403) and reported in the interface.
- `/api/profile/favori` was not confined to the profiles folder.
- An invalid OSC target in `settings.json` made **all** other settings fall
  back to defaults on the next save; only the target does now.
- A failed profile save could let the auto-save delete the recovery file.
- A command-line verb expiring between two reads could send `None Executor N`.
- A faders-pickup reset from the UI during a USB loop iteration lost one tick.
- Uninstall dialog claimed success when the engine had not answered; six other
  buttons could leave a “working…” text forever after a failed request.

### Known issues

- **Integrated firmware capture can hang on some PCs** (seen on a Dell XPS
  7590, Windows 11 Pro: every attempt stalled at step 3 then failed with no
  interface detected). Cause not established. Workaround: manual Wireshark
  capture + *Import a capture*. See `README.md`, “Known limitations”.
- **Capture assistant, step 2 (“Unplug your wing”) can move on without an
  unplug** (seen once, 2026-11-12): a single “not on the bus” sample is taken
  as an unplug, while a wing in bootloader drops off the bus by itself for a
  few seconds. If grandMA2 onPC pushes the firmware before the recording
  starts, the capture fails with a misleading “check grandMA2 onPC is
  running” message. Workaround: **unplug the wing before launching grandMA2
  onPC**, then follow the steps; a second attempt succeeded.
- On a successful capture the log can still say “no usable transfer —
  stopping the capture” right before “valid firmware blob extracted”, and
  “Wing in bootloader … unplug then replug” right before “Late auto-start …
  resumed”. Read the last line, not the first.
- The Bridge dot's “N DMX/LED write(s) refused by the wing” warning is never
  reset; it stays until the engine is restarted even after a clean reconnect.
- The Wing USB dot can say the wing “cannot start until a firmware is
  imported” while the wing is actually running (firmware kept in RAM by its
  power-only USB socket): it checks the file, not the wing.
- **All status dots grey (“…”) with an empty log, on a PC that has not been
  truly restarted for weeks**: Windows had stopped recycling `TIME_WAIT`
  connections on port 8765 (16 058 of them, the whole dynamic port range) and
  even v1.0.0 could not listen. Fix: **Restart**, not *Shut down* — Fast
  Startup turns *Shut down* into a kernel hibernate that keeps the broken
  TCP state. See `docs/WINDOWS.md`, “Port 8765 saturé”.

## [1.0.0] — 2026-09-27

First public release. Wing Bridge makes a grandMA2 onPC command wing (VID
`0x03EB` / PID `0x160B`, genuine MA hardware or a compatible model) work with
grandMA3 onPC.

### Added

- **Wing USB protocol fully reverse-engineered**: bootloader, upload of the
  application firmware into RAM, handshake, state packet, LED map.
- **Keys → grandMA3**: each physical key is assignable to an MA3 command (OSC)
  or to a keystroke injected into the command line (“console mode”). Short press
  / long press relayed faithfully, double-press configurable per key.
- **Faders → grandMA3**: 8 faders, type configurable per fader (executor,
  crossfade, GrandMaster, Speed Master…), with pickup when the console has moved
  without the fader.
- **Encoder wheels → grandMA3**: 4 wheels, configurable attribute groups, option
  to follow the fixture selected in MA3.
- **2 DMX outputs** on the wing's XLR ports, fed by grandMA3's sACN / Art-Net
  (the wing becomes a 2-universe node).
- **Button LEDs driven**: backlight at rest + press feedback, and feedback of
  the executors' real state when the MA3 probe is installed.
- **MA3 Lua probe** (`src/plugin_ma3/`): a plugin to install in grandMA3, on the
  same footing as the firmware. It makes grandMA3 report its state (current
  page, executors, masters, shortcuts, OSC config) — the only feedback channel,
  OSC only goes one way. Without it, the app drives MA3 blind (no LED feedback,
  no fader pickup): it does not crash, but runs degraded.
- **Plugin state in 5 situations**: the “MA3 probe” indicator and the grandMA3
  card now distinguish plugin active / plugin inactive (restart with
  `Plugin 3`) / plugin not installed / plugin installed but grandMA3 off /
  plugin not installed and grandMA3 off — the app knows whether the files are in
  place even with the console closed. The setup step offers “Restart the plugin”
  when the files are already there, instead of a full reinstall.
- **Tested with grandMA3 onPC 2.4.x and 2.5.x** (up to 2.5.0.3, probe under
  Lua 5.5).
- **Named mapping profiles**: one profile per wing, reassignable in the
  interface, without touching the code.
- **Firmware acquired by the user**: the distribution does not contain
  `wing_firmware.bin` (MA Lighting's property). The app helps extract a copy
  from a grandMA2 onPC capture (`.pcapng` or `.bin` import, sha256 check); on
  Windows x64, integrated capture through vendored USBPcap, installed for the
  duration of the capture then removed.
- **Windows x64 port**: keyboard helper (`SendInput`), grandMA3 detection,
  integrated firmware capture. macOS (Apple Silicon and Intel) remains the
  reference target.
- **Built-in uninstaller** (Settings tab).
- **Bilingual French / English interface**: flag selector 🇫🇷 / 🇬🇧 in the
  header, in-house engine with no dependency (`src/ui/i18n.js`), flat catalogue
  (`src/locales/*.json`) served by a dedicated route. French by default and as
  fallback; the choice is remembered. All interface text is extracted into the
  catalogue. See `docs/I18N.md`. The `en.json` catalogue is translated (MA3
  vocabulary and literal MA3 keywords kept as-is).

- **macOS app ad-hoc signed.** The build scripts now sign the whole `.app`
  bundle inside-out with an ad-hoc signature (`codesign -s -`, no Apple account,
  no notarisation) and verify it with `codesign --verify --deep --strict`; the
  `.zip` is produced by `src/build_zip_macos.sh`, which checks the signature
  survives a compress/extract round-trip. Without this, macOS 15+ blocked the
  unsigned script-based bundle with no “Open Anyway” option. First launch still
  needs *System Settings → Privacy & Security → “Open Anyway”* (ad-hoc is not
  notarised).

### Known limitations

- **Not notarised.** The macOS app is ad-hoc signed only (no paid Apple
  Developer account); first launch requires *Privacy & Security → “Open
  Anyway”*. The Windows build is unsigned (SmartScreen: *More info → Run
  anyway*).
- The DMX chain has never been validated end to end: getting a universe out of
  grandMA3 onPC requires an official grandMA license / dongle. Only the LEDs are
  confirmed as output from the wing.
- Intel Mac: built universal and checked under Rosetta, but never tested on a
  real Intel machine with the wing.
- Integrated firmware capture is Windows x64 only (USBPcap and grandMA2 onPC
  don't exist elsewhere).
