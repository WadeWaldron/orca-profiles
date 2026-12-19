# /// script
# requires-python = ">=3.12"
# dependencies = ["shapely~=2.1", "numpy>=1.26", "manifold3d>=3.3,<4"]
#
# [tool.orcaslicer.plugin]
# name = "Resin Style Supports"
# description = "Resin-style point supports for FDM overhangs in OrcaSlicer 2.5.3, based on Resin Supports by Gartov. USE: In Process settings, add Resin Style Supports under Slicing Pipeline Plugin (not G-code post-processing). Turn native Enable support off. Slice and check Preview under model wall line types, not Support: pins use the model's filament and extrusion settings. CONFIGURE: Plugins > Config > Resin Style Supports for global settings, or Process > Plugin Configuration > Configure for a process override. Hover over a setting for its range and default. All support settings, including threshold angle, support/object xy distance and on build plate only, are set here, not in OrcaSlicer. Click Save settings, then re-slice. SEPARATE PART EXPORT: when enabled, writes the model and pins as two parts to a new .3mf at an absolute path instead of adding pins to the slice. Requires one object, one model part, one instance, and a non-belt printer without raft or support modifiers."
# author = "Wade Waldron, based on Resin Supports by Gartov"
# version = "2.2.0"
# type = "slicing-pipeline"
# ///
"""Resin Style Supports for OrcaSlicer 2.5.3.

Copyright (C) 2026 Wade Waldron (Resin Style Supports changes).
Copyright (C) 2026 Gartov (OrcaSlicer adaptation).
Original plugin: https://github.com/danigt91/Gartov.OrcaSlicer.Plugin.ResinSupports
Upstream pin support generator: Stavros Kasidis and BambuStudio contributors.
https://github.com/stavroskasidis/BambuStudio-ResinSupports/blob/b1f8822b9aeabdca6b5fb2de682e0d9da64ca5af/src/libslic3r/Support/PinSupport.cpp
Modified by Gartov as a Python port for OrcaSlicer (2026-12-01).
Modified as Resin Style Supports (2026-12-16): contact spacing, overhang regions,
mini pillars and contact shape changes. See resin_style_supports_design.md.
SPDX-License-Identifier: AGPL-3.0-only

You may redistribute and/or modify this program under the GNU Affero General
Public License, version 3. It is provided without any warranty. See the
accompanying LICENSE or https://www.gnu.org/licenses/agpl-3.0.html.
"""

import json
import math
from bisect import bisect_left, bisect_right
from collections import defaultdict
from dataclasses import dataclass
from html import escape
from io import BytesIO
from itertools import product
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZIP_DEFLATED, ZipFile

import shapely
import numpy as np
import orca
from shapely.geometry import Point, Polygon, box
from shapely.ops import polylabel


_NUMBERS = {
    "contact_spacing": (3.0, 0.2, 50),
    "min_overhang_area": (1.0, 0, 100),
    "threshold_angle": (30, 1, 89),
    "island_support_height": (1.5, 0, 20),
    "island_contact_spacing": (1.5, 0.2, 50),
    "tip_diameter": (0.8, 0.1, 5),
    "tip_length": (1.0, 0, 20),
    "max_mini_pillar_length": (4.0, 0, 20),
    "mini_pillar_diameter": (0.8, 0.2, 5),
    "pillar_diameter": (1.2, 0.2, 10),
    "foot_diameter": (8.0, 0, 30),
    "foot_height": (1.0, 0, 10),
    "max_branch_length": (10.0, 0, 100),
    "max_tips_per_pillar": (8, 1, 50),
    "vertical_contact_gap_layers": (1, 0, 10),
    "xy_distance": (0.3, 0, 5),
}
_FLAGS = {
    "on_build_plate_only": True,
    "export_separate_parts": False,
}
_WHOLE_NUMBERS = ("max_tips_per_pillar", "vertical_contact_gap_layers")
_DEFAULTS = {key: limits[0] for key, limits in _NUMBERS.items()}
_DEFAULTS.update(_FLAGS)
_DEFAULTS["pillar_bracing"] = "zigzag"
_DEFAULTS["separate_part_3mf_path"] = ""

_LANDING_MM = 1.5  # pillars on the model: taper from tip to pillar diameter over this height
_MIN_PATCH_AREA = 1e-3  # mm²: smaller overhang patches (that aren't islands) are slicing noise
_COVERAGE_PART = 0.25  # uncovered parts smaller than (this × spacing)² are ignored

_HELP = {
    'contact_spacing': 'Target 3D distance between contacts, whatever the layer height or nozzle. Every part of an overhang ends up within about this distance of a contact.',
    'min_overhang_area': 'Overhangs smaller than this, seen from above, get no contacts. Islands that start in mid-air always get one. Zero turns this off.',
    'island_support_height': 'How far above the lowest point of an island (a piece that starts in mid-air, like a boot or the hem of a lifted figure) its underside gets dense support, whatever the angle. Zero turns island support off.',
    'island_contact_spacing': 'Distance between contacts under an island, within the island support height. Measured from above.',
    'tip_diameter': 'Diameter where a tapered pin touches the model: the top layer of a tip and the bottom layer of a pillar standing on the model. Must not exceed the pillar diameter. Too narrow for the extrusion width and it may not print.',
    'tip_length': 'Vertical length of the tip, which narrows from the pillar diameter to the tip diameter. Zero turns the taper off.',
    'max_mini_pillar_length': 'Supports from the model to the model this short or shorter print as a straight mini pillar with no taper or branches. Zero means they are always tapered pillars.',
    'mini_pillar_diameter': 'Diameter of mini pillars. Around two extrusion widths prints reliably and is easy to clip.',
    'pillar_diameter': 'Diameter of pillars, branches and braces. Keep this at least as large as the tip diameter.',
    'foot_diameter': 'Diameter of the flared foot on pillars that stand on the bed. At or below the pillar diameter there is no flare.',
    'foot_height': 'Height over which the bed foot narrows to the pillar diameter. Zero turns the flare off.',
    'max_branch_length': 'Longest angled branch from a contact to a pillar, and the farthest apart two pillars can be and still get braced. Zero means vertical pillars only, with no bracing.',
    'max_tips_per_pillar': 'Most contacts one pillar can carry, counting its own. Whole numbers only.',
    'threshold_angle': 'Overhangs steeper than this, measured from vertical, get contacts. Same meaning as OrcaSlicer\'s Threshold angle, but set only here.',
    'vertical_contact_gap_layers': 'Number of empty layers between the tip and the model above it. Zero means tips touch the model. One layer snaps off cleanly on minis.',
    'xy_distance': 'Horizontal gap kept between the model and pillars, branches and braces. Tips and mini pillars only have to stay out of the model itself.',
    'on_build_plate_only': 'On: all supports stand on the bed, with nothing standing on the model (no mini pillars). Off: supports may also stand on the model when no route to the bed works.',
}

