"""
Windows Startup Manager
Comprehensive startup control with PowerShell batch execution and beautiful CLI

New Features:
- Rich library for beautiful tables and displays
- questionary for interactive checkbox selection
- PowerShell batch executor (10x faster - all changes in ONE call)
- Modern, professional UI experience
"""

import os
import sys
import json
import winreg
import ctypes
import subprocess
from pathlib import Path
from dataclasses import dataclass
from typing import List, Dict, Optional, Any
from abc import ABC, abstractmethod
from enum import Enum


# ============================================================================
# DEPENDENCIES CHECK
# ============================================================================
try:
    from rich.console import Console
    from rich.table import Table
    from rich.panel import Panel
    from rich.progress import track, Progress, SpinnerColumn, TextColumn
    from rich import print as rprint
    import questionary
    from questionary import Choice, Separator
except ImportError:
    print("ERROR: Required packages not installed.")
    print("\nPlease install dependencies:")
    print("  pip install rich questionary")
    print("\nOr install all at once:")
    print("  pip install rich questionary")
    sys.exit(1)


# Initialize Rich console
console = Console()


# ============================================================================
# SINGLE SOURCE OF TRUTH - Startup Location Definitions
# ============================================================================

class StartupLocation(Enum):
    """All possible startup locations - SSOT for location types"""
    HKCU_RUN = "HKCU_Run"
    HKCU_RUNONCE = "HKCU_RunOnce"
    HKLM_RUN = "HKLM_Run"
    HKLM_RUNONCE = "HKLM_RunOnce"
    HKLM_RUN32 = "HKLM_Run32"
    HKLM_RUNONCE32 = "HKLM_RunOnce32"
    HKCU_STARTUP_APPROVED = "HKCU_StartupApproved"
    HKLM_STARTUP_APPROVED = "HKLM_StartupApproved"
    USER_STARTUP_FOLDER = "User_Startup_Folder"
    COMMON_STARTUP_FOLDER = "Common_Startup_Folder"
    SCHEDULED_TASKS = "Scheduled_Tasks"
    SERVICES = "Services"


REGISTRY_PATHS: Dict[StartupLocation, tuple] = {
    StartupLocation.HKCU_RUN: (
        winreg.HKEY_CURRENT_USER,
        r"Software\Microsoft\Windows\CurrentVersion\Run"
    ),
    StartupLocation.HKCU_RUNONCE: (
        winreg.HKEY_CURRENT_USER,
        r"Software\Microsoft\Windows\CurrentVersion\RunOnce"
    ),
    StartupLocation.HKLM_RUN: (
        winreg.HKEY_LOCAL_MACHINE,
        r"SOFTWARE\Microsoft\Windows\CurrentVersion\Run"
    ),
    StartupLocation.HKLM_RUNONCE: (
        winreg.HKEY_LOCAL_MACHINE,
        r"SOFTWARE\Microsoft\Windows\CurrentVersion\RunOnce"
    ),
    StartupLocation.HKLM_RUN32: (
        winreg.HKEY_LOCAL_MACHINE,
        r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Run"
    ),
    StartupLocation.HKCU_STARTUP_APPROVED: (
        winreg.HKEY_CURRENT_USER,
        r"SOFTWARE\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run"
    ),
    StartupLocation.HKLM_STARTUP_APPROVED: (
        winreg.HKEY_LOCAL_MACHINE,
        r"SOFTWARE\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run"
    ),
}


# ============================================================================
# DATA MODELS
# ============================================================================

@dataclass
class StartupEntry:
    """Represents a single startup entry"""
    name: str
    command: str
    location: StartupLocation
    enabled: bool
    category: str
    is_suspicious: bool = False
    reg_value_name: Optional[str] = None
    file_path: Optional[Path] = None
    
    def get_display_status(self) -> str:
        """Get colored status indicator for Rich"""
        return "[green]✓ ON[/green]" if self.enabled else "[red]✗ OFF[/red]"


