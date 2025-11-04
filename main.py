import os
from typing import Optional
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class PromptRequest(BaseModel):
    prompt: str


class MermaidResponse(BaseModel):
    mermaid: str
    diagram_type: str
    title: Optional[str] = None


@app.get("/")
def read_root():
    return {"message": "Hello from FastAPI Backend!"}


@app.get("/api/hello")
def hello():
    return {"message": "Hello from the backend API!"}


@app.get("/test")
def test_database():
    """Test endpoint to check if database is available and accessible"""
    response = {
        "backend": "✅ Running",
        "database": "❌ Not Available",
        "database_url": None,
        "database_name": None,
        "connection_status": "Not Connected",
        "collections": []
    }

    try:
        # Try to import database module
        from database import db

        if db is not None:
            response["database"] = "✅ Available"
            response["database_url"] = "✅ Configured"
            response["database_name"] = db.name if hasattr(db, 'name') else "✅ Connected"
            response["connection_status"] = "Connected"

            # Try to list collections to verify connectivity
            try:
                collections = db.list_collection_names()
                response["collections"] = collections[:10]  # Show first 10 collections
                response["database"] = "✅ Connected & Working"
            except Exception as e:
                response["database"] = f"⚠️  Connected but Error: {str(e)[:50]}"
        else:
            response["database"] = "⚠️  Available but not initialized"

    except ImportError:
        response["database"] = "❌ Database module not found (run enable-database first)"
    except Exception as e:
        response["database"] = f"❌ Error: {str(e)[:50]}"

    # Check environment variables
    import os
    response["database_url"] = "✅ Set" if os.getenv("DATABASE_URL") else "❌ Not Set"
    response["database_name"] = "✅ Set" if os.getenv("DATABASE_NAME") else "❌ Not Set"

    return response


# -----------------------------
# AI-ish Mermaid Generation
# -----------------------------

def _clean(text: str) -> str:
    return " ".join(text.strip().split())


def _extract_steps(prompt: str) -> list[str]:
    # Try to parse common separators: ->, →, =>, -, >, comma, newline
    lowered = prompt.lower()
    if "->" in prompt or "=>" in prompt or "→" in prompt:
        for sep in ["->", "=>", "→"]:
            prompt = prompt.replace(sep, ",")
    # Replace newlines with commas for simple parsing
    parts = [p.strip(" -•>\n\t ") for p in prompt.split(",")]
    parts = [p for p in parts if p]
    # Deduplicate consecutive duplicates
    steps = []
    for p in parts:
        if not steps or steps[-1].lower() != p.lower():
            steps.append(p)
    return steps[:12]


def generate_mermaid_from_prompt(prompt: str) -> MermaidResponse:
    p = prompt.strip()
    pl = p.lower()

    # Determine diagram type heuristically
    diagram_type = "flowchart"
    title = None

    # Titles
    for key in ["titled", "title:", "title "]:
        if key in pl:
            # naive title extraction after the token
            idx = pl.find(key)
            title = _clean(p[idx + len(key):]).split(" ")
            title = " ".join(title[:8]) if title else None
            break

    # Class Diagram
    if any(k in pl for k in ["class diagram", "class-diagram", "classdiagram", "class"]):
        diagram_type = "classDiagram"
        # Attempt to extract class names
        names = _extract_steps(p)
        if not names:
            names = ["User", "Order", "Product"]
        classes = []
        for n in names[:6]:
            n_clean = "".join(ch for ch in n.title() if ch.isalnum())
            classes.append(f"class {n_clean} {{\n  +id: int\n  +name: string\n}}")
        rels = []
        if len(names) >= 2:
            a = "".join(ch for ch in names[0].title() if ch.isalnum())
            b = "".join(ch for ch in names[1].title() if ch.isalnum())
            rels.append(f"{a} <|-- {b}")
        mermaid = "classDiagram\n" + "\n".join(classes + rels)
        return MermaidResponse(mermaid=mermaid, diagram_type=diagram_type, title=title)

    # ER Diagram
    if any(k in pl for k in ["erd", "entity relationship", "entity-relationship", "er diagram", "database schema"]):
        diagram_type = "erDiagram"
        entities = _extract_steps(p)
        if not entities:
            entities = ["USER", "ORDER", "PRODUCT"]
        # Make entities upper-case, alpha only
        ents = ["".join(ch for ch in e.upper() if ch.isalnum()) or "ENTITY" for e in entities[:6]]
        lines = ["erDiagram"]
        for e in ents:
            lines.append(f"  {e} {{\n    INT id\n    TEXT name\n  }}")
        if len(ents) >= 2:
            lines.append(f"  {ents[0]} ||--o{ents[1]} : contains")
        mermaid = "\n".join(lines)
        return MermaidResponse(mermaid=mermaid, diagram_type=diagram_type, title=title)

    # Sequence Diagram
    if any(k in pl for k in ["sequence", "sequence diagram", "interaction", "message flow"]):
        diagram_type = "sequenceDiagram"
        actors = _extract_steps(p)
        if len(actors) < 2:
            actors = ["Client", "API"]
        lines = ["sequenceDiagram"]
        # define participants
        uniq = []
        for a in actors:
            name = "".join(ch for ch in a.title() if ch.isalnum()) or "Actor"
            if name not in uniq:
                uniq.append(name)
                lines.append(f"  participant {name}")
        # simple chain of messages
        for i in range(len(uniq) - 1):
            lines.append(f"  {uniq[i]}->>{uniq[i+1]}: request {i+1}")
        mermaid = "\n".join(lines)
        return MermaidResponse(mermaid=mermaid, diagram_type=diagram_type, title=title)

    # Mindmap
    if any(k in pl for k in ["mindmap", "mind map"]):
        diagram_type = "mindmap"
        nodes = _extract_steps(p)
        if not nodes:
            nodes = ["Idea", "Topic A", "Topic B"]
        root = nodes[0].title()
        children = nodes[1:6]
        body = "\n".join([f"  ::icon(fa fa-star) {root}"] + [f"    - {c.title()}" for c in children])
        mermaid = f"mindmap\n{body}"
        return MermaidResponse(mermaid=mermaid, diagram_type=diagram_type, title=title)

    # Default: Flowchart
    steps = _extract_steps(p)
    if not steps:
        steps = ["Start", "Process", "Decision", "End"]
    ids = [f"N{i}" for i in range(len(steps))]
    node_defs = []
    for i, s in enumerate(steps):
        label = _clean(s).title()
        shape_open, shape_close = "[", "]"
        if any(k in s.lower() for k in ["start", "begin"]):
            shape_open, shape_close = "(", ")"
        if any(k in s.lower() for k in ["end", "finish", "stop"]):
            shape_open, shape_close = "(", ")"
        node_defs.append(f"{ids[i]}{shape_open}{label}{shape_close}")
    edges = [f"{ids[i]} --> {ids[i+1]}" for i in range(len(ids) - 1)]
    mermaid = "flowchart LR\n  " + "\n  ".join(node_defs + edges)
    return MermaidResponse(mermaid=mermaid, diagram_type=diagram_type, title=title)


@app.post("/generate", response_model=MermaidResponse)
def generate(req: PromptRequest):
    if not req.prompt or not req.prompt.strip():
        raise HTTPException(status_code=400, detail="Prompt is required")
    result = generate_mermaid_from_prompt(req.prompt)
    return result


if __name__ == "__main__":
    import uvicorn
    port = int(os.getenv("PORT", 8000))
    uvicorn.run(app, host="0.0.0.0", port=port)
