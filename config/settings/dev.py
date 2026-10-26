"""Local development on the clinic PC (Docker)."""

from .base import *  # noqa: F403

DEBUG = True

# Local only: lets the page checker load CRM pages in frames on the same machine. The live server keeps DENY.
X_FRAME_OPTIONS = "SAMEORIGIN"
CSP_FRAME_ANCESTORS = "'self'"
