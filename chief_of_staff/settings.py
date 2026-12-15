"""Where the memory is kept and how Cognee runs. Nothing here loads Cognee, so it is quick to import."""

import os
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STORE = ROOT / ".chief_memory"  # ignored by git; delete it to start with an empty memory
DATASET = "main_dataset"  # Cognee's own default, so its MCP server saves to the same place
COGNEE_MCP = [
    *("uvx", "--python", "3.12", "--from", "cognee-mcp==0.5.13"),
    *("--with", "cognee[anthropic,fastembed]==1.6.13", "cognee-mcp"),
    *("--transport", "stdio", "--no-migration", "--tool-mode", "minimal"),
]


def prepare() -> None:
    """Cognee reads these when it is imported, so call this first. A fixed folder is what
    lets a new process find what an earlier one learned."""
    os.environ.setdefault("SYSTEM_ROOT_DIRECTORY", str(STORE / "system"))
    os.environ.setdefault("DATA_ROOT_DIRECTORY", str(STORE / "data"))
    os.environ.setdefault("CACHE_ROOT_DIRECTORY", str(STORE / "cache"))
    os.environ.setdefault("COGNEE_LOGS_DIR", str(STORE / "logs"))
    os.environ.setdefault("TELEMETRY_DISABLED", "1")
    os.environ.setdefault("LOG_LEVEL", "ERROR")
    # Corrections are saved on purpose with the add command. Cognee's automatic detection adds a
    # model call per question, in a format that some providers reject.
    os.environ.setdefault("AUTO_FEEDBACK", "false")


def cognee_mcp() -> int:
    """Run Cognee's own MCP server, unchanged, on this memory. uv keeps it in an environment of
    its own, so this project needs no extra package."""
    from dotenv import dotenv_values  # comes with Cognee

    prepare()
    os.environ.update({k: v for k, v in dotenv_values(ROOT / ".env").items() if v})
    os.environ["PYTHONUTF8"] = "1"
    # One dataset for every app, and no earlier chat in an answer, as in our own recalls.
    os.environ["COGNEE_MCP_AGENT_SCOPED"] = "false"
    os.environ["COGNEE_MCP_RECALL_SEARCH_TYPE"] = "HYBRID_COMPLETION"
    os.environ["COGNEE_MCP_RECALL_FRESH_SESSION"] = "true"
    # The databases run inside the server. On Windows their helper process hung, because the
    # server's input is busy with the MCP connection.
    os.environ["GRAPH_DATABASE_SUBPROCESS_ENABLED"] = "false"
    os.environ["VECTOR_DB_SUBPROCESS_ENABLED"] = "false"
    return subprocess.run([shutil.which("uvx") or "uvx", *COGNEE_MCP[1:]], cwd=ROOT).returncode
