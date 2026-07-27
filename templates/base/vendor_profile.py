from dataclasses import dataclass
from typing import Dict


@dataclass
class VendorProfile:
    platform: str
    netmiko_device_type: str
    day0_template: str
    day1_template: str
    show_running_config_cmd: str
    save_config_cmd: str
    supports_confirm: bool
    confirm_cmd: str
    cancel_confirm_cmd: str
    timed_reload_cmd: str
    cancel_reload_cmd: str


CISCO_IOS_PROFILE = VendorProfile(
    platform="cisco_ios",
    netmiko_device_type="cisco_ios",
    day0_template="cisco_ios/day0.j2",
    day1_template="cisco_ios/day1.j2",
    show_running_config_cmd="show running-config",
    save_config_cmd="write memory",
    supports_confirm=True,
    confirm_cmd="configure confirm",
    cancel_confirm_cmd="",
    timed_reload_cmd="reload in 5",
    cancel_reload_cmd="reload cancel",
)

ARISTA_EOS_PROFILE = VendorProfile(
    platform="arista_eos",
    netmiko_device_type="arista_eos",
    day0_template="arista_eos/day0.j2",
    day1_template="arista_eos/day1.j2",
    show_running_config_cmd="show running-config",
    save_config_cmd="write memory",
    supports_confirm=True,
    confirm_cmd="configure session",
    cancel_confirm_cmd="abort",
    timed_reload_cmd="reload in 5",
    cancel_reload_cmd="reload cancel",
)

VENDOR_PROFILES: Dict[str, VendorProfile] = {
    "cisco_ios": CISCO_IOS_PROFILE,
    "arista_eos": ARISTA_EOS_PROFILE,
}


def get_vendor_profile(platform: str) -> VendorProfile:
    if platform not in VENDOR_PROFILES:
        raise ValueError(f"Unsupported vendor platform: '{platform}'. Supported: {list(VENDOR_PROFILES.keys())}")
    return VENDOR_PROFILES[platform]
