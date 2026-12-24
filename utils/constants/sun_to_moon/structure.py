from math import pi
from . import env
from ..placement import Placement, gear_placements
from ..structure import LAYERS

DATA = {
    "1_r": 0.0,
    "2_r": (env.DATA["1_n"] + env.DATA["2_n"]) * env.DATA["1_2_mod"] / 2,
    "3_r": (env.DATA["3_n"] + env.DATA["4_n"]) * env.DATA["3_4_mod"] / 2,
    "4_r": 0.0,
    "theta": 1 / 10 * pi,
    "1_offset": 3,
    "2_offset": 3,
    "3_offset": 0,
    "4_offset": 0,
    "gears": env.DATA,
}

DATA["dist_12"] = DATA["2_r"]

PLACEMENT = gear_placements("sun_to_moon", DATA, LAYERS["sun_to_moon"])

PLACEMENT["moon_shaft"] = Placement(layer=LAYERS["sun_to_moon"] - 1)
