import sys

from lumen_api.tenancy.operator import run

if __name__ == "__main__":
    raise SystemExit(run(sys.argv[1:]))
