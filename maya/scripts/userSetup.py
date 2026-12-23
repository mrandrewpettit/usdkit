"""Maya startup hook for the usdkit module."""
import logging

try:
    from usdkit.hosts.maya import startup

    startup.install()
except Exception:
    logging.getLogger("usdkit").exception("usdkit startup failed")
