"""
Fake Trail Traversal.
"""

from typing import TypeAlias
import io
import time
import decimal
import argparse
import datetime
import itertools
import dataclasses

import geopy.distance  # type: ignore

import faketrails.adb
import faketrails.kml
import faketrails.altitude
import faketrails.hikefile


AVERAGE_HUMAN_WALKING_SPEED_KM_PER_HOUR = 4.8


def play(args: argparse.Namespace) -> None:
    """
    `play` commmand.

    Play back a HikeFile.
    """

    with open(args.hikefile, "rb") as file:
        ph, mh = faketrails.hikefile.load_header(file)
        assert ph.version == 1
        assert isinstance(mh, faketrails.hikefile.MetaHeaderV1)

        # sample rate in ms to s
        sample_rate_s = mh.sample_rate / 1000

        records = faketrails.hikefile.load_records(file)
        for record in records:
            kind = record[0]
            vs = record[1:]

            match kind:
                case faketrails.hikefile.RecordKind.SET_LOCATION:
                    latitude, longitude, *_ = vs
                    print(f"info: setting latitude={latitude}, longitude={longitude}")

                    faketrails.adb.set_location(latitude, longitude)
                case faketrails.hikefile.RecordKind.SET_LOCATION_ALTITUDE:
                    latitude, longitude, altitude, *_ = vs  # type: ignore
                    print(
                        f"info: setting latitude={latitude}, longitude={longitude}, altitude={altitude}"
                    )

                    faketrails.adb.set_location(latitude, longitude, altitude)
                case _:
                    raise ValueError(f"cannot handle {kind}")

            time.sleep(sample_rate_s)


def dump(args: argparse.Namespace) -> None:
    """
    `dump` command.

    Dump the contents of a HikeFile in a human-readable format for debugging
    purposes.
    """
    with open(args.hikefile, "rb") as file:
        ph, mh = faketrails.hikefile.load_header(file)

        print("--- prefix_header")
        print(f"version: {ph.version}")

        mh_fields = dataclasses.fields(mh)

        print("--- meta_header")
        for field in mh_fields:
            value = getattr(mh, field.name)
            print(f"{field.name}: {value}")

        print("--- records")
        for record in faketrails.hikefile.load_records(file):
            print(record)


def info(args: argparse.Namespace) -> None:
    """
    `info` command.

    Analyze a HikeFile and print out important derived properties.
    """

    with open(args.hikefile, "rb") as file:
        ph, mh = faketrails.hikefile.load_header(file)
        sample_rate: int = mh.sample_rate

        n_records = 0

        records = faketrails.hikefile.load_records(file)
        for _ in records:
            n_records += 1

        total_ms = n_records * sample_rate
        total_d = datetime.timedelta(milliseconds=total_ms)

        print("--- prefix_header")
        print(f"version: {ph.version}")

        print("--- hike")
        print(f"n_records:        {n_records}")
        print(f"sample_rate (ms): {sample_rate}")
        print(f"total runtime:    {total_d}")


_LERPKML_DISTANCE_PRECISION = 10


def _lerp(v0: float, v1: float, t: float) -> float:
    return (1 - t) * v0 + t * v1


def _lerp_points(
    p0: faketrails.kml.LatitudeLongitude, p1: faketrails.kml.LatitudeLongitude, t: float
) -> faketrails.kml.LatitudeLongitude:
    p0_lat, p0_long = p0
    p1_lat, p1_long = p1

    n_lat = _lerp(p0_lat, p1_lat, t)
    n_long = _lerp(p0_long, p1_long, t)

    return (n_lat, n_long)