_ARTWORK = '''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 640 360" width="640" height="360"
role="img" aria-label="Two tapered pins supporting a layered overhang">
<rect width="640" height="360" rx="24" fill="#182827"/>
<path d="M94 300H546M130 314H510" fill="none" stroke="#52716b" stroke-width="3" stroke-linecap="round"/>
<path d="M236 277 253 260V173L263 150 273 173V260L290 277Z
M379 277 396 260V173L406 150 416 173V260L433 277Z" fill="#60dbc0"/>
<path d="M270 236 399 197" stroke="#60dbc0" stroke-width="13"/>
<path d="M270 237 399 198" stroke="#182827" stroke-width="2" opacity=".35"/>
<path d="M138 62H504V145H197V277H138Z" fill="#f2bd77"/>
<path d="M138 83H504M138 104H504M138 125H504M138 146H197M138 167H197
M138 188H197M138 209H197M138 230H197M138 251H197" stroke="#a96536" stroke-width="3"/>
<path d="M124 277H516" stroke="#9fbbb1" stroke-width="5" stroke-linecap="round"/>
</svg>'''


_BRACING_ROW = '<label title="Choose how nearby pillars are connected: Cross adds both diagonals; Zigzag alternates a single diagonal; Dynamic uses Cross when at least three spans fit and Zigzag otherwise; None adds no braces. Default: Zigzag. Braces that hit the model are skipped.">Pillar bracing<select name="pillar_bracing" title="Choose how nearby pillars are connected: Cross adds both diagonals; Zigzag alternates a single diagonal; Dynamic uses Cross when at least three spans fit and Zigzag otherwise; None adds no braces. Default: Zigzag. Braces that hit the model are skipped.">\n<option value="cross">Cross</option><option value="zigzag">Zigzag</option><option value="dynamic">Dynamic</option>\n<option value="none">None</option></select></label>'
_EXPORT_ROWS = '<label><span>Export pins as a separate part</span><input type="checkbox" name="export_separate_parts" title="Off (default): generate pins in the same model part. On: export the model and pins as two selectable parts in one 3MF instead of adding pins to the slice."></label>\n<label><span>3MF export path</span><input type="text" name="separate_part_3mf_path" title="Default: blank. When separate part export is on, enter an absolute path to a new .3mf file in an existing folder. Existing files are never overwritten."></label>'


def _config_html():
        groups = (
                ('Contacts', (('contact_spacing', 'Contact spacing', 'mm'),
                              ('min_overhang_area', 'Minimum overhang area', 'mm²'),
                              ('threshold_angle', 'Threshold angle', 'deg'),
                              ('tip_diameter', 'Tip diameter', 'mm'),
                              ('tip_length', 'Tip length', 'mm'),
                              ('vertical_contact_gap_layers', 'Vertical contact gap', 'layers'))),
                ('Islands', (('island_support_height', 'Island support height', 'mm'),
                             ('island_contact_spacing', 'Island contact spacing', 'mm'))),
                ('Pillars', (('pillar_diameter', 'Pillar diameter', 'mm'),
                             ('foot_diameter', 'Foot diameter', 'mm'),
                             ('foot_height', 'Foot height', 'mm'),
                             (None, _BRACING_ROW, 'html'),
                             ('xy_distance', 'Support/object xy distance', 'mm'),
                             ('on_build_plate_only', 'On build plate only', None))),
                ('Mini pillars', (('max_mini_pillar_length', 'Maximum mini pillar length', 'mm'),
                                  ('mini_pillar_diameter', 'Mini pillar diameter', 'mm'))),
                ('Branches', (('max_branch_length', 'Maximum branch length', 'mm'),
                              ('max_tips_per_pillar', 'Maximum tips per pillar', ''))),
                ('Other', ((None, _EXPORT_ROWS, 'html'),)),
        )
        sections = []
        for title, fields in groups:
                rows = []
                for key, label, unit in fields:
                        if unit == 'html':
                                rows.append(label)
                                continue
                        if unit is None:
                                help_text = escape(f'{_HELP[key]} Default: {"on" if _FLAGS[key] else "off"}.')
                                rows.append(f'<label title="{help_text}"><span>{label}</span>'
                                            f'<input type="checkbox" name="{key}" title="{help_text}"></label>')
                                continue
                        default, minimum, maximum = _NUMBERS[key]
                        step = '1' if key in _WHOLE_NUMBERS else 'any'
                        suffix = f' {unit}' if unit else ''
                        help_text = escape(f'{_HELP[key]} Range: {minimum} to {maximum}{suffix}. Default: {default}{suffix}.')
                        rows.append(f'<label title="{help_text}"><span>{label} <small>{unit}</small></span>'
                                    f'<input title="{help_text}" type="number" name="{key}" value="{default}" min="{minimum}" '
                                    f'max="{maximum}" step="{step}" required></label>')
                sections.append(f'<fieldset><legend>{title}</legend>{"".join(rows)}</fieldset>')
        return '''<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Resin Style Supports</title>
<style>:root{color-scheme:light dark;accent-color:#008776}*{box-sizing:border-box}
body{margin:12px;font:14px 'Segoe UI',sans-serif}form{max-width:35rem}fieldset{border:0;padding:0;margin:0 0 1rem;min-width:0}
legend{font-weight:600;padding:0 0 5px;border-bottom:1px solid GrayText;width:100%}
label{display:grid;grid-template-columns:minmax(0,1fr) minmax(5rem,28%);gap:.6rem;align-items:center;margin:.45rem 0}
small{color:GrayText}input,select,button{font:inherit;padding:.25rem .4rem}input,select{width:100%;min-width:0}
input[type=checkbox]{width:auto;justify-self:end}.actions{display:flex;gap:.45rem;flex-wrap:wrap}
header{display:flex;align-items:center;gap:.75rem;margin-bottom:1rem}
header svg{width:96px;height:54px;flex:none}h1{font-size:1.15rem;line-height:1.25;margin:0}header small{display:block;margin-top:.2rem}
output{display:block;margin:.5rem 0}output:empty{display:none}</style></head><body>
<header>''' + _ARTWORK + '''<div><h1>Resin Style Supports</h1><small>based on Resin Supports by Gartov</small></div></header>
<form id="settings">''' + ''.join(sections) + '''
<div class="actions"><button type="button" id="save">Save settings</button><button type="button" id="defaults">Load plugin defaults</button>
<button type="button" id="restore">Restore inherited settings</button></div><output role="status" id="status"></output></form>
<p>Copyright &copy; 2026 Wade Waldron (Resin Style Supports changes). Copyright &copy; 2026 Gartov (OrcaSlicer adaptation). Based on the work of Stavros Kasidis and BambuStudio contributors.
You may redistribute this plugin under the <a href="https://www.gnu.org/licenses/agpl-3.0.html">GNU AGPL v3</a>.
It comes with no warranty.</p>
<script>const defaults=''' + json.dumps(_DEFAULTS) + ''';
const form=document.querySelector('form'), statusText=document.querySelector('output'), api=window.orca;
const exportParts=form.elements.namedItem('export_separate_parts'), exportPath=form.elements.namedItem('separate_part_3mf_path');
let pending=null, saveTimeout=null, readOnly=true;
function show(values){for(const [key,fallback] of Object.entries(defaults)){
    const field=form.elements.namedItem(key), value=values[key] ?? fallback;
    if(field.type==='checkbox')field.checked=value;else field.value=value;
}}
function syncConditionalFields(){exportPath.disabled=readOnly || !exportParts.checked;exportPath.required=exportParts.checked;}
function lock(locked){for(const field of form.querySelectorAll('input,select,button'))field.disabled=locked;syncConditionalFields();}
lock(true);
api.onConfig(config=>{const values={...defaults,...config}, context=api.getContext();
    readOnly=!!context.readOnly;lock(readOnly);
    if(pending){
        const confirmed=Object.keys(defaults).every(key=>values[key]===pending[key]);
        clearTimeout(saveTimeout);pending=null;
        if(!confirmed && !readOnly){statusText.textContent='OrcaSlicer did not return the submitted settings. Check the dialog for an error and try again.';return;}
        statusText.textContent=context.scope==='preset'?'Applied to the current process. Save the process preset in OrcaSlicer to keep these changes.':'Global settings saved.';
    }
    show(values);syncConditionalFields();
    if(readOnly)statusText.textContent='Read-only configuration.';
});
form.oninput=()=>{syncConditionalFields();statusText.textContent='';};
document.querySelector('#save').onclick=()=>{
    if(readOnly)return;
    if(!form.reportValidity()){statusText.textContent='Check the highlighted field before saving.';return;}
    const values={};for(const key of Object.keys(defaults)){const field=form.elements.namedItem(key);
        values[key]=field.type==='checkbox'?field.checked:field.type==='number'?field.valueAsNumber:field.value;}
    if(values.tip_diameter>values.pillar_diameter){statusText.textContent='Tip diameter must not exceed pillar diameter.';
        form.elements.namedItem('tip_diameter').focus();return;}
    clearTimeout(saveTimeout);pending=values;statusText.textContent='Saving...';
    saveTimeout=setTimeout(()=>{if(pending)statusText.textContent='Save not confirmed. Check the OrcaSlicer dialog for an error before closing.';},5000);
    api.saveConfig(values);
};
document.querySelector('#defaults').onclick=()=>{show(defaults);syncConditionalFields();statusText.textContent='Defaults loaded. Save settings to apply.';};
document.querySelector('#restore').onclick=()=>{clearTimeout(saveTimeout);pending=null;statusText.textContent='';api.restoreDefaults();};</script></body></html>'''


