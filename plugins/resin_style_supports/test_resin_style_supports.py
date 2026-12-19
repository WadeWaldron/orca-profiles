"""Runs Resin Style Supports' planner on synthetic models, without OrcaSlicer.

    uv run --no-project --with shapely --with numpy python -I plugins/resin_style_supports/test_resin_style_supports.py

Each model is built as layers of shapely polygons. The `orca` module is stubbed, so only the
pure geometry code runs: sampling, routing and the per-layer pin sections.
"""
import importlib.util
import math
import sys
import types
from pathlib import Path

import shapely
from shapely.geometry import Point, box

orca = types.ModuleType('orca')
orca.slicing = types.SimpleNamespace(SlicingPipelineCapabilityBase=object)
orca.base = object
orca.plugin = lambda cls: cls
orca.register_capability = lambda cls: None
sys.modules['orca'] = orca

PLUGIN = Path(__file__).with_name('resin_style_supports.py')
spec = importlib.util.spec_from_file_location('resin_style_supports', PLUGIN)
plugin = importlib.util.module_from_spec(spec)
spec.loader.exec_module(plugin)


def disc(radius, x=0.0, y=0.0):
    return Point(x, y).buffer(radius, quad_segs=32)


def flared(z):
    """Pedestal r3, 16° flared underside r3 -> r10, cylinder r10, flat tab."""
    if z < 4:
        shape = disc(3)
    elif z < 6:
        shape = disc(3 + 7 * (z - 4) / 2)
    else:
        shape = disc(10)
    return shapely.union_all([shape, box(9, -2, 14, 2)]) if z > 7 else shape


def ledge(z):
    """Wide flat ledge on a single thin stem."""
    return disc(1) if z < 5 else disc(8)


def spike(z):
    """Downward cone, tip at Z 2, joining a floating plate at Z 8."""
    if z < 2:
        return None
    if z < 8:
        return disc(0.05 + 0.6 * (z - 2) / 6)
    return disc(8)


def arm_over_skirt(z):
    """A column with a skirt at Z 2 and an arm reaching out over it at Z 5."""
    shapes = [disc(2)]
    if 2 <= z < 3:
        shapes.append(disc(6))
    if 5 <= z < 6:
        shapes.append(box(0, -1, 8, 1))
    return shapely.union_all(shapes)


def tiny_bumps(z):
    """A column with 0.5 mm square bumps at several heights."""
    shapes = [disc(3)]
    for height in (2, 3, 4, 5):
        if height <= z < height + 0.5:
            shapes.append(box(2.9, -0.25, 3.4, 0.25))
    return shapely.union_all(shapes)


def crease(z):
    """A column with a small bump that starts 0.03 mm off its side at Z 4: prints off the wall."""
    shapes = [disc(3)]
    if 4 <= z < 4.5:
        shapes.append(box(3.03, -0.3, 3.6, 0.3))
    return shapely.union_all(shapes)


def wall_ledge(z):
    """A ledge at Z 4 sticking out from a column: contacts next to the column wall."""
    return disc(2) if z < 4 else disc(6)


def lifted_boot(z):
    """A column from the bed, and a boot that starts at a point at Z 2 in mid-air.

    The boot widens to 5 × 3 mm by Z 5 with steep (about 50°) sides, so no normal overhang
    contacts, rises as a 2 × 2 mm leg, and joins a body at Z 9.
    """
    if z >= 9:
        return box(-3, -3, 11, 3)
    shapes = [disc(2)]
    if 2 <= z < 5:
        grow = (z - 2) / 3
        shapes.append(box(8 - 0.05 - 2.45 * grow, -0.05 - 1.45 * grow, 8 + 0.05 + 2.45 * grow, 0.05 + 1.45 * grow))
    elif 5 <= z < 6:
        shapes.append(box(5.5, -1.5, 10.5, 1.5))
    elif 6 <= z:
        shapes.append(box(7, -1, 9, 1))
    return shapely.union_all(shapes)


def lifted_hem(z):
    """A lifted figure's hem: starts in mid-air at Z 2 and spreads gently to r 8 by Z 2.8, then a column."""
    if z < 2:
        return None
    if z < 2.8:
        return disc(0.05 + 7.95 * (z - 2) / 0.8)
    return disc(8) if z < 3.5 else disc(4)


