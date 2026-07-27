from core.diff_engine import DiffEngine


def test_normalize_config_strips_comments():
    raw_config = """! Building configuration...
! Current configuration : 1024 bytes
hostname SW-TEST
!
vlan 10
 name DATA
"""
    normalized = DiffEngine.normalize_config(raw_config)
    assert "hostname SW-TEST" in normalized
    assert "vlan 10" in normalized
    assert "! Building configuration..." not in normalized


def test_diff_noop_detection():
    config = """hostname SW-TEST
vlan 10
 name DATA
"""
    diff_lines, is_noop = DiffEngine.generate_diff(config, config)
    assert is_noop
    assert len(diff_lines) == 0


def test_diff_detects_changes():
    live = """hostname SW-OLD
vlan 10
 name DATA
"""
    target = """hostname SW-NEW
vlan 10
 name DATA
vlan 20
 name VOICE
"""
    diff_lines, is_noop = DiffEngine.generate_diff(live, target)
    assert not is_noop
    assert len(diff_lines) > 0
