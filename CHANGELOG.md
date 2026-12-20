# Changelog

The installed version is shown in the dashboard under **Definições → Painel → Versão instalada** (Settings → Dashboard →
Installed version).

## 1.3 — 2026-12-20

The Android app **Painel Ecrã** is unchanged in this version and stays at its own version, 1.1 (`app/painel-ecra.apk`).

### Fixed
- Alarms and timers: "às oito menos um quarto" (7:45), "1h30" as a duration, "um quarto de hora" and "12 e meia da noite" were
  understood wrongly.
- The dashboard only answers requests addressed to `localhost`, so a web page can't reach it through DNS rebinding.
- A new `painel.py` that has correct syntax but fails when it starts is now tried first; the old version keeps running.
- `painel.log` is rotated at 1 MB while the dashboard runs, and a timed-out Gemini request is no longer repeated.
- Every request that changes something now only works from the phone and from the dashboard's own page. Before, seven of the
  fourteen did not check it: another web page opened on the phone could stop an alarm, or with `"aberto_na_rede": true`
  another device could create and delete alarms.
- An alarm with an impossible exact time (e.g. in `config.json`) no longer stops every alarm and blanks the page; it is ignored.
- A compressed (gzip) calendar is limited to 40 MB after it is decompressed too.
- `python testes.py` checks the spoken phrases, the alarms and the night window, the address protection, the update and the log rotation (it doesn't touch your `config.json`).

### Changed
- **Update** installs the latest published version (a **Release** on GitHub), not the main branch.
- The football data (ESPN) and Google's use the same connection code.
- Removed the Groq/Whisper option (`--voz groq`); a leftover `voz_groq_chave` is deleted from `config.json` at start-up. The
  assistant understands requests with Gemini (or `"voz_google"`, now explained in the README, or offline with Vosk).
- `requirements.txt` has minimum versions (flask 2, icalendar 6, recurring-ical-events 3).
- Small polish of the screen: no half-pixel font sizes (21 sizes instead of 27, none below 11 px), paddings and gaps of 3, 5, 7 and 9 px
  moved to the 4 px grid, and the switch in Settings animates only the properties that change.

### New
- **Voice assistant (European Portuguese)**: turn it on in Settings → Assistente (or install it with
  `python painel.py --voz instalar`, which turns it on). While it's on, the microphone listens for the word **"Painel"**;
  when it's off, the microphone is off. Say "Painel" and ask; it answers out loud and does what you asked:
  - the time and date; the weather today, tomorrow, on a given day or this week ("vai chover amanhã?");
  - your agenda for a day, or the next event (it also opens that day on the screen);
  - alarms ("acorda-me amanhã às sete e meia", "despertador às 6:45 nos dias úteis"), timers ("temporizador de 10
    minutos") and reminders ("lembra-me de ligar à mãe às 18h"); listing, turning off and deleting them; stopping or
    snoozing a ringing alarm;
  - turning the PC on and telling whether it is on; the score of today's match; your GitHub contributions;
  - opening GitHub, alarms, the forecast or Settings, and closing them.

  The word "Painel" is recognised offline on the phone (Vosk); it only analyses sound when someone is speaking nearby,
  to save CPU. The request that follows is recorded and transcribed by Google's Gemini with your own free key
  (`python painel.py --voz gemini`), so it understands European Portuguese well. You can say it all in one go
  ("Painel, que horas são?") or wait for the beep. Without a key, requests are understood offline (less accurately).
  It's handled by the dashboard itself; answers use Android's Portuguese (Portugal) voice. It's a set of commands, not
  a free chat. While it works, only a small icon shows next to the title on the right (listening, thinking, speaking);
  the answer is only shown written if the phone can't speak it.
  If you say "Painel" and wait, it answers "Sim?" so you know you can speak. Only the start of each sentence goes to the
  offline recogniser and sentences are skipped when it falls behind, so a slow phone never builds up delay. A grey
  microphone means Chrome is waiting for a tap on the screen before it can listen.
  Faster answers: the request starts being transcribed as soon as you stop talking (and is dropped if you go on), the
  connection to Google is opened while you speak, silence is trimmed from the recording and the fastest Gemini model is
  chosen automatically. `painel.log` shows how long each answer took after you stopped talking.
  No more beeps: when Chrome can't say "Sim?", only the icon shows. Short noises (clicks, knocks) that the offline
  recogniser mistook for the name are ignored, and before saying "Sim?" the name is confirmed with Gemini, so a
  false alarm stays silent.
  Weather for any place ("vai chover em Braga amanhã?"), and questions the built-in commands don't know go to Gemini,
  which can search Google when the account allows it (otherwise it answers from what it knows).
  The assistant's name ("Painel") can be changed in Settings, and so can the voice's speed and pitch (with a button to
  hear it).
- **Timers and reminders** ring like alarms, show their name and say it out loud, then disappear from the list.
- `python painel.py --voz teste "..."` tries a request without speaking.
- `painel.log` is also written when the dashboard is started by hand in Termux.

### Changed
- If two alarms are due at the same time, the second one rings after the first is stopped (it used to be lost).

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
