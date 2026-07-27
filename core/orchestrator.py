import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from typing import List, Dict, Optional
from inventory.schema import InventorySchema, SwitchConfig, ResolvedCredentials
from core.loader import InventoryLoader
from core.diff_engine import DiffEngine
from core.guardrails import GuardrailEngine, GuardrailViolation
from core.execution import ExecutionEngine
from templates.base.vendor_profile import VendorProfile


@dataclass
class DeviceRunResult:
    hostname: str
    management_ip: str
    status: str  # SUCCESS, FAILED, ROLLED_BACK, SKIPPED_NOOP, SKIPPED_GUARDRAIL
    diff_lines_changed: int
    duration_seconds: float
    violations: List[GuardrailViolation]
    logs: str


class ProvisioningOrchestrator:

    def __init__(
        self,
        loader: InventoryLoader,
        execution_engine: ExecutionEngine,
        max_workers: int = 5,
        fail_fast: bool = False,
    ):
        self.loader = loader
        self.execution_engine = execution_engine
        self.max_workers = max_workers
        self.fail_fast = fail_fast
        self.guardrail_engine = GuardrailEngine()

    def run_single_device(self, switch: SwitchConfig, day_stage: str = "day0") -> DeviceRunResult:
        start_time = time.time()
        logs_list = []

        try:
            # 1. Resolve credentials
            credentials = self.loader.credentials_resolver.resolve(switch.credential_ref, interactive=False)

            # 2. Render target config
            rendered_config, vendor_profile = self.loader.render_config(switch, credentials, day_stage=day_stage)

            # 3. Guardrail pre-flight check
            violations = self.guardrail_engine.validate(rendered_config)
            if self.guardrail_engine.has_blocking_violations(violations):
                duration = time.time() - start_time
                return DeviceRunResult(
                    hostname=switch.hostname,
                    management_ip=switch.management_ip,
                    status="SKIPPED_GUARDRAIL",
                    diff_lines_changed=0,
                    duration_seconds=round(duration, 2),
                    violations=violations,
                    logs="[!] Aborted: Blocking syntax guardrail violations detected.",
                )

            # 4. Live config fetch & Diff
            live_config = self.execution_engine.fetch_running_config(switch, credentials, vendor_profile)
            diff_lines, is_noop = DiffEngine.generate_diff(live_config, rendered_config)

            if is_noop:
                duration = time.time() - start_time
                return DeviceRunResult(
                    hostname=switch.hostname,
                    management_ip=switch.management_ip,
                    status="SKIPPED_NOOP",
                    diff_lines_changed=0,
                    duration_seconds=round(duration, 2),
                    violations=violations,
                    logs="[+] Device configuration is already compliant. No-op skipped push.",
                )

            # 5. Deploy configuration
            status, logs = self.execution_engine.deploy_config(
                switch=switch,
                credentials=credentials,
                config_commands=rendered_config,
                vendor_profile=vendor_profile,
            )

            duration = time.time() - start_time
            return DeviceRunResult(
                hostname=switch.hostname,
                management_ip=switch.management_ip,
                status=status,
                diff_lines_changed=len(diff_lines),
                duration_seconds=round(duration, 2),
                violations=violations,
                logs=logs,
            )

        except Exception as e:
            duration = time.time() - start_time
            return DeviceRunResult(
                hostname=switch.hostname,
                management_ip=switch.management_ip,
                status="FAILED",
                diff_lines_changed=0,
                duration_seconds=round(duration, 2),
                violations=[],
                logs=f"[!] Device orchestration exception: {str(e)}",
            )

    def run_batch(self, switches: List[SwitchConfig], day_stage: str = "day0") -> List[DeviceRunResult]:
        results: List[DeviceRunResult] = []

        if self.max_workers <= 1:
            # Sequential execution
            for sw in switches:
                res = self.run_single_device(sw, day_stage=day_stage)
                results.append(res)
                if self.fail_fast and res.status in ["FAILED", "ROLLED_BACK", "SKIPPED_GUARDRAIL"]:
                    break
        else:
            # Parallel ThreadPoolExecutor execution
            with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
                future_to_sw = {executor.submit(self.run_single_device, sw, day_stage): sw for sw in switches}

                for future in as_completed(future_to_sw):
                    sw = future_to_sw[future]
                    try:
                        res = future.result()
                        results.append(res)
                        if self.fail_fast and res.status in ["FAILED", "ROLLED_BACK", "SKIPPED_GUARDRAIL"]:
                            executor.shutdown(wait=False, cancel_futures=True)
                            break
                    except Exception as exc:
                        results.append(
                            DeviceRunResult(
                                hostname=sw.hostname,
                                management_ip=sw.management_ip,
                                status="FAILED",
                                diff_lines_changed=0,
                                duration_seconds=0.0,
                                violations=[],
                                logs=f"Execution thread error: {str(exc)}",
                            )
                        )

        return results
