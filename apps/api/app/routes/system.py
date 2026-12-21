"""The data folder: where it is, what uses space, a backup download, and "write case files now". ADR 0016."""
import tempfile
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks
from fastapi.responses import FileResponse

from .. import case_files, config, datadir
from ..schemas import DataInfoOut

router = APIRouter(prefix="/api/v1/system", tags=["system"])


@router.get("/data", response_model=DataInfoOut)
def data_info():
    """Where this installation keeps its data, and how big each part is."""
    return DataInfoOut(data_dir=str(config.DATA_DIR), cases_dir=str(case_files.cases_dir()),
                       evidence_dir=str(config.DATA_DIR / "evidence"), custom="OSINT_DATA_DIR" in config.os.environ,
                       usage=datadir.usage())


@router.post("/case-files")
def write_case_files():
    """Rewrite the plain-text copy of every case now (it is also kept up to date automatically)."""
    return {"written": case_files.export_all(), "folder": str(case_files.cases_dir())}


@router.get("/backup")
def backup(tasks: BackgroundTasks):
    """Zip of the data folder: cases, account, plugin settings, recon-ng modules, evidence, case files.
    API keys and passwords (secrets.json) are NOT included (never returned over the API, rule 5);
    `make backup` on the machine itself makes a complete one."""
    tmp = Path(tempfile.mkdtemp(prefix="osint-backup-")) / "backup.zip"
    datadir.write_backup(tmp, include_secrets=False)
    tasks.add_task(lambda: (tmp.unlink(missing_ok=True), tmp.parent.rmdir()))
    name = f"osint-platform-backup-{datetime.now():%Y%m%d-%H%M}.zip"
    return FileResponse(tmp, media_type="application/zip", filename=name)
