import os
import yaml
from typing import List, Dict, Any, Tuple
from jinja2 import Environment, FileSystemLoader
from inventory.schema import InventorySchema, SwitchConfig, ResolvedCredentials
from core.credentials import CredentialResolver
from templates.base.vendor_profile import get_vendor_profile, VendorProfile


class InventoryLoader:

    def __init__(self, inventory_file: str, template_dir: str = "templates", secrets_backend: str = "env"):
        self.inventory_file = inventory_file
        self.template_dir = template_dir
        self.credentials_resolver = CredentialResolver(backend=secrets_backend)
        self.env = Environment(
            loader=FileSystemLoader(self.template_dir),
            trim_blocks=True,
            lstrip_blocks=True,
        )

    def load_inventory(self) -> InventorySchema:
        if not os.path.exists(self.inventory_file):
            raise FileNotFoundError(f"Inventory file not found: {self.inventory_file}")

        with open(self.inventory_file, "r") as f:
            raw_data = yaml.safe_load(f)

        return InventorySchema.model_validate(raw_data)

    def get_switch(self, hostname: str) -> SwitchConfig:
        inventory = self.load_inventory()
        for sw in inventory.switches:
            if sw.hostname.lower() == hostname.lower():
                return sw
        raise ValueError(f"Switch '{hostname}' not found in inventory {self.inventory_file}")

    def render_config(
        self,
        switch: SwitchConfig,
        credentials: ResolvedCredentials,
        day_stage: str = "day0"
    ) -> Tuple[str, VendorProfile]:
        profile = get_vendor_profile(switch.platform)
        template_name = profile.day0_template if day_stage == "day0" else profile.day1_template
        template = self.env.get_template(template_name)

        context = {
            "hostname": switch.hostname,
            "platform": switch.platform,
            "management_ip": switch.management_ip,
            "subnet_mask": switch.subnet_mask,
            "default_gateway": switch.default_gateway,
            "domain_name": switch.domain_name,
            "admin_user": credentials.username,
            "admin_password": credentials.password.get_secret_value(),
            "vlan_list": [v.model_dump() for v in switch.vlan_list],
        }

        rendered = template.render(context)
        return rendered, profile