def _settings(raw):
    values = json.loads(raw or "{}")
    if not isinstance(values, dict):
        raise ValueError("Pin configuration must be a JSON object")
    settings = _DEFAULTS.copy()
    for key, (default, low, high) in _NUMBERS.items():
        value = values.get(key, default)
        if type(value) not in (int, float) or not math.isfinite(value) or not low <= value <= high:
            raise ValueError(f"{key} must be a number from {low} to {high}")
        settings[key] = value
    for key in _FLAGS:
        value = values.get(key, settings[key])
        if not isinstance(value, bool):
            raise ValueError(f"{key} must be true or false")
        settings[key] = value
    for key in _WHOLE_NUMBERS:
        if int(settings[key]) != settings[key]:
            raise ValueError(f"{key} must be a whole number")
        settings[key] = int(settings[key])
    key = "pillar_bracing"
    mode = values.get(key, settings[key])
    if mode not in ("cross", "zigzag", "dynamic", "none"):
        raise ValueError(f"{key} must be cross, zigzag, dynamic or none")
    settings[key] = mode
    if settings["tip_diameter"] > settings["pillar_diameter"]:
        raise ValueError("Tip diameter must not be larger than the pillar diameter")
    destination = values.get('separate_part_3mf_path', '')
    if not isinstance(destination, str):
        raise ValueError('3MF export path must be text')
    destination = destination.strip()
    if settings['export_separate_parts'] and (not Path(destination).is_absolute()
                                              or Path(destination).suffix.lower() != '.3mf'):
        raise ValueError('Enter an absolute path to a new .3mf file')
    settings['separate_part_3mf_path'] = destination
    return settings


@dataclass(frozen=True)
class _Slice:
    bottom: float
    top: float
    solid: object

    @property
    def middle(self):
        return (self.bottom + self.top) * 0.5


class _Cancelled(Exception):
    pass


def _check(cancelled):
    if cancelled():
        raise _Cancelled


def _parts(shape, kind):
    if shape.is_empty:
        return
    if shape.geom_type == kind:
        yield shape
    elif hasattr(shape, "geoms"):
        for part in shape.geoms:
            yield from _parts(part, kind)


@dataclass
class _Patch:
    """Part of one layer that overhangs the layer below."""
    index: int
    shape: object
    island: bool  # the whole island starts here, with nothing below it
    reach: float  # how far a layer may overhang the one below without support


def _inside_point(shape):
    """The point deepest inside a polygon (its pole of inaccessibility)."""
    try:
        point = polylabel(shape, tolerance=0.01)
    except (ValueError, shapely.errors.ShapelyError):
        point = shape.representative_point()
    if point.is_empty:
        point = shape.representative_point()
    return point.x, point.y


def _axis(low, high, step):
    """Grid positions `step` apart, centred on [low, high]."""
    count = math.floor((high - low) / step) + 1
    return (low + high - (count - 1) * step) / 2 + step * np.arange(count)


