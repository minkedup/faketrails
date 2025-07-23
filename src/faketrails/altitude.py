"""
Elevation Querying.
"""

from typing import TypeAlias, Sequence
import requests

LatitudeLongitude: TypeAlias = tuple[float, float]

_CHUNK_SIZE = 20


def get_altitudes(coords: Sequence[LatitudeLongitude]) -> Sequence[float]:
    """
    Query altitudes of a series of points in meters.
    """

    # XXX(mwp): split input coordinates into groups of _CHUNK_SIZE
    chunked = [coords[i : i + _CHUNK_SIZE] for i in range(0, len(coords), _CHUNK_SIZE)]

    def trans(coord: LatitudeLongitude) -> str:
        lat, long = coord
        return f"{lat},{long}"

    altitudes: list[float] = []

    for i, chunk in enumerate(chunked):
        print(f"info: querying elevation(s) ({i + 1}/{len(chunked)})")

        qs = "|".join(map(trans, chunk))
        url = f"https://api.open-elevation.com/api/v1/lookup?locations={qs}"

        response = requests.get(url, timeout=1000)
        assert response.ok

        body = response.json()

        results = map(lambda entry: entry["elevation"], body["results"])
        altitudes.extend(results)

    return altitudes
