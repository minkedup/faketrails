"""
KML Utilities.
"""

from typing import Sequence, TypeAlias
import xml.etree.ElementTree

LatitudeLongitude: TypeAlias = tuple[float, float]

COORDINATES_TAG = r"{http://www.opengis.net/kml/2.2}coordinates"


def extract_points(path: str) -> Sequence[LatitudeLongitude]:
    """
    Extract latitude, longitude coordinate pairs from a KML file.
    """
    tree = xml.etree.ElementTree.parse(path)
    pairs = []

    for el in tree.iter(tag=COORDINATES_TAG):
        text = el.text
        if text is None:
            continue

        parts = text.strip().split(",")
        assert len(parts) == 2

        latitude = float(parts[0].strip())
        longitude = float(parts[1].strip())

        pair = (latitude, longitude)
        pairs.append(pair)

    return pairs