def _overhang_tangent(threshold):
    """tan of the steepest slope that still needs support (0 means OrcaSlicer's auto: use 30°)."""
    return math.tan(math.radians(min(89, threshold + 1) if threshold > 0 else 30))


def _overhang_patches(layers, threshold, cancelled):
    tangent = _overhang_tangent(threshold)
    for index in range(1, len(layers)):
        _check(cancelled)
        lower, upper = layers[index - 1:index + 1]
        if upper.solid.is_empty or upper.solid.equals(lower.solid):
            continue
        reach = (upper.middle - lower.middle) / tangent
        for island in _parts(upper.solid, "Polygon"):
            overlap = island.intersection(lower.solid)
            if overlap.area == 0:
                nearby = lower.solid.intersection(island.envelope.buffer(2 * reach)) if reach > 0 else None
                if nearby is None or nearby.is_empty or island.distance(nearby) > reach:
                    yield _Patch(index, island, True, reach)
                    continue
                # starts within overhang reach of the layer below: it prints off that wall, not in mid-air
                overlap = nearby
            for part in _parts(island.difference(overlap.buffer(reach)), "Polygon"):
                if part.area >= _MIN_PATCH_AREA:
                    yield _Patch(index, part, False, reach)


def _link_distance(reach):
    """Patches on neighbouring layers this close belong to the same overhang region."""
    return 1.5 * reach + 0.01


def _regions(patches, cancelled):
    """Group patches that touch across neighbouring layers into overhang regions."""
    parent = list(range(len(patches)))

    def root(item):
        while parent[item] != item:
            parent[item] = parent[parent[item]]
            item = parent[item]
        return item

    by_layer = defaultdict(list)
    for number, patch in enumerate(patches):
        by_layer[patch.index].append(number)
    for index, current in by_layer.items():
        previous = by_layer.get(index - 1)
        if not previous:
            continue
        _check(cancelled)
        tree = shapely.STRtree([patches[number].shape for number in previous])
        distance = _link_distance(max(patches[number].reach for number in current))
        pairs = tree.query([patches[number].shape for number in current], predicate='dwithin', distance=distance)
        for mine, theirs in pairs.T:
            first, second = root(current[mine]), root(previous[theirs])
            if first != second:
                parent[first] = second
    groups = defaultdict(list)
    for number, patch in enumerate(patches):
        groups[root(number)].append(patch)
    return sorted(groups.values(), key=lambda region: min(patch.index for patch in region))


def _sample(layers, settings, threshold, cancelled):
    """Contacts as (layer index, (x, y)).

    1. Group overhang patches into regions across layers.
    2. Islands that start in mid-air always get a contact at their lowest point.
    3. Regions smaller than the minimum area, seen from above, get nothing else.
    4. Other regions get a contact at their lowest point, then one grid at the contact spacing.
    5. Any part of a region still more than one spacing from a contact gets one more, until covered.
    6. The bottom of each island, up to the island support height, gets contacts at the island spacing.
    """
    spacing = settings['contact_spacing']
    tip = settings['tip_diameter']
    patches = list(_overhang_patches(layers, threshold, cancelled))
    regions = _regions(patches, cancelled)
    contacts = []
    occupied = defaultdict(list)

    def cell(point):
        return tuple(math.floor(value / spacing) for value in point)

    def crowded(point, distance):
        col, row, level = cell(point)
        return any(math.dist(point, other) < distance
                   for dx, dy, dz in product((-1, 0, 1), repeat=3)
                   for other in occupied.get((col + dx, row + dy, level + dz), ()))

    def add(index, xy, distance):
        """Keep a contact unless another is closer than `distance` in 3D."""
        point = (xy[0], xy[1], layers[index].bottom)
        if distance and crowded(point, distance):
            return False
        occupied[cell(point)].append(point)
        contacts.append((index, xy))
        return True

    starts = [patch for region in regions for patch in region if patch.island]
    for patch in starts:
        add(patch.index, _inside_point(patch.shape), tip)

    for region in regions:
        _check(cancelled)
        shapes = [patch.shape for patch in region]
        tolerance = _link_distance(max(patch.reach for patch in region))
        footprint = shapely.union_all(shapes).buffer(tolerance).buffer(-tolerance)
        if footprint.is_empty or footprint.area < settings['min_overhang_area']:
            continue
        tree = shapely.STRtree(shapes)

        def locate(xy):
            """Lowest layer of this region with a patch at xy."""
            hits = tree.query(Point(xy), predicate='dwithin', distance=tolerance)
            return min((region[hit].index for hit in hits), default=None)

        mine = [_inside_point(patch.shape) for patch in region if patch.island]
        if not mine:
            lowest = min(patch.index for patch in region)
            patch = max((patch for patch in region if patch.index == lowest), key=lambda patch: patch.shape.area)
            xy = _inside_point(patch.shape)
            if add(patch.index, xy, tip):
                mine.append(xy)

        left, low, right, high = footprint.bounds
        xs, ys = np.meshgrid(_axis(left, right, spacing), _axis(low, high, spacing))
        xs, ys = xs.ravel(), ys.ravel()
        inside = shapely.contains_xy(footprint, xs, ys)
        for xy in zip(xs[inside].tolist(), ys[inside].tolist()):
            index = locate(xy)
            if index is not None and add(index, xy, spacing):
                mine.append(xy)

        reach = [Point(xy).buffer(spacing, quad_segs=8) for xy in mine]
        uncovered = footprint.difference(shapely.union_all(reach)) if reach else footprint
        smallest = (_COVERAGE_PART * spacing) ** 2
        for attempt in range(10000):
            parts = [part for part in _parts(uncovered, 'Polygon') if part.area >= smallest]
            if not parts:
                break
            if attempt % 64 == 0:
                _check(cancelled)
            xy = _inside_point(max(parts, key=lambda part: part.area))
            index = locate(xy)
            if index is not None:
                add(index, xy, 0)
            uncovered = uncovered.difference(Point(xy).buffer(spacing, quad_segs=8))

    steep = set()
    if settings['island_support_height'] > 0:
        _island_contacts(layers, patches, contacts, add, steep, settings, threshold, cancelled)
    return contacts, steep


@dataclass
class _Band:
    """The bottom of an island, followed up through its island support height."""
    shape: object  # its polygons on the current layer
    start: int  # layer index of its lowest point
    last: int  # last layer index it covers
    seen: object  # everything it covers, seen from above
    history: list  # (layer index, area first covered on that layer): where its underside is


