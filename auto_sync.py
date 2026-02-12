import time
import requests
import json
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler

# 1. Your Verified Google Apps Script Web App URL
URL = "https://script.google.com/macros/s/AKfycbyKj48Anblf5NHS9GuNkjilHzt8kQwPIFa8VgRxJajyCNqd4_5WvZmJ0mT8BT2n86WT/exec"

# 2. File to monitor (e.g., a log or csv file in your folder)
FILE_TO_WATCH = "data.csv" 

class SyncHandler(FileSystemEventHandler):
    def on_modified(self, event):
        # Only trigger if the specific file is modified
        if not event.is_directory and event.src_path.endswith(FILE_TO_WATCH):
            print(f"Change detected in {FILE_TO_WATCH}. Syncing to Google Sheets...")
            self.send_to_sheets()

    def send_to_sheets(self):
        try:
            with open(FILE_TO_WATCH, "r") as f:
                lines = f.readlines()
                if lines:
                    # Get the most recent line added to the file
                    last_line = lines[-1].strip().split(",")
                    payload = {"values": last_line}
                    
                    # Use -L (location) logic: follow redirects
                    response = requests.post(URL, json=payload)
                    print(f"Sync Result: {response.status_code}")
        except Exception as e:
            print(f"Sync Error: {e}")

if __name__ == "__main__":
    event_handler = SyncHandler()
    observer = Observer()
    observer.schedule(event_handler, path=".", recursive=False)
    observer.start()
    print(f"Now monitoring {FILE_TO_WATCH}. Press Ctrl+C to stop.")
    try:
        while True:
            time.sleep(1) # Keep the main thread alive
    except KeyboardInterrupt:
        observer.stop()
    observer.join()
