import pytest
from pydantic import ValidationError, SecretStr
from inventory.schema import VlanConfig, SwitchConfig, InventorySchema, ResolvedCredentials, DeviceConnectionParams


def test_vlan_config_valid():
    vlan = VlanConfig(id=10, name="DATA")
    assert vlan.id == 10
    assert vlan.name == "DATA"


def test_vlan_config_invalid_id():
    with pytest.raises(ValidationError):
        VlanConfig(id=5000, name="INVALID")


def test_switch_config_validation():
    sw = SwitchConfig(
        hostname="SW-01",
        platform="cisco_ios",
        management_ip="192.168.10.50",
        subnet_mask="255.255.255.0",
        default_gateway="192.168.10.1",
        domain_name="company.local",
        credential_ref="core_admin",
        vlan_list=[VlanConfig(id=10, name="DATA")],
    )
    assert sw.hostname == "SW-01"
    assert sw.management_ip == "192.168.10.50"


def test_switch_config_invalid_ip():
    with pytest.raises(ValidationError):
        SwitchConfig(
            hostname="SW-01",
            management_ip="999.999.999.999",
            subnet_mask="255.255.255.0",
            default_gateway="192.168.10.1",
            credential_ref="core_admin",
        )


def test_secret_str_masking():
    creds = ResolvedCredentials(username="admin", password=SecretStr("SuperSecret123!"))
    assert "SuperSecret123!" not in repr(creds)
    assert "***" in repr(creds)
    assert creds.password.get_secret_value() == "SuperSecret123!"
