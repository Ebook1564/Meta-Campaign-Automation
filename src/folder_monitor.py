import time
from pathlib import Path
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler


class ImageHandler(FileSystemEventHandler):
    def __init__(self, process_callback):
        self.process_callback = process_callback
        self.image_extensions = {".jpg", ".jpeg", ".png", ".gif", ".bmp"}

    def on_created(self, event):
        if event.is_directory:
            return
        path = Path(event.src_path)
        if path.suffix.lower() in self.image_extensions:
            time.sleep(1)
            self.process_callback(str(path))


class FolderMonitor:
    def __init__(self, watch_folder: str, process_callback):
        self.watch_folder = Path(watch_folder)
        self.process_callback = process_callback
        self.observer = Observer()
        self.handler = ImageHandler(process_callback)

    def start(self):
        self.watch_folder.mkdir(parents=True, exist_ok=True)
        self.observer.schedule(self.handler, str(self.watch_folder), recursive=False)
        self.observer.start()
        print(f"Watching folder: {self.watch_folder}")
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            self.observer.stop()
        self.observer.join()
