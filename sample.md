# md2html Sample

A quick **smoke test** document.

## Features
- In-memory conversion
- Syntax highlighting
- Tables

```python
def greet(name: str) -> str:
    return f"Hello, {name}!"
```

| Item | Value |
|------|-------|
| One  | 1     |
| Two  | 2     |

> A blockquote for good measure.

!!! note
    This is an admonition callout.

## Diagram

```mermaid
flowchart TD
    A[Markdown source] --> B{md2html}
    B --> C[HTML fragment]
    C --> D[Browser preview]
    C --> E[Saved HTML export]
```
