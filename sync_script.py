import time
import requests
import json
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler

# Your Verified URL
URL = "https://script.google.com/macros/s/AKfycbyKj48Anblf5NHS9GuNkjilHzt8kQwPIFa8VgRxJajyCNqd4_5WvZmJ0mT8BT2n86WT/exec"
FILE_TO_WATCH = "data.csv"

class SyncHandler(FileSystemEventHandler):
    def on_modified(self, event):
        # Watch specifically for changes to data.csv
        if not event.is_directory and event.src_path.endswith(FILE_TO_WATCH):
            with open(FILE_TO_WATCH, "r") as f:
                lines = f.readlines()
                if lines:
                    # Send the very last line added to the file
                    last_line = lines[-1].strip().split(",")
                    payload = {"values": last_line}
                    try:
                        requests.post(URL, json=payload)
                        print(f"✅ Synced: {last_line}")
                    except Exception as e:
                        print(f"❌ Error: {e}")

if __name__ == "__main__":
    observer = Observer()
    observer.schedule(SyncHandler(), path=".", recursive=False)
    observer.start()
    print(f"👀 Monitoring {FILE_TO_WATCH}... (Ctrl+C to stop)")
    try:
        while True:
            time.sleep(1) # Keep running in the background
    except KeyboardInterrupt:
        observer.stop()
    observer.join()
