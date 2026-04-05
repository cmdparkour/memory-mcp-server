"""MCP server exposing personal memory tools."""
from __future__ import annotations

import os
import sys
from pathlib import Path

from mcp.server.fastmcp import FastMCP

from .embeddings import EmbeddingManager
from .models import Memory, MemoryKind
from .store import MemoryStore


def _default_data_dir() -> str:
    """Platform-aware default data directory."""
    if sys.platform == "win32":
        base = os.environ.get("APPDATA", str(Path.home()))
        return str(Path(base) / "memory-mcp" / "data")
    elif sys.platform == "darwin":
        return str(Path.home() / "Library" / "Application Support" / "memory-mcp" / "data")
    else:
        xdg = os.environ.get("XDG_DATA_HOME", str(Path.home() / ".local" / "share"))
        return str(Path(xdg) / "memory-mcp" / "data")


mcp = FastMCP(
    "memory-server",
    instructions=(
        "Personal memory system. Use memory_store to save information, "
        "memory_search to find relevant memories, memory_list to browse, "
        "memory_update to modify, memory_delete to remove, memory_stats for overview."
    ),
)

_store: MemoryStore | None = None


def _get_store() -> MemoryStore:
    global _store
    if _store is None:
        data_dir = os.environ.get("MEMORY_DATA_DIR", _default_data_dir())
        cache_dir = os.environ.get("MEMORY_CACHE_DIR", None)
        embedding = EmbeddingManager(cache_dir=cache_dir)
        _store = MemoryStore(data_dir=data_dir, embedding_manager=embedding)
    return _store


VALID_KINDS = {k.value for k in MemoryKind}


@mcp.tool()
def memory_store(
    content: str,
    kind: str,
    tags: list[str] | None = None,
    source: str = "",
    project: str = "",
    priority: int = 5,
) -> str:
    """Store a memory. kind must be one of: preference, project, workflow, knowledge, summary."""
    if kind not in VALID_KINDS:
        return f"Error: kind must be one of {sorted(VALID_KINDS)}, got '{kind}'"
    if not content.strip():
        return "Error: content cannot be empty"
    if priority < 1 or priority > 10:
        return "Error: priority must be between 1 and 10"
    memory = Memory(
        kind=MemoryKind(kind),
        content=content.strip(),
        tags=tags or [],
        source=source,
        project=project,
        priority=priority,
    )
    result = _get_store().add(memory)
    return f"Stored memory [{result.id}] kind={kind} tags={result.tags}"


@mcp.tool()
def memory_search(
    query: str,
    kind: str | None = None,
    project: str | None = None,
    limit: int = 10,
) -> str:
    """Search memories by semantic similarity and keywords. Returns ranked results."""
    if not query.strip():
        return "Error: query cannot be empty"
    if kind is not None and kind not in VALID_KINDS:
        return f"Error: kind must be one of {sorted(VALID_KINDS)}, got '{kind}'"
    if limit < 1 or limit > 100:
        return "Error: limit must be between 1 and 100"
    results = _get_store().search(query=query.strip(), kind=kind, project=project, limit=limit)
    if not results:
        return "No memories found matching the query."
    lines: list[str] = []
    for i, sr in enumerate(results, 1):
        m = sr.memory
        tag_str = ", ".join(m.tags) if m.tags else "none"
        lines.append(
            f"{i}. [{m.id}] ({sr.match_type}, score={sr.score:.3f})\n"
            f"   kind={m.kind} project={m.project or '(global)'} priority={m.priority}\n"
            f"   tags: {tag_str}\n"
            f"   {m.content}"
        )
    return "\n\n".join(lines)


@mcp.tool()
def memory_list(
    kind: str | None = None,
    project: str | None = None,
    limit: int = 20,
    offset: int = 0,
) -> str:
    """List memories with optional filters. Ordered by creation date descending."""
    if kind is not None and kind not in VALID_KINDS:
        return f"Error: kind must be one of {sorted(VALID_KINDS)}, got '{kind}'"
    memories = _get_store().list_memories(kind=kind, project=project, limit=limit, offset=offset)
    if not memories:
        return "No memories found."
    lines: list[str] = []
    for m in memories:
        tag_str = ", ".join(m.tags) if m.tags else "none"
        lines.append(
            f"[{m.id}] kind={m.kind} project={m.project or '(global)'} "
            f"priority={m.priority} tags=[{tag_str}]\n"
            f"  {m.content[:200]}{'...' if len(m.content) > 200 else ''}"
        )
    return "\n\n".join(lines)


@mcp.tool()
def memory_update(
    memory_id: str,
    content: str | None = None,
    tags: list[str] | None = None,
    priority: int | None = None,
) -> str:
    """Update an existing memory's content, tags, or priority."""
    if not memory_id.strip():
        return "Error: memory_id is required"
    if priority is not None and (priority < 1 or priority > 10):
        return "Error: priority must be between 1 and 10"
    if content is not None and not content.strip():
        return "Error: content cannot be empty"
    result = _get_store().update(
        memory_id=memory_id.strip(),
        content=content.strip() if content else None,
        tags=tags,
        priority=priority,
    )
    if result is None:
        return f"Error: memory '{memory_id}' not found"
    return f"Updated memory [{result.id}] kind={result.kind}"


@mcp.tool()
def memory_delete(memory_id: str) -> str:
    """Delete a memory by ID."""
    if not memory_id.strip():
        return "Error: memory_id is required"
    deleted = _get_store().delete(memory_id.strip())
    if not deleted:
        return f"Error: memory '{memory_id}' not found"
    return f"Deleted memory [{memory_id}]"


@mcp.tool()
def memory_stats() -> str:
    """Get memory system statistics: total count, breakdown by kind and project."""
    st = _get_store().stats()
    lines = [f"Total memories: {st.total}"]
    if st.by_kind:
        lines.append("By kind:")
        for k, v in sorted(st.by_kind.items()):
            lines.append(f"  {k}: {v}")
    if st.by_project:
        lines.append("By project:")
        for p, v in sorted(st.by_project.items()):
            label = p if p else "(global)"
            lines.append(f"  {label}: {v}")
    return "\n".join(lines)


def main() -> None:
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
