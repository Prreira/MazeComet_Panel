# Painel: turn an old Android phone into a desk dashboard

An idle Android phone becomes a dashboard that sits next to your computer. It shows:
- the time and the weather;
- your Google Calendar agenda;
- your football team's matches, live;
- your GitHub contribution graph.

It also has alarms, can **turn your PC on over the network**, and switches the screen off while the PC is off.

Everything runs **on the phone itself** (Python in Termux). **Nothing is installed on the computer.**

> Built and tuned for a **Maze Comet** (Android 7.0, 18:9 screen in landscape, 720 × 360 px page). It should work on
> other Android phones, but the layout may need tweaks and some parts may not work on newer Android versions (see
> *Limitations*).
>
> **The interface is in Portuguese (Portugal) or English** (Settings → Language). Menu names below are given in
> Portuguese, with a translation.

![Main screen](images/main.png)

| Computer | GitHub | Settings |
|---|---|---|
| ![Computer](images/computer.png) | ![GitHub](images/github.png) | ![Settings](images/settings.png) |

| 7-day forecast | Hourly view | Voice assistant |
|---|---|---|
| ![7-day forecast](images/forecast.png) | ![Hourly view](images/hourly.png) | ![Voice assistant](images/assistant.png) |

| Alarms | Alarm ringing |
|---|---|
| ![Alarms](images/alarms.png) | ![Alarm ringing](images/alarm-ringing.png) |

*(Screenshots use test data.)* · Current version: **1.3**. See [`CHANGELOG.md`](CHANGELOG.md) for what changed in each
version.

---

## Features

- **Big clock** on two lines, with the weekday, date and weather next to it.
- **Google Calendar agenda**:
  - upcoming events in a compact list ("em 4 h" = in 4 h, "faltam 20 min" = 20 min left);
  - the whole month on the right;
  - tap a day to see that day's events.
- **Weather** (Open-Meteo, no sign-up): the current weather; tap it for a 7-day forecast, and tap a day to see it hour by
  hour, with sunrise and sunset, UV index and maximum wind.
- **Live football**: on match days, the match appears above the agenda with the score, the minute and a **GOLO**
  (goal) alert a few seconds after it happens. By default it follows FC Porto and the Portugal national team.
- **Computer**: sees over the network whether the PC is on, and has a button to **turn it on remotely** (Wake-on-LAN).
- **GitHub**: contribution graph, current streak and yearly total. The button shows your profile photo.
- **Portuguese or English**: choose the interface language in Settings → Dashboard.
- **Settings in the dashboard itself** (gear icon next to the month name), with no need to open Termux:
  - screen schedules and brightness;
  - weather location and GitHub user;
  - football teams and alarms;
  - which buttons are shown and in which order.

  Settings is also where you refresh the data and install new versions from GitHub.
- **Alarms**: create, edit and switch them on or off in the dashboard. You can choose the weekdays, snooze (**Adiar**)
  and stop (**Parar**) them. The sound starts quietly and gets louder.
- **Voice assistant** (European Portuguese): turn it on in Settings, then just say **"Painel"** and ask for the time,
  the weather, your agenda, an alarm, a timer or a reminder, the match score, or to turn on the PC. It answers out loud;
  on screen there's only a small icon while it listens, thinks and speaks. It also knows the weather anywhere, and other
  questions go to Gemini (with Google Search when the free account allows it). If you say "Painel" and wait, it says "Sim?".
  In **Settings → Assistente** you can give it another name (a Portuguese word the offline recogniser knows; the
  dashboard checks it), listen to the voice and change its speed and pitch. Other voices are chosen in Android's
  text-to-speech settings.
  Tip: open the dashboard from a home-screen shortcut (Chrome menu → *Add to Home screen*); that way Chrome lets it
  listen and speak without a tap after a restart.
- **Smart screen** (with the included *Painel Ecrã* app):
  - at night (23:30–07:30) and during the day (08:00–17:00), the screen **turns off** while the PC is off and turns back
    on when you switch the PC on;
  - brightness goes down gradually in the evening;
  - an alarm turns the screen on even in the middle of the night;
  - **screen protection**: everything shifts by 1 or 2 pixels every few minutes, so nothing stays in exactly the same
    place for hours (can be turned off in Settings → Screen).
