"""Stage a binary file beside its destination and publish it without overwriting."""
import errno
import os
import tempfile
from contextlib import contextmanager
from pathlib import Path


@contextmanager
def new_output(path):
    path = Path(path)
    temp_path = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".pending-", delete=False) as stream:
            temp_path = Path(stream.name)
            yield stream
            stream.flush()
            os.fsync(stream.fileno())
        if os.name == "nt":
            os.rename(temp_path, path)
        else:
            try:
                os.link(temp_path, path)
            except OSError as error:
                if isinstance(error, FileExistsError) or error.errno not in (errno.EPERM, errno.ENOTSUP, errno.EOPNOTSUPP, errno.EXDEV, errno.ENOSYS):
                    raise
                # 하드링크를 지원하지 않는 파일시스템: 배타적 생성(O_EXCL)으로 복사한다. 원자적 교체는 아니지만 덮어쓰지는 않는다.
                data = temp_path.read_bytes()
                fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0), 0o600)
                with os.fdopen(fd, "wb") as out:
                    out.write(data)
                    out.flush()
                    os.fsync(out.fileno())
    finally:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)
