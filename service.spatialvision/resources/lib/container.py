"""Open a film's file, whichever of the known kinds it is."""

from bluray import PlaylistFile
from mkvaudio import MkvFile
from mp4audio import FIRST_BOXES, Mp4File
from tsaudio import TsFile


def open_container(source):
    head = source.read(8)
    source.seek(0)
    if head[:4] == b"\x1a\x45\xdf\xa3":
        return MkvFile(source)
    if head[4:] in FIRST_BOXES:
        return Mp4File(source)
    if head[:4] == b"MPLS":
        return PlaylistFile(source.name)
    if b"\x47" in (head[:1], head[4:5]):
        return TsFile(source)
    raise ValueError("not a kind of file that can be read")
