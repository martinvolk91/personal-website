"""SigLIP 2 zero-shot prompt sets for label.py.

Each group maps a category to a list of prompts. A category's score is the
log-mean-exp of its prompts' logits, so heterogeneous prompts (headlight,
wheel, badge, ...) can each match without favouring categories that simply
have more prompts. SigLIP 2 was trained on lower-case text.
"""
from __future__ import annotations

# Scene / usability, scored on the whole image.
SCENE = {
    "ok": [
        "a photo of a car",
        "a photo of a car parked on a street",
        "a photo of a car on a road",
        "a photo of a car at a motor show",
        "a press photo of a new car",
        "a photo of a parked car in a car park",
        "a photo of the front of a car",
        "a photo of the back of a car",
        "a photo of a car seen from the side",
    ],
    # counts as usable: liveried but not an emergency vehicle (flagged taxi_or_livery)
    "commercial": [
        "a photo of a taxi",
        "a taxi with a taxi sign on the roof",
        "a car with company advertising on the doors",
        "a driving school car",
    ],
    "interior": [
        "a photo of the interior of a car",
        "a car dashboard with a steering wheel",
        "the seats inside a car",
        "the boot of a car, seen from behind with the tailgate open",
        "the infotainment touchscreen in a car",
    ],
    "detail": [
        "a close-up photo of a car headlight",
        "a close-up photo of a car tail light",
        "a close-up photo of a car wheel and tyre",
        "a close-up photo of a car badge",
        "a close-up photo of part of a car",
        "the engine bay of a car with the bonnet open",
        "a close-up photo of a car grille",
    ],
    "toy": [
        "a photo of a toy car",
        "a photo of a scale model car",
        "a photo of a die-cast model car",
        "a lego model of a car",
    ],
    "render": [
        "a drawing of a car",
        "a 3d render of a car",
        "a computer-generated image of a car",
        "a car in a video game",
        "a technical drawing of a car",
    ],
    "police": [
        "a photo of a police car",
        "a police car with blue lights and police markings",
        "a photo of an ambulance",
        "a photo of a fire brigade car",
        "an emergency vehicle with a high-visibility livery",
    ],
    "multiple": [
        "a photo of a car park full of cars",
        "a photo of a street with many cars in traffic",
        "a row of parked cars",
        "a group of several different cars",
    ],
    "no_car": [
        "a photo of a building",
        "a photo of a street scene",
        "a photo of people",
        "a photo of a landscape",
        "a photo of a document",
    ],
}
SCENE_OK = "ok"

# Viewpoint, scored on the square car crop. Uses mean-embedding ensembles.
VIEW = {
    "front": [
        "a photo of the front of a car",
        "a car seen from the front",
        "a head-on front view of a car",
        "the front of a car facing the camera, showing the grille and both headlights",
    ],
    "front34": [
        "a front three-quarter view of a car",
        "a car seen diagonally from the front",
        "a photo of a car from the front at an angle, showing the front and one side",
        "a front quarter view of a car",
    ],
    "side": [
        "a side profile view of a car",
        "a car seen from the side",
        "a side view of a car showing both wheels on one side",
        "a car in profile",
    ],
    "rear34": [
        "a rear three-quarter view of a car",
        "a car seen diagonally from behind",
        "a photo of a car from the back at an angle, showing the rear and one side",
        "a rear quarter view of a car",
    ],
    "rear": [
        "a photo of the back of a car",
        "a car seen from behind",
        "a head-on rear view of a car",
        "the rear of a car facing the camera, showing the boot and both tail lights",
    ],
}

# Body colour, scored on the square car crop, keyed by common.COLOURS code.
COLOUR = {
    "WEI": ["white"],
    "GEL": ["beige", "gold", "yellow", "champagne"],
    "ORA": ["orange"],
    "ROT": ["red", "dark red"],
    "VIO": ["purple"],
    "BLA": ["blue", "dark blue", "light blue"],
    "GRU": ["green", "dark green"],
    "GRA": ["silver", "grey", "dark grey"],
    "BRA": ["brown", "bronze", "copper"],
    "SCH": ["black"],
    "BUN": ["multi-coloured", "two-tone"],
}
COLOUR_TEMPLATES = ["a photo of a {} car", "a {} car"]


def colour_prompts() -> dict[str, list[str]]:
    return {code: [t.format(c) for c in names for t in COLOUR_TEMPLATES] for code, names in COLOUR.items()}


# Lookalike models that are not classes, for the zero-shot class check.
CONFUSERS = {
    "other:vw-golf-6": ["volkswagen golf vi", "volkswagen golf mk6"],
    "other:vw-polo-5": ["volkswagen polo v", "volkswagen polo mk5"],
    "other:skoda-octavia-3": ["škoda octavia iii", "skoda octavia mk3"],
    "other:bmw-3-f30": ["bmw 3 series f30", "bmw f30"],
    "other:bmw-5-g30": ["bmw 5 series g30"],
    "other:vw-passat": ["volkswagen passat"],
    "other:vw-t-roc": ["volkswagen t-roc"],
    "other:skoda-superb": ["škoda superb"],
    "other:seat-leon": ["seat leon"],
    "other:audi-a3": ["audi a3"],
    "other:toyota": ["toyota corolla"],
}


def class_prompts(classes: list[dict]) -> dict[str, list[str]]:
    """Per class id: prompts from make, model, generation and aliases; plus confusers."""
    out: dict[str, list[str]] = {}
    for c in classes:
        names = [f"{c['make']} {c['model']} {c['generation']}"] + list(c.get("aliases", []))
        names = list(dict.fromkeys(n.lower() for n in names))
        out[c["id"]] = [f"a photo of a {n}" for n in names]
    for k, names in CONFUSERS.items():
        out[k] = [f"a photo of a {n}" for n in names]
    return out
