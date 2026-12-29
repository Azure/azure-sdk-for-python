"""Print a TOML file as JSON so pipeline scripts (e.g. PowerShell) can read it with ConvertFrom-Json."""

import argparse
import json
import sys

try:
    import tomllib
except ModuleNotFoundError:  # Python 3.10
    from pip._vendor import tomli as tomllib


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", help="TOML file to convert")
    path = parser.parse_args().path
    try:
        with open(path, "rb") as file:
            document = tomllib.load(file)
    except FileNotFoundError:
        sys.exit(f"{path}: file not found")
    except tomllib.TOMLDecodeError as error:
        sys.exit(f"{path}: invalid TOML: {error}")
    json.dump(document, sys.stdout, default=str)


if __name__ == "__main__":
    main()