def _island_contacts(layers, patches, contacts, add, steep, settings, threshold, cancelled):
    """Dense contacts under the bottom of each island, up to the island support height.

    Islands start in mid-air. Each is followed up through a short band; everything it covers there,
    seen from above, gets contacts at the island contact spacing on the underside below each spot.
    Existing contacts count. These often sit on steep slopes, so they're added to `steep`.
    """
    height = settings['island_support_height']
    spacing = settings['island_contact_spacing']
    tip = settings['tip_diameter']
    tangent = _overhang_tangent(threshold)
    smallest = (_COVERAGE_PART * spacing) ** 2
    starts = defaultdict(list)
    for patch in patches:
        if patch.island:
            starts[patch.index].append(patch.shape)

    def finish(band):
        footprint = band.seen
        if footprint.is_empty:
            return
        tree = [(index, shape) for index, shape in band.history]

        def locate(xy):
            point = Point(xy)
            return min((index for index, shape in tree if shape.distance(point) < 0.05), default=None)

        mine = [xy for index, xy in contacts
                if band.start <= index <= band.last and footprint.distance(Point(xy)) < 0.05]

        def place(xy):
            index = locate(xy)
            if index is not None and add(index, xy, tip):
                steep.add((index, xy))
            mine.append(xy)

        left, low, right, high = footprint.bounds
        xs, ys = np.meshgrid(_axis(left, right, spacing), _axis(low, high, spacing))
        xs, ys = xs.ravel(), ys.ravel()
        inside = shapely.contains_xy(footprint, xs, ys)
        for xy in zip(xs[inside].tolist(), ys[inside].tolist()):
            if all(math.dist(xy, other) >= spacing / 2 for other in mine):
                place(xy)
        reach = [Point(xy).buffer(spacing, quad_segs=8) for xy in mine]
        uncovered = footprint.difference(shapely.union_all(reach)) if reach else footprint
        for attempt in range(10000):
            parts = [part for part in _parts(uncovered, 'Polygon') if part.area >= smallest]
            if not parts:
                break
            if attempt % 64 == 0:
                _check(cancelled)
            xy = _inside_point(max(parts, key=lambda part: part.area))
            place(xy)
            uncovered = uncovered.difference(Point(xy).buffer(spacing, quad_segs=8))

    bands = []
    for index in range(1, len(layers)):
        if index % 32 == 0:
            _check(cancelled)
        if not bands and index not in starts:
            continue
        current = []
        if bands:
            layer = layers[index]
            lower = list(_parts(layers[index - 1].solid, 'Polygon'))
            tracked = [part for part in lower if any(part.intersects(band.shape) and
                                                     part.intersection(band.shape).area > 0.5 * part.area
                                                     for band in bands)]
            others = [part for part in lower if not any(part is mine for mine in tracked)]
            anchored = shapely.union_all(others) if others else None
            reach = (layer.middle - layers[index - 1].middle) / tangent
            ended = set(range(len(bands)))
            groups = {}  # band number -> group id
            members = defaultdict(list)  # group id -> parts
            fresh = iter(range(1, 1 << 30))
            for part in _parts(layer.solid, 'Polygon'):
                touching = [number for number, band in enumerate(bands) if band.shape.intersects(part)]
                if not touching:
                    continue
                if anchored is not None and part.distance(anchored) <= reach:
                    continue  # held by other model from here on: its band ends
                ids = {groups[number] for number in touching if number in groups}
                gid = min(ids) if ids else next(fresh)
                for other in ids - {gid}:  # merge groups joined by this part
                    members[gid].extend(members.pop(other))
                    for number, group in list(groups.items()):
                        if group == other:
                            groups[number] = gid
                for number in touching:
                    groups[number] = gid
                members[gid].append(part)
            for gid, parts in members.items():
                numbers = [number for number, group in groups.items() if group == gid]
                start = min(bands[number].start for number in numbers)
                if layer.bottom > layers[start].bottom + height + 1e-9:
                    continue  # past the band
                ended -= set(numbers)
                shape = shapely.union_all(parts)
                seen = shapely.union_all([bands[number].seen for number in numbers])
                history = [entry for number in numbers for entry in bands[number].history]
                new = shape.difference(seen)
                if new.area > _MIN_PATCH_AREA:
                    history.append((index, new))
                current.append(_Band(shape, start, index, seen.union(shape), history))
            for number in ended:
                finish(bands[number])
        for shape in starts.get(index, ()):
            current.append(_Band(shape, index, index, shape, [(index, shape)]))
        bands = current
    for band in bands:
        finish(band)


@dataclass
class _Member:
    start: tuple
    end: tuple
    bottom: float
    top: float
    neck: float = 0.0
    contact: bool = True
    foot: bool = False
    land: float = 0.0  # height above bottom that tapers onto the model (pillar on the model)
    thin: float = 0.0  # radius of a mini pillar; 0 = normal pillar
    touch: float = -1.0  # height at the top of a contact that may reach the model; < 0 = from the threshold

    def center(self, z):
        run = self.top - self.neck - self.bottom
        fraction = min(1.0, max(0.0, (z - self.bottom) / run)) if run > 0 else 1.0
        return tuple(start + (end - start) * fraction for start, end in zip(self.start, self.end))


@dataclass
class _Pillar:
    member: _Member
    tips: int = 1


