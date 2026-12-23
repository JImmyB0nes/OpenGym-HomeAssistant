<p align="center">
  <picture>
    <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/JImmyB0nes/OpenGym-HomeAssistant/main/docs/brand/banner-narrow-dark.svg">
    <source media="(max-width: 600px)" srcset="https://raw.githubusercontent.com/JImmyB0nes/OpenGym-HomeAssistant/main/docs/brand/banner-narrow-light.svg">
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/JImmyB0nes/OpenGym-HomeAssistant/main/docs/brand/banner-dark.svg">
    <img src="https://raw.githubusercontent.com/JImmyB0nes/OpenGym-HomeAssistant/main/docs/brand/banner-light.svg" alt="openGym for Home Assistant. Your training in the smart home: workouts, records, muscle balance and plan." width="100%">
  </picture>
</p>

<p align="center">
  <a href="https://github.com/JImmyB0nes/OpenGym-HomeAssistant/releases/latest"><img src="https://img.shields.io/github/v/release/JImmyB0nes/OpenGym-HomeAssistant?style=flat-square&labelColor=2b2e36&color=ff6a33&label=release" alt="Latest release"></a>
  <a href="https://github.com/JImmyB0nes/OpenGym-HomeAssistant/releases"><img src="https://img.shields.io/github/downloads/JImmyB0nes/OpenGym-HomeAssistant/total?style=flat-square&labelColor=2b2e36&color=ff6a33&label=downloads" alt="Release downloads"></a>
  <a href="https://www.home-assistant.io/"><img src="https://img.shields.io/badge/Home%20Assistant-2024.11%2B-ff6a33?style=flat-square&labelColor=2b2e36&logo=homeassistant&logoColor=white" alt="Home Assistant: 2024.11+"></a>
  <a href="https://hacs.xyz/"><img src="https://img.shields.io/badge/HACS-default-ff6a33?style=flat-square&labelColor=2b2e36" alt="HACS: default"></a>
  <a href="https://github.com/JImmyB0nes/OpenGym-HomeAssistant/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/JImmyB0nes/OpenGym-HomeAssistant/ci.yml?branch=main&style=flat-square&labelColor=2b2e36&label=CI" alt="CI status"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-ff6a33?style=flat-square&labelColor=2b2e36" alt="license: MIT"></a>
  <a href="https://git.jimmybones.de/jimmybones/OpenGym-HomeAssistant"><img src="https://img.shields.io/badge/mirror-Forgejo-ff6a33?style=flat-square&labelColor=2b2e36&logo=forgejo&logoColor=white" alt="mirror: Forgejo"></a>
  <img src="https://komarev.com/ghpvc/?username=JImmyB0nes&repo=OpenGym-HomeAssistant&label=views&color=ff6a33&style=flat-square" alt="README views">
</p>

<p align="center">
  <a href="#quick-start">Quick start</a> ·
  <a href="#installation--setup">Installation</a> ·
  <a href="#dashboard-cards">Cards</a> ·
  <a href="#voice-control-assist">Voice</a> ·
  <a href="#goals--weekly-report">Goals</a> ·
  <a href="#ai-assistants">AI</a> ·
  <a href="#long-term-statistics">Statistics</a> ·
  <a href="#entities--services">Entities</a> ·
  <a href="#troubleshooting">Troubleshooting</a> ·
  <a href="#faq">FAQ</a>
</p>

<div align="center">

