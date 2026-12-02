"""Print a greeting. Run with: python3 app.py Marco"""

import sys
from greeting import greeting


def main() -> None:
    name = sys.argv[1] if len(sys.argv) > 1 else "world"
    print(greeting(name))


if __name__ == "__main__":
    main()