# ============================================================================
# POWERSHELL BATCH EXECUTOR
# ============================================================================

class PowerShellBatchExecutor:
    """
    Accumulates PowerShell commands and executes them in a single batch.
    10x faster than individual subprocess calls.
    """
    
    def __init__(self):
        self.commands: List[str] = []
        
        # SSOT for PowerShell command templates
        self.templates = {
            'disable_service': 'Stop-Service -Name "{name}" -Force -EA SilentlyContinue',
            'enable_service': 'Start-Service -Name "{name}" -EA SilentlyContinue',
            'disable_task': 'Disable-ScheduledTask -TaskName "{name}" -EA SilentlyContinue',
            'enable_task': 'Enable-ScheduledTask -TaskName "{name}" -EA SilentlyContinue',
        }
    
    def add_service_toggle(self, service_name: str, enable: bool):
        """Add command to enable/disable a service"""
        template = self.templates['enable_service' if enable else 'disable_service']
        self.commands.append(template.format(name=service_name))
    
    def add_task_toggle(self, task_name: str, enable: bool):
        """Add command to enable/disable a scheduled task"""
        template = self.templates['enable_task' if enable else 'disable_task']
        self.commands.append(template.format(name=task_name))
    
    def build_script(self) -> str:
        """Build final PowerShell script with error handling"""
        if not self.commands:
            return ''
        
        script_parts = [
            '$ErrorActionPreference = "SilentlyContinue"',
            '$results = @()',
            ''
        ]
        
        for i, cmd in enumerate(self.commands):
            wrapped = f'''
try {{
    {cmd}
    $results += [PSCustomObject]@{{Index={i}; Success=$true; Error=$null}}
}} catch {{
    $results += [PSCustomObject]@{{Index={i}; Success=$false; Error=$_.Exception.Message}}
}}
'''
            script_parts.append(wrapped)
        
        script_parts.append('$results | ConvertTo-Json -Compress')
        return '\n'.join(script_parts)
    
    def execute(self) -> Dict[str, Any]:
        """Execute all accumulated commands in ONE PowerShell call"""
        if not self.commands:
            return {'success': True, 'executed': 0, 'errors': []}
        
        script = self.build_script()
        
        try:
            result = subprocess.run(
                ['powershell', '-NoProfile', '-NonInteractive', '-Command', script],
                capture_output=True,
                text=True,
                timeout=30,
                check=False
            )
            
            if result.stdout.strip():
                results = json.loads(result.stdout)
                if not isinstance(results, list):
                    results = [results]
                
                errors = [r for r in results if not r['Success']]
                
                return {
                    'success': len(errors) == 0,
                    'executed': len(self.commands),
                    'errors': [r['Error'] for r in errors if r.get('Error')]
                }
            
            return {'success': True, 'executed': len(self.commands), 'errors': []}
                
        except Exception as e:
            return {'success': False, 'executed': 0, 'errors': [str(e)]}
    
    def clear(self):
        """Clear all accumulated commands"""
        self.commands = []


# ============================================================================
# LOCATION HANDLERS (Simplified for this version)
# ============================================================================

class LocationHandler(ABC):
    @abstractmethod
    def scan(self) -> List[StartupEntry]:
        pass
    
    @abstractmethod
    def enable(self, entry: StartupEntry) -> bool:
        pass
    
    @abstractmethod
    def disable(self, entry: StartupEntry) -> bool:
        pass
    
    @abstractmethod
    def delete(self, entry: StartupEntry) -> bool:
        """Permanently delete the startup entry"""
        pass


