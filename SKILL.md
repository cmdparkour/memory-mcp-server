# Memory System

You have access to a persistent memory system via MCP tools prefixed with `memory_`. Use it to store and retrieve information across sessions.

## When to Use

### ALWAYS Store Memories When:
- User explicitly states a **preference** (coding style, tool choice, naming convention, UI preference)
- User shares **project context** (architecture decisions, tech stack, deployment setup, team conventions)
- User describes a **workflow** (PR process, testing strategy, deployment steps, review process)
- User teaches you something or shares **knowledge** (gotchas, tips, solutions to tricky problems)
- At the end of a significant conversation, store a **summary** of key decisions and outcomes

### ALWAYS Search Memories When:
- Starting work on a project the user has discussed before
- Making decisions that might be influenced by user preferences
- Before suggesting tools, frameworks, or patterns (check if user has preferences)
- When user says "remember", "as usual", "like before", "the way I like it"
- When context from previous conversations would help

## Memory Types (kind parameter)

| Kind | When to Store | Examples |
|------|--------------|----------|
| `preference` | User states how they like things done | "I prefer tabs over spaces", "Use pnpm not npm", "Dark mode", "Minimal comments" |
| `project` | Project-specific architecture/decisions | "Auth uses JWT with refresh tokens", "Monorepo with turborepo", "Deploy to Vercel" |
| `workflow` | Repeatable processes and steps | "Always run tests before PR", "Use conventional commits", "Review checklist" |
| `knowledge` | Technical insights and solutions | "LanceDB needs pyarrow>=17", "Fix: add --legacy-peer-deps for this project" |
| `summary` | End-of-conversation key takeaways | "Implemented auth flow, decided on session-based auth over JWT for this project" |

## How to Use MCP Tools

### Storing a Memory
```
memory_store(
  content="User prefers functional React components with TypeScript",
  kind="preference",
  tags=["react", "typescript", "coding-style"],
  source="conversation",
  project="",           # empty for global, or project name for scoped
  priority=7            # 1-10, higher = more important
)
```

### Searching Memories
```
memory_search(
  query="React coding preferences",
  kind="preference",    # optional: filter by type
  project="my-app",     # optional: filter by project
  limit=5
)
```

### Listing Recent Memories
```
memory_list(kind="preference", project="", limit=20, offset=0)
```

### Updating a Memory
```
memory_update(memory_id="...", content="Updated preference text", tags=["new-tag"])
```

### Deleting a Memory
```
memory_delete(memory_id="...")
```

### Getting Stats
```
memory_stats()
```

## Best Practices

1. **Be specific**: Store "User prefers Tailwind CSS with custom design tokens in `tokens.css`" not "User likes Tailwind"
2. **Tag generously**: Use relevant tags for better search: `["tailwind", "css", "styling", "design-tokens"]`
3. **Set priority wisely**: Strong explicit preferences = 8-10, inferred patterns = 3-5, one-time context = 1-2
4. **Scope to projects**: Use the `project` field when information is project-specific
5. **Search before suggesting**: Always check existing memories before making recommendations
6. **Don't over-store**: Skip trivial or one-off information. Store patterns, not incidents
7. **Summarize conversations**: At natural breakpoints, store a summary of key decisions made

## Automatic Memory Triggers

When you detect these patterns in user messages, proactively store a memory:
- "I always...", "I prefer...", "I like...", "Don't ever..." → `preference`
- "This project uses...", "Our architecture..." → `project`
- "My workflow is...", "I usually...", "The process is..." → `workflow`
- "TIL...", "I found that...", "The trick is..." → `knowledge`