class _Routes:
    def __init__(self, layers, settings, cancelled):
        self.layers = layers
        self.settings = settings
        self.cancelled = cancelled
        self.zs = [layer.middle for layer in layers]
        self.tops = [layer.top for layer in layers]
        self.ground = layers[0].bottom
        bounds = [layer.solid.bounds for layer in layers if not layer.solid.is_empty]
        self.envelope = None
        if bounds:
            left, low, right, high = zip(*bounds)
            self.envelope = box(min(left), min(low), max(right), max(high))
        self.keepouts = {}
        self.pillars = []
        self.cells = defaultdict(list)
        self.members = []
        self.accepted = 0
        self.rejected = 0
        self.lowest_missed_z = None

    def indices(self, member):
        ceilings = self.tops if member.contact else self.zs
        return range(bisect_left(self.zs, member.bottom), bisect_right(ceilings, member.top + 1e-8))

    def keepout(self, index):
        if index not in self.keepouts:
            solid = self.layers[index].solid
            gap = self.settings['xy_distance']
            shape = solid.buffer(gap) if gap and not solid.is_empty else solid
            shapely.prepare(shape)
            self.keepouts[index] = shape
        return self.keepouts[index]

    def clear(self, member):
        indices = self.indices(member)
        if not indices:
            return False
        for index in indices:
            if index % 64 == 0:
                _check(self.cancelled)
            if member.land and self.zs[index] < member.bottom + member.land:
                continue
            # only the very top of a contact may come closer to the model than the xy distance
            shape = self.layers[index].solid if self.touching(member, index) else self.keepout(index)
            if shapely.intersects_xy(shape, *member.center(self.zs[index])):
                return False
        return True

    def touching(self, member, index):
        """True on the top layers of a contact, where it may come right up to the model.

        That's the height over which the supported slope is still within the contact's radius:
        radius × tan(threshold). Below it, contacts keep the xy distance like any pillar.
        """
        if not member.contact:
            return False
        if member.touch >= 0:
            height = member.touch
        else:
            height = (member.thin or self.settings['tip_diameter'] / 2) * self.settings['overhang_tangent']
        return self.tops[index] > member.top - height - 1e-9

    def cell(self, xy):
        size = self.settings['max_branch_length'] or 1
        return tuple(math.floor(value / size) for value in xy)

    def neighbours(self, xy):
        span = self.settings['max_branch_length']
        if span <= 0:
            return []
        col, row = self.cell(xy)
        candidates = ((math.dist(xy, self.pillars[index].member.start), index)
                      for dx, dy in product((-1, 0, 1), repeat=2)
                      for index in self.cells.get((col + dx, row + dy), ()))
        return sorted(item for item in candidates if item[0] <= span)

    def attach(self, layer_index, xy, plate_only, touch=-1.0):
        cfg = self.settings
        top = self.layers[max(0, layer_index - cfg['vertical_contact_gap_layers'])].bottom
        neck = cfg['tip_length']
        for distance, index in self.neighbours(xy):
            trunk = self.pillars[index]
            if trunk.member.thin:
                continue  # thin columns don't carry branches
            if trunk.tips >= cfg['max_tips_per_pillar']:
                continue
            join = min(top - neck - distance, trunk.member.top - trunk.member.neck)
            if join <= trunk.member.bottom or math.hypot(distance, top - neck - join) > cfg['max_branch_length']:
                continue
            branch = _Member(trunk.member.start, xy, join, top, neck, touch=touch)
            if self.clear(branch):
                trunk.tips += 1
                self.members.append(branch)
                return True

        bottom = self.ground
        for index in range(layer_index - 1, -1, -1):
            if index % 64 == 0:
                _check(self.cancelled)
            if shapely.intersects_xy(self.layers[index].solid, *xy):
                bottom = self.layers[index].top
                break
        on_bed = bottom == self.ground
        shaft = _Member(xy, xy, bottom, top, neck, foot=on_bed, land=0.0 if on_bed else _LANDING_MM, touch=touch)
        short = cfg['max_mini_pillar_length']
        if not on_bed and short and top - bottom <= short:
            shaft.thin = cfg['mini_pillar_diameter'] / 2
        if shaft.foot and self.clear(shaft):
            self.add_pillar(shaft)
            return True

        # Prefer an angled branch down to the bed; land on the model only as a last resort.
        reach = min(cfg['max_branch_length'] / math.sqrt(2), top - neck - self.zs[0])
        rings = 0 if reach <= 0 or self.envelope is None else \
            min(8, max(1, math.ceil(reach / cfg['pillar_diameter'])))
        for ring in range(1, rings + 1):
            distance = reach * ring / rings
            join = top - neck - distance
            for direction in range(12):
                _check(self.cancelled)
                angle = math.tau * direction / 12
                root = (xy[0] + distance * math.cos(angle), xy[1] + distance * math.sin(angle))
                if not shapely.intersects_xy(self.envelope, *root):
                    continue
                base = _Member(root, root, self.ground, join, contact=False, foot=True)
                branch = _Member(root, xy, join, top, neck, touch=touch)
                if self.clear(branch) and self.clear(base):
                    self.add_pillar(base)
                    self.members.append(branch)
                    return True

        if not shaft.foot and not plate_only:
            # keep supports on the model a contact spacing apart, seen from above, so tight gaps don't fill solid
            crowded = any(math.dist(xy, other.member.start) < cfg['contact_spacing']
                          for other in self.pillars if other.member.land)
            if not crowded and self.clear(shaft):
                self.add_pillar(shaft)
                return True
        return False

    def route(self, index, xy, plate_only, touch=-1.0):
        if self.attach(index, xy, plate_only, touch):
            self.accepted += 1
            return True
        self.rejected += 1
        height = self.layers[index].bottom
        if self.lowest_missed_z is None or height < self.lowest_missed_z:
            self.lowest_missed_z = height
        return False

    def add_pillar(self, shaft):
        self.cells[self.cell(shaft.start)].append(len(self.pillars))
        self.pillars.append(_Pillar(shaft))
        self.members.append(shaft)

    def brace(self):
        cfg = self.settings
        mode = cfg['pillar_bracing']
        if mode == 'none':
            return
        for index, pillar in enumerate(self.pillars):
            _check(self.cancelled)
            first = pillar.member
            if first.land:
                continue  # no bracing on model-anchored pillars
            for distance, other in self.neighbours(first.start):
                if other >= index or distance < cfg['pillar_diameter']:
                    continue
                second = self.pillars[other].member
                if second.land:
                    continue
                low = max(first.bottom, second.bottom) + cfg['foot_height']
                high = min(first.top, second.top) - cfg['tip_length']
                count = math.floor((high - low) / distance)
                if count < 1:
                    continue
                crossed = mode == 'cross' or (mode == 'dynamic' and count >= 3)
                start, end = first.start, second.start
                for step in range(count):
                    bottom = low + step * distance
                    for source, target in ((start, end), (end, start)) if crossed else ((start, end),):
                        member = _Member(source, target, bottom, bottom + distance, contact=False)
                        if self.clear(member):
                            self.members.append(member)
                    start, end = end, start
                break

    def sections(self):
        cfg = self.settings
        shaft = cfg['pillar_diameter'] / 2
        tip = cfg['tip_diameter'] / 2
        base = max(shaft, cfg['foot_diameter'] / 2)
        foot_height = cfg['foot_height']
        if self.envelope is None or not self.members:
            return {}
        starts = defaultdict(list)
        ends = defaultdict(list)
        for number, member in enumerate(self.members):
            indices = self.indices(member)
            starts[indices.start].append(number)
            ends[indices.stop].append(number)
        active = {}
        result = {}
        for index, z in enumerate(self.zs):
            _check(self.cancelled)
            for number in ends[index]:
                active.pop(number, None)
            for number in starts[index]:
                active[number] = self.members[number]
            if not active:
                continue
            layer_top = self.tops[index]
            layer_bottom = self.layers[index].bottom
            discs = []
            landings = []
            tips = []
            for number, member in enumerate(active.values()):
                if number % 128 == 0:
                    _check(self.cancelled)
                touching = self.touching(member, index)
                if member.thin:
                    # mini pillar: straight column; touches the model only at its two ends
                    on_model = touching or (member.land and z < member.bottom + member.land)
                    (tips if on_model else discs).append(Point(member.center(z)).buffer(member.thin, quad_segs=8))
                    continue
                radius = shaft
                if member.foot and foot_height > 0 and z < member.bottom + foot_height:
                    radius += (base - shaft) * (1.0 - max(0.0, z - member.bottom) / foot_height)
                if member.contact and member.neck > 0:
                    # measured at the layer's top, so the top layer of a tip is exactly the tip diameter
                    below = member.top - min(layer_top, member.top)
                    if below < member.neck:
                        radius = min(radius, tip + (shaft - tip) * below / member.neck)
                if member.land and z < member.bottom + member.land:
                    # taper onto the model, measured at the layer's bottom so the first layer is the tip diameter
                    radius = min(radius, tip + (shaft - tip) * max(0.0, layer_bottom - member.bottom) / member.land)
                    if radius > 0:
                        landings.append(Point(member.center(z)).buffer(radius, quad_segs=8))
                    continue
                if touching:
                    tips.append(Point(member.center(z)).buffer(radius, quad_segs=8))
                    continue
                discs.append(Point(member.center(z)).buffer(radius, quad_segs=8))
            added = shapely.union_all(discs).intersection(self.envelope).difference(self.keepout(index))
            if tips:
                solid = self.layers[index].solid
                tip_shape = shapely.union_all(tips).intersection(self.envelope)
                if not solid.is_empty:
                    tip_shape = tip_shape.difference(solid)
                added = shapely.union_all([added, tip_shape])
            if landings:
                added = shapely.union_all([added, *landings]).intersection(self.envelope)
            if not added.is_empty:
                result[index] = added
        return result


