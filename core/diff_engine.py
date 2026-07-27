import re
import difflib
from typing import List, Tuple


class DiffEngine:

    @staticmethod
    def normalize_config(config_str: str) -> List[str]:
        """
        Normalize running configuration by stripping non-functional lines:
        timestamps, comments, banner noise, trailing whitespace.
        """
        normalized_lines = []
        for line in config_str.splitlines():
            line_str = line.rstrip()
            clean_str = line_str.lstrip("!# ").strip()
            if not line_str:
                continue
            if clean_str.startswith("Building configuration") or clean_str.startswith("Current configuration"):
                continue
            if clean_str.startswith("NVRAM config last updated") or clean_str.startswith("Last configuration change"):
                continue
            normalized_lines.append(line_str)
        return normalized_lines

    @classmethod
    def generate_diff(cls, live_config: str, target_config: str) -> Tuple[List[str], bool]:
        """
        Generates unified diff between normalized live config and target rendered config.
        Returns tuple: (diff_lines, is_noop)
        """
        live_lines = cls.normalize_config(live_config)
        target_lines = cls.normalize_config(target_config)

        diff = list(
            difflib.unified_diff(
                live_lines,
                target_lines,
                fromfile="live_running_config",
                tofile="rendered_target_config",
                lineterm="",
            )
        )

        is_noop = len(diff) == 0
        return diff, is_noop
