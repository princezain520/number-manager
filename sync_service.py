import time
import requests
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler

# Use your verified URL that showed "Success" in your screenshot
GS_URL = "https://script.google.com/macros/s/AKfycbyKj48Anblf5NHS9GuNkjilHzt8kQwPIFa8VgRxJajyCNqd4_5WvZmJ0mT8BT2n86WT/exec"
FILE_TO_WATCH = "data.csv"

class SyncHandler(FileSystemEventHandler):
    def on_modified(self, event):
        # Trigger when either the Web Dashboard or Termux writes to data.csv
        if not event.is_directory and event.src_path.endswith(FILE_TO_WATCH):
            try:
                with open(FILE_TO_WATCH, "r") as f:
                    lines = f.readlines()
                    if lines:
                        last_line = lines[-1].strip().split(",")
                        # Push new data to Google Sheets
                        requests.post(GS_URL, json={"values": last_line}, timeout=10)
                        print(f"☁️ Sync Success: {last_line}")
            except Exception as e:
                print(f"⚠️ Sync Wait: {e}")

if __name__ == "__main__":
    observer = Observer()
    observer.schedule(SyncHandler(), path=".", recursive=False)
    observer.start()
    print(f"🛡️ Security Active: Monitoring {FILE_TO_WATCH} for Web & Termux updates...")
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        observer.stop()
    observer.join()
