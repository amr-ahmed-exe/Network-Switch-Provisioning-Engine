import time
from typing import Dict, Any, Tuple, Optional
from pydantic import SecretStr
from inventory.schema import SwitchConfig, ResolvedCredentials, DeviceConnectionParams
from templates.base.vendor_profile import VendorProfile, get_vendor_profile
from core.backup import BackupManager

# Try importing netmiko
try:
    from netmiko import ConnectHandler, NetmikoTimeoutException, NetmikoAuthenticationException
except ImportError:
    ConnectHandler = None
    NetmikoTimeoutException = Exception
    NetmikoAuthenticationException = Exception


class ExecutionEngine:

    def __init__(self, mock_mode: bool = False, backup_manager: Optional[BackupManager] = None):
        self.mock_mode = mock_mode
        self.backup_manager = backup_manager or BackupManager()

    def fetch_running_config(
        self,
        switch: SwitchConfig,
        credentials: ResolvedCredentials,
        vendor_profile: VendorProfile
    ) -> str:
        if self.mock_mode:
            return f"""hostname {switch.hostname}
ip domain-name {switch.domain_name}
vlan 1
 name default
vlan 99
 name MANAGEMENT
interface Vlan99
 ip address {switch.management_ip} {switch.subnet_mask}
 no shutdown
"""

        if ConnectHandler is None:
            raise RuntimeError("Netmiko library is not installed. Install with: pip install netmiko")

        conn_params = {
            "device_type": vendor_profile.netmiko_device_type,
            "host": switch.management_ip,
            "username": credentials.username,
            "password": credentials.password.get_secret_value(),
            "fast_cli": False,
        }

        try:
            connection = ConnectHandler(**conn_params)
            output = connection.send_command(vendor_profile.show_running_config_cmd)
            connection.disconnect()
            return output
        except (NetmikoTimeoutException, NetmikoAuthenticationException) as e:
            raise RuntimeError(f"Failed to fetch running-config from {switch.hostname} ({switch.management_ip}): {str(e)}")

    def deploy_config(
        self,
        switch: SwitchConfig,
        credentials: ResolvedCredentials,
        config_commands: str,
        vendor_profile: VendorProfile,
        health_check_timeout: int = 60
    ) -> Tuple[str, str]:
        """
        Deploy configuration to switch with backup, safety timer, separate-socket health check, and rollback logic.
        Returns Tuple: (status, stdout_logs)
        Possible statuses: 'SUCCESS', 'ROLLED_BACK', 'FAILED'
        """
        logs = []
        logs.append(f"[*] Initiating deployment for {switch.hostname} ({switch.management_ip})...")

        # Step 1: Pre-change backup
        try:
            live_config = self.fetch_running_config(switch, credentials, vendor_profile)
            backup_path = self.backup_manager.save_snapshot(switch.hostname, live_config, suffix="pre")
            logs.append(f"[+] Saved pre-change backup to: {backup_path}")
        except Exception as e:
            logs.append(f"[!] Pre-change backup failed: {str(e)}")
            return "FAILED", "\n".join(logs)

        # Mock Mode Execution Path
        if self.mock_mode:
            logs.append("[*] [MOCK MODE] Connecting to target switch via SSH/Console...")
            logs.append(f"[*] [MOCK MODE] Arming safety reload timer: '{vendor_profile.timed_reload_cmd}'...")
            logs.append("[*] [MOCK MODE] Applying rendered configuration commands...")
            logs.append("[+] [MOCK MODE] Configuration set applied successfully.")

            # Simulate Health Check on separate socket
            logs.append("[*] [MOCK MODE] Opening NEW separate SSH socket for post-push health check...")
            logs.append("[*] [MOCK MODE] Running: 'show ip interface brief' and 'show ip ssh'...")
            
            # Check if test scenario simulates failure
            if "SIMULATE_HEALTH_CHECK_FAILURE" in config_commands:
                logs.append("[-] [MOCK MODE] Health check failed! New SSH socket timed out / unreachable.")
                logs.append("[-] [MOCK MODE] Safety reload timer allowed to fire automatically.")
                logs.append("[!] [MOCK MODE] Switch configuration rolled back to pre-change state.")
                return "ROLLED_BACK", "\n".join(logs)

            logs.append("[+] [MOCK MODE] Separate-socket health check PASSED!")
            logs.append(f"[*] [MOCK MODE] Cancelling safety reload and writing memory: '{vendor_profile.save_config_cmd}'...")
            
            # Post backup
            post_backup = self.backup_manager.save_snapshot(switch.hostname, config_commands, suffix="post")
            logs.append(f"[+] [MOCK MODE] Post-change audit snapshot saved: {post_backup}")
            return "SUCCESS", "\n".join(logs)

        # Real Hardware Netmiko Execution Path
        if ConnectHandler is None:
            raise RuntimeError("Netmiko library is required for real hardware deployment.")

        conn_params = {
            "device_type": vendor_profile.netmiko_device_type,
            "host": switch.management_ip,
            "username": credentials.username,
            "password": credentials.password.get_secret_value(),
            "fast_cli": False,
        }

        try:
            connection = ConnectHandler(**conn_params)
            
            # Arm timed reload if supported
            if vendor_profile.timed_reload_cmd:
                logs.append(f"[*] Arming timed safety reload: '{vendor_profile.timed_reload_cmd}'...")
                connection.send_command_timing(vendor_profile.timed_reload_cmd)
                connection.send_command_timing("\n")

            # Push configuration commands
            logs.append("[*] Pushing configuration set to switch...")
            config_lines = [line for line in config_commands.splitlines() if line.strip() and not line.strip().startswith("!")]
            push_output = connection.send_config_set(config_lines)
            logs.append(push_output)

            # Close initial socket before health check
            connection.disconnect()
            logs.append("[*] Initial configuration socket closed.")

            # Separate-socket Health Check Verification
            logs.append(f"[*] Initiating separate-socket health check (timeout {health_check_timeout}s)...")
            time.sleep(2)  # Short stabilization pause

            health_check_passed = False
            try:
                hc_connection = ConnectHandler(**conn_params)
                hc_output = hc_connection.send_command("show ip interface brief")
                ssh_output = hc_connection.send_command("show ip ssh")

                if "up" in hc_output.lower():
                    logs.append("[+] Separate-socket health check verification PASSED!")
                    health_check_passed = True

                    # Cancel timed reload and save config
                    if vendor_profile.cancel_reload_cmd:
                        hc_connection.send_command_timing(vendor_profile.cancel_reload_cmd)
                    
                    logs.append(f"[*] Saving configuration: '{vendor_profile.save_config_cmd}'...")
                    hc_connection.save_config()
                
                hc_connection.disconnect()
            except Exception as hc_err:
                logs.append(f"[-] Separate-socket health check failed: {str(hc_err)}")

            if health_check_passed:
                # Save post-change audit snapshot
                post_live = self.fetch_running_config(switch, credentials, vendor_profile)
                self.backup_manager.save_snapshot(switch.hostname, post_live, suffix="post")
                return "SUCCESS", "\n".join(logs)
            else:
                logs.append("[!] Health check failed! Safety reload timer will revert switch to clean state.")
                return "ROLLED_BACK", "\n".join(logs)

        except (NetmikoTimeoutException, NetmikoAuthenticationException) as e:
            logs.append(f"[!] Deployment failed with connection error: {str(e)}")
            return "FAILED", "\n".join(logs)
        except Exception as ex:
            logs.append(f"[!] Unexpected error during deployment: {str(ex)}")
            return "FAILED", "\n".join(logs)
