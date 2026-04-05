from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import lancedb

from .models import Memory, MemoryKind, MemoryStats, SearchResult


class MemoryStore:
    """Dual-backend memory store: SQLite for metadata/FTS, LanceDB for vector search."""

    def __init__(self, data_dir: str, embedding_manager: Any) -> None:
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.embedding_manager = embedding_manager
        self.db = lancedb.connect(str(self.data_dir / "lance"))
        self.sqlite = sqlite3.connect(str(self.data_dir / "memory.db"))
        self.sqlite.row_factory = sqlite3.Row
        self._init_sqlite()
        self._table: Any | None = None
        self._table_checked = False

    def _init_sqlite(self) -> None:
        self.sqlite.executescript(
            """
            CREATE TABLE IF NOT EXISTS memories (
                id TEXT PRIMARY KEY,
                kind TEXT NOT NULL,
                content TEXT NOT NULL,
                tags TEXT NOT NULL DEFAULT '[]',
                source TEXT NOT NULL DEFAULT '',
                project TEXT NOT NULL DEFAULT '',
                priority INTEGER NOT NULL DEFAULT 5,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE VIRTUAL TABLE IF NOT EXISTS memories_fts USING fts5(
                id UNINDEXED,
                content,
                tags
            );
            CREATE INDEX IF NOT EXISTS idx_memories_kind ON memories(kind);
            CREATE INDEX IF NOT EXISTS idx_memories_project ON memories(project);
            CREATE INDEX IF NOT EXISTS idx_memories_created ON memories(created_at);
            """
        )
        self.sqlite.commit()

    def add(self, memory: Memory) -> Memory:
        """Add a memory to both vector and relational stores."""
        vector = self.embedding_manager.embed([memory.content])[0]
        record = self._lance_record(memory, vector)
        table = self._ensure_table()
        if table is None:
            self._ensure_table(create_with=record)
        else:
            table.add([record])

        tags_json = json.dumps(memory.tags, ensure_ascii=False)
        self.sqlite.execute(
            """
            INSERT INTO memories (
                id, kind, content, tags, source, project, priority, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                memory.id,
                self._kind_value(memory.kind),
                memory.content,
                tags_json,
                memory.source,
                memory.project,
                memory.priority,
                self._to_iso(memory.created_at),
                self._to_iso(memory.updated_at),
            ),
        )
        self.sqlite.execute(
            "INSERT INTO memories_fts (id, content, tags) VALUES (?, ?, ?)",
            (memory.id, memory.content, tags_json),
        )
        self.sqlite.commit()
        return memory

    def search(
        self,
        query: str,
        kind: str | None = None,
        project: str | None = None,
        limit: int = 10,
    ) -> list[SearchResult]:
        """Hybrid search: combines vector similarity + FTS keyword matching."""
        merged: dict[str, dict[str, Any]] = {}

        # Vector search
        table = self._ensure_table()
        if table is not None:
            query_vector = self.embedding_manager.embed_query(query)
            vector_results = table.search(query_vector).limit(limit * 2).to_list()
            for result in vector_results:
                memory_id = str(result["id"])
                distance = float(result.get("_distance", 0.0))
                score = 1.0 / (1.0 + distance)
                merged[memory_id] = {
                    "score": score,
                    "has_vector": True,
                    "has_fts": False,
                }

        # FTS search
        fts_rows: list[sqlite3.Row] = []
        try:
            fts_rows = self.sqlite.execute(
                """
                SELECT id, rank
                FROM memories_fts
                WHERE memories_fts MATCH ?
                ORDER BY rank
                LIMIT ?
                """,
                (query, limit * 2),
            ).fetchall()
        except sqlite3.OperationalError:
            fts_rows = []

        if fts_rows:
            ranks = [float(row["rank"]) for row in fts_rows]
            min_rank = min(ranks)
            max_rank = max(ranks)
            for row in fts_rows:
                memory_id = str(row["id"])
                rank = float(row["rank"])
                if max_rank == min_rank:
                    fts_score = 1.0
                else:
                    fts_score = (max_rank - rank) / (max_rank - min_rank)
                current = merged.setdefault(
                    memory_id,
                    {"score": 0.0, "has_vector": False, "has_fts": False},
                )
                current["score"] += fts_score
                current["has_fts"] = True

        # Merge and filter
        results: list[SearchResult] = []
        expected_kind = self._kind_value(kind) if kind is not None else None
        for memory_id, data in merged.items():
            memory = self.get(memory_id)
            if memory is None:
                continue
            if expected_kind is not None and self._kind_value(memory.kind) != expected_kind:
                continue
            if project is not None and memory.project != project:
                continue
            if data["has_vector"] and data["has_fts"]:
                match_type = "hybrid"
            elif data["has_vector"]:
                match_type = "vector"
            else:
                match_type = "fts"
            results.append(
                SearchResult(memory=memory, score=float(data["score"]), match_type=match_type)
            )

        results.sort(key=lambda item: item.score, reverse=True)
        return results[:limit]

    def list_memories(
        self,
        kind: str | None = None,
        project: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[Memory]:
        """List memories with optional filters, ordered by creation date descending."""
        clauses: list[str] = []
        params: list[Any] = []

        if kind is not None:
            clauses.append("kind = ?")
            params.append(self._kind_value(kind))
        if project is not None:
            clauses.append("project = ?")
            params.append(project)

        where_clause = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        params.extend([limit, offset])
        rows = self.sqlite.execute(
            f"""
            SELECT id, kind, content, tags, source, project, priority, created_at, updated_at
            FROM memories
            {where_clause}
            ORDER BY created_at DESC
            LIMIT ? OFFSET ?
            """,
            params,
        ).fetchall()
        return [self._row_to_memory(row) for row in rows]

    def get(self, memory_id: str) -> Memory | None:
        """Get a single memory by ID."""
        row = self.sqlite.execute(
            """
            SELECT id, kind, content, tags, source, project, priority, created_at, updated_at
            FROM memories
            WHERE id = ?
            """,
            (memory_id,),
        ).fetchone()
        if row is None:
            return None
        return self._row_to_memory(row)

    def update(
        self,
        memory_id: str,
        content: str | None = None,
        tags: list[str] | None = None,
        priority: int | None = None,
    ) -> Memory | None:
        """Update an existing memory's content, tags, or priority."""
        existing = self.get(memory_id)
        if existing is None:
            return None

        updated_memory = Memory(
            id=existing.id,
            kind=existing.kind,
            content=content if content is not None else existing.content,
            tags=list(tags) if tags is not None else list(existing.tags),
            source=existing.source,
            project=existing.project,
            priority=priority if priority is not None else existing.priority,
            created_at=existing.created_at,
            updated_at=self._now(),
        )
        tags_json = json.dumps(updated_memory.tags, ensure_ascii=False)

        self.sqlite.execute(
            """
            UPDATE memories
            SET content = ?, tags = ?, priority = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                updated_memory.content,
                tags_json,
                updated_memory.priority,
                self._to_iso(updated_memory.updated_at),
                memory_id,
            ),
        )
        self.sqlite.execute("DELETE FROM memories_fts WHERE id = ?", (memory_id,))
        self.sqlite.execute(
            "INSERT INTO memories_fts (id, content, tags) VALUES (?, ?, ?)",
            (memory_id, updated_memory.content, tags_json),
        )
        self.sqlite.commit()

        if content is not None:
            record = self._lance_record(
                updated_memory,
                self.embedding_manager.embed([updated_memory.content])[0],
            )
            table = self._ensure_table()
            escaped_id = memory_id.replace('"', '""')
            if table is None:
                self._ensure_table(create_with=record)
            else:
                table.delete(f'id = "{escaped_id}"')
                table.add([record])

        return updated_memory

    def delete(self, memory_id: str) -> bool:
        """Delete a memory by ID."""
        existing = self.get(memory_id)
        if existing is None:
            return False

        self.sqlite.execute("DELETE FROM memories_fts WHERE id = ?", (memory_id,))
        self.sqlite.execute("DELETE FROM memories WHERE id = ?", (memory_id,))
        self.sqlite.commit()

        table = self._ensure_table()
        if table is not None:
            escaped_id = memory_id.replace('"', '""')
            table.delete(f'id = "{escaped_id}"')
        return True

    def stats(self) -> MemoryStats:
        """Get memory system statistics."""
        total = int(
            self.sqlite.execute("SELECT COUNT(*) AS count FROM memories").fetchone()["count"]
        )
        kind_counts = {
            str(row["kind"]): int(row["count"])
            for row in self.sqlite.execute(
                "SELECT kind, COUNT(*) AS count FROM memories GROUP BY kind"
            ).fetchall()
        }
        project_counts = {
            str(row["project"]): int(row["count"])
            for row in self.sqlite.execute(
                "SELECT project, COUNT(*) AS count FROM memories GROUP BY project"
            ).fetchall()
        }
        return MemoryStats(total=total, by_kind=kind_counts, by_project=project_counts)

    # -- internal helpers --

    def _row_to_memory(self, row: sqlite3.Row) -> Memory:
        tags_raw = row["tags"]
        return Memory(
            id=row["id"],
            kind=row["kind"],
            content=row["content"],
            tags=json.loads(tags_raw) if tags_raw else [],
            source=row["source"],
            project=row["project"],
            priority=row["priority"],
            created_at=datetime.fromisoformat(row["created_at"]),
            updated_at=datetime.fromisoformat(row["updated_at"]),
        )

    def _ensure_table(self, create_with: dict[str, Any] | None = None) -> Any | None:
        if self._table is not None:
            return self._table
        if not self._table_checked:
            try:
                self._table = self.db.open_table("memories")
            except (FileNotFoundError, KeyError, OSError, ValueError):
                self._table = None
            self._table_checked = True
        if self._table is None and create_with is not None:
            self._table = self.db.create_table("memories", data=[create_with])
        return self._table

    def _lance_record(self, memory: Memory, vector: list[float]) -> dict[str, Any]:
        return {
            "id": memory.id,
            "vector": vector,
            "kind": self._kind_value(memory.kind),
            "project": memory.project,
            "priority": memory.priority,
            "created_at": self._to_iso(memory.created_at),
        }

    def _kind_value(self, kind: str | MemoryKind) -> str:
        if isinstance(kind, MemoryKind):
            return kind.value
        return str(kind)

    def _now(self) -> datetime:
        return datetime.now(timezone.utc)

    def _to_iso(self, value: datetime | str) -> str:
        if isinstance(value, datetime):
            return value.isoformat()
        return value