def _plan(layers, settings, threshold, plate_only, cancelled):
    """Route every contact, highest first, then brace."""
    settings = dict(settings, overhang_tangent=_overhang_tangent(threshold))
    routes = _Routes(layers, settings, cancelled)
    contacts, steep = _sample(layers, settings, threshold, cancelled)
    for index, xy in sorted(contacts, key=lambda item: -item[0]):
        _check(cancelled)
        # island contacts often sit on steep slopes: the whole tip may come up to the model there
        touch = settings['tip_length'] if (index, xy) in steep else -1.0
        routes.route(index, xy, plate_only, touch)
    routes.brace()
    return routes


def _read_solid(layer, unit):
    shapes = []
    for island in layer.lslices():
        shell = island.contour.as_array() * unit
        holes = [hole.as_array() * unit for hole in island.holes]
        shape = Polygon(shell, holes)
        shapes.extend(_parts(shape if shape.is_valid else shapely.make_valid(shape), 'Polygon'))
    return shapely.union_all(shapes)


def _host_islands(shape, unit):
    def ring(coords):
        return np.rint(np.asarray(coords)[:-1] / unit).astype(np.int64)

    return [orca.host.ExPolygon(ring(part.exterior.coords), [ring(hole.coords) for hole in part.interiors])
            for part in _parts(shapely.set_precision(shape, unit), 'Polygon')]


def _pin_mesh(layers, sections, unit, cancelled):
    from manifold3d import CrossSection, Error, FillRule, Manifold, OpType

    slabs = []
    for index, shape in sections.items():
        _check(cancelled)
        rings = [np.asarray(ring.coords)[:-1] for polygon in _parts(
            shapely.orient_polygons(shapely.set_precision(shape, unit)), 'Polygon')
                 for ring in (polygon.exterior, *polygon.interiors)]
        if rings:
            layer = layers[index]
            slab = CrossSection(rings, FillRule.Positive).extrude(layer.top - layer.bottom)
            if not slab.is_empty():
                slabs.append(slab.translate((0, 0, layer.bottom)))
    mesh = Manifold.batch_boolean(slabs, OpType.Add)
    _check(cancelled)
    if mesh.status() != Error.NoError or mesh.is_empty():
        raise ValueError('Could not build a solid support mesh from the pin contours')
    result = mesh.to_mesh64()
    return result.vert_properties[:, :3], result.tri_verts


def _model_mesh(obj, model, unit):
    instances = model.instances()
    volumes = [volume for volume in model.volumes() if volume.is_model_part()]
    if len(instances) != 1 or len(volumes) != 1 or len(model.volumes()) != 1:
        raise ValueError('Separate part export requires one model part and one instance')
    volume = volumes[0]
    mesh = volume.mesh()
    vertices = mesh.vertices()
    faces = mesh.triangles()
    volume_matrix = volume.matrix()
    positions = vertices @ volume_matrix[:3, :3].T + volume_matrix[:3, 3]
    unshifted = positions @ instances[0].matrix()[:3, :3].T
    center = (unshifted.min(axis=0) + unshifted.max(axis=0)) / 2
    transform = obj.trafo()
    positions = positions @ transform[:3, :3].T + transform[:3, 3]
    positions[:, :2] -= np.rint(center[:2] / unit) * unit
    if np.linalg.det((transform @ volume_matrix)[:3, :3]) < 0:
        faces = faces[:, ::-1]
    return positions, faces


