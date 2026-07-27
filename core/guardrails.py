import re
from dataclasses import dataclass
from typing import List, Literal, Optional

try:
    from ciscoconfparse2 import CiscoConfParse
except ImportError:
    # Graceful fallback if ciscoconfparse2 is not yet installed
    CiscoConfParse = None


@dataclass
class GuardrailViolation:
    severity: Literal["BLOCK", "WARN"]
    line_number: Optional[int]
    rule_name: str
    message: str


class GuardrailEngine:
    """
    Two-layer pre-flight safety inspector:
    Layer 1: Lexical / Regex check (fast search for destructive commands)
    Layer 2: Structural check using ciscoconfparse2 (hierarchy & context analysis)
    """

    REGEX_RULES = [
        (
            "BLOCK",
            "NO_IP_ROUTING",
            r"^\s*no\s+ip\s+routing\b",
            "Destructive command detected: 'no ip routing' breaks layer-3 routing.",
        ),
        (
            "BLOCK",
            "SHUTDOWN_MGMT_VLAN",
            r"^\s*interface\s+Vlan99\s*\n\s*shutdown\b",
            "Management interface Vlan99 must not be shut down.",
        ),
        (
            "WARN",
            "UNENCRYPTED_PASSWORDS",
            r"^\s*username\s+\S+\s+password\s+\b",
            "Warning: Use 'secret' instead of cleartext 'password' for users.",
        ),
        (
            "BLOCK",
            "RELOAD_NOW",
            r"^\s*reload\s+now\b",
            "Destructive command detected: Immediate reboot command found.",
        ),
    ]

    def validate(self, config_text: str, mgmt_vlan_id: int = 99) -> List[GuardrailViolation]:
        violations: List[GuardrailViolation] = []

        # Layer 1: Regex Validation
        lines = config_text.splitlines()
        for idx, line in enumerate(lines, 1):
            for severity, rule_name, pattern, msg in self.REGEX_RULES:
                if re.search(pattern, line, re.IGNORECASE):
                    violations.append(
                        GuardrailViolation(
                            severity=severity,
                            line_number=idx,
                            rule_name=rule_name,
                            message=msg,
                        )
                    )

        # Multi-line regex check (e.g. shutdown under interface Vlan99)
        if re.search(r"interface\s+Vlan" + str(mgmt_vlan_id) + r"[\s\S]*?\bshutdown\b", config_text, re.IGNORECASE):
            # Verify it's not 'no shutdown'
            if not re.search(r"interface\s+Vlan" + str(mgmt_vlan_id) + r"[\s\S]*?\bno shutdown\b", config_text, re.IGNORECASE):
                violations.append(
                    GuardrailViolation(
                        severity="BLOCK",
                        line_number=None,
                        rule_name="MGMT_VLAN_SHUTDOWN",
                        message=f"Management VLAN {mgmt_vlan_id} stanza contains shutdown command.",
                    )
                )

        # Layer 2: Structural Validation with ciscoconfparse2
        if CiscoConfParse is not None:
            try:
                parse = CiscoConfParse(config_text.splitlines(), syntax="ios")

                # Structural Rule 1: Check management VLAN interface block
                mgmt_intfs = parse.find_objects(f"^interface Vlan{mgmt_vlan_id}")
                for intf in mgmt_intfs:
                    if intf.has_child_with(r"^\s*shutdown"):
                        violations.append(
                            GuardrailViolation(
                                severity="BLOCK",
                                line_number=intf.lineno,
                                rule_name="STRUCTURAL_MGMT_SHUTDOWN",
                                message=f"Management Interface Vlan{mgmt_vlan_id} has 'shutdown' configured.",
                            )
                        )

                # Structural Rule 2: Check for switchport access vlan reference validity
                access_vlan_lines = parse.find_objects(r"^\s*switchport access vlan \d+")
                for obj in access_vlan_lines:
                    match = re.search(r"vlan\s+(\d+)", obj.text)
                    if match:
                        vid = int(match.group(1))
                        # Verify if vlan vid is defined in config
                        vlan_objs = parse.find_objects(f"^vlan {vid}$")
                        if not vlan_objs:
                            violations.append(
                                GuardrailViolation(
                                    severity="WARN",
                                    line_number=obj.lineno,
                                    rule_name="UNDEFINED_VLAN_ASSIGNMENT",
                                    message=f"Access port assigned to VLAN {vid}, which is not explicitly defined in template.",
                                )
                            )
            except Exception as e:
                violations.append(
                    GuardrailViolation(
                        severity="WARN",
                        line_number=None,
                        rule_name="STRUCTURAL_PARSE_ERROR",
                        message=f"Structural parse warning: {str(e)}",
                    )
                )

        return violations

    @staticmethod
    def has_blocking_violations(violations: List[GuardrailViolation]) -> bool:
        return any(v.severity == "BLOCK" for v in violations)