class RegistryHandler(LocationHandler):
    """Handles registry-based startup locations"""
    
    def __init__(self, location: StartupLocation):
        self.location = location
        self.root_key, self.subkey = REGISTRY_PATHS[location]
        self.is_approved_key = "StartupApproved" in self.subkey
        
        # Map Run locations to their corresponding StartupApproved locations
        self._approved_mapping = {
            StartupLocation.HKCU_RUN: (winreg.HKEY_CURRENT_USER, 
                r"SOFTWARE\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run"),
            StartupLocation.HKLM_RUN: (winreg.HKEY_LOCAL_MACHINE,
                r"SOFTWARE\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run"),
            StartupLocation.HKLM_RUN32: (winreg.HKEY_LOCAL_MACHINE,
                r"SOFTWARE\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run32"),
        }
    
    def _check_startup_approved_state(self, entry_name: str) -> Optional[bool]:
        """
        Check if an entry is enabled/disabled via StartupApproved registry.
        Returns: True=enabled, False=disabled, None=no entry found
        
        This is the official Windows mechanism - how Task Manager tracks state.
        Binary format: First byte 0x02 or 0x03 = disabled, other values = enabled
        """
        if self.location not in self._approved_mapping:
            return None
        
        root_key, subkey = self._approved_mapping[self.location]
        
        try:
            key = winreg.OpenKey(root_key, subkey, 0, winreg.KEY_READ)
            try:
                value, _ = winreg.QueryValueEx(key, entry_name)
                winreg.CloseKey(key)
                
                # Check binary data - byte 0 indicates state
                if isinstance(value, bytes) and len(value) >= 1:
                    # 0x02 = disabled by user, 0x03 = disabled (another variant)
                    return value[0] not in (0x02, 0x03)
                return True
            except FileNotFoundError:
                winreg.CloseKey(key)
                return None  # No entry = not tracked in StartupApproved
        except (FileNotFoundError, PermissionError):
            return None
    
    def scan(self) -> List[StartupEntry]:
        entries = []
        try:
            key = winreg.OpenKey(self.root_key, self.subkey, 0, winreg.KEY_READ)
            i = 0
            while True:
                try:
                    name, value, _ = winreg.EnumValue(key, i)
                    
                    if self.is_approved_key:
                        # This IS a StartupApproved key - read state directly
                        enabled = self._is_approved_enabled(value)
                        command = "(State data)"
                    else:
                        command = str(value)
                        
                        # Method 1: Check if disabled via _disabled_ prefix (our mechanism)
                        if name.startswith("_disabled_"):
                            enabled = False
                        else:
                            # Method 2: Cross-reference with StartupApproved (Windows mechanism)
                            approved_state = self._check_startup_approved_state(name)
                            if approved_state is not None:
                                enabled = approved_state
                            else:
                                # No StartupApproved entry = assume enabled
                                enabled = True
                    
                    suspicious = self._is_suspicious(command)
                    
                    entry = StartupEntry(
                        name=name,
                        command=command,
                        location=self.location,
                        enabled=enabled,
                        category="Registry",
                        is_suspicious=suspicious,
                        reg_value_name=name
                    )
                    entries.append(entry)
                    i += 1
                except OSError:
                    break
            winreg.CloseKey(key)
        except (FileNotFoundError, PermissionError):
            pass
        
        return entries
    
    def enable(self, entry: StartupEntry) -> bool:
        """Enable a startup entry using the Windows StartupApproved mechanism"""
        if self.is_approved_key:
            return self._set_approved_state(entry.reg_value_name, enabled=True)
        
        # For Run keys, set the StartupApproved state
        return self._set_startup_approved(entry.reg_value_name, enabled=True)
    
    def disable(self, entry: StartupEntry) -> bool:
        """Disable a startup entry using the Windows StartupApproved mechanism"""
        if self.is_approved_key:
            return self._set_approved_state(entry.reg_value_name, enabled=False)
        
        # For Run keys, set the StartupApproved state
        return self._set_startup_approved(entry.reg_value_name, enabled=False)
    
    def _is_approved_enabled(self, binary_data: bytes) -> bool:
        """Check if binary data indicates enabled state"""
        if len(binary_data) >= 1:
            # 0x02 = disabled by user, 0x03 = disabled (another variant)
            return binary_data[0] not in (0x02, 0x03)
        return True
    
    def _set_approved_state(self, name: str, enabled: bool) -> bool:
        """Set state directly on a StartupApproved key entry"""
        try:
            key = winreg.OpenKey(self.root_key, self.subkey, 0,
                               winreg.KEY_READ | winreg.KEY_WRITE)
            current_value, _ = winreg.QueryValueEx(key, name)
            new_value = bytearray(current_value)
            # 0x02 = disabled, 0x00 or 0x06 = enabled
            new_value[0] = 0x02 if not enabled else 0x02 if current_value[0] == 0x02 else 0x00
            new_value[0] = 0x00 if enabled else 0x02
            winreg.SetValueEx(key, name, 0, winreg.REG_BINARY, bytes(new_value))
            winreg.CloseKey(key)
            return True
        except Exception:
            return False
    
    def _set_startup_approved(self, name: str, enabled: bool) -> bool:
        """
        Set enabled/disabled state via StartupApproved registry.
        This is the PROPER way to disable startup items - same as Task Manager.

        The binary format is 12 bytes:
        - Byte 0: 0x02 = disabled, 0x00/0x06 = enabled
        - Bytes 1-3: padding (0x00)
        - Bytes 4-11: FILETIME timestamp (when it was disabled/enabled)
        """
        if self.location not in self._approved_mapping:
            # RunOnce entries have no StartupApproved equivalent — delete to prevent execution
            if not enabled and "RUNONCE" in self.location.name:
                try:
                    key = winreg.OpenKey(self.root_key, self.subkey, 0,
                                       winreg.KEY_READ | winreg.KEY_WRITE)
                    winreg.DeleteValue(key, name)
                    winreg.CloseKey(key)
                    return True
                except Exception as e:
                    console.print(f"[red]Failed to delete RunOnce entry '{name}': {e}[/red]")
                    return False
            console.print(f"[red]No approved mapping for {self.location}[/red]")
            return False

        root_key, subkey = self._approved_mapping[self.location]

        try:
            # Try to open existing key, create if needed
            try:
                key = winreg.OpenKey(root_key, subkey, 0,
                                   winreg.KEY_READ | winreg.KEY_WRITE)
            except FileNotFoundError:
                key = winreg.CreateKey(root_key, subkey)

            # Try to read existing value
            try:
                current_value, _ = winreg.QueryValueEx(key, name)
                new_value = bytearray(current_value)
            except FileNotFoundError:
                # Create new 12-byte value with current timestamp
                import time
                # Windows FILETIME: 100-nanosecond intervals since Jan 1, 1601
                # Python time: seconds since Jan 1, 1970
                # Difference: 11644473600 seconds
                filetime = int((time.time() + 11644473600) * 10000000)
                new_value = bytearray(12)
                # Store FILETIME in bytes 4-11 (little-endian)
                for i in range(8):
                    new_value[4 + i] = (filetime >> (i * 8)) & 0xFF

            # Set the enabled/disabled byte
            new_value[0] = 0x00 if enabled else 0x02

            winreg.SetValueEx(key, name, 0, winreg.REG_BINARY, bytes(new_value))
            winreg.CloseKey(key)
            return True

        except PermissionError as e:
            console.print(f"[red]Permission denied writing StartupApproved for '{name}': {e}[/red]")
            return False
        except Exception as e:
            console.print(f"[red]Failed to set startup approved for '{name}': {e}[/red]")
            return False
    
    def delete(self, entry: StartupEntry) -> bool:
        """Permanently delete a registry startup entry"""
        try:
            # Delete from the Run key
            key = winreg.OpenKey(self.root_key, self.subkey, 0,
                               winreg.KEY_READ | winreg.KEY_WRITE)
            winreg.DeleteValue(key, entry.reg_value_name)
            winreg.CloseKey(key)
            
            # Also delete from StartupApproved if it exists
            if self.location in self._approved_mapping:
                root_key, subkey = self._approved_mapping[self.location]
                try:
                    approved_key = winreg.OpenKey(root_key, subkey, 0,
                                                 winreg.KEY_READ | winreg.KEY_WRITE)
                    try:
                        winreg.DeleteValue(approved_key, entry.reg_value_name)
                    except FileNotFoundError:
                        pass  # No approved entry to delete
                    winreg.CloseKey(approved_key)
                except (FileNotFoundError, PermissionError):
                    pass
            
            return True
        except Exception:
            return False
    
    def _is_suspicious(self, command: str) -> bool:
        suspicious_paths = ["%TEMP%", "%TMP%", "\\AppData\\Local\\Temp", "powershell -enc"]
        return any(s in command.lower() for s in suspicious_paths)


