import os
import subprocess
from pathlib import Path

from ..constants import extractor_commands

_failed_texture_extractions = set()


def clear_extraction_failures():
    _failed_texture_extractions.clear()


def _wrote_expected_file(expected_file):
    return expected_file is None or os.path.exists(expected_file)


def extract_texture_with_cli(
    extractor_path, cache_path, texture_format, internal_path, output_dir, expected_file=None
):
    failure_key = (
        str(extractor_path),
        str(cache_path),
        texture_format,
        internal_path,
        str(output_dir),
    )
    if not internal_path or failure_key in _failed_texture_extractions:
        return False

    cmd = extractor_commands["Texture"].format(
        Path(extractor_path), Path(cache_path), texture_format, internal_path, Path(output_dir)
    )

    try:
        print(f"Running command: {cmd}")
        result = subprocess.run(cmd, shell=True, capture_output=True, text=True)
        if result.returncode == 0:
            if not _wrote_expected_file(expected_file):
                print(f"Extractor wrote no texture file: {expected_file}")
                _failed_texture_extractions.add(failure_key)
                return False
            print(f"Successfully extracted texture: {internal_path}")
            return True
        else:
            print(f"Extractor failed with error: {result.stderr}")
            _failed_texture_extractions.add(failure_key)
            return False
    except Exception as e:
        print(f"Error running extractor: {e!s}")
        _failed_texture_extractions.add(failure_key)
        return False


def extract_material_with_cli(
    extractor_path, cache_path, internal_path, output_dir, expected_file=None
):
    cmd = extractor_commands["Material"].format(
        Path(extractor_path), Path(cache_path), internal_path, Path(output_dir)
    )

    try:
        print(f"Running command: {cmd}")
        result = subprocess.run(cmd, shell=True, capture_output=True, text=True)
        if result.returncode == 0:
            if not _wrote_expected_file(expected_file):
                print(f"Extractor wrote no material file: {expected_file}")
                return False
            print(f"Successfully extracted material: {internal_path}")
            return True
        else:
            print(f"Extractor failed with error: {result.stderr}")
            return False
    except Exception as e:
        print(f"Error running extractor: {e!s}")
        return False
