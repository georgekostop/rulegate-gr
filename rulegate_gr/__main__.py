"""`python -m rulegate_gr` starts the desktop app (the same window as the Windows installer).

    python -m rulegate_gr               open the app
    python -m rulegate_gr --selftest    check the app without opening a window
    python -m rulegate_gr.cli ...       command line (scan / gate), see README
"""

import sys

from .gui import main

sys.exit(main())
