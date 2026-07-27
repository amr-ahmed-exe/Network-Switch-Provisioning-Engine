from typing import List, Literal, Optional
from pydantic import BaseModel, Field, SecretStr, field_validator
import ipaddress


class VlanConfig(BaseModel):
    id: int = Field(..., ge=1, le=4094, description="VLAN ID between 1 and 4094")
    name: str = Field(..., min_length=1, max_length=32, description="VLAN Name")


class SwitchConfig(BaseModel):
    hostname: str = Field(..., min_length=1, max_length=64, description="Switch Hostname")
    platform: Literal["cisco_ios", "arista_eos"] = Field("cisco_ios", description="Network OS platform")
    management_ip: str = Field(..., description="Management IPv4 address")
    subnet_mask: str = Field(..., description="Subnet mask e.g. 255.255.255.0")
    default_gateway: str = Field(..., description="Default gateway IPv4 address")
    domain_name: str = Field("company.local", description="Domain name for SSH keys")
    credential_ref: str = Field(..., description="Reference key for credential lookup")
    vlan_list: List[VlanConfig] = Field(default_factory=list, description="List of configured VLANs")

    @field_validator("management_ip", "default_gateway")
    @classmethod
    def validate_ipv4(cls, v: str) -> str:
        try:
            ipaddress.IPv4Address(v)
        except ValueError:
            raise ValueError(f"Invalid IPv4 address: {v}")
        return v

    @field_validator("subnet_mask")
    @classmethod
    def validate_subnet_mask(cls, v: str) -> str:
        try:
            ipaddress.IPv4Network(f"0.0.0.0/{v}")
        except ValueError:
            raise ValueError(f"Invalid subnet mask: {v}")
        return v


class InventorySchema(BaseModel):
    switches: List[SwitchConfig]


class ResolvedCredentials(BaseModel):
    username: str
    password: SecretStr

    def __repr__(self) -> str:
        return f"ResolvedCredentials(username='{self.username}', password='***')"

    def __str__(self) -> str:
        return self.__repr__()


class DeviceConnectionParams(BaseModel):
    device_type: str
    host: str
    username: str
    password: SecretStr
    port: int = 22
    fast_cli: bool = False
    secret: Optional[SecretStr] = None

    def __repr__(self) -> str:
        return f"DeviceConnectionParams(device_type='{self.device_type}', host='{self.host}', username='{self.username}', password='***')"

    def __str__(self) -> str:
        return self.__repr__()
