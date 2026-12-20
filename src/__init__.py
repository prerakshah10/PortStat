"""PortStat: Windows tray utility for local listening TCP ports."""

import logging

__version__ = "1.1.1"

# Library-style default: stay silent unless setup_logging() attaches a handler.
logging.getLogger("src").addHandler(logging.NullHandler())
