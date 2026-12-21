"""The data folder: where it is, what uses space, a backup download, and "write case files now". ADR 0016."""
import tempfile
from datetime import datetime
from pathlib import Path

import os

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request
from fastapi.responses import FileResponse

from .. import case_files, config, datadir
from ..schemas import DataInfoOut

router = APIRouter(prefix="/api/v1/system", tags=["system"])


@router.get("/data", response_model=DataInfoOut)
def data_info():
    """Where this installation keeps its data, and how big each part is."""
    return DataInfoOut(data_dir=str(config.DATA_DIR), cases_dir=str(case_files.cases_dir()),
                       evidence_dir=str(config.DATA_DIR / "evidence"), custom="OSINT_DATA_DIR" in config.os.environ,
                       usage=datadir.usage(), restore_pending=datadir.pending_restore_path().exists())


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


MAX_RESTORE_BYTES = 20 * 1024 ** 3


@router.put("/restore")
async def stage_restore(request: Request):
    """Upload a backup zip (raw body). It is checked now and applied at the next start of the platform, which keeps
    the current data folder next to the restored one. API keys in the current folder are kept when the backup has none."""
    dest = datadir.pending_restore_path()
    fd, tmp = tempfile.mkstemp(dir=dest.parent, prefix=".restore-upload-")
    size = 0
    try:
        with os.fdopen(fd, "wb") as f:
            async for chunk in request.stream():
                size += len(chunk)
                if size > MAX_RESTORE_BYTES:
                    raise HTTPException(413, "backup too large")
                f.write(chunk)
        try:
            datadir.check_backup(Path(tmp))
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from None
        os.replace(tmp, dest)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise
    return {"staged": True, "bytes": size, "message": "Backup checked. Restart the platform (Ctrl+C, then make run) to restore it."}


@router.delete("/restore")
def cancel_restore():
    """Forget an uploaded backup that has not been applied yet."""
    datadir.pending_restore_path().unlink(missing_ok=True)
    return {"staged": False}
