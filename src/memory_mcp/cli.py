"""CLI for memory-mcp-server: setup, configure, and manage."""
from __future__ import annotations

import os
import sys

import click

from .config import TOOLS, generate_config_snippet, install_all, install_to_tool


def _safe_echo(text: str) -> None:
    """Echo text with fallback for terminals that can't handle unicode/emoji."""
    try:
        click.echo(text)
    except UnicodeEncodeError:
        # Strip emoji and retry with ascii-safe version
        import re
        cleaned = re.sub(r'[^\x00-\x7f]', '?', text)
        click.echo(cleaned)


@click.group()
@click.version_option(package_name="memory-mcp-server")
def main() -> None:
    """Memory MCP Server -- universal personal memory for AI assistants."""
    pass


@main.command()
@click.option("--tool", type=click.Choice(list(TOOLS.keys()) + ["all"]), default="all",
              help="Which AI tool to configure (default: all detected)")
@click.option("--dry-run", is_flag=True, help="Show what would be written without modifying files")
@click.option("--use-uv-run", is_flag=True, help="Use 'uv run' instead of 'uvx' in generated commands")
def setup(tool: str, dry_run: bool, use_uv_run: bool) -> None:
    """Auto-configure memory-mcp for your AI tools.

    Detects installed AI tools (Claude Desktop, Cursor, Windsurf, Cline, Roo, OpenCode)
    and adds memory-mcp to their MCP configuration.
    """
    use_uvx = not use_uv_run

    if tool == "all":
        results = install_all(use_uvx=use_uvx, dry_run=dry_run)
        _safe_echo("\n[*] Memory MCP Server -- Setup Results\n")
        for name, ok, msg in results:
            icon = "[OK]" if ok else "[--]"
            _safe_echo(f"  {icon} {name}: {msg}")
        _safe_echo("")
        any_ok = any(ok for _, ok, _ in results)
        if any_ok and not dry_run:
            _safe_echo("Done! Restart your AI tools to activate memory.")
        elif dry_run:
            _safe_echo("(Dry run -- no files were modified)")
    else:
        ok, msg = install_to_tool(tool, use_uvx=use_uvx, dry_run=dry_run)
        icon = "[OK]" if ok else "[FAIL]"
        _safe_echo(f"{icon} {msg}")


@main.command()
@click.option("--tool", type=click.Choice(list(TOOLS.keys())), required=True,
              help="Show config snippet for a specific tool")
@click.option("--use-uv-run", is_flag=True, help="Use 'uv run' instead of 'uvx'")
def show_config(tool: str, use_uv_run: bool) -> None:
    """Print the MCP config snippet for a given tool (for manual setup)."""
    import json
    use_uvx = not use_uv_run
    snippet = generate_config_snippet(tool, use_uvx=use_uvx)
    info = TOOLS[tool]
    config_key = info["config_key"]

    _safe_echo(f"\nConfig snippet for {info['name']}:\n")
    _safe_echo(f"Add to: {info['config_path_fn']()}\n")
    _safe_echo(json.dumps({config_key: {"memory": snippet}}, indent=2))
    _safe_echo("")


@main.command()
def doctor() -> None:
    """Check system dependencies and memory data health."""
    _safe_echo("\n[*] Memory MCP Server -- Health Check\n")

    # Check Python
    _safe_echo(f"  Python: {sys.version.split()[0]} [OK]")

    # Check uv
    import shutil
    uv_path = shutil.which("uv")
    if uv_path:
        _safe_echo(f"  uv: {uv_path} [OK]")
    else:
        _safe_echo("  uv: not found [FAIL] (install: https://docs.astral.sh/uv/)")

    # Check uvx
    uvx_path = shutil.which("uvx")
    if uvx_path:
        _safe_echo(f"  uvx: {uvx_path} [OK]")
    else:
        _safe_echo("  uvx: not found [WARN] (comes with uv)")

    # Check fastembed model
    try:
        from .embeddings import EmbeddingManager
        _safe_echo("  FastEmbed: available [OK]")
    except ImportError:
        _safe_echo("  FastEmbed: not installed [FAIL]")

    # Check data directory
    from .server import _default_data_dir
    from pathlib import Path
    data_dir = Path(os.environ.get("MEMORY_DATA_DIR", _default_data_dir()))
    if data_dir.exists():
        db_path = data_dir / "memory.db"
        if db_path.exists():
            import sqlite3
            conn = sqlite3.connect(str(db_path))
            count = conn.execute("SELECT COUNT(*) FROM memories").fetchone()[0]
            conn.close()
            _safe_echo(f"  Data: {data_dir} ({count} memories) [OK]")
        else:
            _safe_echo(f"  Data: {data_dir} (empty, will initialize on first use) [OK]")
    else:
        _safe_echo(f"  Data: {data_dir} (will be created on first use) [OK]")

    # Check tool configs
    _safe_echo("\n  AI Tools:")
    for tool_id, info in TOOLS.items():
        config_path = info["config_path_fn"]()
        if config_path.exists():
            try:
                import json
                cfg = json.loads(config_path.read_text(encoding="utf-8"))
                key = info["config_key"]
                if key in cfg and "memory" in cfg[key]:
                    _safe_echo(f"    {info['name']}: configured [OK]")
                else:
                    _safe_echo(f"    {info['name']}: installed but not configured [WARN]")
            except Exception:
                _safe_echo(f"    {info['name']}: config exists but unreadable [WARN]")
        else:
            _safe_echo(f"    {info['name']}: not detected")

    _safe_echo("")


if __name__ == "__main__":
    main()