MODELS = {
    'lifted boot': (lifted_boot, 11),
    'lifted hem': (lifted_hem, 6),
    'flared': (flared, 8),
    'ledge': (ledge, 6),
    'spike': (spike, 10),
    'arm over skirt': (arm_over_skirt, 6),
    'tiny bumps': (tiny_bumps, 6),
    'crease': (crease, 6),
    'wall ledge': (wall_ledge, 6),
}


def layers_for(model, height, layer):
    layers = []
    z = 0.0
    while z < height - 1e-9:
        shape = model(z + layer / 2)
        layers.append(plugin._Slice(z, z + layer, shape if shape is not None else shapely.Polygon()))
        z += layer
    return layers


BASELINE = {'xy_distance': 0.35, 'vertical_contact_gap_layers': 0}


def plan(model, height, layer, **overrides):
    settings = plugin._settings('{}')
    settings.update(BASELINE)  # keep counts comparable with earlier results
    settings.update(overrides)
    layers = layers_for(model, height, layer)
    routes = plugin._plan(layers, settings, 30, False, lambda: False)
    return layers, routes


def main():
    print(f"{'model':<16}{'layer':>6}{'routed':>8}{'dropped':>9}{'pillars':>9}")
    results = {}
    for name, (model, height) in MODELS.items():
        for layer in (0.04, 0.08, 0.2):
            layers, routes = plan(model, height, layer)
            sections = routes.sections()
            results[name, layer] = (layers, routes, sections)
            print(f'{name:<16}{layer:>6}{routes.accepted:>8}{routes.rejected:>9}{len(routes.pillars):>9}')

    failures = []

    def check(condition, message):
        if not condition:
            failures.append(message)

    for name in MODELS:
        counts = [results[name, layer][1].accepted + results[name, layer][1].rejected for layer in (0.04, 0.08, 0.2)]
        check(max(counts) <= max(2, 1.5 * min(counts)), f'{name}: contact count changes with layer height {counts}')

    layers, routes, sections = results['ledge', 0.04]
    check(routes.accepted >= 12, f'ledge: expected the 8 mm ledge to be covered, got {routes.accepted} contacts')

    layers, routes, sections = results['spike', 0.04]
    check(any(member.contact and abs(member.top - 2.0) < 1e-6 and math.dist(member.end, (0, 0)) < 0.1
              for member in routes.members), 'spike: the tip of the spike got no contact')

    def contacts_in(routes, low, high, left, right):
        return [member for member in routes.members if member.contact and low <= member.top < high
                and left <= member.end[0] <= right]

    layers, routes, sections = results['lifted boot', 0.04]
    _, plain = plan(lifted_boot, 11, 0.04, island_support_height=0)
    boot = contacts_in(routes, 1.9, 3.6, 5, 11)
    check(len(boot) >= 3, f'lifted boot: expected the boot spread over 3+ contacts, got {len(boot)}')
    check(len(contacts_in(plain, 1.9, 3.6, 5, 11)) == 1, 'lifted boot: with island support off the boot should keep 1 contact')
    above = len(contacts_in(routes, 3.6, 99, -99, 99)), len(contacts_in(plain, 3.6, 99, -99, 99))
    check(above[0] == above[1], f'lifted boot: contacts above the band changed with island support on {above}')

    layers, routes, sections = results['lifted hem', 0.04]
    spacing = plugin._settings('{}')['island_contact_spacing']
    hem = [member.end for member in contacts_in(routes, 1.9, 3.6, -99, 99)]
    far = max(min(math.dist((x, y), xy) for xy in hem)
              for x in range(-7, 8) for y in range(-7, 8) if math.hypot(x, y) <= 7.5)
    check(far <= spacing + 0.3, f'lifted hem: a spot under the hem is {far:.2f} mm from a contact, expected about {spacing}')

    for name, (model, height) in MODELS.items():
        if name.startswith('lifted') or name == 'spike':
            continue
        _, off = plan(model, height, 0.04, island_support_height=0)
        on = results[name, 0.04][1]
        check((on.accepted, on.rejected) == (off.accepted, off.rejected),
              f'{name}: island support changed a model with no islands')

    layers, routes, sections = results['tiny bumps', 0.04]
    check(routes.accepted + routes.rejected == 0, 'tiny bumps: bumps under the minimum area got contacts')

    layers, routes, sections = results['crease', 0.04]
    check(routes.accepted + routes.rejected == 0, 'crease: a bump starting just off the wall was treated as an island')

    # Only the top of a contact may come within the xy distance: radius × tan(threshold), threshold 30° here.
    gap = BASELINE['xy_distance']
    settings = plugin._settings('{}')

    def contact_height(member):
        if member.touch >= 0:  # island contact on a steep slope: the whole tip
            return member.touch
        radius = member.thin or settings['tip_diameter'] / 2
        return radius * plugin.math.tan(plugin.math.radians(31))
    for (name, layer), (layers, routes, sections) in results.items():
        for index, shape in sections.items():
            solid = layers[index].solid
            if solid.is_empty:
                continue
            close = shape.intersection(solid.buffer(gap - 0.02))
            if close.area < 1e-4:
                continue
            allowed = [Point(member.center(routes.zs[index])).buffer(settings['pillar_diameter'])
                       for member in routes.members if index in routes.indices(member)
                       and ((member.contact and routes.tops[index] > member.top - contact_height(member) - 1e-9)
                            or (member.land and routes.zs[index] < member.bottom + member.land))]
            stray = close.difference(shapely.union_all(allowed)) if allowed else close
            check(stray.area < 1e-3, f'{name} @ {layer}: pins within the xy distance of the model at Z '
                                     f'{layers[index].bottom:.2f} away from any contact ({stray.area:.4f} mm²)')

    # Vertical contact gap in layers: the tip stops that many whole layers below the contact.
    for layer in (0.04, 0.2):
        for gap_layers in (0, 1, 2):
            layers, routes = plan(MODELS['flared'][0], MODELS['flared'][1], layer, vertical_contact_gap_layers=gap_layers)
            bottoms = [item.bottom for item in layers]
            for member in routes.members:
                if member.contact:
                    index = min(range(len(bottoms)), key=lambda i: abs(bottoms[i] - member.top))
                    contact = index + gap_layers
                    check(abs(bottoms[index] - member.top) < 1e-6 and contact < len(layers)
                          and not layers[contact].solid.is_empty,
                          f'flared @ {layer}, gap {gap_layers}: tip top at Z {member.top:.3f} is not {gap_layers} '
                          f'whole layers below a contact')
                    break
    for raw, message in (('{"vertical_contact_gap_layers": 0.5}', 'a fractional gap'),
                         ('{"vertical_contact_gap_layers": 11}', 'a gap over the limit')):
        try:
            plugin._settings(raw)
            check(False, f'settings accepted {message}')
        except ValueError:
            pass
    defaults = plugin._settings('{}')
    check(defaults['vertical_contact_gap_layers'] == 1 and defaults['xy_distance'] == 0.3
          and defaults['threshold_angle'] == 30 and defaults['on_build_plate_only'] is True,
          'defaults: expected gap 1 layer, xy 0.3, threshold 30, on build plate only on')

    layers, routes, sections = results['arm over skirt', 0.04]
    arm = [member for member in routes.members if member.contact and member.top > 4.5]
    check(arm, 'arm over skirt: the arm got no contacts')

    layers, routes, sections = results['flared', 0.04]
    tip = plugin._settings('{}')['tip_diameter']
    for member in routes.members:
        if member.contact and member.neck and not member.thin:
            top = routes.indices(member)[-1]
            shape = sections.get(top)
            if shape is None:
                continue
            piece = [part for part in plugin._parts(shape, 'Polygon')
                     if part.distance(Point(member.end)) < 1e-6]
            width = max(part.bounds[2] - part.bounds[0] for part in piece) if piece else 0
            check(width <= tip + 0.02, f'flared: top layer of a tip is {width:.2f} mm wide, expected {tip}')
            break

    if failures:
        print('\nFAILED')
        for failure in failures:
            print(f'  {failure}')
        sys.exit(1)
    print('\nAll checks passed')


if __name__ == '__main__':
    main()