[![Open in HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=JImmyB0nes&repository=OpenGym-HomeAssistant&category=integration)
[![Add integration](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=opengym)

</div>

Workouts, personal records, muscle balance and training plan, straight from your self-hosted [openGym](https://github.com/DuarteSantos8/openGym) instance into Home Assistant.

<table>
  <tr>
    <td width="40%" align="center"><img src="https://raw.githubusercontent.com/JImmyB0nes/OpenGym-HomeAssistant/main/docs/screenshots/card/v0101-dark-all.png" alt="All three cards in the dark theme" /><br/><sub>Muscle, week and next-training card (dark)</sub><br/><br/><img src="https://raw.githubusercontent.com/JImmyB0nes/OpenGym-HomeAssistant/main/docs/screenshots/card/v011-progress-dark.png" alt="Progress card: 1RM trend, body weight and records" /><br/><sub>Progress card: 1RM trend, weight vs. goal, records</sub></td>
    <td width="60%" align="center"><img src="https://raw.githubusercontent.com/JImmyB0nes/OpenGym-HomeAssistant/main/docs/screenshots/card/v010-muscle-light.png" alt="Muscle card in the light theme" /><br/><sub>Muscle balance with stats (light)</sub><br/><br/><img src="https://raw.githubusercontent.com/JImmyB0nes/OpenGym-HomeAssistant/main/docs/screenshots/card/v010-next-dark-live.png" alt="Next training with live progress" /><br/><sub>Next training with live progress</sub></td>
  </tr>
</table>

## Highlights

| | |
|:---|:---|
| **📊 See it** | |
| **Dashboard cards** | Muscle balance on openGym's body map, training week, next workout and progress (1RM trend, weight vs. goal, records) — bundled, no extra resource. |
| **Sensors for everything** | Workouts, volume, streaks, records, 1RM, weight & goal, fatigue and weekly sets for 14 muscle groups (catalog of 5,600+ exercises, German/English names). |
| **Full history** | Body weight, volume and 1RM per exercise in the long-term statistics — back to your first workout, not just since installing. |
| **🤖 Ask it** | |
| **Voice** | *"When is my next workout?"*, *"Log 80.4 kilos"*, *"What should I train today?"*, *"How was my week?"* — German and English, set up automatically. |
| **AI assistants** | Pick *openGym* in your AI conversation agent and ask anything: *"How did my deadlift develop since summer?"* |
| **Coach** | Ask questions, get workout debriefs (optionally after every session), accept proposals *(instances with the Coach)*. |
| **⚡ Automate it** | |
| **Real time** | Signed webhooks for workout finished, new record and weigh-in — as event entities, events, logbook lines and device triggers. |
| **Gym presence** | *Training now*, session duration and started/ended events — for music, lights or "do not disturb". |
| **Goals & weekly report** | Goal weight and weekly workout goal right in HA, plus a ready-made weekly report for a Sunday push. |
| **What to train today** | Fresh muscle groups that are behind their weekly target, plus the routine that fits. |
| **Plan control** | Plan and history as calendars; pick today's routine, set a rest day, move a workout — written back conflict-safely. |
| **During training** | Rest-timer pushes to your devices, live progress, heart rate and zone from your watch. |
| **🔐 Rely on it** | |
| **Comparison & trainer view** | Where you stand among everyone who shares; for trainers, one device per member with an *inactive* flag. |
| **Your language, safe by design** | Names in your language with stable English IDs; pairing code instead of passwords, signed webhooks, repair hints — tested against a real Home Assistant in CI. |

> [!TIP]
> **New in 0.13:** goal weight and weekly workout goal, a weekly report (service and voice), gym presence with *Training now* and session events, openGym tools for AI assistants, the comparison with others and the trainer view. Nothing to migrate. All changes per version: [releases](https://github.com/JImmyB0nes/OpenGym-HomeAssistant/releases).

## Quick start

Setup takes about ten minutes. TL;DR:

1. **openGym `.env`** — add `INTEGRATIONS=webhook` (plus `INTEGRATIONS_ALLOW_LAN=1` if HA runs in your home network), then `docker compose up -d`.
2. **Install** — openGym in HACS → *Integrations* → download, restart Home Assistant.
3. **Pair** — add the *openGym* integration and enter the pairing code from **Settings → Account → "Pair mobile app"** in the openGym web app.
4. **Cards** — Dashboard → *Add card* → search for *openGym*. Done. 🎉

<details>
<summary>How the pieces talk to each other</summary>

```mermaid
flowchart LR
    O[openGym server<br/>Docker Compose] -- "REST API · poll 15 min + 30 s check" --> HA[Home Assistant]
    O -- "signed webhooks<br/>workout · PR · weigh-in" --> HA
    HA -- "plan edits · weigh-ins<br/>rest timer · coach" --> O
    HA --- C[Dashboard cards]
    HA --- V[Voice / Assist]
    HA --- S[Statistics & logbook]
    HA --- A[Automations, events & triggers]
    HA --- L[AI assistants · openGym tools]
```

</details>

The rest of this guide explains every step in detail — with example addresses you can simply adapt:

| What | Example |
|---|---|
| openGym in the home network | `http://192.168.123.14:8080` |
| openGym public (reverse proxy/tunnel) | `https://gym.example.com` |
| Home Assistant in the home network | `http://192.168.123.20:8123` |
| Home Assistant public (optional) | `https://ha.example.com` |

## Installation & Setup

### 1. Prerequisites

- A **self-hosted openGym instance** ([DuarteSantos8/openGym](https://github.com/DuarteSantos8/openGym), Docker Compose). The phone app alone without a server is not enough, because Home Assistant needs the server's API.
- An **openGym account** on that instance that you can log in to in the browser (passkey or password). For live progress and "training in progress" it must be an **admin** account, because openGym only shares live presence with admins.
- **Home Assistant 2024.11 or newer.**
- **[HACS](https://hacs.xyz/)** (recommended) or access to the `config/custom_components` folder.

### 2. Prepare openGym (server)

The integration works without this step too, but only via **polling** (default every 15 minutes, plus a fast revision check every 30 s). With webhooks, openGym reports finished workouts, records and weigh-ins **instantly**.

**2.1 Enable webhooks.** Integrations are off by default in openGym. Without this setting, openGym hides the webhook card from everyone except admins and does not create any webhooks. Add to the `.env` next to `docker-compose.yml`:

```ini
INTEGRATIONS=webhook
```

**2.2 Allow webhooks into the home network (`INTEGRATIONS_ALLOW_LAN`).** openGym treats a webhook URL like a push endpoint: `https://` only, and never a private address. The address is checked when the connection is established, so also when a hostname resolves to a private IP. If Home Assistant runs at `http://192.168.123.20:8123`, openGym discards every delivery until you allow this:

```ini
INTEGRATIONS_ALLOW_LAN=1
```

<details>
<summary>What exactly is allowed — and what stays blocked</summary>

What the switch allows (`api/net-guard.js`):

- the home-network ranges `10.0.0.0/8`, `172.16.0.0/12`, `192.168.0.0/16`, `100.64.0.0/10` (Tailscale & Co.) and IPv6 `fc00::/7`
- **unencrypted `http://`, but only to these addresses**

What stays blocked no matter the setting:

- Loopback (`127.0.0.1`, i.e. the openGym server itself)
- Link-local (`169.254.x.x`)
- Multicast and reserved ranges
- `http://` to an internet address

Valid values are `1`, `true`, `yes` or `on`. Note: afterwards every logged-in user of your instance can have the server send requests into your home network. Only enable it on an instance whose users you trust.

</details>

<details>
<summary>More variables: <code>ALLOWED_PRIVATE_IPS</code>, <code>ORIGIN</code>/<code>RP_ID</code>, <code>WEB_PORT</code></summary>

| Variable | Purpose |
|---|---|
| `ALLOWED_PRIVATE_IPS` | Individual private addresses, ranges (`a-b`) or CIDR blocks that are additionally allowed, e.g. `192.168.123.20` or `10.0.0.0/8`. Applies to push and webhooks. This is the way to go if you want to allow *only* Home Assistant; with `INTEGRATIONS_ALLOW_LAN=1` the whole home network is open. |
| `ORIGIN` / `RP_ID` | The address you open openGym in the browser under (passkeys). Home Assistant authenticates with a bearer token and is unaffected by this. But you do have to create the pairing code in the browser under this address. |
| `WEB_PORT` | Host port of the `web` container (default `8080`), i.e. the port in the LAN URL. |

</details>

**Where to put it?** openGym's `docker-compose.yml` loads the `.env` into the `api` container via `env_file: .env`, so the `.env` is the easiest way:

```ini
# .env (next to docker-compose.yml)
INTEGRATIONS=webhook
INTEGRATIONS_ALLOW_LAN=1
```

<details>
<summary>Alternative: directly in <code>docker-compose.yml</code></summary>

Alternatively, directly on the `api` service in `docker-compose.yml`:

```yaml
services:
  api:
    environment:
      - INTEGRATIONS=webhook
      - INTEGRATIONS_ALLOW_LAN=1
```

</details>

**Apply.** A plain `docker compose restart` does **not** re-read changed environment variables. The container has to be recreated:

```bash
docker compose up -d
```

Compose detects the changed configuration and recreates the `api` container. If it doesn't get recreated: `docker compose up -d --force-recreate api`.

**Check whether it took effect:**

```bash
docker compose exec api printenv INTEGRATIONS INTEGRATIONS_ALLOW_LAN
# expected:
# webhook
# 1
```

In the openGym web app, the **Webhooks** card with **Connect** now appears under **Settings → Integrations**. A typo in `INTEGRATIONS` shows up as a warning in the log (`docker compose logs api`).

### 3. Which openGym URL Home Assistant uses

You will enter this URL later in the setup dialog. Home Assistant reads the data state from it and writes plan changes back.

| | LAN URL `http://192.168.123.14:8080` | Public URL `https://gym.example.com` |
|---|---|---|
| **Pros** | no proxy needed, fast, works without internet | encrypted, works even if HA is located elsewhere |
| **Cons** | unencrypted in the LAN; needs a static IP or DHCP reservation | depends on proxy/tunnel and DNS; Cloudflare Access or similar in front of it blocks HA |
| **When** | HA and openGym in the same network (the normal case) | HA outside, or openGym only reachable via proxy |

Notes:

- This means the **`web` container** (port `WEB_PORT`, default `8080`), not the `api` port `3000`. The API port is not published in the standard compose file.
- No trailing `/`. For an installation under a sub-path (`BASE_PATH=/gym`), include the path: `https://example.com/gym`.
- Quick test from a machine in the LAN: `curl http://192.168.123.14:8080/api/config` must return JSON containing `invite_only`. An HTML page means: wrong port or a proxy login in between.

### 4. The URL openGym uses to reach Home Assistant

Webhooks go the **other direction**: openGym's `api` container sends a `POST` to `https://<HA>/api/webhook/<id>`. The integration builds this URL from Home Assistant's network settings, under **Settings → System → Network → Home Assistant URL**. The field is only visible in **advanced mode**, which you enable in your user profile.

- **Internet**, e.g. `https://ha.example.com`: **preferred** as soon as it is set. Public HTTPS; no `INTEGRATIONS_ALLOW_LAN` needed for this.
- **Local network**, e.g. `http://192.168.123.20:8123`: used when no internet URL is set. For this, openGym needs `INTEGRATIONS_ALLOW_LAN=1` (or the IP in `ALLOWED_PRIVATE_IPS`).

The chosen URL must be reachable **from inside the openGym container**, not just from your machine:

<details>
<summary>Checklist: reachable from the container?</summary>

- Use the **IP address**. `homeassistant.local` (mDNS) usually does not resolve inside a Docker container.
- Do not use `127.0.0.1` or `localhost`, even if both run on the same host. Loopback is always blocked. Use the host's LAN IP.
- Test from the container: `docker compose exec api wget -qO- http://192.168.123.20:8123/api/` must answer with `401 Unauthorized` — that means: reachable. If `wget` is missing in the image, use `node -e "fetch('http://192.168.123.20:8123/api/').then(r=>console.log(r.status))"`.

</details>

Which URL the integration uses is shown in the setup dialog in step 6.

### 5. Install the integration

**Via HACS (recommended)** — openGym is listed in HACS, you don't need to add a custom repository.

[![Open in HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=JImmyB0nes&repository=OpenGym-HomeAssistant&category=integration)

1. HACS → **Integrations** → **Explore** → search for *openGym* → **Download**
2. **Restart Home Assistant** (Settings → System → ⏻ → Restart Home Assistant)

<details>
<summary>If openGym doesn't show up in the search (older HACS versions)</summary>

Add the repository manually: HACS → **⋮ → Custom repositories** → `https://github.com/JImmyB0nes/OpenGym-HomeAssistant`, type **Integration** → **Add**, then *openGym* → **Download**.

</details>

<details>
<summary>Manual (without HACS)</summary>

```bash
git clone https://github.com/JImmyB0nes/OpenGym-HomeAssistant
cp -r OpenGym-HomeAssistant/custom_components/opengym <config>/custom_components/
```
Then restart as well.

</details>

### 6. Set up and pair the integration

1. **Settings → Devices & Services → Add integration → openGym** — or directly:
   [![Add integration](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=opengym)
2. Enter the **URL** from step 3, e.g. `http://192.168.123.14:8080`. The integration immediately checks `GET /api/config`.
3. **Create a pairing code.** Open the openGym web app in the browser, logged in with the account HA should see:
   **Settings → Account → "Pair mobile app"** → confirm with passkey or password ("Confirm it's you first.") → openGym shows an 8-digit code.
   - The code is valid for **5 minutes** and only once. A new code replaces the old one.
   - Create it in the **browser**. In the phone app this only works if the account has a password.
4. Enter the code in the dialog. Optionally give it a name — useful with multiple profiles.
5. Choose **webhook**:
   - **"Set up webhook automatically"** (default): the integration itself creates the webhook connection "Home Assistant" in openGym with the events `workout.finished`, `workout.pr` and `weighin.logged`, and takes over the signing secret. Steps 2 and 4 are the prerequisites. If it fails, the HA log says *"could not create the webhook connection automatically"*. The integration still works and keeps polling.
   - **Manually** (unchecked): the dialog shows the webhook URL (`…/api/webhook/<id>`). Enter it in openGym under **Settings → Integrations → Webhooks → Connect**, select the three events *Workout finished*, *New personal record* and *Weigh-in logged*, and copy the signing secret — shown **only once** — into the *Secret* field. Without a secret, deliveries are not signature-verified.
6. Verify: in HA, subscribe to the event `opengym_workout_finished` under **Developer tools → Events**. Then in openGym, open the connection under **Settings → Integrations → Webhooks** and tap **Send test event**, or run the `opengym.trigger_test_event` action in HA. An event with `"test": true` must appear. The connection's detail sheet in openGym also shows the last delivery and the last error.

### 7. Add the cards

The integration ships four cards (`custom:opengym-muscle-card`, `custom:opengym-week-card`, `custom:opengym-next-card`, `custom:opengym-progress-card`), all in one module. No separate HACS entry needed.

- **Dashboards in UI mode (default):** the resource `/opengym/opengym-muscle-card.js?v=<version>` is registered automatically at startup and adjusted on updates. Then Dashboard → **Edit → Add card** → search for *openGym*.
- **Dashboards in YAML mode:** here the integration cannot register anything. Add the resource yourself:

  ```yaml
  # configuration.yaml
  lovelace:
    mode: yaml
    resources:
      - url: /opengym/opengym-muscle-card.js?v=0.13.6
        type: module
  ```

  Alternatively in the UI under **Settings → Dashboards → ⋮ → Resources → Add resource**, with URL `/opengym/opengym-muscle-card.js` and type *JavaScript module*. This menu item only appears in advanced mode.
- **After an update:** the card reports itself if the browser still has the old version in cache. Then hard-reload the page (Ctrl+F5). In the companion app, reset the frontend cache: **Settings → Companion App → Troubleshooting** (Android) or **Debugging** (iOS) **→ Reset frontend cache**.

## Dashboard cards

Four cards come with the integration. They follow the HA theme (light/dark) and the HA language (de/en) and have a visual editor.

### Muscle balance — `custom:opengym-muscle-card`

openGym's real body map, overlaid with your week. Use ‹ › to page through past weeks. Clicking a muscle opens details (weekly sets, fatigue, 1RM history, exercises). Plus a 12-week heatmap and stats (sets, volume, sessions, week streak, PRs, avg heart rate, weight).

| Mode | What the card shows |
|---|---|
| **Sets** | Effective sets per muscle against the target range (10–20 & co., like in the app) |
| **Recovery** | Fresh to neglected — red means "just trained", green "not in weeks" |
| **Strength** | Best estimated 1RM per muscle (Epley) |
| **Planned** | Which muscles the next planned session would hit — plus a weekly plan bar |

<details>
<summary>Configuration</summary>

```yaml
type: custom:opengym-muscle-card
entity: sensor.opengym_muscle_balance   # default, may be omitted
body: male          # male | female
mode: sets          # sets | recovery | strength | planned
show_list: true     # muscle list with target bars
show_week: true     # week row with arrow navigation
show_heatmap: true  # 12-week heatmap
show_detail: true   # detail panel on muscle click
show_plan_week: true # weekly plan bar in planned mode
show_stats: true    # stats in the header
show_legend: true   # color legend
list_limit: 8       # rows until "Show all" (0 = all)
title: Muscle balance # custom title
accent: "#a3e635"   # custom accent color (default: HA primary color)
```

</details>

### Training week — `custom:opengym-week-card`

Plan and reality side by side: planned routine with icon, completed sessions with volume and sets.

<details>
<summary>Configuration</summary>

```yaml
type: custom:opengym-week-card
entity: sensor.opengym_muscle_balance
days: 14            # days starting Monday of this week (1–14)
title: Training week
accent: "#a3e635"
```

</details>

### Next workout — `custom:opengym-next-card`

Routine with icon, exercises with sets × reps and weight, muscle chips, live progress during the workout, and a button for the rest timer.

<details>
<summary>Configuration</summary>

```yaml
type: custom:opengym-next-card
entity: sensor.opengym_next_session   # default
max_exercises: 6        # 0 = all
show_muscles: true      # muscle chips
show_rest_button: true  # "Start rest timer" (opengym.start_rest_timer)
```

</details>

### Progress — `custom:opengym-progress-card`

Are you getting stronger? The estimated 1RM of your most-trained exercises over the last 12 months (tabs to switch, change since the start of the period, best ever), your body weight against the goal line, and a timeline of your latest records. The data comes straight from the integration (WebSocket), so it covers your entire history — not only what the sensors recorded.

<details>
<summary>Configuration</summary>

```yaml
type: custom:opengym-progress-card
entity: sensor.opengym_estimated_1rm   # default; picks the openGym profile
title: Progress
days: 365           # period in days (7–3650)
exercises: 6        # most-trained exercises as tabs (1–20)
exercise: "0025"    # optional: preselect this exercise (openGym id)
show_weight: true   # body weight with goal line
show_prs: true      # record timeline
pr_limit: 5         # timeline entries
accent: "#a3e635"
```

</details>

The data source is `sensor.opengym_muscle_balance`, `sensor.opengym_next_session` or (progress card) the integration's WebSocket API. All values are in their attributes and can also be used in your own cards, templates or automations.

## Voice control (Assist)

Talk to openGym through Home Assistant's built-in voice assistant — on your phone, a smart speaker or the Assist dialog. German and English work out of the box:

| You say | openGym answers / does |
|---|---|
| *"Wann ist mein nächstes Training?"* · *"When is my next workout?"* | *"Dein nächstes Training ist Push, morgen. 5 Übungen, 18 Sätze."* |
| *"Wie oft habe ich diese Woche trainiert?"* · *"How often did I work out this week?"* | workouts and volume this week, plus your week streak |
| *"Wann habe ich zuletzt trainiert?"* · *"When did I last work out?"* | name and day of your last workout |
| *"Trag 80,4 Kilo ein"* · *"Ich wiege 80 komma 4"* · *"Log 80.4 kilos"* · *"I weigh 176 pounds"* | logs today's weigh-in in openGym (pounds/kilos are converted to your openGym unit) and tells you how far it is to your goal |
| *"Starte die Pause"* · *"Starte 90 Sekunden Pause"* · *"Start a 2 minute rest"* | starts the rest timer on your devices (without a number: the *Rest timer duration* slider) |
| *"Stoppe die Pause"* · *"Stop the rest timer"* | stops it |
| *"Was soll ich heute trainieren?"* · *"What should I train today?"* | *"Heute ideal: oberer Rücken, Bizeps und Waden. Dazu passt deine Routine Pull."* — or a rest day when nothing has recovered |
| *"Frag den Coach, ob ich heute Beine trainieren soll"* · *"Ask the coach whether I should deload"* | reads out the Coach's answer *(Coach instances)* |
| *"Wie war mein letztes Training?"* · *"How was my last workout?"* | the Coach's debrief: score out of 10 and a short summary *(Coach instances)* |
| *"Wie war meine Woche?"* · *"Wie war meine letzte Woche?"* · *"How was last week?"* | the weekly report: workouts vs. plan, volume vs. the week before, records, streak, weight |
| *"Wie viele Trainings fehlen mir noch?"* · *"Did I reach my weekly goal?"* | *"1 von 3 Trainings geschafft, noch 2 diese Woche."* |
| *"Wie stehe ich im Vergleich?"* · *"How do I compare to the others?"* | where you sit among everyone who shares *(Coach instances with the comparison on)* |

The Coach needs a few seconds to think. If it takes longer than about 25 seconds, Assist says so and the answer appears as a notification in Home Assistant (and in the logbook).

<details>
<summary>How it works, customising, switching it off</summary>

- The integration writes its sentences to `config/custom_sentences/de/opengym.yaml` and `config/custom_sentences/en/opengym.yaml` and reloads the conversation agent — nothing to set up.
- Every variant of German and English the conversation agent knows (e.g. Swiss German `de-CH`) gets its own copy, because the agent reads the folder of the variant it picked.
- **Your own wording:** edit the files and **delete their first line** (`# managed-by: opengym`). From then on the integration never touches them again. Otherwise they are refreshed on updates.
- **Off:** integration **options → Voice commands (Assist)**. Switching it off removes the files again (only unedited ones).
- With several openGym profiles, voice uses the first one.
- The intents (`OpenGymNextWorkout`, `OpenGymWeekSummary`, `OpenGymLastWorkout`, `OpenGymLogWeight`, `OpenGymStartRestTimer`, `OpenGymCancelRestTimer`) can also be used from your own sentences or `intent_script`.

</details>

## Long-term statistics

Sensors only start recording the day you install an integration. openGym already knows everything since your first workout — so after each change the integration imports that history into Home Assistant's long-term statistics:

| Statistic | Contains |
|---|---|
| `opengym:<entry>_body_weight` | every weigh-in (one value per day) |
| `opengym:<entry>_volume` | lifted volume per training day — as a sum, so a statistics graph with *change* shows volume per day, week, month or year |
| `opengym:<entry>_1rm_<exercise>` | best estimated 1RM per training day, for your 8 most-trained exercises |

Show them with the built-in **Statistics graph** card (search for "openGym" in the statistic picker):

```yaml
type: statistics-graph
title: Volume per month
period: month
chart_type: bar
stat_types: [change]
entities:
  - opengym:01jabc..._volume   # pick it in the editor
```

Re-importing is idempotent, so nothing is duplicated. Switch it off in the integration **options → Import history into long-term statistics**.

<a id="what-to-train-today"></a>

## What to train today

`sensor.opengym_training_recommendation` reads openGym's recovery model every time your data changes:

- Only **recovered** muscle groups qualify (the same fatigue model as the muscle card).
- Among those, the ones **furthest below their weekly set target** and **longest untrained** come first. A group you set to 0–0 sets in openGym is never suggested.
- Then it picks the **routine** that hits those groups best without loading the tired ones.

The state is a short list (*"upper back, biceps and calves"*), *Rest* when nothing has recovered or *Free choice* when everything is fresh and your weekly targets are met. Attributes: `kind` (`train` / `rest` / `free`), `muscles`, `fatigued`, `routine`, `routine_id`, `scores` and `text` (the full sentence, ready for a notification).

```yaml
# A morning push with the plan for today
automation:
  - alias: "Training tip"
    triggers:
      - trigger: time
        at: "07:30:00"
    actions:
      - action: notify.mobile_app_my_phone
        data:
          title: "openGym"
          message: "{{ state_attr('sensor.opengym_training_recommendation', 'text') }}"
```

<a id="coach"></a>

## Coach

If your openGym instance runs the Coach, Home Assistant can talk to it:

| | |
|---|---|
| `opengym.coach_ask` | Ask a question; the answer comes back as the action's **response** (waits up to `wait` seconds, default 60). |
| `opengym.coach_debrief` | Have the Coach read one workout (default: the latest): score 1–10, summary, highlights, things to watch, next time. |
| **Option** *Coach: debrief every new workout* | Off by default. When on, every new session is debriefed right after it lands — uses the Coach's daily budget. |

Every result also fires `opengym_coach_answer` / `opengym_coach_debrief`, updates `event.opengym_coach_result` and shows up in the logbook. With `notify: true` a result that takes longer than `wait` becomes a notification in Home Assistant. Questions asked in the openGym app stay in the app; Home Assistant only picks up the answers to its own questions.

```yaml
action: opengym.coach_ask
data:
  question: "Should I train legs today? My knee feels a bit sore."
  wait: 60
response_variable: coach
# -> coach.status: answered | pending | failed, coach.answer, coach.question
```

```yaml
# Read the debrief to me as soon as it is there
automation:
  - alias: "Coach debrief"
    triggers:
      - trigger: state
        entity_id: event.opengym_coach_result
        attribute: event_type
        to: debrief
    actions:
      - action: notify.mobile_app_my_phone
        data:
          title: "Workout {{ trigger.to_state.attributes.score }}/10"
          message: "{{ trigger.to_state.attributes.summary }}"
```

<a id="goals"></a>

## Goals & weekly report

| | |
|---|---|
| `number.opengym_goal_weight` | openGym's goal weight, **written back to the app** (`0` = no goal). The goal line in the cards and `sensor.opengym_goal_weight` follow it. |
| `number.opengym_weekly_workout_goal` | Workouts per week you aim for. Kept in Home Assistant; until you set it, it follows the number of sessions in your weekly plan (`0` = follow the plan again). |
| `sensor.opengym_weekly_goal` | Progress in % — attributes `done`, `goal`, `remaining`, `reached`, `planned`. |
| `opengym.get_weekly_report` | Numbers **and a ready-made sentence** for this week (`week_offset: 0`) or an earlier one: workouts vs. plan, missed sessions, volume vs. the week before, working sets, records, best session, week streak, weight change. |

```yaml
# Sunday evening: the week in one push
automation:
  - alias: "Weekly report"
    triggers:
      - trigger: time
        at: "20:00:00"
    conditions:
      - condition: time
        weekday: sun
    actions:
      - action: opengym.get_weekly_report
        response_variable: week
      - action: notify.mobile_app_my_phone
        data:
          title: "Your training week"
          message: "{{ week.text }}"
```

<a id="gym-presence"></a>

## Gym presence

While a session runs, Home Assistant knows it:

- `binary_sensor.opengym_training_now` — `on` during a session (attributes `source`, `name`, `started_at`).
- `sensor.opengym_workout_duration` — minutes into the running session.
- `event.opengym_workout_session` — `started` / `ended` (with `duration_min`); also as `opengym_workout_started` / `opengym_workout_ended` on the event bus and in the logbook.

The best source is openGym's **live presence**, which openGym only shares with **admin** accounts. Without admin rights, a **paired watch** works too: recent watch events count as a session (best effort — they are only visible until the phone picked them up). With neither, these entities are not created.

```yaml
# Home gym: music on, phone quiet while lifting
automation:
  - alias: "Gym mode"
    triggers:
      - trigger: state
        entity_id: binary_sensor.opengym_training_now
    actions:
      - action: "{{ 'media_player.media_play' if trigger.to_state.state == 'on' else 'media_player.media_pause' }}"
        target:
          entity_id: media_player.gym_speaker
```

<a id="ai-assistants"></a>

## AI assistants

Using an AI conversation agent (OpenAI, Anthropic, Google, Ollama, …)? In its options under **Control Home Assistant**, tick **openGym** (you can keep *Assist* ticked too). The model can then look things up on its own — read-only, it never changes anything in openGym:

| Tool | What the model gets |
|---|---|
| `opengym_overview` | last workout, this week vs. plan and goal, streaks, next workout, today's recommendation, body weight and goal, training now |
| `opengym_workout_history` | workouts of the last N days with exercises, best sets, volume, duration |
| `opengym_exercise_progress` | estimated 1RM over time for one exercise, found by (part of) its English or German name |
| `opengym_muscle_status` | per muscle group: sets this week vs. target, recovery, last trained |
| `opengym_body_weight` | weigh-ins, goal and change |
| `opengym_weekly_report` | the weekly report of any week |

Questions like *"How did my deadlift develop since summer?"*, *"Which muscles did I neglect this month?"* or *"Was I more consistent in November than in October?"* then just work.

<a id="comparison"></a>

## Comparison & trainer view

**Comparison** *(Coach instances)* — `sensor.opengym_comparison`: the share of everyone on the instance who shares whom you are stronger than (averaged over the exercises), plus sessions per week against the median and per-exercise medians as attributes. openGym only computes it when the admin switched the comparison on, you share your own numbers and at least three people do; otherwise the attribute `reason` says which (`off`, `not_sharing`, `too_few`).

**Trainer view** — if the paired account is a **trainer** in openGym, every connected member gets their own device under the openGym device:

| Entity | Shows |
|---|---|
| `sensor.opengym_<member>_last_workout` | date of the last workout |
| `sensor.opengym_<member>_days_without_workout` | days since then |
| `sensor.opengym_<member>_week_streak` | weeks in a row with training |
| `sensor.opengym_<member>_workouts_this_week` | sessions this week (`planned` as attribute) |
| `sensor.opengym_<member>_body_weight` | latest weigh-in and its 14-day change |
| `binary_sensor.opengym_<member>_inactive` | `on` after 7 days without a workout (also missed sessions, records, pending suggestions as attributes) |

Each value only appears where the member shares that category with you; new members show up without a restart. For accounts that are not trainers, nothing is created and the trainer list is not asked again.

## Logbook

No automation needed: every finished workout, personal record and weigh-in lands in Home Assistant's **logbook** as a readable line, e.g.

> *openGym finished Push (12,400 kg volume, 18 sets, 54 min)*
> *openGym set a new personal record: Bench press 100 kg × 3*

## Entities & Services

Entity **names** follow Home Assistant's language (German or English). Entity **IDs** are always built from the English names and the device name *openGym* — in every language — so the IDs below, the cards' defaults and your automations stay valid. If you renamed the integration entry, the prefix changes. Existing entities keep their IDs on updates.

<details>
<summary><b>🏋️ Training & progress</b></summary>

| Entity | Shows |
|---|---|
| `sensor.opengym_last_workout` | last workout (date, volume, sets as attributes) |
| `sensor.opengym_days_since_last_workout` | days without training — for reminders |
| `sensor.opengym_workouts_this_week` | sessions this week |
| `sensor.opengym_volume_this_week` | volume this week |
| `sensor.opengym_total_lifted` | volume lifted ever |
| `sensor.opengym_workout_streak` | training days in a row |
| `sensor.opengym_week_streak` | weeks in a row with training, like in openGym (one freeze every 4 weeks, max 2; the running week never breaks it) |
| `sensor.opengym_weekly_training_history` | 12-week history (sets, sessions, volume) for the heatmap |
| `sensor.opengym_last_personal_record` | records of the last workout |
| `sensor.opengym_personal_records` | number of personal records, all per exercise as attribute |
| `sensor.opengym_estimated_1rm` | best estimated 1RM (Epley), all exercises as attribute |
| `sensor.opengym_workout_heart_rate` | avg heart rate of the last workout (if HR was recorded) |
| `sensor.opengym_custom_exercises` | number of custom exercises (list as attribute) |
| `binary_sensor.opengym_worked_out_today` / `binary_sensor.opengym_worked_out_this_week` | trained today / in the last 7 days |

</details>

<details>
<summary><b>🎯 Body weight, goals & plan</b></summary>

| Entity | Shows |
|---|---|
| `sensor.opengym_last_weigh_in` | weight — a real scale sensor |
| `sensor.opengym_goal_weight` | goal weight with `delta` and `at_or_below_goal` |
| `number.opengym_goal_weight` | set the goal weight — written back to openGym (`0` = no goal) |
| `number.opengym_weekly_workout_goal` | workouts per week to aim for (follows the weekly plan until set) |
| `sensor.opengym_weekly_goal` | progress towards it in % (`done`, `goal`, `remaining`, `reached`) |
| `sensor.opengym_next_session` | `Push · 2026-11-16` or `Rest`, exercises as attributes |
| `sensor.opengym_training_recommendation` | what to train today — see [What to train today](#what-to-train-today) |
| `select.opengym_today_s_routine` | today's routine or *Rest day*; picking one writes a day override, picking what the plan has anyway removes it |
| `binary_sensor.opengym_rest_day` | `on` when no session is planned today |
| `binary_sensor.opengym_today_done` | `on` once today has a workout or a day note (openGym's `nudge-check`) |
| `binary_sensor.opengym_workout_reminder_due` | `on` while openGym's reminder rule would still remind today |
| `calendar.opengym_training_plan` | weekly plan incl. day overrides |
| `calendar.opengym_workout_history` | completed workouts |

</details>

<details>
<summary><b>💪 Muscles & recovery</b></summary>

From openGym's exercise catalog (same weights as the app: primary muscle 1.0, secondary 0.4; custom exercises via their muscles or body part), covering 14 groups. In entity IDs they are called `chest`, `upper_back`, `lower_back`, `traps`, `shoulders`, `biceps`, `triceps`, `forearms`, `quadriceps`, `hamstrings`, `adductors`, `calves`, `glutes` and `core`:

| Entity | Shows |
|---|---|
| `sensor.opengym_<group>_idle` (e.g. `sensor.opengym_chest_idle`) | days since the group was last trained (`999` = never) |
| `sensor.opengym_<group>_weekly_sets` (e.g. `sensor.opengym_chest_weekly_sets`) | effective sets this week — with long-term statistics |
| `binary_sensor.opengym_<group>_recovering` | `on` while the group (< 2 days) is still recovering |
| `sensor.opengym_muscle_fatigue` | fatigue per muscle (half-life model) as attributes |
| `sensor.opengym_muscle_balance` | everything the muscle card needs as attributes (sets vs. targets, last trained, best 1RM, week PRs, weight history, HR) |

</details>

<details>
<summary><b>⏱️ During training</b></summary>

| Entity | Shows |
|---|---|
| `binary_sensor.opengym_training_now` | `on` during a session — see [Gym presence](#gym-presence) |
| `sensor.opengym_workout_duration` | minutes into the running session |
| `event.opengym_workout_session` | `started` / `ended` (with `duration_min`) |
| `binary_sensor.opengym_active_workout` | `on` while lifting live, with exercise and sets *(admin accounts)* |
| `sensor.opengym_live_workout_progress` | progress of the running workout in % *(admin accounts)* |
| `sensor.opengym_rest_timer` | rest timer started from HA: `idle` / `running`, `ends_at`, `remaining` |
| `number.opengym_rest_timer_duration` | rest timer length (15 s – 10 min); follows openGym's rest setting until you move it |
| `sensor.opengym_paired_watches` | paired watches, last seen *(once a watch is paired)* |
| `sensor.opengym_watch_heart_rate` / `sensor.opengym_heart_rate_zone` | latest heart rate from the watch and its zone 1–5 (% of max HR from the options) |

</details>

<details>
<summary><b>⚡ Events, Coach & more</b></summary>

Event entities: the state is the time of the latest event, the details are attributes — pick them in the automation editor under *Entity → State*.

| Entity | Shows |
|---|---|
| `event.opengym_workout_finished` | `name`, `date`, `duration_min`, `volume`, `sets`, `reps`, `exercises`, `unit`, `records`, `test` |
| `event.opengym_personal_record` | `workout`, `date`, `unit`, `records` (name, weight, reps) |
| `event.opengym_weigh_in` | `weight`, `unit`, `date` |
| `event.opengym_coach_result` | `answer` / `debrief` / `failed` with the Coach's result *(Coach instances)* |
| `sensor.opengym_coach` | `idle` · `queued` · `running` · `proposal`; the proposal and the last answers as attributes *(Coach instances)* |
| `button.opengym_accept_coach_proposal` / `button.opengym_reject_coach_proposal` | accept or reject the Coach's proposal *(Coach instances)* |
| `sensor.opengym_comparison` | how you sit against everyone who shares — see [Comparison](#comparison) *(Coach instances)* |
| `update.opengym_opengym_instance` | your openGym instance against the latest openGym release (installs before 0.11: `update.opengym_opengym_instanz`) |

Trainer accounts additionally get one device per member — see [Trainer view](#comparison).

</details>

<details>
<summary><b>Device triggers & actions (no YAML)</b></summary>

The **openGym** device offers in the automation editor:

| | |
|---|---|
| **Triggers** | Workout finished · New personal record · Weigh-in logged |
| **Action** | Log weigh-in |

</details>

<details>
<summary><b>Services</b></summary>

| Service | Does |
|---|---|
| `opengym.log_weighin` | log a weigh-in (another unit is converted; openGym's unit setting never changes) |
| `opengym.start_rest_timer` / `opengym.cancel_rest_timer` | rest-timer push to your devices |
| `opengym.set_rest_day` · `opengym.move_day` · `opengym.add_day_note` | edit the plan (conflict-safe) |
| `opengym.get_weekly_report` | weekly numbers and a ready-made sentence *(response)* |
| `opengym.get_workout_history` · `opengym.get_routines` | history with summary, routines with exercises *(response)* |
| `opengym.coach_ask` · `opengym.coach_debrief` · `opengym.coach_review` | talk to the Coach *(Coach instances)* |
| `opengym.trigger_test_event` | have openGym send a test webhook |

Multiple openGym profiles? Every service optionally takes `entry_id`.

```yaml
action: opengym.log_weighin
data:
  weight: 80.4
  unit: kg            # optional; default: your openGym unit
  date: "2026-11-13"  # optional, default: today

# Rest timer: openGym sends the push to your devices that rings when it expires
action: opengym.start_rest_timer
data:
  seconds: 90          # optional, default: the rest-timer duration slider

# Edit the plan (writes with baseRev; on 409 the change is re-applied to the new
# state, up to 4 attempts)
action: opengym.set_rest_day
data:
  date: "2026-11-18"   # optional, default: today; clear: true reverts the day override
action: opengym.move_day
data:
  from_date: "2026-11-18"
  to_date: "2026-11-19"
action: opengym.add_day_note
data:
  tag: sick            # sick | travel | rest | injured — today or earlier only
  text: "Flu"

# Workout history with summary
action: opengym.get_workout_history
data:
  days: 7
response_variable: history
# -> history.summary: { total_workouts, total_volume, workout_days, avg_duration_min, unit }

# Coach review (answer arrives as proposal → sensor.opengym_coach + buttons)
action: opengym.coach_review
data:
  note: "Knee twinges, fewer squats"
  lang: en
```

</details>

<details>
<summary><b>Events</b></summary>

For those who want to know exactly:

| openGym event | HA event |
|---|---|
| `workout.finished` | `opengym_workout_finished` |
| `workout.pr` | `opengym_personal_record` |
| `weighin.logged` | `opengym_weighin_logged` |
| *(Coach answer, HA-started)* | `opengym_coach_answer` |
| *(Coach debrief, HA-started)* | `opengym_coach_debrief` |
| *(session started, presence/watch)* | `opengym_workout_started` |
| *(session ended, with `duration_min`)* | `opengym_workout_ended` |

Each event also shows up in the **logbook** (see above). The event data is openGym's webhook payload (`data.workout`, `data.records`, `data.weighin`), see openGym's `docs/INTEGRATIONS.md`.

</details>

<details>
<summary><b>Example automations</b></summary>

**Lights on when the workout is done:**

```yaml
automation:
  - alias: "Workout done"
    triggers:
      - trigger: event
        event_type: opengym_workout_finished
    actions:
      - action: light.turn_on
        target:
          entity_id: light.living_room
        data:
          brightness: 200
```

**Reminder when nothing happened for too long:**

```yaml
automation:
  - alias: "Back to the gym"
    triggers:
      - trigger: numeric_state
        entity_id: sensor.opengym_days_since_last_workout
        above: 4
    actions:
      - action: notify.notify
        data:
          message: "No training for 5 days. Next session: {{ states('sensor.opengym_next_session') }}"
```

**Write the scale back automatically:**

```yaml
automation:
  - alias: "Morning scale"
    triggers:
      - trigger: state
        entity_id: sensor.smart_scale_weight
    actions:
      - action: opengym.log_weighin
        data:
          weight: "{{ trigger.to_state.state | float }}"
```

</details>

## Troubleshooting

**Can't connect or pair?**

<details>
<summary><b><code>cannot_connect</code> during setup</b></summary>

Wrong URL or port (`3000` instead of `8080`), a proxy login or HTML page instead of the API, an invalid HTTPS certificate, or a firewall.

- `curl <URL>/api/config` from the HA host must return JSON — use the LAN URL of the `web` container.
- If a proxy/SSO is in front of openGym, exempt `/api/*` from Cloudflare Access or similar.
</details>

<details>
<summary><b><code>invalid_code</code></b></summary>

The pairing code is older than 5 minutes, already used, replaced by a newer one, or created for a different instance. Create a new code under *Settings → Account → Pair mobile app* and enter it right away — on the same instance you entered as the URL.
</details>

**Webhooks**

<details>
<summary><b>Webhooks don't arrive</b> — data only after polling</summary>

- `INTEGRATIONS=webhook` missing in openGym's `.env`, or the container was not recreated after the change (`docker compose up -d`, check with `docker compose exec api printenv INTEGRATIONS_ALLOW_LAN`).
- HA URL is a private address without `INTEGRATIONS_ALLOW_LAN=1`, or a `.local` name / `127.0.0.1` — see steps 2 and 4.
- Open the webhook connection's detail sheet in openGym and read the last error: `refusing to connect` means the address is blocked.
</details>

<details>
<summary><b><code>ECONNREFUSED</code> or timeout</b></summary>

HA's port blocked by the firewall, or openGym in a docker network without route into the LAN. Open port `8123` for the openGym host, test from the container (step 4); with `network_mode`/custom networks check the route.
</details>

<details>
<summary><b>HA reports a repair "Webhook deliveries failed"</b></summary>

openGym could not deliver multiple times. Fix the cause above, then confirm the repair — the failed deliveries are re-queued.
</details>

<details>
<summary><b>HA reports a repair "deliveries arrive unsigned"</b></summary>

No signing secret is configured, so HA accepts the deliveries without verifying the signature — anyone who can reach the webhook URL could post events. Create the connection again under *openGym → Settings → Integrations → Webhooks → Connect*, copy the secret it shows and save it in the integration's options (or re-add the entry with *Set up webhook automatically* on). From 0.11.4 this state is reported as a repair instead of running silently.
</details>

**Cards & entities**

<details>
<summary><b>Cards missing</b> in the card picker, or *Custom element doesn't exist*</summary>

- HA not restarted after installation, or the dashboard is in YAML mode — add the resource manually (step 7).
- Browser cache: Ctrl+F5, or clear the app's frontend cache. The *Resources* list must contain `/opengym/opengym-muscle-card.js?v=…`.
</details>

<details>
<summary><b>Entities "Unavailable"</b></summary>

openGym unreachable (a repair appears after multiple failures) or the session expired — when asked to *re-authenticate*, enter a new pairing code. Check URL and reachability. Watch sensors only exist once a watch is paired, live sensors only with an admin account; stale entries are removed by the integration itself.
</details>

<details>
<summary><b>Live progress / "training in progress" missing</b></summary>

openGym only exposes live presence to admins. Pair with an admin account.
</details>

**Voice & statistics**

<details>
<summary><b>Assist doesn't understand</b> an openGym sentence</summary>

- The *Voice commands* option is off — enable it in the integration's options.
- Assist uses another conversation agent (e.g. an LLM) without *"Prefer handling commands locally"* — enable local handling in the voice assistant settings.
- Check `config/custom_sentences/<lang>/opengym.yaml` exists (only German/English); add your own wording there (delete the first line).
</details>

<details>
<summary><b>No openGym statistics</b> in the statistics picker</summary>

The recorder is not running, the option is off, or there was no full fetch since the update. Enable the option, then reload the integration once — the import runs after every full fetch.
</details>

## FAQ

<details>
<summary><b>Do I need webhooks?</b></summary>

No. Without webhooks the integration polls (default every 15 minutes, plus the fast check every 30 s). Webhooks make *workout finished*, *record* and *weigh-in* visible instantly and trigger automations without delay.
</details>

<details>
<summary><b>Why are live progress and "training in progress" missing?</b></summary>

openGym only shares live presence with admin accounts (`/api/admin/users`). Without admin rights the integration does not create these entities at all.
</details>

<details>
<summary><b>Why don't I see watch or coach entities?</b></summary>

Watch sensors only appear once a watch is paired, then without a restart. Coach entities only exist if the instance offers the coach. If the coach is enabled later, reload the integration once.
</details>

<details>
<summary><b>Can I accept coach proposals in HA?</b></summary>

Simple values (sets, reps, rep range, seconds, progression, warm-up, routine name) are applied by Home Assistant itself, including an undo snapshot for the app. Proposals with structural changes (swap exercise, weekly plan, new plan) must be accepted in the app; the accept button tells you so. Rejecting always works.
</details>

<details>
<summary><b>Why does the rest timer only know timers from HA?</b></summary>

openGym keeps timers only in memory and does not expose them. `sensor.opengym_rest_timer` therefore shows timers started with `opengym.start_rest_timer`: `idle` or `running`, with end time in `ends_at`.
</details>

<details>
<summary><b>Multiple openGym profiles?</b></summary>

Add the integration multiple times, one pairing code per profile. Every service optionally takes `entry_id`, and the cards query the right entry.
</details>

<details>
<summary><b>What can be configured?</b></summary>

Via the integration's **options**: polling interval (default 15 min), fast check (default 30 s, `0` = off), maximum heart rate for the HR zones (default 190), voice commands (on), the long-term statistics import (on) and the automatic Coach debrief (off). On the device: the rest timer duration, today's routine, the goal weight and the weekly workout goal.
</details>

<details>
<summary><b>How secure is this?</b></summary>

- The **webhook URL is the secret** — it is unique, long and unguessable.
- With a stored **signing secret** the integration verifies every call: `X-OpenGym-Signature` as HMAC-SHA256 over `t=<timestamp>.<body>`, 5-minute window, compared timing-safe. Non-matching deliveries are discarded.
- **No passwords:** access runs via a pairing code, the token is renewed automatically.
- openGym delivers via **HTTPS** only, or `http://` into the LAN if `INTEGRATIONS_ALLOW_LAN=1` is set. Deliveries come "at least once"; retries of the same delivery (same `event_id`) are recognised and fire only once.
</details>

## Development

```bash
# pure logic + conformity checks (no Home Assistant needed)
python -m unittest discover tests -v

# a real Home Assistant core with a mocked openGym API
pip install -r tests_ha/requirements.txt
pytest tests_ha -q
```

CI runs both suites plus *hassfest* and the HACS validation on every pull request. The cards are one dependency-free ES module (`custom_components/opengym/frontend/opengym-muscle-card.js`); bump `CARD_VERSION` there together with the manifest version.

## Credits & License

- **[openGym](https://github.com/DuarteSantos8/openGym)** by DuarteSantos8 (AGPL-3.0). Logo, body-map geometry and exercise catalog come from the openGym project; details and licenses in [NOTICE.md](NOTICE.md).
- Body map based on [MuscleMap](https://github.com/melihcolpan/MuscleMap) (MIT).
- This integration: **[MIT](LICENSE)**. Not an official openGym or Home Assistant project.

---

<p align="center">
  <sub><a href="https://jimmybones.de">jimmybones.de</a> · <a href="https://github.com/JImmyB0nes">More projects by JImmyB0nes</a></sub>
</p>
