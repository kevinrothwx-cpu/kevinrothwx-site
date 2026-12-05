# MySportsWeather — things to do ASAP

Last updated: 2026-12-03

## MASTER LIST (2026-12-03), in order. Everything below this list is history/reference.

### A. Now (this week; peak NFL weather season)
1. [ ] **Kevin: push** `app.py`, `templates/nfl/slate.html`, `social.py`, `OUTREACH-LOG.md`, `TODO-ASAP.md`.
2. [ ] **Kevin: Render → Settings → Start Command**, send it to Claude. Pages refresh up to
       30 min late because the warmer runs in a different process than the one serving pages.
       Likely a one-line fix (should be `gunicorn -w 1 --threads 4 app:app`, no `--preload`).
3. [ ] **Kevin: Cloudflare → AI bots setting.** Make sure "Block AI bots / AI crawlers" is OFF
       (robots.txt already welcomes GPTBot, ClaudeBot, PerplexityBot, Google-Extended).
4. [ ] **Outreach (Kevin):** Heavy link ask; VSIN thank-you; playoff-season pitches from the list
       (FanSided playoffs, On3 CFP in December, Yahoo/Cwik winter roundup).
5. [ ] **/nfl-weather Q&A section:** Kevin rewrites the drafts (Desktop/articles/nfl-weather-faq-draft.md),
       Claude builds it with question headings + FAQ markup. Targets the long questions /nfl-weather
       already shows up for (0 clicks now).
