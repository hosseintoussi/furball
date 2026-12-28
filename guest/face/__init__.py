"""Furball's face, in parts. `deck.py` puts them together: each part is a class that holds the methods for one area of the screen."""
import os

import gi

os.environ["NO_AT_BRIDGE"] = "1"  # otherwise GTK waits seconds for an accessibility service that isn't there
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
