"""Stream candidate mod files to the hash checker. Never extract by member name."""
from bisect import bisect_right
from contextlib import ExitStack
import os
from pathlib import Path, PureWindowsPath
import stat
import subprocess
import sys
import tarfile
import zipfile
import zlib


def _regular(path):
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise ValueError("Expected a regular archive file.")


def _safe(name):
    path = PureWindowsPath(name)
    return bool(path.parts) and not path.anchor and ".." not in path.parts and ":" not in name and "\0" not in name


class _ZipSource:
    """One seekable view over byte-split ZIPs, including VF's three volumes."""

    def __init__(self, path, stack, stop):
        self.parts, self.ends, self.pos, self.stop = [], [], 0, stop
        self.length = 0
        self.directory = True
        split = path.name.lower().endswith(".zip.001")
        for number in range(1, 33):
            part = path.with_suffix(f".{number:03}") if split else path
            try:
                _regular(part)
            except FileNotFoundError:
                if number <= 2:
                    raise
                break
            file = stack.enter_context(part.open("rb"))
            self.parts.append(file)
            self.length += file.seek(0, os.SEEK_END)
            self.ends.append(self.length)
            if not split:
                break

    def seekable(self):
        return True

    def tell(self):
        return self.pos

    def seek(self, offset, whence=os.SEEK_SET):
        dest = (0, self.pos, self.length)[whence] + offset
        if dest < 0:
            raise OSError("Invalid ZIP offset.")
        self.pos = dest
        return dest

    def read(self, size=-1):
        # zipfile reads its entire central directory in a single request.
        end = self.length if size < 0 else min(self.length, self.pos + size)
        if self.directory and end - self.pos > 64 << 20:
            raise ValueError("Excessive ZIP directory size.")
        chunks = []
        while self.pos < end:
            self.stop()
            i = bisect_right(self.ends, self.pos)
            file = self.parts[i]
            file.seek(self.pos - (self.ends[i - 1] if i else 0))
            data = file.read(min(end, self.ends[i]) - self.pos)
            if not data:
                raise ValueError("Incomplete ZIP volume.")
            self.pos += len(data)
            chunks.append(data)
        return b"".join(chunks)


def _zip(path, sizes, consume, stop):
    with ExitStack() as stack:
        source = _ZipSource(path, stack, stop)
        archive = stack.enter_context(zipfile.ZipFile(source))
        source.directory = False
        for item in archive.infolist():
            stop()
            kind = stat.S_IFMT(item.external_attr >> 16)
            if (item.file_size not in sizes or item.is_dir() or kind not in (0, stat.S_IFREG)
                    or item.external_attr & (stat.FILE_ATTRIBUTE_DIRECTORY | stat.FILE_ATTRIBUTE_REPARSE_POINT)
                    or not _safe(item.orig_filename)):
                continue
            if item.flag_bits & 1:
                raise ValueError("Password-protected ZIP.")
            with archive.open(item) as stream:
                consume(stream, item.file_size)


class _Pipe:
    """Poll during skipped entries too. Stop a small input expanding without bound."""

    def __init__(self, output, stop):
        self.output, self.stop = output, stop
        self.left = 16 << 30

    def read(self, size):
        self.stop()
        data = self.output.read(size)
        self.left -= len(data)
        if self.left < 0:
            raise ValueError("Archive expands beyond the import limit.")
        return data


def _bsdtar():
    if sys.platform == "win32":
        return Path(os.environ["SystemRoot"]) / "System32/tar.exe"
    if sys.platform == "linux":
        # GNU tar cannot transcode 7z/RAR. Source checkouts can use libarchive-tools.
        bundled = Path(__file__).resolve().parents[1] / "archive-tools/bsdtar"
        return bundled if bundled.is_file() else Path("/usr/bin/bsdtar")
    return Path("/usr/bin/tar")


def _native(path, sizes, consume, stop):
    _regular(path)
    with path.open("rb") as stream:
        if not stream.read(8).startswith((b"7z\xbc\xaf\x27\x1c", b"Rar!\x1a\x07\x00", b"Rar!\x1a\x07\x01\x00")):
            raise ValueError("Invalid 7z or RAR header.")
    windows = sys.platform == "win32"
    tool = _bsdtar()
    # bsdtar's @archive copies members into a new archive on stdout. No -x,
    # no member arguments, no PATH lookup and no writable extraction folder.
    command = [tool, "-cf", "-", "--format", "pax", "@" + str(path.absolute())]
    with subprocess.Popen(command, cwd=tool.parent, stdin=subprocess.DEVNULL,
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                          start_new_session=not windows,
                          creationflags=subprocess.CREATE_NO_WINDOW if windows else 0) as proc:
        try:
            with tarfile.open(fileobj=_Pipe(proc.stdout, stop), mode="r|", bufsize=512 * 1024) as archive:
                for item in archive:
                    stop()
                    if item.size in sizes and item.isfile() and _safe(item.name):
                        with archive.extractfile(item) as stream:
                            consume(stream, item.size)
            proc.stdout.close()
            if proc.wait():
                raise ValueError("Unsupported or damaged archive. Select the unpacked folder.")
        finally:
            if proc.poll() is None:
                proc.kill()


def read(path: Path, sizes: set[int], consume, stop):
    """Call consume(stream, size) for each matching regular file. Consume it before returning."""
    stop()
    try:
        if path.name.lower().endswith((".zip", ".zip.001")):
            _zip(path, sizes, consume, stop)
        elif path.suffix.lower() in (".7z", ".rar"):
            _native(path, sizes, consume, stop)
        else:
            raise ValueError("Select ZIP, the first ZIP volume, 7z, RAR or the unpacked folder.")
    # Leave cancellation and errors writing to the destination (e.g. disk full)
    # visible to the caller rather than treating them as unrelated archives.
    except (FileNotFoundError, NotADirectoryError, EOFError, zipfile.BadZipFile,
            zlib.error, tarfile.TarError, NotImplementedError) as exc:
        raise ValueError("Cannot read archive. Select the unpacked folder.") from exc
