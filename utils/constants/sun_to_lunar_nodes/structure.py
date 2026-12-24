from math import pi
from . import env
from ..placement import Placement, gear_placements
from ..structure import LAYERS

DATA = {
    "1_r": 0,
    "2_r": (env.DATA["1_n"] + env.DATA["2a_n"]) * env.DATA["1_2a_mod"] / 2,
    "3_r": 0,
    "theta": 13 / 10 * pi,
    "1_offset": 0,
    "2_offset": 0,
    "3_offset": 1,
    "gears": env.DATA,
}

PLACEMENT = gear_placements("sun_to_lunar_nodes", DATA, LAYERS["sun_to_lunar_nodes"])

PLACEMENT["lunar_nodes_shaft"] = Placement(layer=LAYERS["sun_to_lunar_nodes"] + 1)
