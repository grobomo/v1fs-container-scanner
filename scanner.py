#!/usr/bin/env python3
"""Trend Micro Vision One File Security (V1FS) containerized scanner."""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
from pathlib import Path
from typing import Iterable

import amaas.grpc

EICAR_SIGNATURE = (
    r"X5O!P%@AP[4\PZX54(P^)7CC)7}$EICAR-STANDARD-ANTIVIRUS-TEST-FILE!$H+H*"
)

SUPPORTED_REGIONS = {
    "us-east-1",
    "us-1",
    "eu-central-1",
    "eu-1",
    "ap-southeast-1",
    "ap-1",
    "ap-southeast-2",
    "ap-2",
    "ap-northeast-1",
    "ap-3",
    "ap-south-1",
    "ap-4",
    "ca-central-1",
    "ca-1",
    "trend-us-1",
}

log = logging.getLogger("v1fs-scanner")


def configure_logging(verbose: bool) -> None:
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        stream=sys.stderr,
    )


def write_eicar(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(EICAR_SIGNATURE)
    log.info("Wrote EICAR test file to %s", path)
    return path


def iter_targets(target: Path) -> Iterable[Path]:
    if target.is_file():
        yield target
        return
    if target.is_dir():
        for entry in sorted(target.rglob("*")):
            if entry.is_file():
                yield entry
        return
    raise FileNotFoundError(f"Target path does not exist: {target}")


def parse_result(raw: object) -> dict:
    if isinstance(raw, (bytes, str)):
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            return {"raw": raw.decode() if isinstance(raw, bytes) else raw}
    if isinstance(raw, dict):
        return raw
    return {"raw": repr(raw)}


def scan_one(handle, path: Path) -> dict:
    log.info("Scanning %s", path)
    raw = amaas.grpc.scan_file(handle, file_name=str(path))
    result = parse_result(raw)
    result.setdefault("file", str(path))
    return result


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Scan files with Trend Micro Vision One File Security.",
    )
    parser.add_argument(
        "target",
        nargs="?",
        help="File or directory to scan. Defaults to a generated EICAR test file.",
    )
    parser.add_argument(
        "--region",
        default=os.environ.get("V1_REGION"),
        help="Vision One region (or set V1_REGION).",
    )
    parser.add_argument(
        "--api-key",
        default=os.environ.get("V1_API_KEY"),
        help="Vision One API key (or set V1_API_KEY).",
    )
    parser.add_argument(
        "--eicar-path",
        default=os.environ.get("V1_EICAR_PATH", "/scan/eicar.com"),
        help="Where to write the EICAR test file when no target is provided.",
    )
    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="Enable debug logging.",
    )
    return parser


def validate_credentials(api_key: str | None, region: str | None) -> tuple[str, str]:
    if not api_key:
        log.error("Missing V1_API_KEY. Set the env var or pass --api-key.")
        sys.exit(2)
    if not region:
        log.error("Missing V1_REGION. Set the env var or pass --region.")
        sys.exit(2)
    if region not in SUPPORTED_REGIONS:
        log.warning(
            "Region %r is not in the known list; the SDK may still accept it.",
            region,
        )
    return api_key, region


def resolve_target(raw_target: str | None, eicar_path: str) -> Path:
    if raw_target:
        return Path(raw_target).expanduser().resolve()
    return write_eicar(Path(eicar_path).expanduser().resolve())


def main(argv: list[str] | None = None) -> int:
    args = build_arg_parser().parse_args(argv)
    configure_logging(args.verbose)

    api_key, region = validate_credentials(args.api_key, args.region)
    target = resolve_target(args.target, args.eicar_path)

    log.info("Initializing V1FS client in region %s", region)
    handle = amaas.grpc.init_by_region(region=region, api_key=api_key)

    results: list[dict] = []
    exit_code = 0
    try:
        for path in iter_targets(target):
            try:
                results.append(scan_one(handle, path))
            except Exception as exc:
                log.exception("Scan failed for %s", path)
                results.append({"file": str(path), "error": str(exc)})
                exit_code = 1
    finally:
        try:
            amaas.grpc.quit(handle)
        except Exception:
            log.debug("Error while closing V1FS handle", exc_info=True)

    json.dump(results if len(results) != 1 else results[0], sys.stdout, indent=2, default=str)
    sys.stdout.write("\n")
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
