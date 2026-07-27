import sys
import typer
from typing import Optional
from rich.console import Console
from rich.table import Table
from rich.syntax import Syntax
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn

# Reconfigure stdout for UTF-8 compatibility on Windows terminal
if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

from core.loader import InventoryLoader
from core.diff_engine import DiffEngine
from core.guardrails import GuardrailEngine
from core.execution import ExecutionEngine
from core.backup import BackupManager
from core.orchestrator import ProvisioningOrchestrator

app = typer.Typer(
    help="Enterprise Automated Day-0/Day-1 Network Switch Provisioning Engine",
    add_completion=False,
)
console = Console()


@app.command("preview")
def preview_cmd(
    inventory: str = typer.Option("inventory/switches.yaml", help="Path to inventory YAML file"),
    device: Optional[str] = typer.Option(None, help="Target specific hostname"),
    day_stage: str = typer.Option("day0", help="Provisioning stage: day0 or day1"),
    secrets_backend: str = typer.Option("env", help="Secrets backend: env or vault"),
):
    """
    Render Jinja2 template for inventory switches and show pre-flight guardrail status.
    """
    console.print(Panel.fit("[bold blue]Switch Provisioning Engine - Configuration Preview[/bold blue]"))
    loader = InventoryLoader(inventory_file=inventory, secrets_backend=secrets_backend)
    inv_schema = loader.load_inventory()

    switches = inv_schema.switches
    if device:
        switches = [s for s in switches if s.hostname.lower() == device.lower()]
        if not switches:
            console.print(f"[bold red]Device '{device}' not found in inventory.[/bold red]")
            raise typer.Exit(1)

    guardrail_engine = GuardrailEngine()

    for sw in switches:
        console.rule(f"[bold green]Hostname: {sw.hostname} ({sw.management_ip})[/bold green]")
        try:
            creds = loader.credentials_resolver.resolve(sw.credential_ref, interactive=False)
            rendered, profile = loader.render_config(sw, creds, day_stage=day_stage)

            # Display rendered syntax
            syntax = Syntax(rendered, "cisco", theme="monokai", line_numbers=True)
            console.print(syntax)

            # Display Guardrails
            violations = guardrail_engine.validate(rendered)
            if violations:
                table = Table(title=f"Guardrail Analysis for {sw.hostname}", show_header=True)
                table.add_column("Severity", style="bold")
                table.add_column("Line")
                table.add_column("Rule")
                table.add_column("Message")

                for v in violations:
                    sev_style = "bold red" if v.severity == "BLOCK" else "bold yellow"
                    table.add_row(
                        f"[{sev_style}]{v.severity}[/{sev_style}]",
                        str(v.line_number or "N/A"),
                        v.rule_name,
                        v.message,
                    )
                console.print(table)
            else:
                console.print("[bold green][+] All syntax guardrail checks PASSED without violations.[/bold green]\n")

        except Exception as e:
            console.print(f"[bold red]Failed to render configuration for {sw.hostname}: {str(e)}[/bold red]\n")


@app.command("diff")
def diff_cmd(
    inventory: str = typer.Option("inventory/switches.yaml", help="Path to inventory YAML file"),
    device: Optional[str] = typer.Option(None, help="Target specific hostname"),
    mock: bool = typer.Option(True, "--mock/--live", help="Use mock switch responses or live Netmiko connection"),
    day_stage: str = typer.Option("day0", help="Provisioning stage: day0 or day1"),
    secrets_backend: str = typer.Option("env", help="Secrets backend: env or vault"),
):
    """
    Fetch live running-config and display colorized unified diff against rendered template.
    """
    console.print(Panel.fit("[bold blue]Switch Provisioning Engine - Configuration Diff[/bold blue]"))
    loader = InventoryLoader(inventory_file=inventory, secrets_backend=secrets_backend)
    inv_schema = loader.load_inventory()
    execution_engine = ExecutionEngine(mock_mode=mock)

    switches = inv_schema.switches
    if device:
        switches = [s for s in switches if s.hostname.lower() == device.lower()]

    for sw in switches:
        console.rule(f"[bold cyan]Diff preview: {sw.hostname} ({sw.management_ip})[/bold cyan]")
        try:
            creds = loader.credentials_resolver.resolve(sw.credential_ref, interactive=False)
            rendered, profile = loader.render_config(sw, creds, day_stage=day_stage)

            live_config = execution_engine.fetch_running_config(sw, creds, profile)
            diff_lines, is_noop = DiffEngine.generate_diff(live_config, rendered)

            if is_noop:
                console.print("[bold green][+] Device running configuration is already fully compliant (No-Op).[/bold green]\n")
            else:
                diff_text = "\n".join(diff_lines)
                diff_syntax = Syntax(diff_text, "diff", theme="monokai")
                console.print(diff_syntax)
                console.print(f"[bold yellow]Total diff lines changed: {len(diff_lines)}[/bold yellow]\n")

        except Exception as e:
            console.print(f"[bold red]Failed diff execution for {sw.hostname}: {str(e)}[/bold red]\n")