class FolderHandler(LocationHandler):
    """Handles startup folder locations"""
    
    def __init__(self, location: StartupLocation):
        self.location = location
        if location == StartupLocation.USER_STARTUP_FOLDER:
            appdata = os.getenv("APPDATA")
            self.folder = Path(appdata) / "Microsoft/Windows/Start Menu/Programs/Startup"
        else:
            programdata = os.getenv("PROGRAMDATA")
            self.folder = Path(programdata) / "Microsoft/Windows/Start Menu/Programs/Startup"
    
    def scan(self) -> List[StartupEntry]:
        entries = []
        if not self.folder.exists():
            return entries
        
        for item in self.folder.iterdir():
            if item.suffix.lower() in ['.lnk', '.exe', '.bat']:
                entry = StartupEntry(
                    name=item.stem,
                    command=str(item),
                    location=self.location,
                    enabled=not item.name.startswith("_disabled_"),
                    category="Folder",
                    file_path=item
                )
                entries.append(entry)
        
        return entries
    
    def enable(self, entry: StartupEntry) -> bool:
        if entry.file_path and entry.file_path.name.startswith("_disabled_"):
            new_name = entry.file_path.name.replace("_disabled_", "", 1)
            new_path = entry.file_path.parent / new_name
            try:
                entry.file_path.rename(new_path)
                return True
            except Exception:
                return False
        return True
    
    def disable(self, entry: StartupEntry) -> bool:
        if entry.file_path and not entry.file_path.name.startswith("_disabled_"):
            new_name = f"_disabled_{entry.file_path.name}"
            new_path = entry.file_path.parent / new_name
            try:
                entry.file_path.rename(new_path)
                return True
            except Exception:
                return False
        return True
    
    def delete(self, entry: StartupEntry) -> bool:
        """Permanently delete a startup folder entry"""
        if entry.file_path and entry.file_path.exists():
            try:
                entry.file_path.unlink()
                return True
            except Exception:
                return False
        return False