def lerpkml(args: argparse.Namespace) -> None:
    """
    `lerpklm` command.

    Create a HikeFile that does a very simple linear interpolation of the points
    in the provided KLM file according to some variables.
    """

    # pace in km/hr
    pace_km_hr: decimal.Decimal = decimal.Decimal(args.pace)
    pace_km_s: decimal.Decimal = pace_km_hr / 3600

    # sampling rate in milliseconds
    sample_rate: int = args.sample_rate

    points = faketrails.kml.extract_points(args.kml)

    # XXX(mwp): sum of total distance travelled at that point; calculated using
    # the latitude and longitude coordinates
    totals: list[decimal.Decimal] = [decimal.Decimal(0)]

    for i in range(1, len(points)):
        previous = totals[i - 1]

        span_obj = geopy.distance.distance(points[i - 1], points[i])
        span_km = span_obj.km

        span = decimal.Decimal(span_km)
        span = round(span, _LERPKML_DISTANCE_PRECISION)

        total = previous + span
        totals.append(total)
    end = totals[-1]

    created = []

    s = 0
    while True:
        time_ms: int = s * sample_rate
        time_s: decimal.Decimal = decimal.Decimal(time_ms / 1000)

        # XXX(mwp): total distance traversed up to this sample point; make sure
        # that it cannot be greater than the end amount
        at = pace_km_s * time_s
        at = round(at, _LERPKML_DISTANCE_PRECISION)
        at = min(at, end)

        # XXX(mwp): find the index of the upper bound segment
        found = 0
        for i, total in enumerate(totals):
            if total > at:
                found = i
                break

        # XXX(mwp): special case: at is greater than or equal to the last total
        # value; infer the correct value
        if found == 0:
            found = len(totals) - 1
        assert found != 0

        # XXX(mwp): get the minimum and maximum distances within this segment
        minimum = totals[found - 1]
        maximum = totals[found]

        distance = maximum - minimum
        index = at - minimum

        portion_d = round(index / distance, 2)
        portion_d = max(portion_d, decimal.Decimal(0.01))
        portion = float(portion_d)

        p_start = points[found - 1]
        p_end = points[found]

        lerped = _lerp_points(p_start, p_end, portion)
        created.append(lerped)

        if at == end:
            break
        s += 1

    altitudes = faketrails.altitude.get_altitudes(created)

    with open(args.output, "wb") as file:
        ph_header = faketrails.hikefile.PrefixHeader(1)
        mh_header = faketrails.hikefile.MetaHeaderV1(sample_rate)

        def to_record(
            i_lat_long: tuple[int, faketrails.kml.LatitudeLongitude],
        ) -> faketrails.hikefile.SetLocationAltitudeRecord:
            i, (lat, long) = i_lat_long
            altitude = altitudes[i]

            return (
                faketrails.hikefile.RecordKind.SET_LOCATION_ALTITUDE,
                lat,
                long,
                altitude,
            )

        records = map(to_record, enumerate(created))
        faketrails.hikefile.dump(file, (ph_header, mh_header), records)


COMMANDS = {"play": play, "dump": dump, "info": info, "lerpkml": lerpkml}


def main() -> None:
    """Parse Arguments."""
    parser = argparse.ArgumentParser()
    subparsers = parser.add_subparsers(dest="cmd", required=True)
    play_parser = subparsers.add_parser("play", help="playback contents of hikefile")
    play_parser.add_argument("hikefile", help="the hikefile to play")
    dump_parser = subparsers.add_parser(
        "dump", help="dump contents of hikefile in a human readable format"
    )
    dump_parser.add_argument("hikefile", help="the hikefile to dump")
    info_parser = subparsers.add_parser(
        "info", help="derive useful information from analyzing a hikefile"
    )
    info_parser.add_argument("hikefile", help="the hikefile to analyze")
    lerpkml_parser = subparsers.add_parser(
        "lerpkml", help="simply linearly interpolate points in klm"
    )
    lerpkml_parser.add_argument("kml", help="input kml file")
    lerpkml_parser.add_argument(
        "-o",
        "--output",
        help="output hikefile (default %(default)s)",
        default="hikefile",
    )
    lerpkml_parser.add_argument(
        "-s",
        "--sample-rate",
        help="sample rate of the gps (default %(default)s ms)",
        type=int,
        default=2500,
    )
    lerpkml_parser.add_argument(
        "-p",
        "--pace",
        help="flat rate of travel (default %(default)s km/h)",
        type=float,
        default=4.8,
    )
    args = parser.parse_args()

    command = COMMANDS[args.cmd]
    command(args)
