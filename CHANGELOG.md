# Changelog

The installed version is shown in the dashboard under **Definições → Painel → Versão instalada** (Settings → Dashboard →
Installed version).

## 1.2 — 2026-12-19

### New
- **7-day forecast**: tap the weather next to the date to see the next 7 days in place of the upcoming events (icon,
  high, low and chance of rain). Tap the weather again, or wait 1 minute, to go back. On match days it shows a compact
  version below the match. It comes in the same request as the current weather, so it costs nothing extra.
- **Hourly view**: in the 7-day forecast, tap a day to see it every 3 hours (06h to 21h) with icon, temperature and chance
  of rain, plus sunrise and sunset, UV index and maximum wind. Hours that have already passed today are dimmed. Tap the
  card to go back to the 7 days. (On match days and at 720 × 290 the sun/UV/wind line is hidden to save space.)
- **English interface**: Settings → Dashboard → Language switches the whole dashboard between Portuguese and English
  (dates, weekdays, weather, football, alarms, settings and messages). The page reloads by itself.
- **Screen protection**: every 3 minutes the whole dashboard shifts by 1 or 2 pixels in a slow cycle, so the clock and
  the cards don't stay in exactly the same place for hours. On by default; Settings → Screen to turn it off.

### Fixed
- **Parts of the dashboard could stop for good**: if the PC check, calendar, weather, GitHub, football, screen, alarm,
  update or file-watch loop hit an unexpected error, it died silently. They now log the error and restart 30 s later.
- **A typo in `config.json` no longer breaks things**: a number written wrong (e.g. `"tempo_min": "abc"`) used to stop that
  part of the dashboard, and a wrong `meses_agenda` made the whole page fall back to the clock-only mode. Bad values now
  fall back to the default, within the same limits as Settings. Saving from Settings while `config.json` has a JSON
  error shows a clear message instead of failing.
- **Football**: a match that ESPN never marked as finished stayed "live" forever, so the dashboard never looked for the
  next day's matches. Four hours after kick-off it is now closed (or removed, if it never started). One malformed match
  in ESPN's data no longer hides the others.
- **Alarms**: if `play-audio` failed straight away, it was restarted non-stop for 10 minutes; it now gives up after 3
  tries. Auto-stop now happens exactly at the limit (it could be up to 30 s late).
- **Screen and brightness**: if a request to the Painel Ecrã app failed, the screen could stay in the wrong state until
  the next change, and brightness was retried every 30 s (each try costs about a second of CPU) with an error logged
  every time. Both now retry with growing gaps.
- **Times like 10:75** were accepted in Settings; hours must now be 00–23 and minutes 00–59.
- **Updating by copying the file**: a file copied with stray bytes stopped the automatic restart for good; it now waits
  until the copy is complete and keeps the old version if the new one is broken.
- The page now gives up on a request after 20 s (45 s for live football) instead of waiting forever if the server
  hangs.

### Changed
- `/api/tudo` reads the configuration once per request instead of nine times (about 20 % less CPU per request).

## 1.1 — 2026-12-19

### New
- **Settings in the dashboard itself** (gear icon next to the month name). With no need to open Termux, you can change:
  - screen schedules and brightness;
  - the PC's network card and the weather location;
  - the calendar settings and the GitHub user;
  - football teams and alarms.

  Everything is saved immediately, with no restart.
- **Choose the buttons**: in Settings → Buttons, pick which ones are shown and in which order. With the GitHub button
  hidden, the dashboard stops fetching GitHub data.
- **Updates from GitHub**:
  - once a day the dashboard checks for a new version and shows a blue dot on the gear icon;
  - one tap installs it (Settings → Dashboard → Update);
  - it works with `git clone` or, if you only copied `painel.py`, by entering the repository in Settings;
  - the previous version is kept as `painel.py.anterior`.
- **Football teams in Settings**: switch each team on or off, add others (up to 6) and choose the competitions.

### Changed
- The refresh button moved from the month header to **Settings → Dashboard → Refresh data**.
- Tapping a calendar day now shows that day's events **in place of the upcoming events**, with the clock always visible.
  There's no close button any more: tap the day again, or wait 1 minute, to go back to the upcoming events.
- The **computer** card now appears in place of the upcoming events instead of covering the calendar. On days without a
  match it fills the whole area; on match days it sits below the match.

## 1.0 — 2026-12-18

First published version.

- Big two-line clock in the Pixel (Material 3) style, dark theme with a blue accent.
- Google Calendar agenda (one or more calendars):
  - a month view with dots;
  - upcoming events in a compact list;
  - each day's events.
- Current weather (Open-Meteo).
- Live football (ESPN) for FC Porto and Portugal: score, minute and a goal alert within seconds.
- Computer: sees over the network whether it's on, and turns it on remotely (Wake-on-LAN).
- GitHub: contribution graph, streak, and your profile photo on the button.
- Alarms with sound through Termux (`play-audio`), getting louder, with snooze and stop.
- **Painel Ecrã** app:
  - turns the screen off at night and during the day while the PC is off;
  - turns it on when the PC starts or an alarm rings;
  - lowers the brightness in the evening.
- Autostart with Termux:Boot, and automatic restart when `painel.py` is updated.
