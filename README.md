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
- [Posting to Bluesky](#posting-to-bluesky)
- [The settings editor](#the-settings-editor)
- [Settings](#settings)
- [Every setting](#every-setting)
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
- **Skipped**: what came through the zone but was left out by your rules, and by which
  one: `post.rules[0]` is the first
- **Special aircraft lists**: everything on the lists behind
  [`[specials]`](#special-aircraft-specials), also what is in a group you have off, with
  how often the bot has seen it. Each has links to its photos and to where it is now, and
  a photo from planespotters.net if your config uses its photos (`photo` under `[post]`)

**Who is behind it.** Many jets belong to a company with a name that says nothing, like
Falcon Landing LLC. For about 130 owners the page says who that is, or what the company
does. They are in
[`descriptions.csv`](src/abovetustin/source/descriptions.csv), each with its source, and are
shown only here, never in a post. To add one, put a line in that file with the owner as the
page shows it, a registration or an address under `match`, then rebuild.

**Search** goes through all of it, and each tab shows how many it found. Type any part of
a registration, callsign, type, owner, airline, airport or special name, or a whole hex
address. Dashes and capitals don't matter, so `t7czw` finds T7-CZW, and with several words
all of them have to match. A search of the sightings covers the whole log, posted or not.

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

### Adding new settings to your config

You don't have to: a setting that isn't in your `config.toml` uses its default, so an old
file keeps working after an update. To see what there is to set, with an explanation of
each, run this after the `git pull`:

```bash
cd ~/AboveRiverdale
python3 update-config.py
```

It lists the settings your file doesn't mention and asks before it changes anything. Then
it adds them under their own sections as comments, so nothing changes until you turn one
on. Your own lines, rules, keys and comments stay as they are, and the old file is kept
next to it as `config.toml.bak_` with the date and time.

Each one is shown with its default value, marked `# default`, so taking away the `# `
alone changes nothing. To use a setting, remove the `# ` in front of it, and in front of
its `[section]` if that is a comment too, and change the value. For example,
`# trail_wait = "0 s"` becomes `trail_wait = "60 s"`. Put your own value in place of any
`"..."`. Then check the file and restart:

```bash
docker compose run --rm bot check
docker compose restart
```

- The first run adds a lot, as it covers every setting there is. Later runs add only what
  is new.
- A setting you delete is offered again next time. One you leave as a comment is not.
- It does not add [rules](#choosing-what-to-post-the-rules). For new ones, look in
  `deploy/config.classic.toml`.
- `python3 update-config.py --yes` skips the question. It needs Python 3.11 or newer.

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

1. Sign in to [console.x.com](https://console.x.com) as the account that will post, and
   create an app. An app you already have works too, even an old one.
2. Open the app and click **Set up** next to **User authentication settings**:
   - **Permissions:** read and write.
   - **Type:** Web App, or Automated App / Bot. Not Native App, which has no secret.
   - **Callback URL**, exactly:

     ```
     http://127.0.0.1:8765/callback
     ```

3. Save, and copy the **OAuth 2.0 Client ID** and **Client Secret** right away: X shows the
   secret only once. The bearer token, consumer key and access token are not needed.
4. Buy some credits. Set a **spend cap**, and turn on the **low balance alert**. When the
   cap is reached, X refuses posts until the next billing cycle.
5. Back on the app's page, click **Manage** next to **API access**, then
   **Connect · Production** under Pay Per Use.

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
docker compose run --rm bot x-login --redirect-uri http://127.0.0.1:8765/callback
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
`dry run, posting nowhere`. Each post then adds a line starting `posted to X`.

**To go back to dry-run:** `rm .env`, then `docker compose up -d`.

### Posting less

Add this to the `[x]` section to post only sightings that earned one of these tags.
The rest are still logged and drawn:

```toml
only_tagged = ["#AirForceOne", "#Military", "#BizJet", "#Seaplane"]
```

Then run `docker compose restart`. Any tag from your `[[post.rules]]` can go in the list.

To drop the image descriptions and their cost, add `alt_text = false`. They are what
blind and low-vision readers get in place of the map.

Threads works too; `config.example.toml` describes it. Its images come from the
Bluesky post, so it needs Bluesky set up first.

## Posting to Bluesky

Bluesky charges nothing to post, so it can take every sighting that passes the skip
rules, not only the tagged ones. The bot uploads the map itself, and hashtags become
clickable tags.

1. Create the account in the Bluesky app or at [bsky.app](https://bsky.app).
2. In **Settings > Privacy and security > App passwords**, add one named for the bot.
   Copy it: Bluesky shows it only once. Never put the account's own password in the
   config.
3. Add this to `config/config.toml`, with your handle and the app password:

   ```toml
   [bluesky]
   handle = "yourbot.bsky.social"
   app_password = "xxxx-xxxx-xxxx-xxxx"
   ```

4. Run the check, which logs in to Bluesky, then restart:

   ```bash
   docker compose run --rm bot check
   docker compose restart
   ```

   The log should now say
   `posting to Bluesky as yourbot.bsky.social and X as @YourAccount`.

The X `only_tagged` list does not apply to Bluesky. To narrow Bluesky too, give
`[bluesky]` an `only_tagged` list of its own.

### Your own domain as the handle

A handle can be any domain or subdomain you control, such as
`aboveriverdale.example.com`, with no web page needed there. In the Bluesky app, go to
**Settings > Account > Handle > I have my own domain**. It shows a DNS `TXT` record.
Add that record at your DNS host, then click **Verify**. The bot's `handle` in
`config.toml` must then be the new one.

## The settings editor

**<https://gonzalu.github.io/AboveRiverdale/>** edits `config.toml` in your browser, so you do
not have to know how the file is written. Open your own file, or start from scratch. Then
choose the airlines, kinds of aircraft, distances, special aircraft and accounts, and
download the result.

- It changes only what you change. Your comments and everything else stay as they were.
- **Your file stays on your computer.** It holds your location and your account keys, so the
  page has no server to send it to, its security policy blocks it from contacting any other
  site, and it remembers nothing once closed.
- **Try it** shows what your rules would do with an aircraft you describe, and which rule
  decided.

Save the downloaded file as `config/config.toml`, then:

```bash
chmod 600 config/config.toml
docker compose run --rm bot check
docker compose restart
```

<sub>For your own fork: on GitHub, open Settings, then Pages, choose **Deploy from a branch**,
branch `main`, folder `/docs`, and save.</sub>

## Settings

Everything is in `config/config.toml`. These are the ones you are most likely to
change. [Every setting](#every-setting) lists all of them, with their defaults.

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
| `special_distance_alarm` | `"10 mi"` | The same for [special aircraft](#special-aircraft-specials) in the air. Leave it out to treat them like the rest |
| `elevation_alarm_deg` | `50` | ...or that rise higher than this many degrees above the horizon |
| `wait_updates` | `4` | Seconds out of the zone before it posts |

### Choosing what to post: the rules

A `[[post.rules]]` block is an instruction: *if an aircraft looks like this, do that*. Four
things explain nearly all of it:

1. **Everything that comes close enough is posted, unless a rule says to skip it.** There is
   no list of allowed airlines. There is only a list of skipped ones, so to allow an airline
   you take it off that list.
2. **One skip is enough.** If any skip rule matches, the aircraft is not posted anywhere, and
   no other rule can bring it back.
3. **The other rules only change the words**: they add a hashtag, a sentence or different
   text to a post that is going out anyway.
4. **The blocks look different because each uses only the lines it needs.** They all draw on
   the same set of keywords, and any keyword may go in any block.

What counts as close enough is decided before the rules, by
[`[tracker]`](#when-to-post-tracker).

#### How to read a rule

```toml
[[post.rules]]                    # a new rule starts here
skip = true                       # DO: leave it out
military = false                  # IF: it is not military
special = false                   # AND IF: it is not a special aircraft
airline = ["AAL", "DAL", "UAL"]   # AND IF: it is American, Delta or United
```

Every rule has two kinds of line:

| Kind | Keywords | Meaning |
|---|---|---|
| **What to do** | `skip`, `tag`, `template`, `append` | Every rule needs at least one |
| **When to do it** | Everything else: `airline`, `type`, `military`, `altitude_max`... | None means always |

- **Separate lines mean AND.** All of them must be true.
- **A list in `[ ]` means OR.** Any one of its items is enough.

So the rule above says: leave it out if it is not military **and** not special **and** it is
American **or** Delta **or** United. To say OR between two different keywords, write two rules.

The way a value is written depends on what it is:

| Value | Write it like | Used by |
|---|---|---|
| A list of words | `["DAL", "UAL"]` | `airline`, `type`, `category`, `icao`, `origin`... |
| Yes or no | `true` or `false`, small letters, no quotes | `skip`, `military`, `anonymous`, `route_known`... |
| An amount with a unit | `"1000 ft"`, `"300 mph"`, `"2 mi"` | `altitude_`, `speed_`, `distance_` and `vertical_rate_` `min` and `max` |
| A plain number | `45` | Degrees, years and counts |
| Text | `"#Military"` | `tag`, `template`, `append` |

[`[[post.rules]]`](#postrules-tags-templates-and-skips) further down lists every keyword.

#### The rules you start with

These are the blocks in the starter settings, from top to bottom. The log counts from 0, so
`not posted: matches post.rules[0]` means the first one. Blocks turned off with `#` are not
counted.

| Log number | If the aircraft... | Then |
|---|---|---|
| **0** | is flown by one of 25 everyday airlines, and is not military or special | **Skip** |
| **1** | sent no callsign, is an airliner type, and is not military or special | **Skip**. Without a callsign the bot cannot tell the airline, so it goes by the type |
| **2** | has a temporary ID like `~D10072` | **Skip**. These have no name or type, and are mostly aircraft the bot has already seen |
| 3 | is one of the three presidential aircraft, by address | Add `#AirForceOne`, and start the text with "Air Force One" |
| 4 | is military: listed as such, or with a US military address | Add `#Military` |
| 5 | is in the group `government` | Add `#Government` |
| 6 | is in the group `foreign_military` | Add `#ForeignMilitary` |
| 7 | is in the group `famous` | Add `#Famous` |
| 8 | is in the group `liveries` | Add `#SpecialLivery` |
| 9 | is in the group `brands`, `unusual` or `favorites` | Add `#Special` |
| 10 | is a business jet, by type, and is not military | Add `#BizJet` |
| 11 | is a flying boat or floatplane, by type | Add `#Seaplane` |
| 12 | is a Caravan, and its owner's name sounds like a seaplane operator | Add `#Seaplane` |
| 13 | is special | Add who it is: "Cirque du Soleil." |
| 14 | has a type name in the database | Add it: "Boeing 737-800." |
| 15 | has a known route | Use the text that includes the route |
| 16 | is at 1,000 ft or lower | Add `#2CloseForComfort` |
| 17 | is between 20,000 and 35,000 ft | Add `#UpInTheClouds` |
| 18 | is at 35,000 ft or higher | Add `#WayTheHeckUpThere` |
| 19 | is doing 300 to 500 mph | Add `#MovingQuickly` |
| 20 | is doing 500 mph or more | Add `#FlyingFast` |
| 21 | says it is a helicopter | Add `#Helicopter` |

Three real flights, put through them:

- **DAL1475** starts with `DAL`, so rule 0 skips it. Nothing else matters.
- **PAT326**, an Army C-12 at 625 ft: no skip rule matches, so it is posted. Rules 4, 14
  and 16 add `#Military`, "Beech C-12V Huron." and `#2CloseForComfort`.
- **JSX883**: `JSX` is not on the list, so it is posted. Rules 14, 15 and 19
  add "Embraer ERJ-145.", the route `HPN-DJT` and `#MovingQuickly`.

Order matters in one case only: when several matching rules have a `template`, the first one
is used. That is why Air Force One comes before the route rule. Every matching `tag` and
`append` is added, and a skip rule works wherever you put it.

#### Choosing airlines

The [settings editor](#the-settings-editor) does all of this with tick boxes. By hand:

An airline is the **first three letters of the callsign**: `DAL1475` is `DAL`. These are not
the two letters on a ticket, so Delta is `DAL`, not `DL`. The callsign is in every post and
on the web page.

| | Codes |
|---|---|
| Skipped at the start | `AAL` American, `DAL` Delta, `UAL` United, `SWA` Southwest, `JBU` JetBlue, `NKS` Spirit, `FFT` Frontier, `ASA` Alaska, `AAY` Allegiant, `MXY` Breeze, `EDV` Endeavor, `RPA` Republic, `SKW` SkyWest, `ENY` Envoy, `JIA` PSA, `PDT` Piedmont, `GJS` GoJet, `UCA` CommuteAir, `ASH` Mesa, `AWI` Air Wisconsin, `ACA` Air Canada, `JZA` Jazz, `ROU` Rouge, `WJA` WestJet, `POE` Porter |
| Posted at the start, as they are not on the list | All others, such as `UAE` Emirates, `BAW` British Airways, `VIR` Virgin Atlantic, `DLH` Lufthansa, `AFR` Air France, `KLM` KLM, `ELY` El Al, `AIC` Air India, `AVA` Avianca, `CMP` Copa, `JSX` JSX, `FDX` FedEx, `UPS` UPS |

The regional airlines fly for the big ones under their own callsigns. Endeavor (`EDV`) is
Delta, and Republic (`RPA`) flies for American, Delta and United alike. Allowing `DAL` alone
does not bring back the Delta Connection flights.

**Post an airline that is skipped now.** Delete its code from the `airline` list in the first
rule. To post JetBlue and Delta, this line:

```text
    "AAL", "DAL", "UAL", "SWA", "JBU",
```

becomes:

```text
    "AAL", "UAL", "SWA",
```

**Skip one more airline.** Add its code to the same list, in quotes, with a comma after it.
To leave out FedEx and UPS, add a line before the closing `]`:

```text
    "FDX", "UPS",
```

**Post every airline except a few.** Shorten the same list to the ones you do not want, and
put a `#` in front of every line of the second rule, or airliners without a callsign are
still skipped. This posts everyone except Republic and Endeavor:

```toml
[[post.rules]]
skip = true
military = false
airline = ["RPA", "EDV"]
```

**Post every airline.** Put a `#` in front of every line of the first two rules. An empty
list, `airline = []`, is an error.

**Skip an airline only some of the time.** Take it off the first list, then give it a skip
rule of its own with one more condition. This posts Delta only when it comes closer than
half a mile, because farther ones are skipped:

```toml
[[post.rules]]
skip = true
airline = ["DAL"]
distance_min = "0.5 mi"
```

**Post only the airlines you name.** The rules have no "everything except", but an account
can be told to take only certain tags, and that works as an allow list. Give the airlines a
tag:

```toml
[[post.rules]]
tag = "#HeavyMetal"
airline = ["UAE", "DLH", "BAW"]
```

Then list the tags the account may post, in its own section, `[bluesky]` or `[x]`. Anything
without one of them stays off that account:

```toml
only_tagged = ["#HeavyMetal", "#Military"]
```

This is also how X gets fewer posts than Bluesky. It cannot bring back a skipped aircraft:
an airline on the skip list is posted nowhere, even with a tag.

#### More recipes

Add each as a new block, next to the other `[[post.rules]]`.

```toml
# Leave out small private aircraft and helicopters.
[[post.rules]]
skip = true
military = false
category = ["light", "helicopter"]
```

```toml
# Leave out anything above 25,000 ft, unless it is military.
[[post.rules]]
skip = true
military = false
altitude_min = "25000 ft"
```

```toml
# Post nothing but military overnight.
[[post.rules]]
skip = true
military = false
hours = "23:00-07:00"
```

```toml
# Leave out one aircraft, by its address: the six characters after the flag on the map.
[[post.rules]]
skip = true
icao = ["A12345"]
```

```toml
# A hashtag for flights going to LaGuardia.
[[post.rules]]
tag = "#WelcomeHome"
destination = ["LGA"]
```

```toml
# A hashtag for jumbo jets, whoever flies them.
[[post.rules]]
tag = "#Jumbo"
type = ["B741", "B742", "B743", "B744", "B748", "A388"]
```

**The same aircraft again** is not a rule but a setting. `repeat_after = "1 h"` under
`[post]` posts each aircraft at most once an hour, so a helicopter going round in circles is
one post and not ten. It counts from the last post, and a restart does not reset it. Use
`"0 s"` for no limit.

#### Trying a change

1. Check it for mistakes. Nothing is posted:

   ```bash
   docker compose run --rm bot check
   ```

2. See what your new rules would do with the last 20 aircraft. Nothing is posted here
   either. The ones left out say `not posted: matches post.rules[0]`:

   ```bash
   docker compose run --rm bot compose --last 20
   ```

3. Start using it:

   ```bash
   docker compose restart
   ```

What is skipped is still logged, and shown on the web page under **Skipped**, so you can
check you are not missing anything.

If `check` complains:

| It says | Usually |
|---|---|
| `Invalid value` | Missing quotes: `[DAL]` should be `["DAL"]`. Or `True` should be `true` |
| `Unclosed array` | A missing comma between two items, or a missing `]` |
| `Cannot overwrite a value` | The same keyword twice in one block. Put everything in one list |
| `must be a list of strings` | Missing brackets: `"DAL"` should be `["DAL"]` |
| `is not a three-letter callsign prefix` | `DL` should be `DAL` |
| `must list at least one value` | The list is empty. Put a `#` in front of every line of the rule instead |
| `must be an array of tables` | `[post.rules]` should have double brackets: `[[post.rules]]` |
| `must be a string with units` | `25000` should be `"25000 ft"` |
| `unknown key(s)` | A misspelled keyword, such as `airlines` for `airline` |
| `needs a tag, a template, an append or skip = true` | The rule says when, but not what to do |

### Special aircraft: `[specials]`

Some aircraft are worth a post whoever flies them: the King of Jordan's Gulfstream, a Royal
Air Force transport, Cirque du Soleil's jet, or an airliner in a special livery. With a
`[specials]` section, the bot recognises them, looks for them out to `special_distance_alarm`
and can say who they are.

```toml
[specials]
groups = ["government", "foreign_military", "famous", "brands", "liveries", "unusual"]
```

| Group | What is in it |
|---|---|
| `government` | Heads of state, royal flights, government departments and the United Nations |
| `foreign_military` | Military aircraft of other countries. They are `#Military` as well |
| `famous` | Jets of well-known people |
| `brands` | Jets of well-known companies, teams and churches |
| `liveries` | Airliners in a special livery |
| `unusual` | NASA, test aircraft, airships, aerobatic teams and other rare sights |
| `historic` | Warbirds and other historic aircraft |
| `executive` | Other large private and company jets |
| `police`, `medical`, `firefighting`, `coastguard` | What they say. Near a city, these can be many |

**Where they come from.** Liveries are in [`docs/liveries.csv`](docs/liveries.csv), a short list
kept in this repository, each with its source. No open list of them exists, and liveries come
and go, so it needs looking after: add a line and push, and the bot has it at its next restart,
once its copy is a day old. Everything else comes from
[plane-alert-db](https://github.com/sdr-enthusiasts/plane-alert-db), about 17,000 aircraft
picked by hand by the SDR-Enthusiasts
([ODbL](https://opendatacommons.org/licenses/odbl/1-0/)).

**Add your own**, by registration or by address. These count before the lists:

```toml
[[specials.aircraft]]
registration = "N12345"
name = "The neighbour's Cessna"
```

They are in the group `favorites`, unless you give another with `group = "..."`. To leave an
aircraft out, add `exclude = ["N12345"]` under `[specials]`.

**In the rules.** `special = true` matches any of them, and `special_group = ["government"]`
those in a group. `${special}` is who they are. The skip rules for airliners need
`special = false`, as they have `military = false`, or a Delta jet in a special livery is
skipped for being Delta.

**Famous people and X.** In December 2022, X banned sharing people's live location and
suspended @ElonJet and other accounts that tracked jets. Posting one there could cost you the
account, so keep them off it, in the `[x]` section:

```toml
never_tagged = ["#Famous"]
```

This wins over `only_tagged`: without it, the same jet could go out as a `#BizJet`.

### The map: `[render]`

| Setting | Starter value | Meaning |
|---|---|---|
| `style` | `"classic"` | The 2018 look. `"tar1090"` is AboveTustin's own, and needs tar1090 |
| `zoom` | `11` | One more is twice as close. The map zooms out by itself for an aircraft that would not fit |
| `width_px`, `height_px` | `816`, `720` | Image size |
| `ring_distances` | `["1 km", "5 km", "10 km"]` | Range rings. Miles work too: `"5 mi"` |
| `center` | `"grid"` | `"track"` fits the whole trail; `"aircraft"` centres on the aircraft |
| `show_receiver` | `false` | See below |
| `tile_url`, `attribution` | OpenStreetMap | Use another map |
| `marker` | Not in the file: `true` | The yellow disc under the posted aircraft. `false` leaves it out |
| `trail_wait`, `trail_length` | Not in the file: `"0 s"`, `"5 km"` | See below |

**Your location.** With `show_receiver = false` the dot, the rings and the card's
"Distance from Site" use a nearby grid point, not your antenna. Set it to `true` for
your exact position, as in the 2018 posts. Either way, the "mi away" in the post text
is measured from your real position, so many posts together do hint at where you are.

**Waiting for a longer trail.** Most aircraft have a long trail by the time they are
posted, as the map keeps everything the receivers heard of them, from long before they
came near. One that has just taken off nearby has hardly any, and its trail hides under
its own icon. With `trail_wait = "60 s"`, the bot waits up to a minute before drawing
an aircraft whose trail is shorter than `trail_length`, while it flies on. It decides
and logs the sighting as usual, and only the picture and the post come later. An aircraft
that goes quiet is drawn at once with what there is, and so is any still waiting when the
bot stops. The map and the card then show where the aircraft was when it was drawn, a
little farther on, while the post's text keeps its closest approach.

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

`hashtags` go on every post. Rules add more of them, or change the text:
[Choosing what to post](#choosing-what-to-post-the-rules) explains how.

### Links to tracking and photo sites: `links`

Posts can end with a line of links that open the aircraft on flight-tracking sites, or
photos of it:

> DAL869 LGA-DFW: 0.8mi away @ 4275ft ... #ADSB #dump1090<br>
> adsb.fi · adsb.lol · airplanes.live · FlightAware · Flightradar24 · jp.net · a.net

The starter settings have no `links` line, so posts have no links. To add them, put a
`links` line under `[post]`, with the sites you want **in square brackets**, each in
quotes and separated by commas:

```toml
[post]
links = ["adsb.fi", "flightradar24"]
```

| Site | Opens |
|---|---|
| `"adsb.fi"` | The aircraft on adsb.fi's map, with its whole trail for the day. Free, no account |
| `"adsb.lol"` | The same on adsb.lol |
| `"airplanes.live"` | The same on airplanes.live |
| `"flightaware"` | The flight on FlightAware, by its callsign |
| `"flightradar24"` | The flight on Flightradar24, by its callsign |
| `"jetphotos"` | Photos of this aircraft on JetPhotos, the newest first. Shown as `jp.net` |
| `"airliners.net"` | The same on Airliners.net. Shown as `a.net` |

- **Any mix of them works**: one, a few or all seven, each listed once.
- **The order is up to you.** It is just the order they appear in on the post.
- Aircraft that sent no callsign get no FlightAware or Flightradar24 link, and aircraft
  with a temporary ID such as `~D10072` get no links at all.
- The photo links need a registration, which the aircraft database usually knows. Some
  aircraft have no photos there yet, and then the page is empty.
- On Bluesky, tapping a link first shows where it goes and asks. The app does that for
  any link whose text isn't the site's full address. For `jp.net` and `a.net`, as for
  `adsb.fi`, it says "Potentially misleading link". They are safe.
- X and Threads write the addresses out, after the names JetPhotos and Airliners.
- The links say nothing about where your receiver is.
- On Bluesky, room is kept for the links first, so on a long post some hashtags may be
  left off to fit the 300 characters.
- **X doesn't get the links unless you also put `links = true` under `[x]`.** Leaving
  them off saves money: X charges $0.20 for a post with a link, against $0.015
  without one. This is a different setting, which only switches links on or off for X.
  The `[post]` one says which sites.

Common mistakes:

| Written | Why it fails |
|---|---|
| `links = true` under `[post]` | `[post] links` needs a list of sites. `true` goes only under `[x]` |
| `links = "adsb.fi", "adsb.lol"` | A list needs square brackets. The bot reports this as "not valid TOML" |
| `links = ["adsb"]` | Not a site name. The error lists the right ones |

## Every setting

This is the complete list of what `config/config.toml` takes, section by section. The
**Default** column is what the bot uses when you leave a setting out. "Required" means
the bot will not start without it. [`config.example.toml`](config.example.toml) has
the same settings as a commented file you can copy from.

An unknown key in a rule or a webhook stops the bot with an error naming it, so a typo
cannot pass silently. Run `docker compose run --rm bot check` after every change. It
reads the whole file and says what is wrong, before the running bot ever sees it.

### How values are written

| Kind | Written as | Examples |
|---|---|---|
| Distance | A string with a unit | `"1.2 mi"`, `"1 nmi"`, `"2 km"`, `"500 m"`, `"10000 ft"` |
| Speed | A string with a unit | `"300 mph"`, `"250 kt"` |
| Vertical rate | A string with a unit | `"-1000 ft/min"` (descending), `"500 ft/min"` |
| Time span | A string with a unit | `"30 s"`, `"2 min"`, `"1 h"`, `"30 d"` |
| Angle | A plain number, in degrees | `50`, `157.5` |
| Count | A whole number | `4`, `1979` |
| Switch | `true` or `false`, no quotes | `true` |
| Time window | A string, 24-hour clock | `"23:00-07:00"` (may cross midnight) |

**Miles:** `mi` is the statute mile (1,609 m), the one in the post text. Nautical miles
are `nmi` (1,852 m). `NM` is not understood and stops the bot with an error.

`DATA` below means the bot's data folder: `/data/abovetustin` in Docker, which is the
`data` volume, otherwise `~/.local/share/abovetustin`.

### `[receiver]` (required)

| Setting | Default | What it does |
|---|---|---|
| `latitude_deg` | Required | Where the antenna is, in decimal degrees. North is positive |
| `longitude_deg` | Required | West is negative: New York is about `-73.9` |

Every distance, elevation and "mi away" is measured from here. Keep this file out of
any repository.

### `[source]`

| Setting | Default | What it does |
|---|---|---|
| `url` | `"http://localhost/tar1090/data/aircraft.json"` | One receiver's `aircraft.json` |
| `urls` | | Several receivers, read as one. Use `url` or `urls`, not both. Each may be listed only once |
| `poll_interval` | `"1 s"` | How often the receivers are read |
| `timeout` | `"10 s"` | How long to wait for a receiver before counting it as down |

With several receivers, each aircraft is taken from whichever has its freshest position.
A receiver that stops answering, or keeps sending the same old data, is left out until it
recovers.

### `[tracker]` (required): when a sighting happens

An aircraft is **in the zone** when it is closer than `distance_alarm`, or higher above
the horizon than `elevation_alarm_deg`. While it is in the zone, the bot remembers its
closest moment. Once it has been out of the zone for `wait_updates` readings in a row, that
moment becomes a **sighting**, which the rules then post or skip.

| Setting | Default | What it does |
|---|---|---|
| `distance_alarm` | Required | The zone's radius |
| `elevation_alarm_deg` | Required | Or anything higher above the horizon than this, however far |
| `military_distance_alarm` | Same as `distance_alarm` | A larger radius for military aircraft in the air. Parked ones are ignored. Needs `[aircraft_db]`, or a receiver that knows which aircraft are military |
| `special_distance_alarm` | Same as `distance_alarm` | A larger radius for the aircraft on the `[specials]` lists, in the air |
| `wait_updates` | `4` | Readings out of the zone before the sighting is complete. With `poll_interval = "1 s"`, that is 4 seconds |
| `max_position_age` | `"30 s"` | A position older than this counts as gone, so an aircraft that fades out inside the zone is still posted |

The elevation counts as well as the distance: with `50`, an airliner at 35,000 ft is in
the zone when it is within about 5.6 miles and nearly overhead. To post only by distance,
set `elevation_alarm_deg = 90`.

Garbled messages sometimes carry a height no aircraft could be at. The bot ignores any
height above 51,000 ft, and any sudden jump unless the next positions confirm it, and uses
the last good height instead. When there is none, the post shows `?` for the height.

### `[aircraft_db]`: what each aircraft is

The section being there turns it on. It downloads the
[tar1090 aircraft database](https://github.com/wiedehopf/tar1090-db), which supplies
registration, type, long name, owner, year and the military and interesting flags. These
are what a receiver such as PiAware does not send. Anything the receiver does send is kept.

| Setting | Default | What it does |
|---|---|---|
| `enabled` | `true` | `false` keeps the section but turns it off |
| `url` | The tar1090-db `aircraft.csv.gz` on GitHub | Where to download it |
| `path` | `DATA/aircraft.sqlite` | Where the copy is kept |
| `refresh` | `"30 d"` | A copy older than this is replaced when the bot starts |
| `timeout` | `"2 min"` | Longest the download may take |

### `[specials]`: special aircraft

The section being there turns it on. See [Special aircraft](#special-aircraft-specials).

| Setting | Default | What it does |
|---|---|---|
| `enabled` | `true` | `false` keeps the section but turns it off |
| `groups` | `["government", "foreign_military", "famous", "brands", "liveries", "unusual"]` | Which groups count |
| `exclude` | None | Registrations or addresses that never count |
| `refresh` | `"1 d"` | Copies older than this are replaced when the bot starts |
| `url` | plane-alert-db's CSV on GitHub | Where to download the main list |
| `liveries_url` | `docs/liveries.csv` of this repository | Where to download the liveries |
| `path` | `DATA/specials.csv` | Where the main list is kept |
| `liveries_path` | `DATA/liveries.csv` | Where the liveries are kept |
| `timeout` | `"60 s"` | Longest each download may take |

Each `[[specials.aircraft]]` block adds one aircraft:

| Key | Default | What it does |
|---|---|---|
| `registration`, `icao` | One is required | Which aircraft: `"N12345"`, or its address in six hex digits |
| `name` | Required | What `${special}` says |
| `group` | `"favorites"` | One of the groups above, or a new one |

### `[web]`: the status page

The section being there turns it on. The page has no login, so keep it on your own
network.

| Setting | Default | What it does |
|---|---|---|
| `enabled` | `true` | `false` keeps the section but turns it off |
| `host` | `"0.0.0.0"` | The address it listens on: `"0.0.0.0"` is every network, `"127.0.0.1"` only this computer |
| `port` | `8095` | The port inside the container. In Docker, change the outside one with `WEB_PORT` in `.env` |

### `[log]`

| Setting | Default | What it does |
|---|---|---|
| `path` | `DATA/sightings.jsonl` | Every sighting, posted or skipped, one JSON line each, with where it was posted |

The `seen` counts, `repeat_after` and the web page all read this file, so deleting it
starts them over.

### `[render]`: the map image

| Setting | Default | Style | What it does |
|---|---|---|---|
| `enabled` | `true` | Both | `false` posts text only |
| `style` | `"tar1090"` | | `"classic"` draws the 2018 dump1090 look itself. `"tar1090"` screenshots a tar1090 page |
| `zoom` | `11` | Both | Map zoom. One more is twice as close. In the classic style, with `center` on `"grid"` or `"receiver"`, a sighting that would fall outside the image or under the details card is drawn zoomed out just enough to show it. The next one is back at `zoom` |
| `width_px` | `1280` | Both | Image width |
| `height_px` | `720` | Both | Image height |
| `image_format` | `"jpeg"` | Both | `"jpeg"` or `"png"`. Bluesky refuses images over 1,000,000 bytes, which a PNG often is |
| `jpeg_quality` | `85` | Both | 1 to 100 |
| `center` | `"grid"` | Both | `"grid"`: your position moved to the nearest point of a grid, so the posts don't all point at your home. `"receiver"`: your exact position. `"aircraft"`: the aircraft at its closest. `"track"`: the whole trail, zoomed in no further than `zoom` |
| `grid_deg` | `0.1` | Both | The grid's spacing in degrees. `0.1` is about 11 km north to south |
| `show_receiver` | `false` | Both | `true` draws your exact position. With `false`, tar1090 draws no dot or rings, and the classic style puts them on the grid point |
| `ring_distances` | `["1 mi", "2 mi", "5 mi"]` | Both | The range rings |
| `image_dir` | `DATA/images` | Both | Where the images are kept. The web page shows them from here |
| `tile_url` | OpenStreetMap | Classic | Map tiles, as `{z}/{x}/{y}` |
| `attribution` | `"© OpenStreetMap contributors"` | Classic | Credit printed on the map. Change it with `tile_url` |
| `cache_dir` | `DATA/map-cache` | Classic | Downloaded tiles, kept for a month |
| `aircraft_db_url` | None | Classic | SkyAware's database, such as `"http://YOUR-PI/skyaware/db/"`, for registrations and types on the card |
| `marker` | `true` | Classic | A yellow disc under the posted aircraft, so it stands out among the rest |
| `trail_wait` | `"0 s"` | Classic | Wait up to this long to draw an aircraft with a trail shorter than `trail_length`, while it flies on. `"0 s"` draws at once. See [Waiting for a longer trail](#the-map-render) |
| `trail_length` | `"5 km"` | Classic | A trail this long needs no wait |
| `url` | `"http://localhost/tar1090/"` | tar1090 | The tar1090 page to screenshot |
| `info_panel` | `false` | tar1090 | Keep tar1090's panel with registration, route and photo |
| `photo_source` | `"planespotting"` | tar1090 | The panel's photo: `"planespotting"` (mostly Europe, no setup), `"planespotters"` (worldwide, needs `operator_contact`) or `"none"` |
| `photo_wait` | `"8 s"` | tar1090 | How long to wait for the panel's photo |
| `operator_contact` | None | tar1090 | Your URL or email, which planespotters.net requires. Needed for `photo_source = "planespotters"` and for `[post] photo` |
| `labels_selected_only` | `false` | tar1090 | With labels on, label only the sighted aircraft |
| `browser_channel` | `"chrome"` | tar1090 | `""` for the Chromium that Docker has, `"chrome"` or `"msedge"` for an installed one |
| `reload_after` | `"1 h"` | tar1090 | Reopen the page this often while idle, to keep its memory down |

**`[render.tar1090]`** passes anything to tar1090's URL as written: `enableLabels = true`,
`extendedLabels = 2`, `baseMap = "esri"`, `overlays = "noaa_radar"`, `mapDim = 0.45`.

**`[render.toggles]`** sets switches from tar1090's settings menu, `true` or `false`:
`darkMode`, `MapDim`, `ColoredTrails`, `monochromeMarkers` and so on.

### `[routes]`: where each flight is going

Fills `${route}`, `${origin}`, `${dest}` and the route conditions of rules.

| Setting | Default | What it does |
|---|---|---|
| `enabled` | `true` | `false` looks up nothing |
| `order` | Every configured source, free ones first | Which sources to ask, in order, until one knows: `"adsb.im"`, `"standing-data"`, `"flightaware"`. `[]` asks none |
| `routeset_url` | `"http://adsb.im/api/0/routeset"` | adsb.im, the route source tar1090 uses |
| `contact` | This project's GitHub page | Sent to adsb.im with each lookup. Their terms ask for a way to reach you, so put your own URL or email |
| `url` | adsb.lol's copy of the standing data | Virtual Radar Server's schedule table, with `{prefix}` and `{callsign}` |
| `timeout` | `"10 s"` | For each lookup |
| `cache` | `"6 h"` | How long an answer is remembered |
| `max_off_route` | `"150 km"` | Flight numbers get reused. A route counts only if the aircraft is this close to it, or within 15 % of a long leg |
| `max_past_end` | `"100 km"` | ...and no farther than this before its start or past its end |
| `low_altitude` | `"10000 ft"` | ...and below this height, within `terminal_radius` of one of its airports |
| `terminal_radius` | `"100 km"` | See `low_altitude` |

### `[aeroapi]`: FlightAware, paid

A paid route source for what the free ones miss. It is asked last, and when no skip rule
looks at the route, only for sightings that will be posted.

| Setting | Default | What it does |
|---|---|---|
| `api_key` | Required in this section | From [FlightAware's AeroAPI portal](https://www.flightaware.com/aeroapi/portal/) |
| `enabled` | `true` | `false` keeps the key but turns it off |
| `daily_limit` | `100` | Most lookups a day, to cap the bill |
| `cache` | `"6 h"` | How long an answer is remembered |
| `timeout` | `"10 s"` | For each lookup |
| `url` | FlightAware's AeroAPI address | Only for testing |

### `[airlines]`: airline names

Turns `UAL` into United Airlines for `${airline}` and `${operator}`.

| Setting | Default | What it does |
|---|---|---|
| `enabled` | `true` | `false` leaves `${airline}` empty |
| `url` | Virtual Radar Server's `airlines.csv` on GitHub | Where to download the list |
| `path` | `DATA/airlines.csv` | Where the copy is kept |
| `refresh` | `"30 d"` | A copy older than this is downloaded again |
| `timeout` | `"30 s"` | Longest the download may take |

### `[post]`: the text, shared by every account

| Setting | Default | What it does |
|---|---|---|
| `template` | `"#${flight} : ${dist_mi} mi away @ ${alt_ft} ft and ${el}° frm hrzn, heading ${heading} @ ${speed_mph}mi/h ${time}."` | The post, with `${...}` filled in. The [variables](#template-variables) are listed below |
| `hashtags` | None | Added to every post after any rule tags, as long as they fit |
| `links` | Not in the file: no links | A list of sites to link under the text, in brackets, in the order you want them: any of `"adsb.fi"`, `"adsb.lol"`, `"airplanes.live"`, `"flightaware"`, `"flightradar24"`, and for photos `"jetphotos"`, `"airliners.net"`. See [Links to tracking and photo sites](#links-to-tracking-and-photo-sites-links) |
| `photo` | `"none"` | A planespotters.net photo of the aircraft as a second image: `"after"` the map or `"before"` it. Needs `[render] operator_contact` |
| `repeat_after` | `"0 s"` (no limit) | Post each aircraft at most once in this time. It counts from the last post and survives restarts |
| `timezone` | The computer's | Clock for `${time}`, `${date}` and the `hours` and `weekdays` conditions, as an IANA name like `"America/New_York"` |

### `[[post.rules]]`: tags, templates and skips

New to these? Start with [Choosing what to post](#choosing-what-to-post-the-rules), which
explains them with examples. This is the full list.

Each `[[post.rules]]` block is one rule. A rule applies when **all** of its conditions
hold, and a rule with no conditions always applies. Each rule then does one of these:

| Action | What it does |
|---|---|
| `skip = true` | Don't post the sighting anywhere. It is still logged and shown under **Skipped**. The first matching skip rule is the reason the log gives: `post.rules[0]` is the first block |
| `tag = "#Name"` | Add the hashtag. Every matching rule adds its own, in order, as long as they fit |
| `template = "..."` | Use this text in place of `[post] template`. The first matching rule with a template wins |
| `append = "..."` | Add this sentence after the text. Every matching rule adds its own |

A rule may combine `tag`, `template` and `append`, but a skip rule takes none of them.
The order matters only for `template`, so put special cases before general ones.

**Conditions.** Ranges include both ends. Leave out a setting to not check it.

| Condition | Matches when |
|---|---|
| `altitude_min`, `altitude_max` | The altitude at the closest moment is within the range |
| `distance_min`, `distance_max` | The closest distance is within the range |
| `speed_min`, `speed_max` | The ground speed is within the range |
| `vertical_rate_min`, `vertical_rate_max` | Climbing (positive) or descending (negative) within the range |
| `elevation_min_deg`, `elevation_max_deg` | Its height above the horizon, in degrees, is within the range |
| `heading_min_deg`, `heading_max_deg` | Its heading is within the range. May wrap through north: `315` to `45` |
| `hours` | The local time is within the window, such as `"23:00-07:00"` |
| `weekdays` | The day is one of these: `["sat", "sun"]` |
| `airline` | The callsign starts with one of these three letters: `["UAL", "EDV"]` |
| `icao` | The aircraft is one of these addresses, six hex digits: `["ADFDF8"]` |
| `type` | Its ICAO type is one of these: `["B748", "C172"]` |
| `category` | It broadcasts one of these categories, as codes or words: `light`, `small`, `large`, `heavy`, `high-performance`, `helicopter`, `glider`, `balloon`, `parachutist`, `ultralight`, `drone`, `spacecraft` |
| `desc_contains` | Its long type name contains one of these, any case: `["Gulfstream"]` |
| `operator_contains` | Its airline or owner contains one of these, any case: `["air medical"]` |
| `year_min`, `year_max` | The year it was built is within the range |
| `seen_min`, `seen_max` | How many times it has been posted, this time included |
| `military` | `true`: listed as military, or a US military address. `false`: not |
| `interesting` | The database marks it interesting: government, test or celebrity |
| `special` | It is on one of the [special aircraft](#special-aircraft-specials) lists |
| `special_group` | It is in one of these groups: `["government", "liveries"]` |
| `anonymous` | It has a temporary ID such as `~D10072`, with no real address |
| `on_ground` | It is on the ground |
| `callsign_known` | It sent a callsign |
| `desc_known`, `year_known` | The database has its long name, or its year |
| `route_known` | A route was found |
| `destination_known` | The destination is known (`false` for `"TEB-?"`) |
| `route_source` | The route came from one of these sources: `["flightaware"]` |
| `origin`, `destination` | The flight left from, or is going to, one of these airports, ICAO or IATA: `["LGA", "KTEB"]` |

The switches (`military` to `destination_known`) take `true` or `false`, and `false` is
a condition too: `military = false` matches only aircraft that are not military.

### Account sections: `[bluesky]`, `[threads]`, `[x]`

Without any of them, the bot only logs and draws. Each one takes these, which replace the
shared `[post]` setting for that account alone:

| Setting | Default | What it does |
|---|---|---|
| `template` | `[post] template` | This account's own text |
| `hashtags` | `[post] hashtags` | This account's own hashtags |
| `[[bluesky.rules]]` and so on | `[[post.rules]]` | This account's own tag and template rules, replacing all the shared ones. Skip rules may only be in `[[post.rules]]`, so a sighting is posted everywhere or nowhere |
| `only_tagged` | Everything | Post only sightings that matched a rule with one of these tags. Each must be a `tag` of a rule |
| `never_tagged` | None | Never post a sighting that matched a rule with one of these tags, even if it has one of `only_tagged` |

**`[bluesky]`**

| Setting | Default | What it does |
|---|---|---|
| `handle` | Required | The account, such as `"yourbot.bsky.social"` or your own domain |
| `app_password` | Required | An app password from Bluesky's settings. Never the account password |
| `service` | `"https://bsky.social"` | The server the account lives on |
| `manifest` | `false` | Also write a public record of each post, linking its copies on Threads and X |
| `manifest_collection` | `"io.github.kevinabrandon.abovetustin.sighting"` | Where those records go |

**`[threads]`**

| Setting | Default | What it does |
|---|---|---|
| `access_token` | Required | A long-lived token from a Meta developer app with the Threads use case |
| `images` | `"bluesky"` | Threads only takes images by web address, so it reuses the Bluesky post's copies. `"none"` posts text only. `"bluesky"` needs `[bluesky]` |
| `topic_tag` | `true` | Threads has one topic tag per post: `true` for the first rule tag, `"planespotting"` for the same one every time, `false` for none |
| `token_path` | `DATA/threads_token.json` | Where the bot keeps the token it renews every 60 days |
| `timeout` | `"30 s"` | For each request |

**`[x]`**

| Setting | Default | What it does |
|---|---|---|
| `client_id` | Required | The app's OAuth 2.0 Client ID |
| `client_secret` | None | Its Client Secret |
| `access_token`, `refresh_token` | None | The first pair, from `x-login`. The bot renews them itself |
| `alt_text` | `true` | Image descriptions, $0.005 each |
| `links` | `false` | `true` or `false`, unlike `[post] links`. `true` sends X the sites listed in `[post] links`, and the photo credit. A post with a link costs $0.20, not $0.015 |
| `token_path` | `DATA/x_token.json` | Where the bot keeps the current pair. A new pair in the config replaces it |
| `timeout` | `"30 s"` | For each request |

### `[[post.webhooks]]`: send sightings elsewhere

Calls a web address for each posted sighting, for a display or a home automation hub.

| Setting | Default | What it does |
|---|---|---|
| `url` | Required | The address. It may use `${text}` and any [variable](#template-variables), URL-encoded |
| `name` | `"webhook 1"` and so on | Its name in the log |
| `template` | `[post] template` | The text for `${text}`. The request has no body |
| `method` | `"POST"` | `"POST"` or `"GET"` |
| `only_tagged` | Everything | Only sightings that matched rules with these tags |
| `hours` | Always | Only within this window: `"08:00-22:00"` |
| `timeout` | `"30 s"` | For each request |
| `[[post.webhooks.rules]]` | None | Rules with the same conditions and a `template` each. The first that holds supplies the text |

### Template variables

For `template`, `append` and webhook addresses, written `${name}`. Anything unknown shows
as `?`.

| Variable | Gives |
|---|---|
| `${flight}` | Callsign, else registration, else the address |
| `${icao}` | The 24-bit address: `A1B2C3` |
| `${registration}` | `N654FX` |
| `${type}` | ICAO type: `GLF6` |
| `${desc}` | Long type name: `Gulfstream G650`. The type when unknown |
| `${desc_raw}` | As the database spells it: `GULFSTREAM G650` |
| `${owner}` | Registered owner: `Southwest Airlines` |
| `${owner_raw}` | As the database spells it |
| `${airline}` | The airline flying the callsign |
| `${operator}` | The airline, else the owner |
| `${special}` | Who or what makes it [special](#special-aircraft-specials): `Cirque du Soleil` |
| `${year}` | Year built |
| `${category}` | What it says it is: `light`, `large`, `heavy`, `helicopter` |
| `${dist_mi}`, `${dist_km}`, `${dist_nm}` | Closest distance in statute miles, kilometres, nautical miles |
| `${alt_ft}`, `${alt_m}` | Altitude at the closest moment |
| `${alt_ft_comma}`, `${alt_m_comma}` | The same with a thousands separator: `37,250` |
| `${el}` | Degrees above the horizon |
| `${az}` | Bearing from you, in degrees |
| `${heading}` | Compass point: `NE` |
| `${track}` | Heading in degrees |
| `${speed_mph}`, `${speed_kmph}`, `${speed_kts}` | Ground speed |
| `${vert_rate_ftpm}`, `${vert_rate_mpm}` | Climb or descent per minute |
| `${squawk}` | Transponder code |
| `${rssi}` | Signal strength, dB |
| `${time}`, `${date}` | When, in `[post] timezone`: `20:19:04`, `2026-12-14` |
| `${route}` | The leg: `LAX-SFO`, or `TEB-?` with only the origin known |
| `${route_full}` | Every stop: `SFO-IAH-DEN-LGA` |
| `${origin}`, `${dest}` | Airport codes, IATA where there is one |
| `${origin_icao}`, `${dest_icao}` | ICAO codes |
| `${origin_city}`, `${dest_city}` | The cities they serve |
| `${route_source}` | Which source knew the route |
| `${seen}` | Times posted, this one included |
| `${seen_before}` | Times posted before, 0 the first time |
| `${seen_ordinal}` | `1st`, `2nd`, `3rd` |
| `${id}` | The sighting's id: `20261214T011904Z_a89c29` |

### `.env`

Docker settings, one per line, in `.env` next to `docker-compose.yml`. After a change,
run `docker compose up -d`. A restart does not read it.

| Line | Default | What it does |
|---|---|---|
| `BOT_FLAGS=` | `--dry-run` | Empty posts for real. Without the line, the bot posts nowhere |
| `WEB_PORT=8100` | `8095` | The status page's port on the host |
| `TZ=America/Chicago` | `America/New_York` | Time zone of the log lines. Post times use `[post] timezone` |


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
fill out a few minutes after a restart. An aircraft that has just taken off has little
trail too; `trail_wait` under `[render]` gives it time.

**A landing aircraft shows a negative altitude**: ADS-B altitude is not corrected for
the day's air pressure, so it can be a few hundred feet off.

**`X token refresh failed`**: [approve the bot again](#3-approve-it-as-the-posting-account) and put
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