@app.command("deploy")
def deploy_cmd(
    inventory: str = typer.Option("inventory/switches.yaml", help="Path to inventory YAML file"),
    device: Optional[str] = typer.Option(None, help="Target specific hostname"),
    mock: bool = typer.Option(True, "--mock/--live", help="Run in mock test mode or live Netmiko execution"),
    parallel: int = typer.Option(3, help="Max parallel worker threads"),
    sequential: bool = typer.Option(False, "--sequential", help="Force sequential single-device execution"),
    fail_fast: bool = typer.Option(False, "--fail-fast", help="Abort entire batch on first failure"),
    day_stage: str = typer.Option("day0", help="Provisioning stage: day0 or day1"),
    secrets_backend: str = typer.Option("env", help="Secrets backend: env or vault"),
):
    """
    Execute Day-0/Day-1 provisioning workflow with safety reloads, separate-socket health check, and rollback.
    """
    console.print(Panel.fit("[bold magenta]Switch Provisioning Engine - Automated Deployment[/bold magenta]"))
    loader = InventoryLoader(inventory_file=inventory, secrets_backend=secrets_backend)
    inv_schema = loader.load_inventory()
    execution_engine = ExecutionEngine(mock_mode=mock)

    workers = 1 if sequential else parallel
    orchestrator = ProvisioningOrchestrator(
        loader=loader,
        execution_engine=execution_engine,
        max_workers=workers,
        fail_fast=fail_fast,
    )

    switches = inv_schema.switches
    if device:
        switches = [s for s in switches if s.hostname.lower() == device.lower()]

    console.print(f"[*] Starting provisioning run for {len(switches)} device(s) (workers={workers}, mock={mock})...\n")

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console,
    ) as progress:
        task = progress.add_task("Provisioning switches...", total=len(switches))
        results = orchestrator.run_batch(switches, day_stage=day_stage)
        progress.update(task, completed=len(switches))

    # Output Summary Table
    table = Table(title="Provisioning Batch Summary", show_header=True, header_style="bold cyan")
    table.add_column("Hostname", style="bold")
    table.add_column("Management IP")
    table.add_column("Status")
    table.add_column("Diff Lines")
    table.add_column("Duration (s)")
    table.add_column("Logs / Violation Summary")

    for r in results:
        status_style = {
            "SUCCESS": "bold green",
            "SKIPPED_NOOP": "green",
            "ROLLED_BACK": "bold yellow",
            "SKIPPED_GUARDRAIL": "bold red",
            "FAILED": "bold red",
        }.get(r.status, "white")

        table.add_row(
            r.hostname,
            r.management_ip,
            f"[{status_style}]{r.status}[/{status_style}]",
            str(r.diff_lines_changed),
            str(r.duration_seconds),
            r.logs.splitlines()[-1] if r.logs else "N/A",
        )

    console.print(table)


@app.command("backup")
def backup_cmd(
    inventory: str = typer.Option("inventory/switches.yaml", help="Path to inventory YAML file"),
    device: Optional[str] = typer.Option(None, help="Target specific hostname"),
    mock: bool = typer.Option(True, "--mock/--live", help="Use mock mode or live Netmiko connection"),
    secrets_backend: str = typer.Option("env", help="Secrets backend: env or vault"),
):
    """
    On-demand running-config backup for inventory switches.
    """
    console.print(Panel.fit("[bold yellow]Switch Provisioning Engine - On-Demand Backup[/bold yellow]"))
    loader = InventoryLoader(inventory_file=inventory, secrets_backend=secrets_backend)
    inv_schema = loader.load_inventory()
    execution_engine = ExecutionEngine(mock_mode=mock)

    switches = inv_schema.switches
    if device:
        switches = [s for s in switches if s.hostname.lower() == device.lower()]

    for sw in switches:
        try:
            creds = loader.credentials_resolver.resolve(sw.credential_ref, interactive=False)
            rendered, profile = loader.render_config(sw, creds)
            config = execution_engine.fetch_running_config(sw, creds, profile)
            filepath = execution_engine.backup_manager.save_snapshot(sw.hostname, config, suffix="manual")
            console.print(f"[bold green][+] Saved snapshot for {sw.hostname} to: {filepath}[/bold green]")
        except Exception as e:
            console.print(f"[bold red][!] Backup failed for {sw.hostname}: {str(e)}[/bold red]")


@app.command("restore")
def restore_cmd(
    device: str = typer.Option(..., help="Hostname of switch to restore"),
    from_file: str = typer.Option(..., "--from", help="Path to backup .cfg file"),
    mock: bool = typer.Option(True, "--mock/--live", help="Mock mode or live Netmiko connection"),
    inventory: str = typer.Option("inventory/switches.yaml", help="Path to inventory YAML file"),
    secrets_backend: str = typer.Option("env", help="Secrets backend: env or vault"),
):
    """
    Restore switch configuration from a pre-existing backup file.
    """
    console.print(Panel.fit(f"[bold red]Switch Provisioning Engine - Manual Restore for {device}[/bold red]"))
    backup_mgr = BackupManager()
    backup_content = backup_mgr.read_backup(from_file)

    loader = InventoryLoader(inventory_file=inventory, secrets_backend=secrets_backend)
    sw = loader.get_switch(device)
    creds = loader.credentials_resolver.resolve(sw.credential_ref, interactive=False)
    _, profile = loader.render_config(sw, creds)

    execution_engine = ExecutionEngine(mock_mode=mock, backup_manager=backup_mgr)
    status, logs = execution_engine.deploy_config(
        switch=sw,
        credentials=creds,
        config_commands=backup_content,
        vendor_profile=profile,
    )

    console.print(f"[bold cyan]Restore status: {status}[/bold cyan]")
    console.print(logs)


if __name__ == "__main__":
    app()
