"""Open, save and create user planner files for the explorer's editor panel.

Only local ``.py`` files are handled, at most MAX_BYTES, UTF-8 (a byte order mark is kept). The editor works with
``\\n`` line ends; a save writes the file's own line ends (CRLF or LF; a file mixing both is written with the more
common one) and BOM back. Files with bare CR line ends are refused rather than rewritten. A save names the sha256 of
the text it started from and is refused (Conflict) when the file on disk has changed since, so a change made in
another editor is not overwritten silently; saves and creations in this process run one at a time, so two explorer
tabs saving the same version cannot both succeed. Another program writing in the moment between that check and the
replacement is not excluded. Saves replace the file atomically (a temporary file in the same folder with the file's
permission bits, then ``os.replace``); read-only files are refused. A file that is itself a link (symlink, junction,
other reparse point) is refused rather than replaced by a regular file; links in the folders above it are followed,
and the real path is what is checked. Files inside RacePlan itself (the installed package or the packaged exe), whose
sources the run records hash, are refused.
Reading or writing a file never runs it: running stays a separate, explicit decision (``trust_user_code``).
"""
from __future__ import annotations

from hashlib import sha256
import os
from pathlib import Path
import stat
import sys
import tempfile
import threading

import raceplan

MAX_BYTES = 1024 * 1024
BOM = b'\xef\xbb\xbf'
TEMPLATE = Path(__file__).parent / 'static' / 'planner_template.txt'  # examples/my_planner.py; not a RacePlan source.
_WRITE = threading.Lock()  # The server answers requests on threads: a check and its write are not interleaved.


class FileRefused(ValueError):
    pass


class Conflict(Exception):
    def __init__(self, message, current_sha256):
        super().__init__(message)
        self.current_sha256 = current_sha256


def _protected():
    roots = [Path(raceplan.__file__).resolve().parent]
    if getattr(sys, 'frozen', False):
        roots.append(Path(sys.executable).resolve().parent)
        roots.append(Path(getattr(sys, '_MEIPASS', roots[-1])).resolve())
    return roots


def _is_link(path):
    try:
        info = os.lstat(path)
    except FileNotFoundError:
        return False
    return stat.S_ISLNK(info.st_mode) or bool(getattr(info, 'st_file_attributes', 0)
                                              & getattr(stat, 'FILE_ATTRIBUTE_REPARSE_POINT', 0))


def _network(path):
    return str(path).startswith(('\\\\', '//')) or path.drive.startswith(('\\\\', '//'))


def _path(text, *, exists=True):
    if not isinstance(text, str) or not text.strip():
        raise FileRefused('give the path of a .py file')
    text = text.strip()
    given = Path(text).expanduser()
    if text.startswith(('\\\\', '//', '\\/', '/\\')) or _network(given):
        raise FileRefused('planner files must be on this computer, not a network share')
    if not given.is_absolute():
        raise FileRefused(f'give the full path of the file: {text}')
    if given.suffix.lower() != '.py' or ':' in given.name:  # Not an NTFS stream such as a.txt:b.py either.
        raise FileRefused(f'only Python (.py) files can be edited: {given}')
    if _is_link(given):
        raise FileRefused(f'links are not edited; open the file they point to: {given}')
    path = given.resolve()
    if _network(path):
        raise FileRefused('planner files must be on this computer, not a network share')
    for root in _protected():
        if path == root or root in path.parents:
            raise FileRefused(f'files inside RacePlan itself are not edited here: {path}')
    if exists and not path.is_file():
        raise FileRefused(f'file not found: {path}')
    if not exists:
        if path.exists():
            raise FileRefused(f'a file with this name already exists: {path}')
        if not path.parent.is_dir():
            raise FileRefused(f'folder not found: {path.parent}')
    return path


def _raw(path):
    too_big = FileRefused(f'the file is larger than {MAX_BYTES // 1024} KiB: {path}')
    with open(path, 'rb') as stream:
        if os.fstat(stream.fileno()).st_size > MAX_BYTES:
            raise too_big
        raw = stream.read(MAX_BYTES + 1)  # The file may grow after the size check.
    if len(raw) > MAX_BYTES:
        raise too_big
    return raw