# ============================================================================
# SCANNER
# ============================================================================

class StartupScanner:
    """Main scanner orchestrating all location handlers"""
    
    def __init__(self):
        self.handlers: List[LocationHandler] = []
        self._initialize_handlers()
    
    def _initialize_handlers(self):
        # Registry handlers
        for loc in REGISTRY_PATHS.keys():
            self.handlers.append(RegistryHandler(loc))
        
        # Folder handlers
        self.handlers.append(FolderHandler(StartupLocation.USER_STARTUP_FOLDER))
        self.handlers.append(FolderHandler(StartupLocation.COMMON_STARTUP_FOLDER))
    
    def scan_all(self) -> List[StartupEntry]:
        """Scan all locations and return all entries"""
        all_entries = []
        for handler in self.handlers:
            try:
                entries = handler.scan()
                all_entries.extend(entries)
            except Exception:
                pass
        return sorted(all_entries, key=lambda e: (e.category, e.name.lower()))
    
    def get_handler(self, entry: StartupEntry) -> Optional[LocationHandler]:
        """Get handler for specific entry"""
        for handler in self.handlers:
            if hasattr(handler, 'location') and handler.location == entry.location:
                return handler
        return None


# ============================================================================
# UI DISPLAY FUNCTIONS
# ============================================================================

