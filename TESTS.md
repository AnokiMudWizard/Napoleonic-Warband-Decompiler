# Version 1.1.1 compatibility checks

The Windows x64 executable rebuilt **180 of 180 supported tables** byte for byte in the six full modules below. For each module, an isolated WSE2 client then loaded a changed copy and executed the new code in a scene behind the main menu.

| Installed module | Script calls | Scripts | Operations across 30 tables | Scene test |
| --- | --- | ---: | ---: | --- |
| Native | Tagged | 610 | 85,326 | Passed |
| Full Invasion Osiris | Tagged | 947 | 172,066 | Passed |
| Napoleonic Wars 1.210 | Direct | 298 | 79,527 | Passed |
| North and South First Manassas 1.1 | Direct | 271 | 64,919 | Passed |
| Blood and Iron 3.1 | Direct | 282 | 76,404 | Passed |
| War of 1812 (Workshop item 546946065) | Direct | 272 | 68,779 | Passed |

## How we tested the edits

1. Decompile, rebuild without edits and compare every output file with the input by both SHA-256 and byte equality.
2. Append three scripts, a string and a mission template to the exported Python data. Verify that only `scripts.txt`, `strings.txt` and `mission_templates.txt` changed. Decompile the rebuilt files a second time and check all 30 hashes.
3. Launch a private local copy of each full module. A trigger after mission start reads the active scene, calls an existing game script and calls the new script with a numeric argument. The new script adds 37 and reads the new string. The test checks the scene and template indices, both values from the existing script, the calculated number and the string in the engine log.
4. Compare the normal main menu separately with the scene test disabled. The multiplayer-only NW family does not ship a campaign `map.txt`. The WSE2 background test needed a temporary map in the isolated copies. The normal menus loaded without this file. **Do not add a campaign map to the live modules.**

No script errors were detected in the six scene tests. The original and rebuilt copies produced the same missing-texture warnings in North and South (2) and Full Invasion Osiris (21). Blood and Iron warned that ground paint was smaller than the terrain when the test loaded its quick battle scene. The scene file and scene table were unchanged.

## Additional checks

- The source build passed an editing test on all three NW submods with 14 changed tables per mod, including equipment, troops, party templates, factions, scenes and triggers. The other 48 files were unchanged. A second rebuild reproduced all 90 resulting files.
- The executable also reproduced 30 Napoleonic Wars Extended tables, a standalone NW Patch script table and 30 Viking Conquest tables. These 61 files bring total coverage to **241 files across nine input sets**. These three sets were tested offline only.
- Fourteen unit tests passed. The executable also verified NW projects created with versions 1.0.0, 1.0.1 and 1.1.0. A sparse party template kept its empty slots after editing. Missing and mistyped script targets were rejected without leaving an output directory.
- As a separate reference check, the original NW 1.210 Module System built the official source with Python 2.7.18. All 32 TXT outputs matched the installed game files. This includes two tracking files outside the decompiler's 30 supported tables.

## Scope

These are local client tests on the specific copies listed above. A background mission does not establish that a playable battle, a full campaign, a dedicated server or a live multiplayer match works. The decompiler uses its own rebuild format. The SDK check used only the official source.

Only the tool and summary results are distributed. Game files, screenshots of the game, third-party mod data and raw logs stay local.