def _write_parts(destination, model, pins, cancelled):
    model_xml = ET.Element('model', xmlns='http://schemas.microsoft.com/3dmanufacturing/core/2015/02', unit='millimeter')
    resources = ET.SubElement(model_xml, 'resources')
    for object_id, name, (positions, faces) in (('1', 'Original model', model), ('2', 'Resin Style Supports', pins)):
        mesh = ET.SubElement(ET.SubElement(resources, 'object', id=object_id, name=name, type='model'), 'mesh')
        vertices = ET.SubElement(mesh, 'vertices')
        for index, (x_coord, y_coord, z_coord) in enumerate(positions):
            if index % 4096 == 0:
                _check(cancelled)
            ET.SubElement(vertices, 'vertex', x=str(x_coord), y=str(y_coord), z=str(z_coord))
        triangles = ET.SubElement(mesh, 'triangles')
        for index, (first, second, third) in enumerate(faces):
            if index % 4096 == 0:
                _check(cancelled)
            ET.SubElement(triangles, 'triangle', v1=str(first), v2=str(second), v3=str(third))
    assembly = ET.SubElement(resources, 'object', id='3', name='Model with resin supports', type='model')
    components = ET.SubElement(assembly, 'components')
    for object_id in ('1', '2'):
        ET.SubElement(components, 'component', objectid=object_id)
    ET.SubElement(ET.SubElement(model_xml, 'build'), 'item', objectid='3')
    output = BytesIO()
    with ZipFile(output, 'w', compression=ZIP_DEFLATED) as archive:
        archive.writestr('[Content_Types].xml',
                         '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                         '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                         '<Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/>'
                         '</Types>')
        archive.writestr('_rels/.rels',
                         '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                         '<Relationship Id="rel0" Target="/3D/3dmodel.model" '
                         'Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/></Relationships>')
        archive.writestr('3D/3dmodel.model', ET.tostring(model_xml, encoding='utf-8', xml_declaration=True))
    _check(cancelled)
    try:
        with Path(destination).open('xb') as stream:
            stream.write(output.getbuffer())
    except OSError as error:
        raise ValueError(f'Cannot write the 3MF export: {error}. Use a new filename in an existing writable folder.') from error


def _flag(value):
    return str(value).strip().lower() in ('true', '1')


class ResinPinSupports(orca.slicing.SlicingPipelineCapabilityBase):
    def __init__(self):
        super().__init__()
        self._warnings = []

    def get_name(self):
        return 'Resin Style Supports'

    def get_default_config(self):
        return _DEFAULTS.copy()

    def has_config_ui(self):
        return True

    def get_config_ui(self):
        return _config_html()

    def on_lifecycle_event(self, event, ctx):
        if event == orca.LifecycleEvent.SliceStarted:
            self._warnings.clear()
        elif event == orca.LifecycleEvent.SlicingJobComplete:
            warnings, self._warnings = self._warnings, []
            if warnings and ctx.code == orca.LifecycleEvtCode.Ok:
                ui = orca.host.ui
                ui.push_notification(ui.NotificationLevel.WarningNotificationLevel, '\n'.join(warnings))

    def execute(self, ctx):
        if ctx.step != orca.slicing.Step.posSlice or ctx.object is None:
            return orca.ExecutionResult.success()
        try:
            return self._slice(ctx, _settings(self.get_config()))
        except _Cancelled:
            return orca.ExecutionResult.skipped('Pin generation cancelled')
        except ValueError as error:
            return orca.ExecutionResult.failure(orca.PluginResult.FatalError, f'Resin Style Supports: {error}')

    def _slice(self, ctx, settings):
        obj = ctx.object
        _check(ctx.cancelled)
        destination = settings['separate_part_3mf_path'] if settings['export_separate_parts'] else ''
        if destination and (len(ctx.print.objects()) != 1 or _flag(ctx.config_value('belt_printer'))):
            raise ValueError('Separate part export requires one object on a non-belt printer')
        if _flag(obj.config_value('enable_support')):
            raise ValueError('Turn off native Enable support to avoid generating two sets of supports.')
        model = obj.model_object()
        if model.is_fdm_support_painted() or any(volume.is_support_modifier() for volume in model.volumes()):
            raise ValueError('This port cannot apply painted support masks or enforcer/blocker volumes. '
                             'Remove them or use native supports for this object.')
        host_layers = obj.layers()
        if len(host_layers) < 2:
            return orca.ExecutionResult.success()
        if abs(host_layers[0].print_z - host_layers[0].height) > 1e-5:
            raise ValueError('This port needs an object layer on the bed; rafts and elevated objects are unsupported.')
        unit = orca.slicing.unscale(1)
        layers = []
        for layer in host_layers:
            _check(ctx.cancelled)
            layers.append(_Slice(layer.print_z - layer.height, layer.print_z, _read_solid(layer, unit)))
        routes = _plan(layers, settings, settings['threshold_angle'], settings['on_build_plate_only'], ctx.cancelled)
        problems = []
        if routes.rejected:
            missing = (f'{routes.rejected} of {routes.accepted + routes.rejected} contacts could not be routed. '
                       f'Lowest missed underside: Z {routes.lowest_missed_z:.2f} mm.')
            if not routes.accepted:
                raise ValueError(f'{missing} No pins applied. Reorient or adjust the support settings.')
            problems.append(missing)
        warning = ''
        if problems:
            warning = (f'Resin Style Supports: incomplete coverage. {" ".join(problems)} Remaining pins were generated; '
                       'inspect these areas in Preview before printing.')
        sections = routes.sections()
        if not sections:
            if routes.accepted:
                raise ValueError('Contacts were routed, but no printable pin contours remain.')
            return orca.ExecutionResult.success('No pin supports required')
        if destination:
            original = _model_mesh(obj, model, unit)
            pins = _pin_mesh(layers, sections, unit, ctx.cancelled)
            _write_parts(destination, original, pins, ctx.cancelled)
            if warning:
                self._warnings.append(warning)
            return orca.ExecutionResult.success(f'Exported two separate parts to {destination}. {warning}'.rstrip())
        region_index = next((index for layer in host_layers for index, region in enumerate(layer.regions())
                             if not region.slices.empty()), None)
        pending = []
        for index, shape in sections.items():
            _check(ctx.cancelled)
            layer = host_layers[index]
            regions = layer.regions()
            if region_index is None or region_index >= len(regions):
                raise ValueError('No consistent print region for the pin material.')
            islands = _host_islands(shape, unit)
            if islands:
                pending.append((layer, regions[region_index], islands))
        _check(ctx.cancelled)
        if not pending:
            raise ValueError('No printable pin contours remain at the slicer coordinate precision.')
        for layer, region, islands in pending:
            region.slices.append(islands, orca.host.SurfaceType.stInternal)
            layer.make_slices()
        summary = f'{routes.accepted} contacts, {len(routes.pillars)} pillars, {len(pending)} layers with pins'
        if warning:
            self._warnings.append(warning)
            summary += f'. {warning}'
        return orca.ExecutionResult.success(summary)


@orca.plugin
class ResinPinPackage(orca.base):
    def register_capabilities(self):
        orca.register_capability(ResinPinSupports)