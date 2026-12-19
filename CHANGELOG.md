# Changelog

## 1.2.0 – 2026-12-19

- New: **memory watch** for enigma2 itself. If enigma2 keeps growing over days (a memory leak in the
  GUI, a player or a plugin), RAM and swap fill up until the kernel ends programs; emptying caches
  does not help, only a restart of the GUI gives the memory back
  - main screen: new row "Enigma2" (RAM + swapped out) with a mark at the limit and the growth per day
  - settings: "Memory watch" (off / warn only / warn and restart in standby, default: warn only),
    "Limit for enigma2" (50-80 % of RAM + swap, default 60 %), "Memory log" (on)
  - automatic restart only after ten minutes in standby, never during a recording, a stream or
    shortly before a timer, at most every twelve hours; afterwards the receiver goes back to standby
  - new screen "Memory of enigma2" (OK menu or settings): current use, growth per day, when the
    limit will be reached, growth per activity (IPTV, TV, media playback, standby), last restart,
    lowest / highest value per day, and a key to restart the GUI
  - green key "Clean up": removes unused Python objects and gives memory that enigma2 has freed back
    to the system (glibc malloc_trim), then shows how much was freed; does not fix a real leak
  - "Clean up automatically" (on by default): the same every 30 minutes, before the log value, so the
    log shows what enigma2 really keeps; measured on an SF8008: 20 of 25 MB growth from zapping IPTV
  - "Files in RAM (tmpfs)": files in /tmp and other RAM file systems also use memory, and a GUI
    restart does not free it; shown with the share of the RAM (orange from 10 %, red from 25 %) and the
    largest files. Nothing is deleted automatically
  - log: one value every 30 minutes in `/etc/enigma2/simpleswapmanager.mem`, one week, removed
    together with the plugin
- Shared look with the author's other Enigma2 plugins: colours, list rows, badges, bars and the selection
  dialog now come from the common module `pmstyle.py` (no change in function)
- Selection dialogs: slightly more compact layout; headings in lists are skipped when moving
- Lists show the slim, rounded scroll bar of the common style; long window titles no longer wrap
  into an invisible second line

## 1.1.1 – 2026-11-04

- Manual update check: "Check for updates now" in the settings asks GitHub right away and shows
  whether a new version is available, Simple Swap Manager is up to date, or GitHub could not be
  reached. Works also when the automatic check is off (the request is only sent on OK)

## 1.1.0 – 2026-11-04

- Update hint, only with consent: the first time the plugin is opened, it asks whether it may
  look for updates (also after updating from 1.0.0). If yes, it asks GitHub at most once a day
  when the plugin is opened and shows "Update available" at the top. Only the IP address is
  transmitted, nothing is installed automatically; can be changed in the settings
  ("Check for updates")
- New plugin icon: "SWM" instead of "SW"
- While the plugin is open, the values are still updated every 3 seconds, but the drives are
  only searched for swap files when the plugin is opened and after an action, so a hard disk in
  standby is not woken up
- Better contrast: darker badge colours (green, orange, yellow) so the white label is readable,
  brighter red for "Uninstall" on the selection bar
- Larger, brighter explanation texts: settings help, wizard / dialog texts and system info help
  30 px (was 25-27 px), grey description lines in lists 26 px (was 24 px)
- Wizard: a drive that already has a swap file is marked "EXISTS" with its size; choosing it goes
  straight to "Change size" (startup and active state are kept, the free space includes the old
  file) instead of only saying at the very end that the file will be replaced
- Neutral wording in the translations: German no longer uses "du"; Dutch, Italian, Polish,
  Estonian and Finnish texts no longer address the user personally (Italian uses the infinitive
  style)

## 1.0.0 – 2026-11-03

First public release.

- Dashboard with live RAM, swap and total usage (RAM + swap), CPU load (bar turns yellow / red
  under high load) with clock and temperature, and swap activity (in / out per second)
- Two-step wizard to create a swap file: choose drive, choose size (presets or custom size in MB)
- Real progress bar while the file is written, can be cancelled at any time
- Activate / deactivate / delete with one key, activation at startup, swappiness setting
- zram (compressed swap in RAM) as an option on kernels that support it
- System information screen (INFO): kernel, RAM, swap / zram / zswap support, usable drives;
  unsupported features are shown with the reason, and how often memory ran out (OOM kills,
  kept in a small history because the kernel log forgets them)
- Change the size of a swap file (startup setting and active state are kept)
- Safe by design: everything asynchronous, `dd` with `nice` and `O_DIRECT`, no `swapoff`
  without enough free RAM, only Linux file systems, never edits `/etc/fstab`
- Warns before using internal flash or an SD card (wear); drive type detected from the device,
  also when internal flash is mounted as `/media/hdd`; memory cards in (built-in) USB card readers
  are recognised as SD cards; after creating a swap file on an SD card the plugin offers
  swappiness 10
- Dashboard shows how much was written to swap since boot
- Wizard badges by risk: hard disk / USB recommended, SD card "not ideal", internal flash
  "not recommended" (soldered in, cannot be replaced)
- Tests for `swaputil.py` (`python3 -m unittest discover -s tests`)
- 32 languages: English, العربية, Български, Čeština, Dansk, Deutsch, Eesti, Ελληνικά, Español,
  Français, עברית, Hrvatski, Italiano, Latviešu, Lietuvių, Magyar, Nederlands, Norsk, Polski,
  Português, Română, Русский, Slovenčina, Slovenščina, Srpski, Suomi, Svenska, ไทย, Tiếng Việt,
  Türkçe, Українська, 简体中文
- Uninstall from the settings: keep or delete the swap space, then optional GUI restart
- Clear, translated messages when installing, updating and removing the package
  (colours on a terminal, plain text in the GUI)
- Python 3 and Python 2
- Packages: `.ipk` (opkg images) and an experimental, untested `.deb` for DreamOS