def _decode(path, raw):
    bom = raw.startswith(BOM)
    try:
        text = raw[len(BOM) if bom else 0:].decode('utf-8')
    except UnicodeDecodeError:
        raise FileRefused(f'the file is not UTF-8 text: {path}') from None
    crlf = text.count('\r\n')
    lf, cr = text.count('\n') - crlf, text.count('\r') - crlf
    if cr:
        raise FileRefused(f'the file has bare CR line ends, which the editor would change: {path}')
    return {'file': str(path), 'text': text.replace('\r\n', '\n'), 'sha256': sha256(raw).hexdigest(),
            'newline': 'crlf' if crlf and crlf >= lf else 'lf', 'mixed': bool(crlf and lf), 'bom': bom,
            'bytes': len(raw)}


def read(text):
    """{'file', 'text' (\\n line ends), 'sha256' (of the bytes on disk), 'newline', 'mixed', 'bom', 'bytes'}."""
    path = _path(text)
    return _decode(path, _raw(path))


def save(text, content, base_sha256):
    """Write content (\\n line ends) over the file read as base_sha256. Returns the new read() answer."""
    path = _path(text)
    if not isinstance(content, str):
        raise FileRefused('text must be a string')
    if not isinstance(base_sha256, str):
        raise FileRefused('base_sha256 must be the sha256 the text was read with')
    data = content.replace('\r\n', '\n')
    if '\r' in data:
        raise FileRefused('the text has bare CR line ends')
    with _WRITE:
        raw = _raw(path)
        current = sha256(raw).hexdigest()
        if current != base_sha256:
            raise Conflict(f'the file changed on disk since it was opened: {path}', current)
        old = _decode(path, raw)
        info = os.stat(path)
        if not os.access(path, os.W_OK) or not info.st_mode & stat.S_IWUSR:
            raise FileRefused(f'the file is read-only: {path}')
        if info.st_mode & (stat.S_ISUID | stat.S_ISGID):
            raise FileRefused(f'set-user-ID or set-group-ID files are not edited: {path}')
        folder = os.stat(path.parent).st_mode
        if os.name != 'nt' and folder & stat.S_IWOTH and not folder & stat.S_ISVTX:
            # Anyone could swap the temporary file before it replaces the planner.
            raise FileRefused(f'the folder is writable by every account; save the file elsewhere: {path.parent}')
        if old['newline'] == 'crlf':
            data = data.replace('\n', '\r\n')
        encoded = (BOM if old['bom'] else b'') + data.encode('utf-8')
        if len(encoded) > MAX_BYTES:
            raise FileRefused(f'the text is larger than {MAX_BYTES // 1024} KiB')
        handle, temporary = tempfile.mkstemp(prefix=f'.{path.name}.', suffix='.tmp', dir=path.parent)
        try:
            with os.fdopen(handle, 'wb') as stream:
                _same_owner_and_mode(stream.fileno(), info, path)
                stream.write(encoded)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, path)
        except BaseException:
            Path(temporary).unlink(missing_ok=True)
            raise
    return _decode(path, encoded)


def _same_owner_and_mode(descriptor, info, path):
    """POSIX: give the new file the old one's owner, group and permission bits through its open descriptor (mkstemp
    makes 0600 files of the folder's group), or refuse the save. Windows keeps only the read-only attribute in these
    bits, and read-only files are refused before this. Access control lists are not copied."""
    if not hasattr(os, 'fchmod'):
        return
    made = os.fstat(descriptor)
    if (made.st_uid, made.st_gid) != (info.st_uid, info.st_gid):
        try:
            os.fchown(descriptor, info.st_uid, info.st_gid)
        except OSError:
            raise FileRefused(f'the file\'s owner or group cannot be kept, so it is not replaced: {path}') from None
    os.fchmod(descriptor, stat.S_IMODE(info.st_mode))


def create(text):
    """Create a new planner file from the template (never over an existing file). Returns its read() answer."""
    raw = TEMPLATE.read_bytes()
    with _WRITE:
        path = _path(text, exists=False)
        try:
            stream = open(path, 'xb')
        except FileExistsError:
            raise FileRefused(f'a file with this name already exists: {path}') from None
        try:
            with stream:
                stream.write(raw)
        except BaseException:
            path.unlink(missing_ok=True)  # Not a half-written planner under the asked name (a retry would be refused).
            raise
    return _decode(path, raw)