def display_header():
    """Display application header"""
    console.clear()
    header = Panel.fit(
        "[bold cyan]Windows Startup Manager[/bold cyan]\n"
        "Modern Interactive Edition with PowerShell Batch Processing",
        border_style="cyan"
    )
    console.print(header)
    console.print()


def display_entries_table(entries: List[StartupEntry]):
    """Display entries in beautiful Rich tables grouped by category"""
    by_category = {}
    for entry in entries:
        if entry.category not in by_category:
            by_category[entry.category] = []
        by_category[entry.category].append(entry)
    
    for category, items in sorted(by_category.items()):
        enabled_count = sum(1 for e in items if e.enabled)
        
        table = Table(
            title=f"[bold cyan]{category}[/bold cyan] ({enabled_count}/{len(items)} enabled)",
            show_header=True,
            header_style="bold magenta",
            border_style="dim"
        )
        
        table.add_column("Status", style="dim", width=10)
        table.add_column("Name", style="cyan", no_wrap=False)
        table.add_column("Command/Path", style="white", no_wrap=False, max_width=50)
        table.add_column("⚠", justify="center", width=3)
        
        for entry in items:
            status = "[green]✓ ON[/green]" if entry.enabled else "[dim red]✗ OFF[/dim red]"
            flags = "[yellow]⚠[/yellow]" if entry.is_suspicious else ""
            
            cmd_short = entry.command
            if len(cmd_short) > 50:
                cmd_short = cmd_short[:47] + "..."
            
            table.add_row(status, entry.name, cmd_short, flags)
        
        console.print(table)
        console.print()


# ============================================================================
# INTERACTIVE UI FUNCTIONS
# ============================================================================

def interactive_checkbox_selection(entries: List[StartupEntry]) -> List[tuple]:
    """
    Show interactive checkbox for selecting items to enable/disable.
    Returns list of (entry, 'enable'/'disable') tuples.
    """
    
    choices = []
    last_category = None
    
    for entry in entries:
        # Add category separator
        if entry.category != last_category:
            if last_category is not None:
                choices.append(Separator())
            choices.append(Separator(f"═══ {entry.category} ═══"))
            last_category = entry.category
        
        # Format choice label
        status = "✓ ON" if entry.enabled else "✗ OFF"
        label = f"{entry.name:35s} [{status}]"
        if entry.is_suspicious:
            label += " ⚠ SUSPICIOUS"
        
        choices.append(Choice(
            title=label,
            value=entry,
            checked=entry.enabled
        ))
    
    # Instructions panel
    console.print(Panel.fit(
        "[bold yellow]Instructions:[/bold yellow]\n"
        "• Use [cyan]↑↓[/cyan] arrows to navigate\n"
        "• Press [cyan]Space[/cyan] to toggle selection\n"
        "• Selected items will be [green]ENABLED[/green]\n"
        "• Unselected items will be [red]DISABLED[/red]\n"
        "• Press [cyan]Enter[/cyan] to confirm changes",
        border_style="yellow"
    ))
    console.print()
    
    selected = questionary.checkbox(
        "Select items to ENABLE (unselected = disabled):",
        choices=choices,
        style=questionary.Style([
            ('checkbox-selected', 'fg:green bold'),
            ('checkbox', 'fg:white'),
            ('pointer', 'fg:cyan bold'),
            ('separator', 'fg:yellow'),
        ])
    ).ask()
    
    if selected is None:
        return []
    
    # Determine changes
    changes = []
    for entry in entries:
        should_enable = entry in selected
        if should_enable and not entry.enabled:
            changes.append((entry, 'enable'))
        elif not should_enable and entry.enabled:
            changes.append((entry, 'disable'))
    
    return changes


