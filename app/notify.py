"""A macOS notification (top right of the screen). Text is passed as arguments, never as script."""
import subprocess

SCRIPT = ["on run argv", "display notification (item 2 of argv) with title (item 1 of argv) sound name \"Glass\"",
          "end run"]


def send(title, text):
    command = ["/usr/bin/osascript"]
    for line in SCRIPT:
        command += ["-e", line]
    try:
        subprocess.Popen(command + ["--", title, text], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        pass  # a missed notification must never stop the work
