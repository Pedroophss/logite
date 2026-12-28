"""Where things are: next to the code when run from source, in the user's folder when installed."""
import os
import sys

INSTALLED = getattr(sys, "frozen", False)
HERE = sys._MEIPASS if INSTALLED else os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(os.environ["APPDATA"], "logite") if INSTALLED else HERE
os.makedirs(DATA, exist_ok=True)
