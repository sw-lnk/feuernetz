"""Die Tests schreiben in ein eigenes Log. Muss vor dem Import von src gesetzt sein."""

import os

os.environ["LOG_FILE"] = "log_test"
