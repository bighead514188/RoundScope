# RoundScope 2.0 | VALORANT tactical scouting

[English interface](http://127.0.0.1:8765/?lang=en) · [Category 1 brief](https://cloud9.devpost.com/details/submission-specifics) · [Official rules](https://cloud9.devpost.com/rules) · [Data license](https://github.com/cloud9esports/stl-hackathon-2026-grid-starter/blob/main/LICENSE.md)

RoundScope helps coaches decide which rounds to review before a match. It ranks unusual opening utility, locates the caster on the map, surfaces contrary examples and reconstructs play from time-stamped events. The same workflow supports opponent scouting and self-scouting. Cloud9 and Cloud9 GC have separate team IDs.

## A match-prep walkthrough

Open [Match prep](http://127.0.0.1:8765/prep.html?lang=en). Choose our team, opponent, map, our side and patch. The opponent sample covers their games against all teams on the opposite side.

1. Inspect a brief card, its eligible denominator and exceptions. Check **Sentinel setups** for repeat caster zones and combinations, or **Sniper threats** to compare starting Operator holders across time windows. Neither view establishes a landing point or a sightline.
2. Use **Self-scouting** to check if a pattern discovered in earlier series still appears in our latest independent series. Small samples stay marked for review.
3. Use **Counterplay** to adapt a three-step drill to our lineup. The coach can use either rule plan offline or request AI calls. Send the selected plan to a new editable board.
4. Check **Smart clips** for typical rounds, wins, losses and contrary examples. Watch the 2D replay or sync a local recording to the barrier drop. The browser reads the file locally.
5. Draw two routes under **Route risk**. Compare unique rounds with nearby observations on the same sample. Adjust the radius, inspect individual segments and open the supporting rounds. The measure does not predict deaths or account for walls.

## Start the Windows build

1. Extract the entire Windows zip into a writable directory. The application uses a local browser and a read-only DuckDB snapshot. Python is bundled. The build is unsigned.
2. Only use the data if authorized for this hackathon. Launch `RoundScope.exe`. If there is no adjacent `arena.duckdb`, read the data license, confirm authorization and select **下载并准备数据** in the launcher. This fetches the selected competition files and builds a local snapshot. Allow several minutes for the initial download and validation. The executable and source archives contain no match database or event files.
3. To reuse an authorized local source repository, set `STL_DATA_DIR` to its root before preparation. Otherwise the packaged build caches the source files in `%LOCALAPPDATA%\RoundScope\stl-hackathon-2026-grid-starter`. Source builds default to an adjacent repository.
4. Select **EN** in the header or open [the English view](http://127.0.0.1:8765/?lang=en). Keep the launcher open while reviewing. Select **退出** to stop the service. For a different port run `.\RoundScope.exe --no-browser --port 8766`.
5. Launch the executable directly on subsequent visits. It reads the adjacent snapshot without downloading additional assets. The launcher checks GitHub Releases at startup. Select **更新到最新版** when offered to verify and install the new program while preserving the snapshot. To refresh, choose a new build directory and preserve the previous snapshot until the new one has been verified.

## Reproduce from source

Use Python 3.14 with the standard Zstandard module. The following commands target PowerShell in the project root.

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe tools/fetch_arena.py --circuit --build build/arena.duckdb
.\.venv\Scripts\python.exe -m scout.server
```

The full selection is required for the independent comparisons below. The fallback `start.cmd` prepares only four series if no snapshot exists. Confirm the [health endpoint](http://127.0.0.1:8765/api/health) returns an OK status and inspect **Data** in the header. The tested selection contained 129 accepted series, 323 maps and 6,826 rounds. Ten feeds were isolated. Source indexes may change.

## Suggested review in under three minutes

**First 30 seconds.** Leave Cloud9 and Lotus selected. Explain that the overview covers 252 rounds on 11 maps. Hover a metric and open the denominator to inspect the evidence.

**30–75 seconds.** Open [Compare](http://127.0.0.1:8765/?lang=en&page=chart). On attack in patch 10.06, Cloud9 cast Neon’s Fast Lane in the opening ten seconds in 20 of 29 rounds. Three other teams had 9 of 36 on the same map, patch, side and agent, excluding direct meetings. Open the 20 examples, 9 exceptions and 36 peer rounds. Only two Cloud9 series contribute. The sample warrants a review, with no claim about future matches.

**75–115 seconds.** Select [View map](http://127.0.0.1:8765/?lang=en&side=attacker&page=map&hero=neon&ability=fast-lane&window=early&patch=10.06). The first cast came from near A Lobby in 16 of 20 classified rounds. Click the hotspot and a round. The replay jumps to that cast. Check how teammates follow up. When preparing to face this opener, test whether reserving recon helps defenders confirm numbers before committing a rotation. A cast location alone cannot establish the final attack site.

**115–155 seconds.** Switch the window to the buy phase after clearing filters to inspect repeat placements. Try [starting Operator holders](http://127.0.0.1:8765/?lang=en&page=map&map=haven&layer=op&side=defender) and move through the available time points. The team panel measures opening possession and consecutive single-Operator holder changes. Inventory cannot determine purchase intent or whether a player still held the weapon later.

**155–175 seconds.** Bookmark a round and add a note. Open Rounds and select My bookmarks. Export a text or printable scouting report. Notes stay in this browser origin and only the selected team's matching notes enter the report. Shared filter URLs carry no notes. The link needs a running authorized instance.

## Methodology and limitations

Open [Profiles](http://127.0.0.1:8765/?lang=en&page=profiles) and switch between Player and Team. The card shows the most played agent or the most frequent five-agent lineup in the filtered sample. Expand any of the six ratings to see its three measures and select a measure to review the rounds. Each rating averages three percentiles, and overall averages all six ratings. Players are compared with player-team pairs across the snapshot. Teams are compared with other teams and themselves. Both references stay fixed when you change filters.

Select **Compare** within Profiles. You can select the same player or team twice to compare maps or attack and defense. Each side has its own map, side, advanced filters and round count. Changing the map clears the advanced filters for that side only. Expand a rating in **Stats** to inspect the rounds for either side. **Radar** opens side by side. Switch to **Overlay** to see both sets of scores on one chart.

On the board, preview an ability and rotate directional areas. In a replay, select a cast to see an approximate area or a note on how the ability works. The cross locates the caster. Click the map to try a hypothetical placement. Area guides use PC reference values and can differ across patches. Terrain, hit detection and actual landing points remain unknown.

The parser reconciles final map scores with the independent score index. Invalid boundaries and rollbacks are quarantined. Live time begins at barrier drop and ends at the round decision. Team-only Spike plants count for the attacking team without personal credit. Every one-second frame uses updates available at that time. A location expires two seconds after the last change. In the tested snapshot 52.43% of alive player frames have such a position. An empty area is inconclusive.

Map coordinates show the interpolated caster position from the Cloud9 supplement. These are retrospective estimates. They cannot establish a landing location, line of sight or a continuous path. Nearest callouts within 18 m approximate zones. Placement cards count one round per zone and can overlap. Utility counts retain unlocated casts.

Opening comparisons require at least ten team rounds, twenty peer rounds and two peer teams with at least five rounds each. We screen differences of at least 15 percentage points and retain only directions that survive removal of any one peer team. Wilson intervals prioritize review. Correlated rounds, different economies, lineups and multiple comparisons limit interpretation.

Opening combo labels require consecutive casts by different teammates within three seconds in the first ten seconds. A smoothed conditional estimator uses map, patch, side and opening loadout tier. It gives the historical prior the weight of eight rounds. The most recent series is held out as a whole and the Brier score is compared with historical frequency. No estimate of match outcomes is implied.

## JetBrains tooling and verification

PyCharm 2025.3.2 was used during development. Its [command-line formatter](https://www.jetbrains.com/help/pycharm/command-line-formatter.html) formatted the Python analytics, tendency, intelligence and spatial modules. The bundled PyCharm unittest runner discovered and ran the regression suite. Its initial discovery failure led to making the tests importable as a package. The final run passed 37 tests. The shared run configuration in `.run` starts the local service using the project's Python interpreter.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m tools.check_snapshot
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe tools/check_ui.py --out build
```

The snapshot check verifies each team and map, cohort membership, denominators and one replay per combination. The UI check uses headless Microsoft Edge, a fresh browser context, the complete snapshot and the local unauthenticated server on port 8765.

## Credits

Competition data comes from the [Cloud9 starter repository](https://github.com/cloud9esports/stl-hackathon-2026-grid-starter). GRID event files are © GRID eSports GmbH and Riot Games, Inc. Supplements and indexes are © Cloud9 Esports, Inc. Use is limited to the authorized hackathon purpose and period. Keep the database and event feeds private.

Maps, agent icons and map metadata come via [Valorant-API](https://valorant-api.com/). The Cloud9 mark identifies the team and was sourced from its [VLR listing](https://www.vlr.gg/team/188/cloud9). Font notices accompany Rajdhani and Barlow Condensed. All trademarks belong to their respective owners. Verify third-party permissions before external distribution.

RoundScope was created under Riot Games’ “Legal Jibber Jabber” policy using assets owned by Riot Games. Riot Games does not endorse or sponsor this project.
