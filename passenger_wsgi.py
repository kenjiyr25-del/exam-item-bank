"""Entry point for Hostinger (and other cPanel/hPanel hosts) "Setup Python App",
which runs apps through Phusion Passenger. Passenger looks for a variable
named `application` in this file.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from itembank import create_app  # noqa: E402

application = create_app()
