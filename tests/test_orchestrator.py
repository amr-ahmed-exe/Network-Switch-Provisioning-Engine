from core.loader import InventoryLoader
from core.execution import ExecutionEngine
from core.orchestrator import ProvisioningOrchestrator


def test_orchestrator_batch_execution(tmp_path):
    # Setup mock inventory file
    inv_file = tmp_path / "switches.yaml"
    inv_file.write_text("""switches:
  - hostname: SW-BATCH-01
    platform: cisco_ios
    management_ip: 192.168.10.101
    subnet_mask: 255.255.255.0
    default_gateway: 192.168.10.1
    credential_ref: core_admin
    vlan_list:
      - id: 10
        name: DATA
  - hostname: SW-BATCH-02
    platform: cisco_ios
    management_ip: 192.168.10.102
    subnet_mask: 255.255.255.0
    default_gateway: 192.168.10.1
    credential_ref: core_admin
    vlan_list:
      - id: 20
        name: VOICE
""")

    # Setup environment secret for test
    import os
    os.environ["SWPROV_CORE_ADMIN_USER"] = "testadmin"
    os.environ["SWPROV_CORE_ADMIN_PASS"] = "testpass123"

    loader = InventoryLoader(inventory_file=str(inv_file))
    inv_schema = loader.load_inventory()
    execution_engine = ExecutionEngine(mock_mode=True)

    orchestrator = ProvisioningOrchestrator(
        loader=loader,
        execution_engine=execution_engine,
        max_workers=2,
    )

    results = orchestrator.run_batch(inv_schema.switches)
    assert len(results) == 2
    for r in results:
        assert r.status in ["SUCCESS", "SKIPPED_NOOP"]