6. [ ] **Widget, "find it yourself":** public "Free NFL weather widget" page + small footer link
       (needs Kevin's OK). Picker at /embed already works for anyone, no approval.
7. [ ] **Kevin: check /admin/embed** for any site using the widget; ask Jared if Covers set it up.
8. [ ] **Covers:** send Claude the published article URL(s) to check the link to /nfl survived and is "follow".
9. [ ] **Juice Reel call:** lead with a weather-data license instead of posts; walk-away = pause.

### B. Next (December–January)
10. [ ] About page Person/Organization schema with sameAs (X, LinkedIn, Google Search profile, The Athletic, Covers, RotoGrinders); ask RotoGrinders to update Kevin's bio link.
11. [ ] One-sentence description used everywhere (X bio, Google profile, LinkedIn, About): "Sports meteorologist Kevin Roth's stadium-specific forecasts for every NFL, college football, MLB, PGA and NASCAR game."
12. [ ] Bing Webmaster: AI Performance report (what Copilot cites) + the old "guidelines" warning screenshot.
13. [ ] GA: AI-referral channel (chatgpt.com, perplexity.ai, copilot, gemini) + star `outbound_click` as a key event.
14. [ ] Search Console examples: 404 (97) and Crawled/Discovered-not-indexed (72/76). Only a problem if hubs or guides appear.
15. [ ] Monthly: ask ChatGPT/Claude/Perplexity/Gemini "best NFL weather forecast site"; note who's named and which pages they cite.
16. [ ] Reddit: be genuinely useful in weekly weather threads (r/fantasyfootball, r/sportsbook); no link dumping.
17. [ ] Optional: a short weekly written article by Kevin (Top stories shot), only if worth ~30 min/week.
18. [ ] Social cards: Square + Story sizes; roof-closed look for retractable roofs.

### C. Offseason (February–April)
19. [ ] **MLB push** (Kevin will win MLB): titles/H1 for "mlb weather today" (10K impr) and "mlb weather" (16K), game pages, ready before Opening Day.
20. [ ] Covers MLB pieces (humidity, temperature) + bigger MSW guide pages with OVERcast data (not copies of Covers text).
21. [ ] Money: PrizePicks / Crypto.com / Betr affiliate applications, Kalshi pitch, ProphetX terms (CPA/rev share/no negative carryover), data licensing, MLB OVERcast pricing.
22. [ ] Big Board public-launch decision; NFL future radar.
23. [ ] Optional: YouTube weekly weather video (YouTube results show in "nfl weather").
24. [ ] Site: OVERcast page CFB section, NFL stadium bearing audit, feels-like temps, MLS nav badge, Cross-network traffic investigation.

### Decided / not doing
- /nfl title stays (Kevin 12/3). No weekly copy-cat pages. No automated articles.
- Stadium pages stay (topical coverage, long-tail, link targets); just not optimizing them now.
- Social downpour cards say "Scattered downpours" (12/3).

**SEO is the #1 priority.** Google takes roughly 4-8 weeks to reflect changes,
and the most valuable weather traffic of the year is December and January
(snow games, cold playoffs, wind). Anything live by **mid-October** ranks in
time for that. Anything done in December ranks for the offseason.

The order: fix what Google can't see → tune what it already shows → build links.

---

## 0. Push right away

- [x] **Calm-wind fix (7 files, built and tested 2026-09-28, not yet pushed).**
      Fills hours NWS rounds to "0 mph" with the real light wind, e.g. Rutgers
      "0 mph N" → "1 mph NNE". Files: `wind_gusts.py`, `mlb/nws.py`,
      `mlb/slate.py`, `cfb/nws_client.py`, `cfb/slate.py`, `nfl/slate.py`,
      `nascar/slate.py`.

- [x] **Opening-line fix (4 files, built and tested 2026-09-30).** Openers
      were replaced ~24h before kickoff, so on game day OVERcast's "opener"
      was within a point of the current line. Push before Saturday morning
      to save Week 4 (tonight also saves Thursday's). Files:
      `nfl/odds_storage.py`, `cfb/odds_storage.py`, `nfl/slate.py`, `cfb/slate.py`.
      After it's live, OVERcast can go back to showing openers.

- [x] **Partner weather API (built and tested 2026-09-30, for ETR).** New,
      separate feed at `/api/partner/v1/nfl/slate` and `/cfb/slate`: weather
      only (no odds, no write-ups), own keys, reads the cache only. Files:
      `partner_api.py` (new), `app.py` (11-line guarded registration),
      `docs/PARTNER_API_v1.md` (send this to ETR). To turn on: Render →
      Environment → add `MSW_PARTNER_KEYS` = `etr:<40+ random letters/numbers>`.
      Send ETR that secret (the part after `etr:`) plus the doc.
      International games included (WeatherAPI data, no gusts).

- [x] **PGA fix (built 2026-10-01).** ESPN took over Bank of Utah with no course →
      forecast vanished, and the event_id change deleted Kevin's note. Fix fills the
      course from the fallback schedule and keeps a stable event_id. File:
      `golf/schedule.py`. **Push first, then re-add the note.**

- [ ] **The Big Board (game-weather map) PREVIEW, built 2026-10-07.** Hidden at
      `/lab/big-board` (noindex, unlinked, not in sitemap). Files: `big_board.py`,
      `templates/lab/big_board.html`, `app.py` (2 routes). Before public launch: pick
      final path/name, drop noindex, add nav + sitemap, revisit basemap tile terms
      (CARTO free tier) for public traffic, add NWS forecast-grid layers.

- [ ] **Future radar popup, MLB slate (built 2026-10-07).** Button appears only for
      open-air parks within HRRR range (agreement check built but OFF per Kevin 10/7,
      `AGREEMENT_CHECK` in `future_radar.py`). Files: `future_radar.py`, `templates/mlb/_future_radar.html`,
      `templates/mlb/slate.html`, `app.py` (`/mlb/radar-check/...`). Popup now shared
      (`templates/_future_radar.html`); also on NCAAF game pages (2026-10-09,
      `/ncaaf/radar-check/...`). Next: NFL.

- [ ] **About page "who Kevin is" structured data (Kevin OK'd for the list 10/12).** Person +
      Organization schema on /about: Kevin Roth = founder of MySportsWeather, sameAs X,
      LinkedIn, The Athletic quote, Covers author page, RotoGrinders author page. Goal:
      Google treats MSW as Kevin's home, not Covers/RotoGrinders. Also: ask RotoGrinders to
      update Kevin's old author bio to link MSW.
- [ ] **Covers deal (10/12):** $75/article, 5 evergreen pieces (football wind, precip, temp;
      MLB humidity, temp). Publish the full version on MSW FIRST (new guide pages under
      /nfl-weather/ and /mlb-weather/), Covers gets a fresh shorter write-up with in-body
      links to the matching MSW guide + /nfl. Bio links to MSW. Ask if links are followed.
      Partner API key for Covers (articles only).

## 1. SEO — Claude builds (approved 2026-09-24, not yet built)

About a day of work, low risk.

- [x] (2026-10-02, NFL/CFB/MLB game pages) Drop "| Kevin Roth" from game page titles; lead with how people search
      ("Ravens vs Cowboys Weather: Rio Forecast, Sep 27").
- [x] (2026-10-02, all 5 game templates) Remove the misleading "free, in stock" `Offer` from game-page schema
      (keep the `SportsEvent`).
- [~] DEFERRED (Kevin 10/2: a big generic or stale/wrong-sport card adds risk; revisit with per-page images). Add `max-image-preview:large` so Google Discover can show large images.
- [~] DROPPED (Kevin 10/2: makes the product worse; game pages get found via sitemap anyway). Add a small **"Link to this game"** at the bottom of each NFL game block.
      Gives Google a path to all 16 orphaned game pages without changing how
      the page scrolls. (Kevin: no card clicks to game pages — intentional.)
- [x] (2026-10-02) Redirect finished game pages to their sport page (past dates only; today/future still 404). `_finished_game_response` in app.py.
- [x] (2026-10-02) Hidden from Google (noindex header + off sitemap/IndexNow), zero impressions in 3 months: /ncaaf/stadium/*, /mls/stadium/*, /ipl + /ipl/*, /horse. Rules in `_hidden_from_google` in app.py. Kevin kept everything else, incl. the 62 NFL team/stadium pages (also zero) for now.
- [~] was: Redirect finished game pages to `/nfl` instead of letting them 404.
      (Not "archived" pages — avoids piling up ~1,000 dead pages a season.)

## 2. SEO — Kevin: data that decides what's next

**Indexing report (Kevin, 2026-09-30):** 404s 52 (finished game pages, fixed by the
redirect above), Discovered-not-indexed 437 (≈ all ~390 evergreen pages + game
pages), Crawled-not-indexed 47, redirect 2, canonical 1. Plan: hide (noindex +
drop from sitemap) every evergreen page with zero impressions in 3 months; keep
any with impressions. Needs: Performance → Pages tab (3 mo, by impressions) and
the example URLs under "Discovered – currently not indexed." Section 1 builds
are low risk and ready to go on Kevin's word.



- [ ] **Search Console → Performance → Queries**, last 3 months, sorted by
      Impressions, with **Average position** turned on. Screenshot.
      → Shows which searches we're sitting at positions ~5-15 on.
- [ ] **Search Console → Indexing → Pages → "Why pages aren't indexed."** Screenshot.
      → "Discovered, not indexed" = linking problem. "Crawled, not indexed" = quality problem.
- [ ] **Request Indexing** for `/nfl`, `/ncaaf`, `/mlb` (URL Inspection bar →
      paste URL → Request Indexing). Daily limit ~10, so only the hubs.

## 3. SEO — after the screenshots

- [ ] Tune titles and on-page copy for the "striking distance" queries (positions ~5-15).
      Baseline: 225K impressions, avg position 7.2, 2.1% CTR (28 days to 2026-09-28).
- [ ] **Live team pages**, NFL (32) first, then CFB (138, don't exist yet): each
      shows the upcoming game's forecast, with a big "See every game's forecast →"
      link to the main sport page at the top. `/nfl` stays the flagship; team
      pages are the front door for people searching "Bills weather."
- [ ] Decide the ~460 evergreen venue/team pages: if Google is ignoring them,
      hide them all in one change (no cherry-picking among equally thin pages).
- [ ] Optional: a share image for `/nfl` (e.g. "This week: 3 games with 20+ mph winds").

## 4. SEO — backlinks (Kevin, ongoing)

- [ ] Every podcast, radio or TV appearance: ask for a link to
      `mysportsweather.com/nfl` in the show notes or on the station's site.
- [ ] One genuine data piece, written by Kevin (no AI in his voice): e.g. how
      wind actually moves NFL totals, using OVERcast's historical data.
- [ ] Link X posts to `/nfl`, not the homepage.
- Note: partner links (Underdog etc.) carry `rel="sponsored"` — no ranking credit.

### Source-replacement outreach (researched 2026-09-30)

**Live log of who's pitched and who's next: `OUTREACH-LOG.md`.** The tables below are the original research.

Pitch only PEOPLE WHO WRITE ARTICLES. They already cite AccuWeather or
Weather.com; the ask is to cite a better source. Their win: a quotable
meteorologist, a faster stadium-level source (every game, hourly, one page),
and a Thursday note on which games weather will matter. Lead with the quote
and the note, not the link. Pitch Wed/Thu. Never offer money for a link.

National outlets only (Kevin, 2026-09-30: no team-specific sites).

| # | Outlet | Credits now | Who | Status (2026-09-30) | Next step |
|---|---|---|---|---|---|
| 1 | The Big Lead (weekly NFL weather report) | Weather.com | Second editor said yes; Matt Reed (contact form) | **Yes, unconfirmed** | Confirm credit wording + link to `/nfl`; send Thursday note |
| 2 | Sportsbook Review (weekly NFL Weather Report) | NFLWeather.com | New editor contact; Liam Fox | Reaching out | Pitch the new contact |
| 3 | Sporting News (reprinted on Yahoo) | AccuWeather | Mike Moraitis; Billy Heyen | Pitched | Nudge Oct 6-7 |
| 4 | Sports Illustrated | AccuWeather / nothing | Group email to SI | Pitched | Wait. No team-site follow-ups |
| 5 | The Fantasy Footballers (weekly weather column) | Nothing | DM to a higher-up; Zach Langlois | Pitched | Nudge Oct 6-7 |
| 6 | CBS Sports | Nothing | Writer of last week's weather story (X) | Pitched | Nudge Oct 6-7 |
| 7 | DraftKings Network (weekly "NFL Week N Weather Forecast", also daily MLB weather) | Nothing (AI-written, human-edited) | Site X @DKNetwork; masthead page | Next | Check Underdog exclusivity first. Angle: a named meteorologist makes an unsourced AI piece credible |

**Round 3: national outlets (researched 2026-09-30).** Checked on the page by
Claude. Some pieces are from the 2024 or 2025 season: confirm the writer is
still active before pitching. Winter-only pieces: pitch in November, before the
snow and cold games.

| # | Outlet | Their piece | Credits now | Who / public contact | Notes |
|---|---|---|---|---|---|
| 8 | BettingPros | Weekly "NFL Week N Weather Report & Predictions" (2023-2025) | AccuWeather ("All forecasts courtesy of AccuWeather.com") | Joe Williams. X @WinWithJoe | **Dropped (Kevin, 9/30): nothing recent** |
| 9 | Sports Betting Dime | NFL late-season weather + totals series; weekly CFB weather report | NFL: nothing / The Weather Network. CFB: NWS, timeanddate | Sascha Paruk, Managing Editor. X @SBD_Sascha. CFB: Chris Amberley X @SBD_Chris | **Pitched 9/30 (an SBD contact who follows Kevin); Paruk if no reply.** ~1M visits/mo, owned by Sportradar since late 2024. Paruk also owns their MLB weather page (forecast graphic empty). Pitch editorial (quote + credit), NOT the API. API only as a paid license if they ask |
| 10 | USA TODAY Sports (national desk, runs on Yahoo) | "NFL Week N weather updates" on storm and winter weeks | National Weather Service | Joe Rivera, breaking-news editor. X @JoeRiveraSays (not confirmed on article) | **Pitched (email) 9/30.** Nudge Oct 6-7 |
| 11 | NBC Sports (runs on Yahoo) | Weekly CFB best bets; Week 4 built around the nor'easter | Nothing | Vaughn Dalzell. X @VmoneySports | **Not yet.** CFB angle for `/ncaaf` |
| 12 | Establish The Run | Weekly "The Rundown" | NFLweather.com (competitor) | Staff byline. X @EstablishTheRun | **Pitched 9/30.** Partner API ready if they say yes (see section 0) |
| 13 | The Spun + Athlon Sports + Men's Journal (one owner) | Frequent one-off weather stories, NFL and CFB | Secondhand: NWS, local TV, reporter tweets, NFLweather.com | The Spun: Tzvi Machlin X @TzviLovesSports. Men's Journal: Jonathan Giles X @jgileswrites. Athlon: Ayomide Adeduyite X @ayoadeduyite | **Not yet.** Six writers, one company. Widely syndicated on Yahoo and Yardbarker |
| 14 | VSiN | Nor'easter piece (Sept 24) | Nothing | Adam Burke, Managing Editor. X @VSiNLive | **Not yet.** Also radio/TV: pitch as an on-air guest too |
| 15 | Newsweek Sports | "Weather warning before X game" pieces | The Weather Channel, NWS, or reporter tweets | Sports desk (Andrew McCarty, Jordan Sigler) | Pitch the desk |
| 16 | Fantasy Life | Weekly cheat sheet with a weather section | Weather Underground | Chris Allen. X @chrisallenffwx | He's a fantasy weather analyst, not a meteorologist: pitch as a quote, not a replacement |
| 17 | Yahoo Sports (originals) | Winter weather roundup (Dec 2025); Hayden Winks covers weather in "The Blueprint" | Weather.com (Cwik); Winks not verified | Chris Cwik. X @Chris_Cwik | Pitch in November |
| 18 | Boyd's Bets | Evergreen "NFL weather handicapping" guide | Sends readers to RotoGrinders, RotoWire, Covers | Jimmy Boyd. X @boydsbets | Ask to be added to their resource list. Low effort |
| 19 | EssentiallySports | Templated per-game weather series (2024-25); CFB weather roundups | NFLweather.com; James Spann | Ashutosh Kadam. X @ashutoshk2024 | Check if the series is still running |
| 20 | FanSided (national) | Playoff weather reports | AccuWeather + NWS | Wynston Wilcox | Seasonal: pitch before the playoffs |
| 21 | On3 (national) | College Football Playoff weather pieces | The Weather Channel | Alex Byington. X @_AlexByington | Seasonal: pitch in December |
| 22 | OutKick (Fox) | "NFL weather report" tag, playoff snow games | Fox Weather meteorologist | Mark Harris. Email on author box, X @itismarkharris | Lower odds: Fox has its own meteorologists |
| 23 | FanDuel Research | Weekly "Fantasy Football Weather Report" (2024) | Weather Underground | Jim Sannes. X @JimSannes | Dormant since 2024: offer to help restart it |
| 24 | PlayerProfiler | Weekly "NFL Weather Report" (2024) | Nothing | Matt Babich. X @babich_matt10 | Dormant since 2024 |
| 25 | BetMGM | Per-game weather pages, late season | AccuWeather | House byline. X @BetMGM | Template pages. Check Underdog exclusivity first |

FYI: RotoGrinders hasn't published an NFL weather article since Kevin's own
Conference Championships piece (Jan 23, 2026). Underdog Network has no weather
content.

Follow-ups: one short nudge 5-7 days after the pitch, tied to that week's
weather game, then stop. When a credit runs: check the link goes to `/nfl`,
thank them on X, and watch GA Traffic acquisition → Referral for their domain.

Dropped:
- Automated weather tools that compete with `/nfl` (no win for them):
  RotoWire, Covers, Pro Football Network, Action Network, OddsTrader.
- Fantasy Alarm: has its own weather page.
- Sharp Football Analysis: partnered with a similar weather site.
- Bleacher Report: its Weather.com links carry a BR tracking tag (likely a deal).
- Local TV: own meteorologists.
- Covers editorial weather articles (Covers has its own weather tool).
- College Football Network (same company as Pro Football Network).
- Old or dead: 4for4 (2021), Rotoworld (2019), WagerTalk (2022), Pickswise.
- Team-specific sites (Kevin's call): SI team follow-ups, Rochester Democrat
  and Chronicle, Arrowhead Pride, NorthJersey.com, Giants Wire, Heavy
  (heavy.com; its NFL coverage is organized by team).

---

## Other open items

**Underdog / partnership**
- [ ] Pull for the pitch (GA, Sept 14-28): Traffic acquisition table (how much is
      Cross-network), `outbound_click` count, US states (share in CA/TX/FL).
- [ ] If a deal signs: `rel="sponsored"` on partner links + a visible "Partner"
      label, built before launch. Use only the partner's exact offer copy
      (Underdog's is a 50% deposit match up to $1,000, $10 min — not "$1,000 for $5").

**Data quality**
- [ ] Investigate the Cross-network traffic (11K sessions on 2026-09-20, no ads
      running). Possible bots — affects pitch numbers and ad-network eligibility.
- [ ] Star `outbound_click` as a key event in GA (Admin → Events).

**Site**
- [ ] `/overcast` page: CFB section (Kevin asked to be reminded).
- [ ] NFL stadium bearing audit for the other 31 stadiums + capacity tripwire.
- [ ] Feels-like temps (heat index, wind chill).
- [ ] MLS nav badge counts today's games, not this week's.
- [ ] Optional: why the MLB warmer stalled on 2026-09-26 (self-heal now covers it;
      `/admin/cache-health` shows slate age).

**Capacity — revisit only if one of these trips**
- Peak CPU regularly above ~60%, memory above ~80%, or p90 response time above
  ~200ms during a peak → then build page caching or upgrade the Render instance.
  (Sept 20 record day: CPU ~20%, memory ~60%, p90 ~20ms.)

---

## CIRCLE BACK: SEO strategy review (2026-12-01)

Kevin's question: is it must-win to be #1-2 in Google for every sport?
Answer we landed on: #1-2 for "nfl weather" is the biggest lever; "every
sport" is not the bar, and ranking alone doesn't make the business work.

**Numbers (GSC, Nov 2-29 2026)**
- "nfl weather": 97K impressions, 4.4K clicks, avg position 4.5
- "nfl weather report": 15K impressions, 521 clicks (3.5% CTR), position 4.8
- "college football weather": 4.5K impressions, 1.9K clicks, position 1.4
- Brand queries ("mysportsweather", "kevin roth nfl weather", etc.): ~2.5K clicks
- /nfl: 77K views, ~2 min avg session (engagement rate 38-47% is a GA4 artifact)
- Realistic #1 CTR with AI Overviews etc: ~12-20% → ~12K-19K clicks/mo vs 4.4K now

**Worth doing**
- [x] ~~Title test for /nfl ("NFL Weather Report...")~~ Kevin declined 12/3:
      keep "NFL Weather This Week: Hourly Updates, by a Meteorologist".
- [ ] Check GSC for "week N" queries ("nfl week 14 weather"); if present, put
      the current week number in the /nfl title + H1
- [ ] Check a visible "Updated h:mm ET" timestamp exists on /nfl
- [ ] Check /nfl/stadium/* pages show for "[stadium] weather" in GSC
- [ ] Push the embed to more outlets (already built; branded link only)
- [ ] Publish full OVERcast-data articles on MSW (wind / rain-snow / temp),
      Covers versions link back. Original data = link bait.
- [ ] Kevin: incognito "nfl weather", note positions 1-3 (if #1 is an old
      exact-match domain like nflweather.com, #2 is the realistic 2026 goal)
- [ ] No risky template/title changes on core pages during Dec-Jan peak;
      do outreach/links now

**Dismissed (and why)**
- GA4 engagement rate as a ranking problem: Google doesn't use GA data. The
  real signal is searchers returning to Google; 2-min sessions are good.
- Lower GA engagement timer / "helpful?" poll / "next step" link: changes the
  report, not rankings; poll adds clutter.
- Non-iframe "direct render" widget: gives our content to the host page.
- GA4 hostname filters to stop scraping: GA filters only affect reports.
- Chasing "team vs team" breakout searches: not weather intent.
- Unsourced competitor claims (update frequency, widget = why they rank).
- 28% CTR / 27K clicks projection: too optimistic.

**Google Search profile ("creator page")**: make it.
- profile.google.com/claim; threshold was 100K followers on X/IG/YouTube at
  launch (one newer Google page says 10K). Doesn't affect rankings (Google says);
  benefits are knowledge panel + "Follow" → Discover traffic + brand trust.
- Website = MySportsWeather.com; same bio everywhere ("Sports meteorologist.
  Founder of MySportsWeather.com."); link X.

## CIRCLE BACK: social cards (2026-12-01)
- [ ] Rain wording vs picture: NWS says "Light Rain" at 99% but the card draws a
      downpour (picked from chance). Options: drop the conditions line, replace
      with "Rain likely/possible", or map picture to wording (rec: "Light Rain"
      → regular rain; downpour only for "Rain"/"Rain Showers" 80%+ and storms).
- [ ] Retractable roofs (e.g. Indianapolis) currently get full weather; decide
      on a roof-closed look.
- [ ] Polish Square + Story sizes for the Minimal realistic look.
