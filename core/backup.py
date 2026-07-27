import os
from datetime import datetime
from typing import List, Optional


class BackupManager:

    def __init__(self, backup_dir: str = "backups", max_retention: int = 10):
        self.backup_dir = backup_dir
        self.max_retention = max_retention
        os.makedirs(self.backup_dir, exist_ok=True)

    def save_snapshot(self, hostname: str, config_content: str, suffix: str = "pre") -> str:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"{hostname}_{timestamp}_{suffix}.cfg"
        filepath = os.path.join(self.backup_dir, filename)

        with open(filepath, "w") as f:
            f.write(config_content)

        self.prune(hostname)
        return filepath

    def prune(self, hostname: str) -> None:
        files = [
            os.path.join(self.backup_dir, f)
            for f in os.listdir(self.backup_dir)
            if f.startswith(f"{hostname}_") and f.endswith(".cfg")
        ]
        files.sort(key=lambda x: os.path.getmtime(x))

        while len(files) > self.max_retention:
            to_remove = files.pop(0)
            try:
                os.remove(to_remove)
            except OSError:
                pass

    def get_latest_backup(self, hostname: str) -> Optional[str]:
        files = [
            os.path.join(self.backup_dir, f)
            for f in os.listdir(self.backup_dir)
            if f.startswith(f"{hostname}_") and f.endswith(".cfg")
        ]
        if not files:
            return None
        files.sort(key=lambda x: os.path.getmtime(x), reverse=True)
        return files[0]

    def read_backup(self, filepath: str) -> str:
        if not os.path.exists(filepath):
            raise FileNotFoundError(f"Backup file not found: {filepath}")
        with open(filepath, "r") as f:
            return f.read()
