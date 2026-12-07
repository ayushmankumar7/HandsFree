# Double-click (or autostart) launcher: runs HandsFree in the tray, no console window.
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from handsfree.app import main

main()
