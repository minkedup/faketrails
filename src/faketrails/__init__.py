"""
Fake Trail Traversal.
"""

from typing import TypeAlias
import io
import time
import argparse
import dataclasses

import faketrails.adb
import faketrails.hikefile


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
                    latitude, longitude = vs
                    print(f"info: setting latitude={latitude}, longitude={longitude}")

                    faketrails.adb.set_location(latitude, longitude)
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


COMMANDS = {"play": play, "dump": dump}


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
    args = parser.parse_args()

    command = COMMANDS[args.cmd]
    command(args)
