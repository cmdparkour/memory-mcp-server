"""Configuration generators for all major AI tools."""
from __future__ import annotations

import json
import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass
class ToolConfig:
    name: str
    config_path: Path
    config_key: str  # JSON key path for MCP servers section
    description: str


def _get_uv_command() -> list[str]:
    """Build the `uv run memory-mcp` command list."""
    return ["uv", "run", "--from", "memory-mcp-server", "memory-mcp"]


def _get_uvx_command() -> list[str]:
    """Build the `uvx` command list (simpler, no venv needed)."""
    return ["uvx", "memory-mcp-server"]


def _memory_mcp_entry(use_uvx: bool = True) -> dict[str, Any]:
    """Build the MCP server entry for config files."""
    cmd = _get_uvx_command() if use_uvx else _get_uv_command()
    return {
        "command": cmd[0],
        "args": cmd[1:],
    }


def _memory_mcp_entry_opencode(use_uvx: bool = True) -> dict[str, Any]:
    """OpenCode uses a different config format (command as array)."""
    cmd = _get_uvx_command() if use_uvx else _get_uv_command()
    return {
        "type": "local",
        "command": cmd,
        "enabled": True,
    }


# -- Platform-specific config paths --

def _home() -> Path:
    return Path.home()


def _claude_desktop_config() -> Path:
    if sys.platform == "win32":
        return Path(os.environ.get("APPDATA", "")) / "Claude" / "claude_desktop_config.json"
    elif sys.platform == "darwin":
        return _home() / "Library" / "Application Support" / "Claude" / "claude_desktop_config.json"
    else:
        return _home() / ".config" / "claude" / "claude_desktop_config.json"


def _cursor_config() -> Path:
    return _home() / ".cursor" / "mcp.json"


def _windsurf_config() -> Path:
    return _home() / ".codeium" / "windsurf" / "mcp_config.json"


def _cline_config() -> Path:
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA", "")) / "Code" / "User" / "globalStorage" / "saoudrizwan.claude-dev"
    elif sys.platform == "darwin":
        base = _home() / "Library" / "Application Support" / "Code" / "User" / "globalStorage" / "saoudrizwan.claude-dev"
    else:
        base = _home() / ".config" / "Code" / "User" / "globalStorage" / "saoudrizwan.claude-dev"
    return base / "settings" / "cline_mcp_settings.json"


def _roo_config() -> Path:
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA", "")) / "Code" / "User" / "globalStorage" / "rooveterinaryinc.roo-cline"
    elif sys.platform == "darwin":
        base = _home() / "Library" / "Application Support" / "Code" / "User" / "globalStorage" / "rooveterinaryinc.roo-cline"
    else:
        base = _home() / ".config" / "Code" / "User" / "globalStorage" / "rooveterinaryinc.roo-cline"
    return base / "settings" / "mcp_settings.json"


def _opencode_config() -> Path:
    return _home() / ".config" / "opencode" / "opencode.json"


def _continue_config() -> Path:
    return _home() / ".continue" / "config.json"


# -- Tool registry --

TOOLS: dict[str, dict[str, Any]] = {
    "claude-desktop": {
        "name": "Claude Desktop",
        "config_path_fn": _claude_desktop_config,
        "config_key": "mcpServers",
        "format": "standard",
    },
    "cursor": {
        "name": "Cursor",
        "config_path_fn": _cursor_config,
        "config_key": "mcpServers",
        "format": "standard",
    },
    "windsurf": {
        "name": "Windsurf",
        "config_path_fn": _windsurf_config,
        "config_key": "mcpServers",
        "format": "standard",
    },
    "cline": {
        "name": "Cline (VS Code)",
        "config_path_fn": _cline_config,
        "config_key": "mcpServers",
        "format": "cline",
    },
    "roo": {
        "name": "Roo Code (VS Code)",
        "config_path_fn": _roo_config,
        "config_key": "mcpServers",
        "format": "cline",
    },
    "opencode": {
        "name": "OpenCode",
        "config_path_fn": _opencode_config,
        "config_key": "mcp",
        "format": "opencode",
    },
}


def generate_config_snippet(tool: str, use_uvx: bool = True) -> dict[str, Any]:
    """Generate the MCP config snippet for a specific tool."""
    info = TOOLS.get(tool)
    if info is None:
        raise ValueError(f"Unknown tool: {tool}. Available: {list(TOOLS.keys())}")

    fmt = info["format"]
    if fmt == "opencode":
        return _memory_mcp_entry_opencode(use_uvx)
    elif fmt == "cline":
        entry = _memory_mcp_entry(use_uvx)
        entry["disabled"] = False
        entry["autoApprove"] = []
        return entry
    else:
        return _memory_mcp_entry(use_uvx)


def install_to_tool(tool: str, use_uvx: bool = True, dry_run: bool = False) -> tuple[bool, str]:
    """Install memory-mcp config into a tool's config file.

    Returns (success, message).
    """
    info = TOOLS.get(tool)
    if info is None:
        return False, f"Unknown tool: {tool}"

    config_path: Path = info["config_path_fn"]()
    config_key: str = info["config_key"]
    server_name = "memory"
    snippet = generate_config_snippet(tool, use_uvx)

    if dry_run:
        full = {config_key: {server_name: snippet}}
        return True, f"Would write to {config_path}:\n{json.dumps(full, indent=2)}"

    # Read existing or create new
    config: dict[str, Any] = {}
    if config_path.exists():
        try:
            config = json.loads(config_path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            config = {}

    # Ensure the mcpServers/mcp section exists
    if config_key not in config:
        config[config_key] = {}

    # Check if already configured
    if server_name in config[config_key]:
        return True, f"Already configured in {config_path}"

    # Write
    config[config_key][server_name] = snippet
    config_path.parent.mkdir(parents=True, exist_ok=True)
    config_path.write_text(json.dumps(config, indent=2, ensure_ascii=False), encoding="utf-8")
    return True, f"Configured in {config_path}"


def install_all(use_uvx: bool = True, dry_run: bool = False) -> list[tuple[str, bool, str]]:
    """Install to all detected/available tools."""
    results: list[tuple[str, bool, str]] = []
    for tool_id, info in TOOLS.items():
        config_path: Path = info["config_path_fn"]()
        # Only install if the tool's config directory exists (tool is installed)
        # OR for tools where we can safely create the config
        parent = config_path.parent
        if parent.exists() or tool_id in ("claude-desktop", "cursor", "opencode"):
            ok, msg = install_to_tool(tool_id, use_uvx=use_uvx, dry_run=dry_run)
            results.append((info["name"], ok, msg))
        else:
            results.append((info["name"], False, f"Not installed (config dir not found: {parent})"))
    return results
