# Resin Style Supports: contact spacing design

Status: draft, 2026-12-16. Island support added 2026-12-18 (v2.1.0). Settings regrouped 2026-12-18 (v2.1.1). Plugin-only settings added 2026-12-18 (v2.2.0).

## Goal

Contact spacing should be one setting in millimetres that means the same thing at every layer height and nozzle size.

* **Settings mean what they say.** A spacing of 3 mm gives contacts about 3 mm apart, whatever the layer height or nozzle.

* **Fewer settings, not more.** Replace density and minimum spacing with one spacing value, and add only a minimum overhang area.

* **Contacts where they matter.** Always support lowest points and downward tips. Never leave a wide ledge hanging off a single contact.

* **Skip tiny overhangs.** Overhangs below a minimum area get no contacts, unless they start in mid-air.

## Background

### How contacts are placed today

`_contacts` and `_samples` are the same as in the original Resin Supports plugin by Gartov (v1.3.0).

1. For each layer, find the patches that overhang the layer below by more than the threshold angle.
2. Lay a grid over each patch with
   `pitch = max(min_spacing, √(3.7 × 100/density × nozzle/0.4 × layer/0.2))`.
3. Drop any point closer than the minimum spacing in 3D to one already kept.
4. Route each contact, highest first. Contacts that can't be routed are dropped and counted in a warning.

### Problems

* **Density does nothing at mini layer heights.** The density term shrinks with layer height, so the minimum spacing (default 1.5 mm) always wins. Density only takes effect below about 33% (0.4 nozzle), 16% (0.2) or 8% (0.1) at 0.04 mm layers.

* **Every patch gets at least one point,** however small.

* **Grids are centered per patch,** so they don't line up between neighbouring patches or layers.

### Why the original looked sparse

Both versions sample the same contacts. The original dropped most of them during routing. On a 0.04 mm layer, a sloped underside shifts outward by about 0.07 mm per layer. That puts its contacts within the 0.2 mm xy distance of the layer below, and the original checked the tip against that distance. Resin Style Supports checks tips only against the model itself, so those contacts now get through.

Test model: pedestal, 16° flared underside, flat tab, 0.04 mm layers, default settings.

| Version                                   | Sampled | Routed | Dropped | Pillars |
| ----------------------------------------- | ------- | ------ | ------- | ------- |
| Original                                  | 119     | 9      | 110     | 2       |
| Resin Style Supports                      | 119     | 109    | 10      | 19      |
| Resin Style Supports, tip change reverted | 119     | 9      | 110     | 2       |

The routing change is correct. The density of supports has to be fixed in sampling.

## Terms

* **Contact:** a point on the model's underside that gets supported.

* **Tip:** the tapered top of a pillar, narrowing from the pillar diameter to the tip diameter where it touches the model.

* **Pillar:** the main tapered support. Usually rises from the bed, and stands on the model only when no route to the bed works.

* **Foot:** the flared base of a pillar on the bed.

* **Branch:** an angled member from a contact to a nearby pillar.

* **Brace:** a diagonal between two pillars on the bed.

* **Mini pillar:** a short, straight column from the model to the model, with no taper or branches.

* **Overhang region:** one connected overhang, followed up through all the layers it spans.

* **Spike:** a tall, thin part of the model pointing down, like a sword tip.

## Settings

