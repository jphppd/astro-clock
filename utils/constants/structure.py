from math import pi

from . import constants
from .placement import Placement, Rotate

DATA = {
    "carrier_outer_radius": 200,
    "outer_annulus_sagitta": 15,
    "annulus_sagitta": 6,
    "top_platform_height": 6,
    "bottom_support_height": 6,
    "spoke_width": 2
    * (constants.DATA["gears_shaft_radius"] + constants.DATA["spacer_sleeve"]),
    "nb_of_annuli": 3,
    "hub_split": 0.65,
}
DATA["carrier_inner_radius"] = DATA["carrier_outer_radius"] - DATA["annulus_sagitta"]
DATA["hub_radius"] = 0.1 * DATA["carrier_outer_radius"]
DATA["spoke_length"] = DATA["carrier_inner_radius"] + 2 * constants.DATA["eps"]
DATA["tympan_scale_factor"] = (
    DATA["carrier_outer_radius"] / constants.DATA["stereo_proj_scale_factor"]
)

# Axial positions, in layers
LAYERS = {
    "carrier_1": -5,
    "sun_to_moon": -4,
    "moon_to_zodiac": -3,
    "carrier_2": 0,
    "clock_to_sun": 1,
    "sun_to_lunar_phases": 1,
    "sun_to_lunar_nodes": 4,
    "carrier_3": 6,
}

PLACEMENT = {
    "c1_carrier": Placement(layer=LAYERS["carrier_1"]),
    # The two halves of carrier 2: the first one is turned over
    "c2_carrier_1": Placement(
        layer=LAYERS["carrier_2"] + 1 / 2, mirror=True, before=(Rotate(pi, "X"),)
    ),
    "c2_carrier_2": Placement(layer=LAYERS["carrier_2"] + 1 / 2),
    "c3_carrier": Placement(layer=LAYERS["carrier_3"]),
    "c1_c2": Placement(
        radius=DATA["carrier_outer_radius"], layer=LAYERS["carrier_1"] + 1
    ),
    "c2_c3": Placement(
        radius=DATA["carrier_outer_radius"], layer=LAYERS["carrier_2"] + 1
    ),
}
