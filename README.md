<div align="center">

# ✈️ AboveRiverdale

**An ADS-B bot that posts a map whenever an aircraft passes over Riverdale, NY.**

[@AboveRiverdale on X](https://x.com/AboveRiverdale)

<img src="docs/sample.jpg" width="620" alt="A map of the New York area with range rings and coloured aircraft. Air Force One's trail comes up the Hudson, loops around Teterboro and ends at MetLife Stadium. A white card shows its details">

<sub>Air Force One over MetLife Stadium before the Army-Navy game, 12 December 2026.<br>
The recorded flight, replayed through the bot. Flight data: <a href="https://www.adsb.lol/">adsb.lol</a>, <a href="https://opendatacommons.org/licenses/odbl/1-0/">ODbL</a>.</sub>

</div>

It watches your own ADS-B receiver. When an aircraft comes close enough, it waits
for the closest approach, draws a map and writes a post like this:

> Air Force One: 6.2mi away @ 1200ft and 2.1° frm hrzn, heading SE @ 320mi/h 13:43:56. Boeing 747-8. #AirForceOne #Military #MovingQuickly #AboveRiverdale #RaspberryPi #ADSB #dump1090

This is [Kevin Brandon's AboveTustin](https://github.com/kevinabrandon/AboveTustin)
with one big addition: the **classic map style**, which brings back the look this
bot posted in 2018. It needs only the `aircraft.json` that PiAware already serves,
so there is **no tar1090 to install**. It also reads several receivers at once, knows what
every aircraft is, leaves out the everyday airliners, and has a web page showing what it
has caught.

---

- [What you need](#what-you-need)
- [Install](#install)
- [Everyday commands](#everyday-commands)
- [The web page](#the-web-page)
- [Updating](#updating)
- [Posting to X](#posting-to-x)
- [Settings](#settings)
- [Where things are kept](#where-things-are-kept)
- [Troubleshooting](#troubleshooting)
- [Uninstalling](#uninstalling)
- [Running it without Docker](#running-it-without-docker)
- [Development](#development)
- [Credits and license](#credits-and-license)

---

## What you need

- **A working ADS-B receiver** on your network running PiAware / dump1090-fa.
  Check that this address shows a page of data in your browser:
  `http://YOUR-PI/skyaware/data/aircraft.json`
- **A Linux machine that stays on**, with [Docker](https://docs.docker.com/engine/install/)
  and its Compose plugin. The bot can run on a different machine from the receiver.
- About 2 GB of disk for the image, and an internet connection for map tiles.

Check Docker first. Both commands should print something other than an error:

```bash
docker compose version
docker ps
```

If `docker ps` says *permission denied*, add yourself to the `docker` group with
`sudo usermod -aG docker $USER`, then log out and back in.

## Install

### 1. Get the code

```bash
cd ~
git clone https://github.com/gonzalu/AboveRiverdale.git
cd AboveRiverdale
```

Every command from here on is run in this folder.

### 2. Create your settings

```bash
mkdir -p config data
cp deploy/config.classic.toml config/config.toml
chmod 600 config/config.toml
nano config/config.toml
```

Change the lines marked `CHANGE`:

| Setting | What to put |
|---|---|
| `latitude_deg`, `longitude_deg` | Where your antenna is |
| `urls` under `[source]` | Your Pi's address in place of `YOUR-PI`. [Several are fine](#receivers-source) |
| `operator_contact`, `contact` | Your fork's web address. Map and route servers ask who is calling |

Make `config` and `data` yourself, as above. If Docker has to create them, they
belong to root and the bot cannot write to them.

Git ignores `config/`, `data/` and `.env`, so your location and keys stay out of it.

### 3. Build it

```bash
docker compose build
```

The first build takes a few minutes, because it downloads a browser to draw the maps with.

### 4. Check it

```bash
docker compose run --rm bot check
```

You want to see each receiver with a number of aircraft, `aircraft database` with some
650,000, `chromium launches`, and `config ok`. `accounts: none configured` is right at this stage.

### 5. Start it

```bash
docker compose up -d
docker compose logs -f
```

Ctrl+C stops watching the log; the bot keeps running. It starts again by itself
after a crash or a reboot.

**It posts nothing yet.** Out of the box it runs in *dry-run* mode: it logs
sightings and draws their maps, so you can see what you would be posting. To turn
posting on, see [Posting to X](#posting-to-x).

See what it is doing at **`http://THIS-MACHINE:8095/`**. The maps themselves land in
`data/abovetustin/images/`. An aircraft has to come inside the alarm
zone (1.2 miles by default) and leave it again before there is anything to see, so
give it time, or widen `distance_alarm` for a while.

## Everyday commands

| To | Run |
|---|---|
| See what it has caught | Open `http://THIS-MACHINE:8095/` |
| See whether it is running | `docker compose ps` |
| Watch the log | `docker compose logs -f` |
| See the last 50 lines | `docker compose logs --tail 50` |
| Restart, after editing `config.toml` | `docker compose restart` |
| Stop | `docker compose stop` |
| Start again | `docker compose up -d` |
| Check the settings | `docker compose run --rm bot check` |
| See the last 5 sightings as posts | `docker compose run --rm bot compose --last 5` |

What needs what:

| You changed | Run |
|---|---|
| `config/config.toml` | `docker compose restart` |
| `.env` | `docker compose up -d` (a restart is not enough) |
| The code | `docker compose up -d --build` |

## The web page

`http://THIS-MACHINE:8095/` shows what the bot is doing, and refreshes itself every 30
seconds:

- whether it is in dry-run or live, and whether data is coming in
- each receiver, green or red, and how many aircraft it hears
- the nearest aircraft right now
- **Posts**: the map and the exact text of everything posted, or that would have been.
  Once live, each links to the post on X
- **Skipped**: what came through the zone but was left out by your rules

It only shows things; nothing can be changed from it. It has no password and says how far
aircraft are from you, so **keep it on your own network** and do not forward the port.

To use another port, put `WEB_PORT=8100` in `.env` and run `docker compose up -d`. To turn
the page off, remove the `[web]` section from `config.toml`.

## Updating

```bash
cd ~/AboveRiverdale
git pull
docker compose up -d --build
```

Your settings, log and images are not touched. Old image layers pile up over time;
`docker image prune` removes the unused ones.

Now and then, compare `deploy/config.classic.toml` with your own `config.toml` for
new settings. Anything you leave out uses its default.

### Bringing in updates from AboveTustin

Do this on the machine you develop on, not on the one running the bot:

```bash
git remote add upstream https://github.com/kevinabrandon/AboveTustin.git   # once
git fetch upstream
git merge upstream/master
git push
```

A conflict in `README.md` is to be expected, as this one replaces the original:
`git checkout --ours README.md`, `git add README.md`, then `git commit`.

## Posting to X

X charges for posting through its API, from credits you buy in advance. In December
2026 a post cost about **$0.015**, a post containing a link **$0.20**, and the
image description $0.005. [Check the current prices](https://docs.x.com/x-api/getting-started/pricing)
first. At 40 posts a day that is roughly $25 a month with image descriptions, and
less if you [post only the interesting ones](#posting-less).

### 1. Create the app

1. Sign in to [console.x.com](https://console.x.com) and create a project and an app.
2. In the app's user authentication settings, choose **read and write**, and add
   this callback URL exactly:

   ```
   http://localhost:8765/callback
   ```

3. Copy the **OAuth 2.0 Client ID** and **Client Secret**. The consumer key and
   bearer token are not needed.

### 2. Put them in the settings

At the end of `config/config.toml`:

```toml
[x]
client_id = "your client id"
client_secret = "your client secret"
```

### 3. Approve it as the posting account

In your browser, sign in to X **as the account that will post**. Then run:

```bash
docker compose run --rm bot x-login
```

1. Open the address it prints, and approve the app.
2. Your browser then shows a page that cannot be reached. **That is expected.**
3. Copy the whole address from the address bar and paste it at the prompt. You have
   **30 seconds**. If you miss it, run the command again.

It prints an `access_token` and a `refresh_token`. Add both lines to the `[x]`
section, then check:

```bash
docker compose run --rm bot check
```

The bot renews these tokens itself and keeps the current pair in `data/`. Do not use
the same pair anywhere else, because X cancels a token once it has been renewed.

### 4. Go live

```bash
echo 'BOT_FLAGS=' > .env
docker compose up -d
docker compose logs --tail 20
```

The log should now say `posting to X as @YourAccount` rather than
`dry run, posting nowhere`.

**To go back to dry-run:** `rm .env`, then `docker compose up -d`.

### Posting less

Add this to the `[x]` section to post only sightings that earned one of these tags.
The rest are still logged and drawn:

```toml
only_tagged = ["#2CloseForComfort", "#Helicopter"]
```

To drop the image descriptions and their cost, add `alt_text = false`. They are what
blind and low-vision readers get in place of the map.

Bluesky and Threads work too; `config.example.toml` describes both.

## Settings

Everything is in `config/config.toml`. These are the ones you are most likely to
change; [`config.example.toml`](config.example.toml) explains every setting.

### Receivers: `[source]`

List every receiver you have:

```toml
[source]
urls = [
    "http://PI-ON-THE-ROOF/skyaware/data/aircraft.json",
    "http://PI-IN-THE-ATTIC/skyaware/data/aircraft.json",
]
```

They are read together, once a second. An aircraft heard by several is taken from
whichever has its freshest position. A receiver that stops answering, or keeps sending the
same old data, is left out until it recovers, and the others carry on. The same Pi may be
listed under two addresses, if it has two network connections.

### What each aircraft is: `[aircraft_db]`

PiAware does not say what type an aircraft is or who owns it, so the bot downloads the
[tar1090 aircraft database](https://github.com/wiedehopf/tar1090-db) (9 MB) and looks each
one up. It is what makes `${type}`, `${desc}`, `${owner}`, `${year}` and the `military` rule
condition work. A copy older than `refresh` is replaced when the bot starts.

### When to post: `[tracker]`

| Setting | Starter value | Meaning |
|---|---|---|
| `distance_alarm` | `"1.2 mi"` | Post aircraft that come closer than this |
| `military_distance_alarm` | `"10 mi"` | The same for military aircraft in the air, Air Force One included. Leave it out to treat them like the rest |
| `elevation_alarm_deg` | `50` | ...or that rise higher than this many degrees above the horizon |
| `wait_updates` | `4` | Seconds out of the zone before it posts |

### What to post: the skip rules

The starter settings leave out **everyday airliners** and post everything else: military,
business jets, seaplanes, helicopters, private aircraft, cargo and the rarer airlines.

The airlines are listed by the first three letters of the callsign, so `UAL123` is `UAL`.
Add or remove them under the first `[[post.rules]]`:

```toml
[[post.rules]]
skip = true
military = false
airline = ["AAL", "DAL", "UAL", "SWA", "EDV", "RPA"]
```

Want less? These leave out small private aircraft and helicopters too:

```toml
[[post.rules]]
skip = true
military = false
category = ["light", "helicopter"]
```

**The same aircraft again.** `repeat_after = "1 h"` under `[post]` posts each aircraft at
most once an hour, so a helicopter going round in circles is one post and not ten. It
counts from the last post, and a restart does not reset it. Use `"0 s"` for no limit.

**Nameless signals.** Ground stations rebroadcast some aircraft under a temporary ID such as
`~D10072`, with no name or type. The rule with `anonymous = true` leaves them out, as they are
mostly aircraft the bot has already seen.

What is skipped is still logged, and shown on the web page under **Skipped**, so you can
check you are not missing anything.

| Tag | Goes on |
|---|---|
| `#AirForceOne` | The two VC-25As and the 747-8 that came from Qatar, by their addresses. `icao = ["..."]` in a rule picks out any aircraft this way |
| `#Military` | Anything the database lists as military, or with a US military address |
| `#BizJet` | Gulfstream, Global, Challenger, Citation, Falcon, Learjet and so on, by type |
| `#Seaplane` | Flying boats and floatplanes by type, and Caravans flown by seaplane operators |
| `#Helicopter` | Anything that says it is one |

### The map: `[render]`

| Setting | Starter value | Meaning |
|---|---|---|
| `style` | `"classic"` | The 2018 look. `"tar1090"` is AboveTustin's own, and needs tar1090 |
| `zoom` | `11` | One more is twice as close |
| `width_px`, `height_px` | `816`, `720` | Image size |
| `ring_distances` | `["1 km", "5 km", "10 km"]` | Range rings. Miles work too: `"5 mi"` |
| `center` | `"grid"` | `"track"` fits the whole trail; `"aircraft"` centres on the aircraft |
| `show_receiver` | `false` | See below |
| `tile_url`, `attribution` | OpenStreetMap | Use another map |

**Your location.** With `show_receiver = false` the dot, the rings and the card's
"Distance from Site" use a nearby grid point, not your antenna. Set it to `true` for
your exact position, as in the 2018 posts. Either way, the "mi away" in the post text
is measured from your real position, so many posts together do hint at where you are.

**Aircraft colours** show altitude: orange is low, then green, blue, and magenta is
high. Dark green is on the ground. A dashed trail means the signal was lost for more
than 30 seconds.

### The text: `[post]`

`template` is the post, with `${...}` filled in. Handy ones:

| | |
|---|---|
| `${flight}` `${registration}` `${type}` `${airline}` | What it is |
| `${route}` `${origin_city}` `${dest_city}` | Where it is going |
| `${dist_mi}` `${alt_ft}` `${el}` `${heading}` `${speed_mph}` | What it was doing |
| `${time}` `${date}` | When |
| `${seen_ordinal}` | How often it has been posted: 1st, 2nd, 3rd |

The full list is in [`template.py`](src/abovetustin/post/template.py).

`hashtags` go on every post. Each `[[post.rules]]` adds a `tag`, swaps the `template`,
or with `skip = true` leaves the sighting out, when its conditions hold:

```toml
[[post.rules]]
tag = "#WelcomeHome"
destination = ["LGA"]

[[post.rules]]
skip = true                  # ignore high overflights
altitude_min = "25000 ft"
```

Try changes on real sightings without posting:

```bash
docker compose run --rm bot compose --last 10
```

### Outside `config.toml`: `.env`

| Line | Meaning |
|---|---|
| `BOT_FLAGS=` | Post for real. Without this line the bot runs in dry-run |
| `WEB_PORT=8100` | Port of the web page, 8095 otherwise |
| `TZ=America/Chicago` | Time zone of the log. Post times use `timezone` in `[post]` |

## Where things are kept

| | |
|---|---|
| `config/config.toml` | Your settings and keys. **Back this up** |
| `.env` | Whether it posts for real |
| `data/abovetustin/sightings.jsonl` | Every sighting, one per line, posted or not |
| `data/abovetustin/images/` | The maps, about 220 KB each |
| `data/abovetustin/x_token.json` | The current X tokens |
| `data/abovetustin/aircraft.sqlite` | The aircraft database. Safe to delete; it is downloaded again |
| `data/abovetustin/map-cache/` | Map tiles and flags. Safe to delete |

Images are never deleted for you. To clear those older than 90 days:

```bash
find data/abovetustin/images -name '*.jpg' -mtime +90 -delete
```

## Troubleshooting

**`cannot read http://...aircraft.json`**: open that address in a browser. If it does
not load there either, the receiver is off or its address changed.

**`receiver ... left out`**: that one stopped answering, and the bot is using the others.
It says `is back` when it recovers. If one keeps coming and going, look at its Wi-Fi.

**The web page does not open**: use `http://`, not `https://`. `docker compose ps` should
show `8095->8095`. If `up` says the port is taken, set `WEB_PORT` in `.env`.

**An aircraft was skipped, or posted, and should not have been**: the web page shows its
callsign, type and owner. Adjust the rules, then `docker compose restart`.

**`Permission denied: '/data/...'`**: Docker created `data/` as root. Run
`sudo chown -R 1000:1000 data`, then `docker compose restart`.

**The settings cannot be read**: the bot runs as user 1000. If `id -u` prints another
number, add `user: "YOUR-UID:YOUR-GID"` under `container_name` in `compose.yml`.

**Nothing is ever logged as a sighting**: nothing has flown close enough yet. Watch
for `tracking ...` lines, or set `distance_alarm = "8 mi"` for an hour and restart.

**`no map tiles could be loaded`**: the machine cannot reach OpenStreetMap. The
sighting goes out without an image, and the next one tries again.

**The trail is short**: the bot only knows what it has seen since it started. Trails
fill out a few minutes after a restart.

**A landing aircraft shows a negative altitude**: ADS-B altitude is not corrected for
the day's air pressure, so it can be a few hundred feet off.

**`X token refresh failed`**: run `docker compose run --rm bot x-login` again and put
the new pair in `config.toml`.

**It says `dry run` after you went live**: `.env` must contain `BOT_FLAGS=`, and needs
`docker compose up -d`, not a restart.

## Uninstalling

```bash
cd ~/AboveRiverdale
docker compose down --rmi all
```

That removes the container and the image. Copy `config/` and `data/` somewhere safe
if you might come back, then delete the folder. If you no longer want the bot to have
access to your X account, remove the app under **Settings → Security and account
access → Apps and sessions** on X.

## Running it without Docker

[`deploy/README.md`](deploy/README.md) covers running it as a systemd service. Use
`deploy/config.classic.toml` as the settings file, and ignore what it says about
tar1090.

## Development

```bash
uv sync
uv run pytest
uv run ruff check . && uv run ruff format --check .
```

On Windows use `uv run --with tzdata pytest`. A few of AboveTustin's own tests expect
Linux and fail there.

The classic style lives in `src/abovetustin/render/classic.py`.

## Credits and license

Built on [AboveTustin](https://github.com/kevinabrandon/AboveTustin) by
[Kevin Brandon](https://github.com/kevinabrandon) and its contributors, who did all
the hard parts. Its README has the history of the project and what each source of
route data allows.

The classic map recreates the look of the web page in
[dump1090-mutability](https://github.com/mutability/dump1090) by Oliver Jowett. Maps are
© [OpenStreetMap](https://www.openstreetmap.org/copyright) contributors, and flags
come from [flagcdn.com](https://flagcdn.com). Aircraft details are from
[tar1090-db](https://github.com/wiedehopf/tar1090-db), built on the
[Mictronics](https://www.mictronics.de/aircraft-database/) database.

[MIT licensed](LICENSE).
