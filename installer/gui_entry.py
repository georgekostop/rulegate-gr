"""PyInstaller entry: desktop window."""
import sys

import _frozen_env

_frozen_env.prepare()

from rulegate_gr.gui import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
