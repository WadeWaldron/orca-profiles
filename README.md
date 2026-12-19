# Orca Slicer Profiles

My Orca Slicer printer, filament and process profiles for a Creality CR-10 Smart Pro (Sprite direct-drive extruder), plus process profiles for my resin-style support plugin. The main focus is miniatures printed at 0.04 mm layers.

## Folders

- `profiles/` has the Orca user profiles: `machine/` (printers), `filament/` and `process/`. These are what `./sync.sh` backs up and restores.
- `profiles/gcode/` has each profile's custom G-code (start, end, layer change) as readable `.gcode` files. G-code that's the same in every profile is saved once; if profiles differ, each gets its own file in a subfolder. These are created by `./sync.sh` for easy reading only, so edit G-code in Orca, not here.

## Scripts

- `./sync.sh` copies the current profiles from Orca Slicer into `profiles/` and regenerates `profiles/gcode/`. Then commit and push.
- `./sync.sh restore` copies the profiles back into Orca Slicer. Close Orca first. Useful on a new computer.

## Profiles

- **Printers:** CR-10 Smart Pro with 0.1, 0.2, 0.4, 0.6 and 0.8 nozzles, built on Orca's official Creality CR-10 Smart Pro profile. Mine add the start/end G-code, nozzle size and layer height range.
- **Processes:** the standard layer heights (0.08 to 0.28 mm) on Creality's defaults, plus my tuned ones:
  - **Miniatures 0.04mm** for 0.1, 0.2 and 0.4 nozzles, with organic supports.
  - **Miniatures 0.04mm (Resin Supports)** for the same nozzles, using the Resin Style Supports plugin ([resin-style-supports](https://github.com/WadeWaldron/resin-style-supports)) instead of Orca's supports. Install the plugin in Orca before using these.
  - **Dungeon Blocks 0.08mm** and **Clear PETG 0.24mm**.
- **Filaments:** eSun PLA+ Cold White, plus a Miniatures version (190°C, no cooling slowdown), Polymaker Matte PLA Black, and Duramic PETG Transparent, plus a Clear version.

## Things to know

- **Bed temperature comes from the plate type** picked in Orca's plate dropdown. The filaments set the same temperatures for High Temp Plate and Textured PEI Plate, so either works. Other plate types fall back to Orca's generic defaults.
- **Change profiles in Orca, then run `./sync.sh`.** If you edit the JSON in the repo instead, close Orca and run `./sync.sh restore`, or Orca may overwrite the change.
