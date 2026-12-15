"""Recheck the public 0.8.0 attachment offline from a local Git clone."""
import argparse
import hashlib
from pathlib import Path
import subprocess
import zipfile


COMMIT = "4f2877fe07644cfdd91334e33fe24eac1bd120d9"
SHA256 = "fcd77821f60af7d526e6d3c0b9fa34da6597ab95474c4e2ea45088227c972ae1"
PREFIX = "DistillDesk-0.8.0/"


def verify(path):
    """Do not extract, run the archive or check out a different revision."""
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != SHA256:
            raise ValueError("附件摘要不匹配。请核对是否选中了发行页的 DistillDesk-0.8.0.zip。")
        commit = subprocess.check_output(["git", "rev-parse", "v0.8.0^{commit}"]).decode().strip()
        if commit != COMMIT:
            raise ValueError("v0.8.0 对应的提交与案例记录不同，请先核对仓库和标签。")
        paths = subprocess.check_output(["git", "ls-tree", "-rz", "--name-only", commit])
        names = paths.decode().rstrip("\0").split("\0")
        stream.seek(0)
        with zipfile.ZipFile(stream) as archive:
            files = [entry.filename for entry in archive.infolist() if not entry.is_dir()]
            if sorted(files) != sorted(PREFIX + name for name in names):
                raise ValueError("文件清单与提交不同。")
            for name in names:
                blob = subprocess.check_output(["git", "cat-file", "blob", f"{commit}:{name}"])
                if archive.read(PREFIX + name) != blob:
                    raise ValueError(f"文件内容不同，需复核 {name}")
            return (f"v0.8.0 → {commit}\nSHA-256 {SHA256}\n"
                    f"附件 {stream.seek(0, 2)} 字节，{len(names)} 个文件的路径和内容与提交一致。")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("zip", type=Path)
    try:
        print(verify(parser.parse_args().zip))
    except (OSError, ValueError, subprocess.CalledProcessError, zipfile.BadZipFile) as exc:
        parser.exit(1, f"{exc}\n")
