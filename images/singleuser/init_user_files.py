from pathlib import Path
import os
import shutil


SRC_BASE = Path("/opt/cisei/image_data")
DST_BASE = Path("/home/jovyan/work")

PLANAPP_SOURCE = Path("/home/jovyan/work/planapp-mcp")
PLANAPP_USER_DIR = Path(
    os.environ.get(
        "PLANAPP_USER_DIR",
        "/home/jovyan/work/planapp-user",
    )
)

USERNAME = os.environ.get(
    "CISEI_USERNAME",
    "usuario",
)

START_NOTEBOOK = os.environ.get(
    "CISEI_START_NOTEBOOK",
    "hello_world.ipynb",
)

PLACEHOLDER = "__CISEI_USERNAME__"

TEXT_EXTS = {
    ".ipynb",
    ".py",
    ".txt",
    ".md",
    ".json",
    ".yaml",
    ".yml",
    ".toml",
    ".cfg",
    ".ini",
}


def copy_seed_tree(
    src_dir: Path,
    dst_dir: Path,
) -> None:

    if not src_dir.exists():
        return

    for src in src_dir.rglob("*"):

        rel = src.relative_to(src_dir)
        dst = dst_dir / rel

        if src.is_dir():
            dst.mkdir(
                parents=True,
                exist_ok=True,
            )
            continue

        dst.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        if dst.exists():
            continue

        if src.suffix.lower() in TEXT_EXTS:

            try:

                txt = src.read_text(
                    encoding="utf-8"
                )

                txt = txt.replace(
                    PLACEHOLDER,
                    USERNAME,
                )

                dst.write_text(
                    txt,
                    encoding="utf-8",
                )

                continue

            except UnicodeDecodeError:
                pass

        shutil.copy2(
            src,
            dst,
        )


def ensure_planapp_user_files() -> None:

    PLANAPP_USER_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    logs_dir = PLANAPP_USER_DIR / "logs"
    reports_dir = PLANAPP_USER_DIR / "reports"

    logs_dir.mkdir(
        parents=True,
        exist_ok=True,
    )

    reports_dir.mkdir(
        parents=True,
        exist_ok=True,
    )

    source_notebook = (
        PLANAPP_SOURCE / "agent_jupyter.ipynb"
    )

    destination_notebook = (
        PLANAPP_USER_DIR / "agent_jupyter.ipynb"
    )

    if (
        source_notebook.exists()
        and not destination_notebook.exists()
    ):
        shutil.copy2(
            source_notebook,
            destination_notebook,
        )


DST_BASE.mkdir(
    parents=True,
    exist_ok=True,
)

copy_seed_tree(
    SRC_BASE,
    DST_BASE,
)

ensure_planapp_user_files()



# ============================================================
# Provisionamento oficial do CISEI Workspace
# ============================================================

def ensure_cisei_workspace():
    import subprocess
    import sys

    from cisei_planning_sdk.workspace import init_workspace
    from cisei_scenario_sdk.example_projects import (
        install_example_projects,
    )

    workspace = DST_BASE / "cisei_workspace"

    base_url = (
        "http://cisei-planning-stack-network-service-1:8080"
    )

    print("[CISEI-INIT] Inicializando workspace", flush=True)

    init_workspace(
        path=workspace,
        base_url=base_url,
    )

    print("[CISEI-INIT] Instalando projetos de exemplo", flush=True)

    install_example_projects(workspace)

    print("[CISEI-INIT] Atualizando notebooks oficiais", flush=True)

    subprocess.run(
        [
            sys.executable,
            "-m",
            "cisei_scenario_sdk.install_notebooks",
            "--destination",
            str(workspace / "notebooks"),
            "--update",
        ],
        check=True,
    )

    for name in (
        "CISEI_Scenario_Builder.ipynb",
        "CISEI_Planning_and_link_inspection.ipynb",
    ):
        notebook = workspace / "notebooks" / name

        if not notebook.is_file():
            raise RuntimeError(
                f"Notebook inicial ausente: {notebook}"
            )

    print(
        f"[CISEI-INIT] Workspace pronto: {workspace}",
        flush=True,
    )


ensure_cisei_workspace()
