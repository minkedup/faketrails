"""
Fake Trail Traversal.
"""

from typing import TypeAlias
import io
import argparse
import dataclasses
import faketrails.hikefile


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


COMMANDS = {"dump": dump}


def main() -> None:
    """Parse Arguments."""
    parser = argparse.ArgumentParser()
    subparsers = parser.add_subparsers(dest="cmd", required=True)
    dump_parser = subparsers.add_parser(
        "dump", help="dump contents of hikefile in a human readable format"
    )
    dump_parser.add_argument("hikefile", help="the hikefile to dump")
    args = parser.parse_args()

    command = COMMANDS[args.cmd]
    command(args)