All plugin settings, grouped as in the config dialog. Defaults in parentheses are the current code values. Settings marked **v2.2.0** changed in that version. See [Plugin-only settings](#plugin-only-settings).

### Contacts

* **Contact spacing** (3 mm, **new**): Target 3D distance between contacts. No scaling by layer height or nozzle. Replaces Contact density and Minimum contact spacing.

* **Minimum overhang area** (1 mm², **new**): Overhangs smaller than this, seen from above, get no contacts. Islands that start in mid-air always get one. 0 turns it off.

* **Threshold angle** (30°, **v2.2.0**, was Custom threshold angle): Overhangs steeper than this from vertical get contacts. Same meaning as Orca's Threshold angle, but set only here.

* **Tip diameter** (0.8 mm): Diameter where a pin touches the model, at both ends: the top layer of a tip, and the bottom layer of a pillar that stands on the model. 0.8 mm fits a proper loop on a 0.4 nozzle; set it lower per process for smaller nozzles (about 0.4 for 0.2, 0.25 for 0.1). Can't be larger than the pillar diameter.

* **Tip length** (1.0 mm, renamed from Taper length): Vertical length of the tip, which narrows from the pillar diameter to the tip diameter. 0 turns the taper off.

* **Vertical contact gap** (1 layer, **v2.2.0**, was 0 mm): Number of empty layers between the tip and the model above it. Whole numbers only. 0 means tips touch the model; 1 is what removed cleanly on test minis.

### Islands

See [Island support](#island-support).

* **Island support height** (1.5 mm, **new**): How far above an island's lowest point its underside gets dense support. 0 turns island support off.

* **Island contact spacing** (1.5 mm, **new**): Distance between contacts under an island, within the island support height. Measured from above.

### Pillars

* **Pillar diameter** (1.2 mm): Diameter of pillars, branches and braces.

* **Foot diameter** (8.0 mm): Diameter of the flared foot on pillars that stand on the bed. At or below the pillar diameter there's no flare.

* **Foot height** (1.0 mm): Height over which the bed foot narrows to the pillar diameter. 0 turns the flare off.

* **Pillar bracing** (Zigzag): How nearby bed pillars are braced: Cross, Zigzag, Dynamic (Cross when 3 or more spans fit, otherwise Zigzag) or None. Pillars on the model are never braced.

* **Support/object xy distance** (0.3 mm, **v2.2.0**, was Custom support/object xy distance): Horizontal gap kept between the model and pillars, branches and braces. Pins only come closer than this at the very top of a contact and where a pillar or mini pillar lands on the model (see [Contact shape](#contact-shape)). Used both when routing (a member inside the gap is rejected) and when building each layer (pins are trimmed back from the model). 0.3 mm is the value the test minis were printed with.

* **On build plate only** (on, **v2.2.0**, was read from Orca): When on, nothing stands on the model: no mini pillars, and no pillars on the model.

### Mini pillars

A support that runs from the model to the model is a mini pillar if it's no longer than the maximum mini pillar length. Otherwise it's a normal tapered pillar. Supports on the model are only tried when no route to the bed works. They're kept at least the contact spacing apart, seen from above.

* **Maximum mini pillar length** (4.0 mm, renamed from Short pillar length): Model-to-model supports this short or shorter print as a straight mini pillar with no taper or branches. 0 means they're always tapered pillars.

* **Mini pillar diameter** (0.8 mm, renamed from Short pillar diameter): Diameter of mini pillars.

### Branches

* **Maximum branch length** (10.0 mm): Longest angled branch from a contact to a pillar, and the farthest apart two pillars can be and still get braced. 0 means vertical pillars only, with no bracing.

* **Maximum tips per pillar** (8): Most contacts one pillar can carry, counting its own.

### Other

* **Export pins as a separate part** (off): Writes the model and pins as two parts in a new 3MF instead of adding the pins to the slice.

* **3MF export path** (blank): Absolute path for that 3MF. Existing files are never overwritten.

### Removed

* **Contact density**: Scaled by layer height and nozzle, so it does nothing at mini layer heights. Replaced by Contact spacing.

* **Minimum contact spacing**: Merged into Contact spacing.

* **Spacing of pillars on the model**: Replaced by Contact spacing.

* **Require all contacts to be supported**: Stopped the slice on any routing warning, and nearly every slice has some. The warning is enough.

* **Tip penetration**: Never pushed into the model. It only widened the last layers of the tip, which the tip diameter now controls directly. See [Contact shape](#contact-shape).

* **Override Orca support/object xy distance** and **Override Orca threshold angle** (v2.2.0): The plugin no longer reads these from Orca, so there's nothing to override. Their values are plain plugin settings now.

### Orca settings the plugin reads

* **Enable support**: Must be off, or the slice stops.

* **Layer heights**: The model's own slices, which set where contacts go and how many layers the vertical contact gap is.

From v2.2.0 the plugin reads no other support settings from Orca. Threshold angle, Support/object xy distance and On build plate only are plugin settings. See [Plugin-only settings](#plugin-only-settings).

## Plugin-only settings

### Problem

The plugin needs Orca's Enable support off, and Orca greys out every support setting while it's off. So changing the threshold angle, xy distance or On build plate only meant turning supports on, editing, and remembering to turn them off again. The override toggles worked around that, but split each setting into two (an Orca value and a custom one).

### Change (v2.2.0)

* **All values live in the plugin.** Threshold angle, Support/object xy distance and On build plate only become plain plugin settings, keeping Orca's names. The override toggles and the Overrides group go away. Threshold angle joins Contacts; xy distance and On build plate only join Pillars.

* **Vertical contact gap in layers.** The gap was always rounded up to whole layers, so a distance was misleading: 0.04 mm meant one layer at 0.04 mm layers but a full 0.2 mm at 0.2 mm layers. A layer count means the same thing at every layer height. Default 1, which is what removed cleanly on test minis.

* **Defaults match what was printed.** xy distance 0.3 mm (the test minis used Orca's 0.3), threshold angle 30°, On build plate only on.

### Saved settings

The changed settings get new config keys (`threshold_angle`, `xy_distance`, `on_build_plate_only`, `vertical_contact_gap_layers`), so old saved values can't be misread (an old 0.04 mm gap would otherwise read as 0.04 layers). Old keys are ignored, and those settings fall back to the new defaults. Profiles that saved plugin settings need re-saving once; the three Resin Supports process profiles in this repo get updated with the change.

## Contact shape

Tapered pins touch the model at exactly the tip diameter. Mini pillars touch it at the mini pillar diameter.

* **Tips:** The top layer of a tip is exactly the tip diameter and touches the model's overhang layer (with the vertical gap at 0). Today the tip radius is measured at the middle of each layer and the taper runs 0.3 mm past the contact, so the top layer comes out wider than the tip diameter.

* **Pillars on the model:** The bottom layer is exactly the tip diameter and sits on the model's top surface. It no longer sinks into the model. The foot still widens to the pillar diameter over the fixed 1.5 mm landing.

* **Mini pillars:** Straight at the mini pillar diameter for their whole length, top and bottom. They have no tip and no landing taper.

* **Contact height:** Only the top of a contact may come closer to the model than the support/object xy distance. That height is the contact's radius × tan(threshold angle), the height over which a supported slope is still within the contact's radius: about 0.23 mm for a 0.8 mm tip at 30°. Below it, tips and mini pillars keep the xy distance like pillars do, so they don't fuse to nearby walls.

Pins are added to the model's own slices, so any part pushed into the model would merge with it and print as model anyway, or possibly print twice. Touching is enough for the layers to bond.

A tip diameter narrower than about one extrusion width may not print. Preview will show this as a missing tip.

## Sampling design

1. **Group overhangs across layers.** Link each layer's overhang patches to touching patches on the layer below to form overhang regions. At 0.04 mm layers a slope is a sliver about 0.1 mm wide per layer, so area has to be measured on the whole region seen from above, not per layer.
2. **Islands always get a contact.** An island that starts in mid-air (a patch with nothing below it, including a spike's tip, and more than one overhang reach away from the layer below) gets a contact at its lowest point. These ignore the minimum area and the spacing, but stay at least one tip diameter apart.
3. **Skip small regions, then lowest points.** Regions whose area from above is below the minimum get nothing else. Every other region gets a contact at its lowest layer, such as the spot where an overhang leaves a wall. Applying the minimum area here, not to islands, is what lets it skip tiny bumps while never leaving an island in mid-air.
4. **Fill at the spacing.** Lay one grid over each region as seen from above, at the contact spacing. Each grid point takes the Z of the layer whose patch it falls in. One grid per region means points line up across the whole overhang instead of restarting on every layer. Drop points closer than the spacing in 3D to a kept point. 3D stays on purpose, so stacked features (an arm over a skirt) don't knock each other's contacts out. On shallow slopes it differs from spacing measured from above by only a few percent.
5. **Coverage check.** If any part of a region is more than one spacing from a contact, add a contact at the farthest spot and repeat. This catches a wide ledge held by a single contact. It uses the same spacing value, with no new setting.
6. **Island support.** The bottom of each island, up to the island support height, gets contacts at the island contact spacing, whatever the angle. See [Island support](#island-support).

Routing is unchanged. Contacts that can't be routed are still dropped and reported.

## Island support

### Problem

Minis are usually printed lifted, with nothing under them, so the lowest parts of the figure start in mid-air as islands. Two spots came out under-supported on a lifted test mini (0.2 nozzle, 0.04 mm layers):

* **Boots.** A boot's underside rises steeply from its lowest point, steeper than the threshold angle, so it gets only the island contact. With a vertical contact gap, a boot resting on one contact rocks and can break off.

* **Cloak hem.** The hem rises gently over a wide area. At 3 mm contact spacing that area isn't held well enough. Lowering the contact spacing to 1 mm helps the hem but adds contacts across the whole figure, and still doesn't help the boot.

A first attempt followed every floating piece up until it joined the rest of the model. On a lifted figure nothing is anchored, so the whole figure counted as floating and got far too many contacts. It was rolled back. Island support only looks at a short band at the bottom of each island.

### Rules

1. **Start.** Every island that starts in mid-air (sampling step 2) starts a band at its lowest layer.
2. **Follow it up through the band.** On each layer up to the island support height above the island's lowest point, the island is the part of the layer's solid that touches it on the layer below. Islands that join inside the band become one. If the island touches other model on the layer below, its band ends there: it's held by that model.
3. **Footprint.** The island's footprint is everything it covers inside the band, seen from above. Each spot's underside is the lowest layer of the island inside the band that covers it.
4. **Contacts.** Lay a grid over the footprint at the island contact spacing. Each grid point gets a contact on the underside below it. Then add contacts at the farthest uncovered spots, as in the coverage check, until every part of the footprint is within the island contact spacing of a contact. Contacts already there (the island contact, normal overhang contacts) count, so island support only fills the gaps.
5. **Above the band**, normal rules apply.

### Contact shape

Island contacts often sit on slopes steeper than the threshold angle, like the side of a boot. Under the normal [contact height](#contact-shape) the pin just below the tip would be inside the xy distance of that slope and be rejected. So for island contacts the whole tip (the tip length) may come up to the model. Below it the xy distance applies as usual.

### Effects

* **Boot:** contacts spread around its underside in the first 1.5 mm, not just at the tip.

* **Cloak hem:** a gentle rise climbs little over a wide area, so most of it is inside the band and gets the tighter spacing. The rest of the cloak keeps the contact spacing.

* **Lifted figure:** the bottom 1.5 mm of the figure gets contacts at 1.5 mm, like a resin print's base supports. Nothing above that changes.

* **Small islands:** a fingertip or hair end narrower than the island contact spacing gets few extra contacts, since most of it is already within reach of the island contact.

* **Island on a spike:** a sword pointing down gets dense contacts only along its first 1.5 mm.

### Open questions

* **Steep pieces taller than the band.** A boot whose steep part rises higher than 1.5 mm only gets support up to the band. Raise the island support height if that happens.

* **Contact gap for island contacts.** They could use a 0 gap (fused) for a firmer hold, while other contacts keep the vertical contact gap. Start with the same gap.

## Spikes

A spike pointing down, like a sword tip, gets one contact at its tip, then nothing until its sides flatten out past the threshold angle. That can leave a tall, thin part wobbling on a single contact.

The plugin doesn't fix this automatically. An automatic cross bar was tried and removed: detection fired on fingers, hair, horns and other thin details that didn't need it, and put bars in odd places. Add cross bars by hand in the model where a spike needs one.

## Implementation checklist

* Rename the plugin in the script header to "Resin Style Supports" so it can be installed next to the original. Bump the version.
* Rename config keys to match the new names (`pin_support_short_pillar_*` → mini pillar, `pin_support_head_width` → tip length, and so on). Drop removed keys. Old saved values are ignored.
* Update the config dialog groups, labels, help text and defaults, and the description in the script header.
* Remove the nozzle diameter code (`_nozzle_diameter`, `_REFERENCE_NOZZLE`, `_REFERENCE_LAYER_HEIGHT`).
* Move the test harness into the repo. Done: `plugins/resin_style_supports/test_resin_style_supports.py`.

## Testing

Run `plugins/resin_style_supports/test_resin_style_supports.py` (the command is in its docstring). It stubs the `orca` module, builds synthetic layers, and runs `_plan` and the per-layer sections, then checks the results.

Test models (all in the harness), plus a flared underside from the Background test:

* Crease (a small bump starting 0.03 mm off a wall): checks it isn't treated as an island.

* Wall ledge (a ledge off a column): contacts next to the wall. For every model, the harness also checks that no pin comes within the xy distance of the model except at the top of a contact or where it lands on the model.


* Flat ledge on a single stem: checks the coverage check.

* Downward spike (cone pointing down): checks that the tip gets a contact.

* Arm over a skirt: checks that stacked features keep their own contacts.

* Scattered tiny overhangs: checks the minimum area.

* Lifted boot (**new**): a boot that starts at a point and rises steeply, then a leg. Checks that the boot gets several contacts inside the band, that contacts above the band are the same with island support on or off, and that island support height 0 leaves only the island contact.

* Lifted hem (**new**): a wide, gently rising underside that starts in mid-air. Checks that contacts inside the band are within the island contact spacing of each other, and that the rest keeps the contact spacing.

* Every existing model with no islands keeps the same contacts.

* Vertical contact gap (v2.2.0): with 0, 1 and 2 layers, at 0.04 and 0.2 mm layers, each tip stops exactly that many whole layers below its contact. Fractional and out-of-range gaps are rejected. The model results above use xy distance 0.35 mm and gap 0 so they stay comparable with earlier versions; at the v2.2.0 defaults (0.3 mm, 1 layer, on build plate only) every model still routes, with the same counts or within one or two contacts.

For each model, check how many contacts are sampled and routed, and that changing the layer height (0.04, 0.08, 0.2 mm) barely changes the contact count.

Results at the defaults (contacts routed, 0.04 / 0.08 / 0.2 mm layers): flared 33 / 32 / 33 (was 109 at 0.04), ledge 22 / 23 / 23, spike 24 / 24 / 23, arm over skirt 9 / 9 / 10, tiny bumps 0 / 0 / 0.

Island support (v2.1.0), at 0.04 mm, on vs off: lifted boot 13 vs 9 (the boot gets 5 contacts in its band instead of 1), lifted hem 89 vs 21 (every spot under the hem within about 1.5 mm of a contact), spike 24 vs 24 (its tip is narrower than the island spacing). Models without islands are unchanged. Lifted boot and lifted hem give the same counts at 0.04, 0.08 and 0.2 mm layers.

## Tuning after test prints

Defaults are starting points, to be tuned once real minis are printed.

* Contact spacing (3 mm) and minimum overhang area (1 mm²).

* Island support height and island contact spacing (1.5 mm each): reprint a lifted mini with the 0.04 mm gap and check the boots and hem.