- **Light on resources**:
  - the page asks for data every 30 s;
  - the server only goes online when needed: calendar every 10 min, weather every 30 min, every 8 s during a match.

---

## Requirements

| | |
|---|---|
| Phone | Android 7 or newer, always on the charger, on the same network (Wi-Fi) as the PC |
| [Termux](https://f-droid.org/packages/com.termux/) | from **F-Droid** (the Play Store version is outdated and doesn't work well) |
| [Termux:Boot](https://f-droid.org/packages/com.termux.boot/) | also from F-Droid, so the dashboard starts by itself when the phone boots |
| Google Chrome | already on the phone; this is where the dashboard is shown |
| **Painel Ecrã** app | in [`app/painel-ecra.apk`](app/painel-ecra.apk); turns the screen off/on and changes the brightness |
| PC (optional) | only to turn it on remotely: it needs a network cable and Wake-on-LAN enabled (see section 8) |

---

## 1. Set up Termux

Install **Termux** and **Termux:Boot** from F-Droid. Open Termux and run, one line at a time:

```sh
pkg update && pkg upgrade
pkg install python git openssh play-audio
pip install flask icalendar recurring-ical-events
```

`openssh` lets you update the dashboard from your PC. `play-audio` plays the alarm sound.

**Don't let Android put Termux to sleep:**

- go to *Settings → Battery → Battery optimization* (the path differs between phones);
- set **Termux** and **Termux:Boot** to **Don't optimize**.

## 2. Get the dashboard onto the phone

**Option A: with git** (easiest if you're coming from GitHub). In Termux:

```sh
git clone https://github.com/YOUR_USER/painel-maze-comet
cd painel-maze-comet
```

You don't need Termux to update later. Once a day the dashboard checks GitHub for a new version and shows a blue dot on
the gear icon. In **Definições → Painel** (Settings → Dashboard), tap **Atualizar** (Update): the dashboard installs the
new version and restarts by itself. `git pull` works too.

For the author: a new version only reaches the phones when you publish it as a **Release** on GitHub (*Releases → Draft a
new release*, with a tag such as `v1.3`). A half-finished commit on the main branch is never installed. (Phones installed
with `git clone` update with `git pull`, which follows the main branch.)

**Option B: copy just `painel.py` from your PC** (see section 9).

## 3. First run

```sh
python painel.py
```

The first time, it creates `config.json`, where your settings are stored. Leave it running and go to the next step. For
sections 7 and 8, use another Termux session: swipe in from the left edge of the screen and choose *New session*.

## 4. Open the dashboard in Chrome, full screen

1. In Chrome, open `http://localhost:8080`.
2. In the menu (⋮), choose **Add to Home screen**.
3. Open the dashboard from that icon, so Chrome's bars don't show.
4. Tap the clock once to go full screen in landscape.

## 5. Painel Ecrã app (screen off/on, brightness)

1. Copy [`app/painel-ecra.apk`](app/painel-ecra.apk) to the phone and open it.
   - Android will ask you to allow **unknown sources**: on Android 7 it's under *Settings → Security*.
2. Open the **Painel Ecrã** app and tap:
   - **Dar permissão de administrador** (grant admin permission): only used to turn the screen off;
   - **Dar permissão para mudar o brilho** (allow changing the brightness).
3. Use the app's two **Testar** (test) buttons to check.
4. In *Settings → Security → Screen lock*, choose **None** or **Swipe**. With a PIN or pattern, the app can't wake the
   dashboard again.
5. Test from Termux:

   ```sh
   python painel.py --ecra teste
   ```

   The screen should turn off after 5 s and back on 10 s later.

> To uninstall the app, first remove its admin permission in *Settings → Security → Device administrators*.

## 6. Start automatically

```sh
python painel.py --arranque
```

This creates `~/.termux/boot/painel.sh`. Open the **Termux:Boot** app once, then reboot the phone to test.

When the phone boots, this script:
- keeps Android from putting Termux to sleep;
- starts the SSH server (for updates);
- starts the dashboard;
- opens the dashboard on the screen.

The log is in `~/painel-maze-comet/painel.log` (watch it with `tail -f painel.log`).

## 7. Configure each part

**Almost everything is changed in the dashboard itself**: tap the **gear icon** next to the month name. You'll find:
- the screen schedules and brightness;
- the PC's network card and the weather location;
- the GitHub user and the football teams;
- the calendar and alarm timings.

Changes are saved immediately, with no restart, and can only be made on the phone itself.

Only secrets (the calendar address and the GitHub token) and tests are left for **Termux**. Run the commands inside the
dashboard's folder.

### Google Calendar
1. On a **computer**, open Google Calendar.
2. Go to *Settings → (your calendar) → Integrate calendar* and copy the **Secret address in iCal format**.
3. On the phone, run this and paste the address:

   ```sh
   python painel.py --calendario
   ```

You can add several calendars. Running the same command again lists the ones you have and lets you remove one
(`apagar 2` removes the second). The address is **secret**: it stays only in `config.json`, on the phone.

### Weather
```sh
python painel.py --tempo "Porto"
```

### Computer (see if it's on, and turn it on)
1. On the PC (Windows), run `ipconfig /all` and find the **Physical Address** of the wired network card, for example
   `AA-BB-CC-DD-EE-FF`.
2. On the phone:
   ```sh
   python painel.py --ligar AA:BB:CC:DD:EE:FF   # saves the address (and sends the wake-up signal right away)
   python painel.py --testar                    # with the PC on: finds it on the network and saves its IP
   ```

If the PC's IP changes, the dashboard finds it again by its physical address.

### GitHub
```sh
python painel.py --github your_username
python painel.py --github token      # optional: a read-only token (uses the official API)
python painel.py --github apagar     # remove
```

### Football
- By default it follows **FC Porto** and **Portugal**.
- In **Definições** (Settings) you can switch a team off, add others (up to 6) and choose the competitions.
- To add a team you need its **ESPN number**. It's in the address of the team's page on espn.com, for example
  `.../team/_/id/437/...` for FC Porto. Then pick the competitions it plays in.

To test a given day:
```sh
python painel.py --futebol              # today's matches
python painel.py --futebol 2026-12-13   # matches on a specific day
```

### Alarms
You create them in the dashboard, with the alarm-clock button. To hear the sound and set the volume:
```sh
python painel.py --alarme teste
```

- The sound uses the phone's **media volume**.
- If nobody stops it, the alarm goes quiet after 10 min.
- The snooze (**Adiar**) time is `soneca_min` in `config.json` (5 min).

### Voice assistant (European Portuguese)
It takes two steps, both done once in Termux:

1. **The word "Painel"**, recognised offline on the phone (Vosk, ~35 MB download). This also turns the assistant on:
   ```sh
   python painel.py --voz instalar      # (or: --voz apagar)
   ```
2. **Understanding the request**, with Google's Gemini, using your own Google account (free): open
   [aistudio.google.com/apikey](https://aistudio.google.com/apikey), sign in, accept the terms and press **Create API
   key**. Then run the command below and paste the key (it isn't shown on screen and only stays in `config.json`):
   ```sh
   python painel.py --voz gemini        # (or: --voz gemini apagar)
   ```
   The dashboard tries the suitable Gemini models and keeps the fastest (it checks again once a month, or now with
   `python painel.py --voz gemini rapido`), and picks another one if Google retires it or one reaches its free limit. Without a key,
   requests are understood offline by Vosk, which is much less accurate. Another option, without a key: put
   `"voz_google": true` in `config.json` and, after "Painel", the request is understood by Chrome's own Google speech
   recognition (the audio goes to Google); if it doesn't work on your phone, the dashboard goes back to Vosk by itself.

You can switch the assistant on or off in **Settings → Assistente**: when it's on, the microphone is always listening
for the word **"Painel"**; when it's off, the microphone is off. The first time, Chrome asks for permission to use the
microphone.

Say **"Painel"** and then your request, in one go ("Painel, que horas são?") or after the beep. Examples:

| You say | It does |
|---|---|
| "Que horas são?" / "Que dia é hoje?" | tells you |
| "Vai chover amanhã?" / "Como vai estar o tempo esta semana?" | reads the forecast |
| "O que tenho amanhã?" / "Qual é o próximo evento?" | reads your agenda and opens that day |
| "Acorda-me amanhã às sete e meia" / "Despertador às 6:45 nos dias úteis" | creates the alarm |
| "Temporizador de 10 minutos" / "Lembra-me de ligar à mãe às 18h" | creates a timer or a reminder |
| "Que despertadores tenho?" / "Desliga o despertador das 8" / "Cancela o temporizador" | lists, turns off, deletes |
| "Para" / "Mais cinco minutos" (while an alarm rings) | stops or snoozes it |
| "Liga o computador" / "Como está o jogo do Porto?" / "Quantas contribuições tenho?" | does it |
| "Mostra o GitHub" / "Abre as definições" / "Fecha" | opens and closes views |

To try requests without speaking: `python painel.py --voz teste "acorda-me às sete"`.

- **Privacy**: the phone only listens for "Painel". What you say right after it (a few seconds of audio) is sent to
  Google (Gemini) to be transcribed. Nothing else leaves the phone.
- Chrome only lets a page use the microphone and speak **after someone has touched the screen** since it was loaded.
  After a restart, touch the screen once. (If you install the
  [Termux:API](https://f-droid.org/packages/com.termux.api/) app and run `pkg install termux-api`, answers are spoken
  through Termux in that case.)
- It only listens while the screen is on.
- The assistant speaks European Portuguese only (also when the interface is in English).

### Screen schedules and brightness
```sh
python painel.py --noite 23:30 07:30    # at night, turn the screen off while the PC is off (or: --noite desligar)
python painel.py --dia 08:00 17:00      # the same during the day                          (or: --dia desligar)
python painel.py --tarde 21:00 20       # from 21:00, brightness goes down to 20 %          (or: --tarde desligar)
python painel.py --brilho 30            # change the brightness now, to test (0-100 or auto)
```

These schedules can also be changed in the dashboard's Settings. Every option is also in `config.json`; see
[`config.example.json`](config.example.json).

## 8. Prepare the PC to be turned on over the network (Wake-on-LAN)

Only needed for the **Ligar** (turn on) button. The PC must be connected to the network **by cable**.

**In the BIOS/UEFI** (names vary by brand):
- enable **Wake on LAN**, **S5 LAN Wake Up** or **Power On by PCI-E**;
- if there's an **ErP/EuP** option, disable it (it cuts power to the network card).

**In Windows:**
1. *Device Manager → Network adapters →* (the wired card) *→ Properties → Advanced*:
   - **Wake on Magic Packet** → Enabled;
   - **Shutdown Wake-On-Lan** → Enabled (Realtek cards);
   - if there's a *Power Management* tab, tick **Allow this device to wake the computer**.
2. *Control Panel → Power Options → Choose what the power buttons do*: turn off **Turn on fast startup**.

Test: shut the PC down and run `python painel.py --ligar` on the phone.

## 9. Update the dashboard from your PC

In Termux, once:
```sh
passwd     # choose a password
whoami     # your user name (something like u0_a123)
sshd       # starts the SSH server (port 8022); the autostart script already does this
```

The phone's IP is in its Wi-Fi settings. In Windows PowerShell:
```powershell
scp -P 8022 "$env:USERPROFILE\Downloads\painel.py" USER@PHONE_IP:~/painel-maze-comet/
```

The dashboard notices the file changed and restarts by itself; the page reloads by itself too.

If you installed it this way, with just `painel.py`, you can enter the repository (`user/name`) in **Definições → Painel →
Repositório** (Settings → Dashboard → Repository). From then on, the dashboard tells you when there's a new published
version (Release) on GitHub and installs it with one tap. The previous version is kept as `painel.py.anterior`.

---

## Files the dashboard creates on the phone

| File | Contents |
|---|---|
| `config.json` | your settings, **including secret addresses and tokens** |
| `calendario_cache.json` | a copy of the events (so the agenda shows right away at startup, even offline) |
| `github_foto.img` | your GitHub profile photo |
| `alarme_1/2/3.wav` | the alarm sound (created the first time) |
| `voz/` | the offline recogniser and Portuguese model, if you installed them (`--voz instalar`) |
| `painel.log` | the log (also when you start the dashboard by hand in Termux) |

They're all in [`.gitignore`](.gitignore). **Never share `config.json`.**

## Security and privacy

- The dashboard only accepts connections from **the phone itself** (`"aberto_na_rede": false`). Nobody else on your
  network can open it. Even with `"aberto_na_rede": true`, other devices can only look: every request that changes
  something (alarms, settings, turning the PC on, the assistant) only works from the phone and from the dashboard's own
  page, never from another web page you open on the phone.
- Calendar addresses and tokens stay only on the phone, in `config.json`. Commands show them partly masked.
- Termux's SSH is protected by the password you chose with `passwd`.

## Troubleshooting

| Problem | What to do |
|---|---|
| `scp`: *Connection refused* | `sshd` isn't running: open Termux and run `sshd` |
| The dashboard stops by itself after a while | set Termux and Termux:Boot to **Don't optimize** in the battery settings |
| The screen doesn't turn off/on | run `python painel.py --ecra teste` and check the permissions in the Painel Ecrã app |
| The screen turns on but stays on the lock screen | remove the PIN/pattern screen lock (section 5) |
| The PC always shows as off | run `python painel.py --testar` with the PC on; check both are on the same network |
| The Ligar button doesn't turn the PC on | go through section 8 again (BIOS, Windows and fast startup) |
| The alarm makes no sound | `pkg install play-audio`, then `python painel.py --alarme teste`, and turn up the media volume |
| The agenda says "Liga o Google Calendar" | `python painel.py --calendario` |
| The assistant doesn't hear you | check Settings → Assistente; allow the microphone in Chrome (lock icon next to the address) and touch the screen once |
| The assistant doesn't answer out loud | install the Portuguese (Portugal) voice in Android: Settings → Language → Text-to-speech |

## Limitations

- **Designed for 720 × 360** (Maze Comet in landscape). It's also tuned for 720 × 290 and works in portrait, but other
  screens may need adjustments.
- **The interface is in Portuguese** (Portugal) **or English**. Event names come from your calendar as they are, and the
  weather location is searched by name.
- **Detecting whether the PC is on** uses the network neighbour table (ARP). Since **Android 10**, apps can no longer read
  it. On those phones the dashboard can't tell whether the PC is on, so the screen follows the schedules only. The Ligar
  button still works.
- **Football**: uses ESPN's public data, which isn't an official service and may change. The Taça da Liga (Portuguese
  League Cup) isn't covered.
- **Alarms**: they only ring while the dashboard is running in Termux. Don't rely on them alone on days you really
  can't miss.
- **Voice assistant**: it understands a fixed set of commands (not a free conversation). The offline wake word uses a
  small model trained mostly on Brazilian Portuguese, so it may sometimes miss "Painel" or react to similar words (if the
  request then doesn't make sense, it's ignored).

## Building the Painel Ecrã app (optional)

The source is in [`app/`](app/). To build it on Linux (Debian/Ubuntu) you need `aapt`, `android-sdk-platform-23`,
`dalvik-exchange`, `zipalign`, `apksigner` and a JDK:

```sh
cd app && ./build.sh
```

The first time, it creates a signing key (`app/chave.jks`). Keep it safe and **don't publish it**:
[`.gitignore`](.gitignore) already leaves it out. To install a new version over the old one, the APK must be signed with
the same key.

## License

This project's code is under the **MIT** license (see [`LICENSE`](LICENSE)): you can use, modify and share it, as long as
you keep the copyright notice and the license.

## Credits and third-party licenses

- **Font**: [Google Sans Flex](https://github.com/googlefonts/googlesans-flex), SIL Open Font License 1.1. It's embedded in
  `painel.py`; the license is in [`licenses/GoogleSansFlex-OFL.txt`](licenses/GoogleSansFlex-OFL.txt).
- **Icons**: drawings from Google's [Material Icons](https://github.com/google/material-design-icons) (Apache License 2.0).
- **Weather data**: [Open-Meteo.com](https://open-meteo.com/) (CC BY 4.0).
- **Football**: ESPN's public data. **Agenda**: Google Calendar (iCal). **Contributions**: GitHub.
- **Wake word** (downloaded by `--voz instalar`, not included): [vosk-browser](https://github.com/ccoreilly/vosk-browser)
  (Apache License 2.0) and the [Vosk](https://alphacephei.com/vosk/) small Portuguese model (Apache License 2.0).
- **Speech recognition of requests**: Google's [Gemini API](https://ai.google.dev/) with your own free key.
