# Resin Style Supports

An OrcaSlicer plugin that adds resin-style point supports to FDM prints: thin pillars with tapered tips that touch the model at small points, so they snap or clip off cleanly. It was built for miniatures printed at very low layer heights (0.04 mm), but it works on any model.

Based on [Resin Supports](https://github.com/danigt91/Gartov.OrcaSlicer.Plugin.ResinSupports) by Gartov, a Python port of the [pin support generator](https://github.com/stavroskasidis/BambuStudio-ResinSupports) by Stavros Kasidis and BambuStudio contributors.

## What it does

* **Contacts spaced in millimetres.** Contact spacing means the same thing at every layer height and nozzle size: 3 mm gives contacts about 3 mm apart.
* **No ledge left on one contact.** Every part of an overhang ends up within about the contact spacing of a contact.
* **Tiny overhangs skipped.** Overhangs below a minimum area get no contacts, unless they start in mid-air.
* **Island support.** Parts that start in mid-air, like the boots and cloak hem of a lifted figure, get denser contacts along their bottom edge so they don't rock or break off mid-print.
* **Mini pillars.** Short model-to-model supports print as small straight columns that are easy to clip.
* **Tapered tips** that touch the model at exactly the tip diameter, with an optional vertical gap for easier removal.
* **Bracing** between nearby pillars, and flared feet on the bed.

## Requirements

* OrcaSlicer 2.5.3 or later, with slicing pipeline plugin support.
* Orca installs the Python packages the plugin needs (shapely, numpy, manifold3d) on first use.

## Install

1. Download `resin_style_supports.py`.
2. In OrcaSlicer, open **Plugins → Install local plugin** and pick the file.
3. To update, install the new file the same way.

## Use

1. In **Process settings**, add **Resin Style Supports** under **Slicing Pipeline Plugin**. It goes there, not under G-code post-processing.
2. Turn Orca's own **Enable support** off. The slice stops if both are on.
3. Slice, then check **Preview**. The pins print as part of the model, so they show up under the model's wall line types, not under Support. They use the model's filament and settings.

The plugin runs once per slice. If the preview doesn't update after a change, nudge the model to force a new slice.

If some contacts can't be reached by any pillar, Orca shows a warning such as "12 of 300 contacts could not be routed". The slice still finishes without them.

## Settings

Open **Plugins → Config → Resin Style Supports** for global settings, or **Process → Plugin Configuration → Configure** to override them for one process. Hover over a setting to see its range and default. Click **Save settings**, then slice again.

### Contacts

* **Contact spacing** (3 mm): Target distance between contacts.
* **Minimum overhang area** (1 mm²): Smaller overhangs get no contacts. 0 turns this off.
* **Threshold angle** (30°): Overhangs steeper than this, measured from vertical, get contacts.
* **Tip diameter** (0.8 mm): Where the tip touches the model. 0.8 suits a 0.4 nozzle; try about 0.4 for a 0.2 nozzle and 0.25 for a 0.1. A tip narrower than one extrusion width may not print.
* **Tip length** (1 mm): Height over which the tip narrows from the pillar diameter to the tip diameter.
* **Vertical contact gap** (1 layer): Empty layers between a tip and the model. 1 snaps off cleanly; 0 holds more firmly.

### Islands

* **Island support height** (1.5 mm): How far up from the lowest point of a mid-air part its underside gets dense contacts. 0 turns island support off.
* **Island contact spacing** (1.5 mm): Distance between contacts inside that band.

### Pillars

* **Pillar diameter** (1.2 mm): Diameter of pillars, branches and braces.
* **Foot diameter** (8 mm) and **Foot height** (1 mm): The flared foot where a pillar meets the bed.
* **Pillar bracing** (Zigzag): Cross, Zigzag, Dynamic or None.
* **Support/object xy distance** (0.3 mm): Sideways gap between the model and pillars, branches and braces.
* **On build plate only** (on): All supports stand on the bed. Turn it off to let supports stand on the model, including mini pillars, when no route to the bed works.

### Mini pillars

* **Maximum mini pillar length** (4 mm): Model-to-model supports this short or shorter print as a straight mini pillar. 0 turns mini pillars off.
* **Mini pillar diameter** (0.8 mm): About two extrusion widths prints well and is easy to clip.

### Branches

* **Maximum branch length** (10 mm): Longest angled branch from a contact to a pillar, and the farthest apart two pillars can be and still get braced.
* **Maximum tips per pillar** (8): Most contacts one pillar can carry.

### Other

* **Export pins as a separate part** (off): Instead of adding pins to the slice, writes the model and pins as two parts to a new 3MF at the path you give. Useful for editing the supports by hand. Needs one object with one part and one instance.

### Orca settings it uses

None, apart from **Enable support**, which must be off. Orca greys out its support settings while supports are off, so everything the plugin needs is in its own settings.

## Tips

* **Lifted minis.** Raise the figure a few millimetres so nothing touches the bed. Island support holds the lowest parts.
* **Downward spikes** like a sword pointing down get a contact at the tip only. Add a cross bar in the model if one needs more hold.
* **Pins print as model walls,** so model speed and wall count apply to them too.

## License

GNU Affero General Public License v3.0 only. See [LICENSE](LICENSE).

* Copyright (C) 2026 Wade Waldron (Resin Style Supports changes).
* Copyright (C) 2026 Gartov (OrcaSlicer adaptation).
* Based on the work of Stavros Kasidis and BambuStudio contributors.
