"""
COMNAV — Main Entry Point
Launches the Gyrocompass Data Viewer GUI.
"""

import sys
import os

# Ensure the COMNAV package directory is on the path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from gui import COMNAVApp
from log_reader import LogReader


def main():
    # Default log file: look in the parent directory
    default_log = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        'gyro_log_20260804_170033.txt',
    )

    # Accept an optional CLI argument for the log path
    log_file = sys.argv[1] if len(sys.argv) > 1 else default_log

    # Create the threaded log reader
    reader = LogReader()

    # Create the GUI and wire the reader's callback to the GUI queue
    app = COMNAVApp(log_reader=reader)
    reader.callback = app.update_data

    # Pre-load dataset and plot full history chart instantly at startup
    if os.path.exists(log_file):
        app.load_dataset_file(log_file)

    # Run the Tk main loop
    app.mainloop()


if __name__ == '__main__':
    main()
