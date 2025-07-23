"""
HikeFile Format Definition.

Serialization and De-Serialization of HikeFile format.
"""

from typing import TypeAlias, Literal, BinaryIO, Iterable, Sequence, Any
import enum
import struct
import dataclasses


KnownMetaHeaderVersion: TypeAlias = Literal[1]
KNOWN_META_HEADER_VERSIONS: frozenset[KnownMetaHeaderVersion] = frozenset([1])


@dataclasses.dataclass(frozen=True)
class PrefixHeader:
    """Metadata portion of all Headers."""

    # version (unsigned char = "B")
    version: KnownMetaHeaderVersion


PREFIX_HEADER_STRUCT = "!B"


@dataclasses.dataclass(frozen=True)
class MetaHeaderV1:
    """HikeFile Header V1"""

    # sample rate (unsigned long long = "Q")
    sample_rate: int


MetaHeader: TypeAlias = MetaHeaderV1

META_HEADER_STRUCTS: dict[KnownMetaHeaderVersion, str] = {
    1: "!Q",
}

META_HEADER_KLASS: dict[KnownMetaHeaderVersion, type[MetaHeader]] = {1: MetaHeaderV1}

CombinedHeader: TypeAlias = tuple[PrefixHeader, MetaHeader]


# record kind - '!B'
class RecordKind(enum.Enum):
    """Type of Record."""

    SET_LOCATION = 0
    SET_LOCATION_ALTITUDE = 1


RECORD_KIND_STRUCT = "!B"
RECORD_KIND_SIZE = 1

# (latitude: float, longitude: float) - `!dd`
SetLocationRecord: TypeAlias = tuple[Literal[RecordKind.SET_LOCATION], float, float]

# (latitude: float, longitude: float, altitude: float) - `!ddd`
SetLocationAltitudeRecord: TypeAlias = tuple[
    Literal[RecordKind.SET_LOCATION_ALTITUDE], float, float, float
]

Record: TypeAlias = SetLocationRecord | SetLocationAltitudeRecord

RECORD_BODY_STRUCT: dict[RecordKind, str] = {
    RecordKind.SET_LOCATION: "!dd",
    RecordKind.SET_LOCATION_ALTITUDE: "!ddd",
}


def _deserialize(fmt: str, io: BinaryIO) -> Sequence[Any]:
    target_len = struct.calcsize(fmt)
    bites = io.read(target_len)

    if len(bites) != target_len:
        # TODO: add better custom error type
        raise ValueError("buffer too short!")

    vs = struct.unpack(fmt, bites)
    return vs


def load_header(io: BinaryIO) -> CombinedHeader:
    """Load the headers from a HikeFile."""
    vs_prefix_header = _deserialize(PREFIX_HEADER_STRUCT, io)

    meta_version, *_ = vs_prefix_header
    if meta_version not in KNOWN_META_HEADER_VERSIONS:
        raise ValueError("error: invalid version in prefix")

    meta_header_struct = META_HEADER_STRUCTS[meta_version]
    vs_meta_header = _deserialize(meta_header_struct, io)

    klass = META_HEADER_KLASS[meta_version]
    # TODO: add better validation logic here; we just kind of trust that these
    # values are valid
    meta_header = klass(*vs_meta_header)

    prefix_header = PrefixHeader(meta_version)
    return (prefix_header, meta_header)


def load_records(io: BinaryIO) -> Iterable[Record]:
    """Iteratively yield Record(s) from a HikeFile."""

    while True:
        kind_bytes = io.read(RECORD_KIND_SIZE)
        if len(kind_bytes) != RECORD_KIND_SIZE:
            return None
        kind_raw, *_ = struct.unpack(RECORD_KIND_STRUCT, kind_bytes)
        try:
            kind = RecordKind(kind_raw)
        except ValueError:
            return None

        body_struct = RECORD_BODY_STRUCT[kind]
        body_size = struct.calcsize(body_struct)

        body_bytes = io.read(body_size)
        if len(body_bytes) != body_size:
            return None

        # TODO: add better validation logic
        body_vs = struct.unpack(body_struct, body_bytes)
        record = (kind, *body_vs)

        yield record


def dump(io: BinaryIO, header: CombinedHeader, records: Iterable[Record]) -> None:
    """Dump information to a HikeFile."""
    prefix_header, meta_header = header

    b_prefix_header = struct.pack(PREFIX_HEADER_STRUCT, prefix_header.version)
    io.write(b_prefix_header)

    meta_header_struct = META_HEADER_STRUCTS[prefix_header.version]

    # INVARIANT(mwp): dataclasses.fields must list fields in the order they
    # appear in the dataclass body
    meta_header_fields = dataclasses.fields(meta_header)
    meta_header_values = map(
        lambda field: getattr(meta_header, field.name), meta_header_fields
    )

    b_meta_header = struct.pack(meta_header_struct, *meta_header_values)
    io.write(b_meta_header)

    def pack(record: Record) -> bytes:
        kind = record[0]
        body = record[1:]

        kind_bytes = struct.pack(RECORD_KIND_STRUCT, kind.value)

        body_fmt = RECORD_BODY_STRUCT[kind]
        body_bytes = struct.pack(body_fmt, *body)

        return b"".join([kind_bytes, body_bytes])

    sered = map(pack, records)
    for packed in sered:
        io.write(packed)
