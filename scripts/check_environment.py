import importlib.metadata
import shutil
import sys


def main() -> int:
    print(f"Python: {sys.version.split()[0]} ({sys.executable})")
    for command in ("node", "npm", "docker", "git"):
        print(f"{command}: {shutil.which(command) or 'not found'}")
    for package in ("fastapi", "numpy", "Pillow", "scikit-image", "scikit-learn"):
        try:
            print(f"{package}: {importlib.metadata.version(package)}")
        except importlib.metadata.PackageNotFoundError:
            print(f"{package}: not installed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

