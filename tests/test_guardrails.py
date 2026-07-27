from core.guardrails import GuardrailEngine, GuardrailViolation


def test_guardrail_blocking_no_ip_routing():
    engine = GuardrailEngine()
    bad_config = """hostname SW-TEST
no ip routing
vlan 10
 name DATA
"""
    violations = engine.validate(bad_config)
    assert engine.has_blocking_violations(violations)
    assert any(v.rule_name == "NO_IP_ROUTING" for v in violations)


def test_guardrail_blocking_mgmt_shutdown():
    engine = GuardrailEngine()
    bad_config = """hostname SW-TEST
interface Vlan99
 description Mgmt
 shutdown
"""
    violations = engine.validate(bad_config, mgmt_vlan_id=99)
    assert engine.has_blocking_violations(violations)


def test_guardrail_warning_unencrypted_passwords():
    engine = GuardrailEngine()
    warn_config = """hostname SW-TEST
username admin password mysecretpass
"""
    violations = engine.validate(warn_config)
    assert not engine.has_blocking_violations(violations)
    assert any(v.rule_name == "UNENCRYPTED_PASSWORDS" for v in violations)


def test_guardrail_clean_config():
    engine = GuardrailEngine()
    clean_config = """hostname SW-TEST
username admin privilege 15 secret SuperSecret!
interface Vlan99
 ip address 192.168.10.50 255.255.255.0
 no shutdown
"""
    violations = engine.validate(clean_config)
    assert not engine.has_blocking_violations(violations)
    assert len([v for v in violations if v.severity == "BLOCK"]) == 0