def apply_changes(changes: List[tuple], scanner: StartupScanner):
    """Apply changes using batch executor and Python handlers"""
    
    console.print()
    console.print(Panel.fit(
        f"[bold cyan]Applying {len(changes)} changes...[/bold cyan]",
        border_style="cyan"
    ))
    
    executor = PowerShellBatchExecutor()
    python_changes = []
    
    # Separate PS vs Python changes
    for entry, action in changes:
        if entry.category in ['Service', 'Task']:
            # Use PowerShell batch
            enable = (action == 'enable')
            if entry.category == 'Service':
                executor.add_service_toggle(entry.command, enable)
            else:
                executor.add_task_toggle(entry.name, enable)
        else:
            # Use Python handlers (Registry, Folder)
            python_changes.append((entry, action))
    
    success_count = 0
    
    # Execute Python changes
    if python_changes:
        with console.status("[bold green]Applying registry/folder changes...", spinner="dots"):
            for entry, action in python_changes:
                handler = scanner.get_handler(entry)
                if handler:
                    if action == 'enable':
                        if handler.enable(entry):
                            success_count += 1
                        else:
                            console.print(f"[red]✗ Failed to enable '{entry.name}'[/red]")
                    else:
                        if handler.disable(entry):
                            success_count += 1
                        else:
                            console.print(f"[red]✗ Failed to disable '{entry.name}'[/red]")
                else:
                    console.print(f"[red]✗ No handler found for '{entry.name}'[/red]")
    
    # Execute PowerShell batch
    if executor.commands:
        with console.status("[bold green]Executing PowerShell batch...", spinner="dots"):
            result = executor.execute()
            if result['success']:
                success_count += result['executed']
                console.print(f"[green]✓ PowerShell: {result['executed']} operations succeeded[/green]")
            else:
                console.print(f"[yellow]⚠ PowerShell: Some errors occurred[/yellow]")
                for error in result['errors']:
                    console.print(f"  • {error}", style="dim red")
    
    console.print()
    console.print(f"[bold green]✓ Successfully applied {success_count}/{len(changes)} changes![/bold green]")


# ============================================================================
# MAIN APPLICATION
# ============================================================================

def check_admin():
    """Check if running with admin privileges"""
    try:
        return ctypes.windll.shell32.IsUserAnAdmin()
    except:
        return False


