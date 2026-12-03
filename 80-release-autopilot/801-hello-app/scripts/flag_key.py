"""Print each flag key that a variation() call in a file uses, one per line.

prove-setup.sh calls this on the app's server.py in your private repo. The toggle then
follows the code that actually runs, not a name written in the docs.
"""

import re
import sys

PATTERN = re.compile(r"""variation\(\s*["']([^"']+)["']""")

with open(sys.argv[1]) as handle:
    keys = sorted(set(PATTERN.findall(handle.read())))

for key in keys:
    print(key)
