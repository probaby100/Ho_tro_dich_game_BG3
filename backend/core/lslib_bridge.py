import subprocess
from pathlib import Path
from backend.config import detect_divine_exe


def _require_divine() -> str:
    exe = detect_divine_exe()
    if not exe:
        raise FileNotFoundError("Divine.exe (LSLib) not found in tools/LSLib/")
    return exe


def convert_resource(src: str | Path, dst: str | Path, timeout: int = 180) -> None:
    """Convert single .lsf <-> .lsx/.lsj via LSLib Divine.exe."""
    exe = _require_divine()
    Path(dst).parent.mkdir(parents=True, exist_ok=True)
    res = subprocess.run(
        [exe, "-g", "bg3", "-a", "convert-resource", "-s", str(src), "-d", str(dst), "-l", "off"],
        capture_output=True,
        text=True,
        timeout=timeout,
    )
    if res.returncode != 0:
        raise RuntimeError(f"Divine convert-resource failed ({res.returncode}): {res.stderr or res.stdout}")


def convert_resources_batch(src_dir: str | Path, dst_dir: str | Path, in_fmt: str = "lsf", out_fmt: str = "lsx", timeout: int = 600) -> None:
    """Batch-convert directory of .lsf <-> .lsx/.lsj via Divine.exe."""
    exe = _require_divine()
    Path(dst_dir).mkdir(parents=True, exist_ok=True)
    res = subprocess.run(
        [
            exe,
            "-g", "bg3",
            "-a", "convert-resources",
            "-s", str(src_dir),
            "-d", str(dst_dir),
            "-i", in_fmt,
            "-o", out_fmt,
            "-l", "off",
        ],
        capture_output=True,
        text=True,
        timeout=timeout,
    )
    if res.returncode != 0:
        raise RuntimeError(f"Divine convert-resources failed ({res.returncode}): {res.stderr or res.stdout}")


def convert_loca(src: str | Path, dst: str | Path, timeout: int = 120) -> None:
    exe = _require_divine()
    Path(dst).parent.mkdir(parents=True, exist_ok=True)
    res = subprocess.run(
        [exe, "-g", "bg3", "-a", "convert-loca", "-s", str(src), "-d", str(dst), "-l", "off"],
        capture_output=True,
        text=True,
        timeout=timeout,
    )
    if res.returncode != 0:
        raise RuntimeError(f"Divine convert-loca failed ({res.returncode}): {res.stderr or res.stdout}")


def create_package(src_dir: str | Path, dst_pak: str | Path, compression: str = "lz4", timeout: int = 180) -> None:
    exe = _require_divine()
    Path(dst_pak).parent.mkdir(parents=True, exist_ok=True)
    res = subprocess.run(
        [exe, "-g", "bg3", "-a", "create-package", "-s", str(src_dir), "-d", str(dst_pak), "-c", compression, "-l", "off"],
        capture_output=True,
        text=True,
        timeout=timeout,
    )
    if res.returncode != 0:
        raise RuntimeError(f"Divine create-package failed ({res.returncode}): {res.stderr or res.stdout}")


def list_package(pak_path: str | Path, timeout: int = 120) -> list[str]:
    exe = _require_divine()
    res = subprocess.run(
        [exe, "-g", "bg3", "-a", "list-package", "-s", str(pak_path), "-l", "off"],
        capture_output=True,
        text=True,
        timeout=timeout,
    )
    if res.returncode != 0:
        raise RuntimeError(f"Divine list-package failed ({res.returncode}): {res.stderr or res.stdout}")
    return [line.split("\t")[0].strip() for line in res.stdout.splitlines() if line.strip()]
