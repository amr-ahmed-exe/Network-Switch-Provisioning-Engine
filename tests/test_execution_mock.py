from pydantic import SecretStr
from inventory.schema import SwitchConfig, VlanConfig, ResolvedCredentials
from templates.base.vendor_profile import CISCO_IOS_PROFILE
from core.execution import ExecutionEngine


def test_mock_deploy_success():
    engine = ExecutionEngine(mock_mode=True)
    sw = SwitchConfig(
        hostname="SW-MOCK-01",
        platform="cisco_ios",
        management_ip="192.168.10.50",
        subnet_mask="255.255.255.0",
        default_gateway="192.168.10.1",
        domain_name="company.local",
        credential_ref="core_admin",
        vlan_list=[VlanConfig(id=10, name="DATA")],
    )
    creds = ResolvedCredentials(username="admin", password=SecretStr("password123"))

    config_cmd = "hostname SW-MOCK-01\nvlan 10\n name DATA"
    status, logs = engine.deploy_config(sw, creds, config_cmd, CISCO_IOS_PROFILE)

    assert status == "SUCCESS"
    assert "Separate-socket health check PASSED!" in logs


def test_mock_deploy_health_check_failure_triggers_rollback():
    engine = ExecutionEngine(mock_mode=True)
    sw = SwitchConfig(
        hostname="SW-MOCK-02",
        platform="cisco_ios",
        management_ip="192.168.10.51",
        subnet_mask="255.255.255.0",
        default_gateway="192.168.10.1",
        domain_name="company.local",
        credential_ref="core_admin",
        vlan_list=[VlanConfig(id=10, name="DATA")],
    )
    creds = ResolvedCredentials(username="admin", password=SecretStr("password123"))

    # Config command injected with simulation flag
    config_cmd = "SIMULATE_HEALTH_CHECK_FAILURE\nhostname SW-MOCK-02"
    status, logs = engine.deploy_config(sw, creds, config_cmd, CISCO_IOS_PROFILE)

    assert status == "ROLLED_BACK"
    assert "Switch configuration rolled back" in logs
