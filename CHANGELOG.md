# Changelog

The installed version is shown in the dashboard under **Definições → Painel → Versão instalada** (Settings → Dashboard →
Installed version).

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
