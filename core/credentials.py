import os
import getpass
from typing import Optional
from dotenv import load_dotenv
from pydantic import SecretStr
from inventory.schema import ResolvedCredentials

# Load .env file automatically if present
load_dotenv()


class CredentialResolver:
    """
    Resolves credential_ref -> ResolvedCredentials using env vars, optional Vault, or interactive prompt.
    """

    def __init__(self, backend: str = "env"):
        self.backend = backend.lower()

    def resolve(self, credential_ref: str, interactive: bool = True) -> ResolvedCredentials:
        if self.backend == "env":
            return self._resolve_env(credential_ref, interactive)
        elif self.backend == "vault":
            return self._resolve_vault(credential_ref)
        else:
            raise ValueError(f"Unsupported credentials backend: {self.backend}")

    def _resolve_env(self, credential_ref: str, interactive: bool) -> ResolvedCredentials:
        prefix = f"SWPROV_{credential_ref.upper()}"
        user_key = f"{prefix}_USER"
        pass_key = f"{prefix}_PASS"

        username = os.environ.get(user_key)
        password = os.environ.get(pass_key)

        if not username and interactive:
            print(f"[!] Missing environment variable '{user_key}' for credential_ref '{credential_ref}'")
            username = input(f"Enter username for {credential_ref}: ").strip()

        if not password and interactive:
            print(f"[!] Missing environment variable '{pass_key}' for credential_ref '{credential_ref}'")
            password = getpass.getpass(f"Enter password for {credential_ref}: ").strip()

        if not username or not password:
            raise ValueError(
                f"Could not resolve credentials for '{credential_ref}'. Set {user_key} and {pass_key} in environment/.env"
            )

        return ResolvedCredentials(username=username, password=SecretStr(password))

    def _resolve_vault(self, credential_ref: str) -> ResolvedCredentials:
        # Vault integration stub (can be extended with hvac library if installed)
        try:
            import hvac  # type: ignore
            client = hvac.Client(url=os.getenv("VAULT_ADDR"), token=os.getenv("VAULT_TOKEN"))
            secret_data = client.secrets.kv.v2.read_secret_version(path=f"network/{credential_ref}")['data']['data']
            return ResolvedCredentials(
                username=secret_data['username'],
                password=SecretStr(secret_data['password'])
            )
        except ImportError:
            raise RuntimeError("hvac library is required for Vault credentials backend. Install with: pip install hvac")
        except Exception as e:
            raise RuntimeError(f"Failed to fetch secret '{credential_ref}' from Vault: {str(e)}")