def main():
    """Main application entry point"""
    
    if not check_admin():
        ctypes.windll.shell32.ShellExecuteW(None, "runas", sys.executable, " ".join(sys.argv), None, 1)
        sys.exit(0)
    
    scanner = StartupScanner()
    
    while True:
        display_header()
        
        # Scan
        with console.status("[bold cyan]Scanning startup locations...", spinner="dots"):
            entries = scanner.scan_all()
        
        console.print(f"[green]✓ Found {len(entries)} startup entries[/green]")
        suspicious_count = sum(1 for e in entries if e.is_suspicious)
        if suspicious_count > 0:
            console.print(f"[yellow]⚠ {suspicious_count} suspicious items detected[/yellow]")
        console.print()
        
        # Display
        display_entries_table(entries)
        
        # Main menu
        disabled_count = sum(1 for e in entries if not e.enabled)
        action = questionary.select(
            "What would you like to do?",
            choices=[
                "🔧 Modify startup items (enable/disable)",
                f"�️  Delete startup items ({disabled_count} disabled)",
                "�🔄 Rescan",
                "⚠️  Show only suspicious items",
                "🚪 Exit"
            ]
        ).ask()
        
        if action is None or "Exit" in action:
            console.print("\n[cyan]Goodbye![/cyan]")
            break
        
        elif "Rescan" in action:
            continue
        
        elif "suspicious" in action:
            suspicious = [e for e in entries if e.is_suspicious]
            if suspicious:
                console.clear()
                display_header()
                display_entries_table(suspicious)
                input("\nPress Enter to continue...")
            else:
                console.print("\n[green]No suspicious items found![/green]")
                input("Press Enter to continue...")
        
        elif "Delete" in action:
            # Show delete selection - default to showing disabled items first
            disabled_entries = [e for e in entries if not e.enabled]
            enabled_entries = [e for e in entries if e.enabled]
            all_for_delete = disabled_entries + enabled_entries
            
            if not all_for_delete:
                console.print("\n[yellow]No entries to delete[/yellow]")
                input("Press Enter to continue...")
                continue
            
            # Instructions
            console.print(Panel.fit(
                "[bold red]⚠️  DELETE STARTUP ITEMS[/bold red]\n"
                "[yellow]WARNING: This permanently removes entries![/yellow]\n\n"
                "• Disabled items shown first for easy cleanup\n"
                "• Use [cyan]↑↓[/cyan] to navigate, [cyan]Space[/cyan] to select\n"
                "• Press [cyan]Enter[/cyan] to confirm selection",
                border_style="red"
            ))
            console.print()
            
            # Build choices with disabled first
            choices = []
            if disabled_entries:
                choices.append(Separator("═══ DISABLED (safe to delete) ═══"))
                for entry in disabled_entries:
                    label = f"[OFF] {entry.name:35s} - {entry.command[:40]}..."
                    choices.append(Choice(title=label, value=entry, checked=False))
            
            if enabled_entries:
                choices.append(Separator())
                choices.append(Separator("═══ ENABLED (use caution!) ═══"))
                for entry in enabled_entries:
                    label = f"[ON]  {entry.name:35s} - {entry.command[:40]}..."
                    choices.append(Choice(title=label, value=entry, checked=False))
            
            to_delete = questionary.checkbox(
                "Select items to DELETE permanently:",
                choices=choices,
                style=questionary.Style([
                    ('checkbox-selected', 'fg:red bold'),
                    ('checkbox', 'fg:white'),
                    ('pointer', 'fg:yellow bold'),
                    ('separator', 'fg:yellow'),
                ])
            ).ask()
            
            if to_delete:
                console.print()
                console.print(Panel.fit(
                    f"[bold red]⚠️  About to DELETE {len(to_delete)} items permanently![/bold red]",
                    border_style="red"
                ))
                
                for entry in to_delete[:10]:
                    console.print(f"  [red]DELETE[/red] {entry.name}")
                if len(to_delete) > 10:
                    console.print(f"  [dim]... and {len(to_delete)-10} more[/dim]")
                
                console.print()
                if questionary.confirm("Are you SURE? This cannot be undone!", default=False).ask():
                    success = 0
                    with console.status("[bold red]Deleting entries...", spinner="dots"):
                        for entry in to_delete:
                            handler = scanner.get_handler(entry)
                            if handler and handler.delete(entry):
                                success += 1
                    
                    console.print(f"\n[bold green]✓ Deleted {success}/{len(to_delete)} entries[/bold green]")
                    input("Press Enter to continue...")
                else:
                    console.print("[yellow]Deletion cancelled[/yellow]")
                    input("Press Enter to continue...")
            else:
                console.print("[dim]No items selected[/dim]")
                input("Press Enter to continue...")
        
        elif "Modify" in action:
            changes = interactive_checkbox_selection(entries)
            
            if changes:
                console.print()
                console.print(Panel.fit(
                    f"[bold yellow]Preview: {len(changes)} changes[/bold yellow]",
                    border_style="yellow"
                ))
                
                for entry, act in changes[:10]:  # Show first 10
                    color = "green" if act == "enable" else "red"
                    console.print(f"  [{color}]{act.upper():7s}[/{color}] {entry.name}")
                
                if len(changes) > 10:
                    console.print(f"  [dim]... and {len(changes)-10} more[/dim]")
                
                console.print()
                
                if questionary.confirm("Apply these changes?", default=False).ask():
                    apply_changes(changes, scanner)
                    console.print()
                    input("Press Enter to continue...")
                else:
                    console.print("[yellow]Changes cancelled[/yellow]")
                    input("Press Enter to continue...")


if __name__ == "__main__":
    if sys.platform != "win32":
        console.print("[bold red]Error: This tool only works on Windows[/bold red]")
        sys.exit(1)
    
    try:
        main()
    except KeyboardInterrupt:
        console.print("\n[yellow]Interrupted by user[/yellow]")
        sys.exit(0)