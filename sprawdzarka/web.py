from __future__ import annotations

import re
import shutil
from pathlib import Path

from fastapi import FastAPI, File, Request, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from sprawdzarka.batch import check_answers_folder, discover_students
from sprawdzarka.config import ANSWERS_DIR
from sprawdzarka.db import ping
from sprawdzarka.models import Assignment, Task
from sprawdzarka.storage import AssignmentStore

TEMPLATES_DIR = Path(__file__).parent / "templates"
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))
app = FastAPI(title="Sprawdzarka SQL")

_SAFE = re.compile(r"[^\w.\-ąćęłńóśźżĄĆĘŁŃÓŚŹŻ]", re.UNICODE)


def _store() -> AssignmentStore:
    return AssignmentStore()


def _safe_part(value: str) -> str:
    cleaned = _SAFE.sub("_", Path(value).name).strip("._")
    return cleaned or "plik"


def _answers_root(assignment_id: str) -> Path:
    return ANSWERS_DIR / _safe_part(assignment_id)


@app.get("/", response_class=HTMLResponse)
def home(request: Request) -> HTMLResponse:
    mysql_error = ping()
    assignments = [] if mysql_error else _store().list_all()
    return templates.TemplateResponse(
        request,
        "index.html",
        {"assignments": assignments, "mysql_error": mysql_error},
    )


@app.get("/zadania/nowe", response_class=HTMLResponse)
def new_assignment(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(request, "form.html", {"assignment": None, "error": None})


@app.post("/zadania", response_model=None)
async def create_assignment(request: Request):
    form = await request.form()
    assignment_id = _safe_part(str(form.get("assignment_id") or ""))
    title = str(form.get("title") or "")
    description = str(form.get("description") or "")
    helper_sql = str(form.get("helper_sql") or "")
    titles = [str(item) for item in form.getlist("task_title")]
    sqls = [str(item) for item in form.getlist("task_sql")]
    tasks: list[Task] = []
    for index, sql in enumerate(sqls, start=1):
        if not sql.strip():
            continue
        label = titles[index - 1].strip() if index - 1 < len(titles) else ""
        tasks.append(Task(title=label or f"Zadanie {index}", expected_sql=sql.strip()))
    if not assignment_id or not tasks:
        return templates.TemplateResponse(
            request,
            "form.html",
            {
                "assignment": None,
                "error": "Podaj identyfikator i przynajmniej jedno zadanie z oczekiwaną odpowiedzią.",
            },
            status_code=400,
        )
    assignment = Assignment(
        id=assignment_id,
        title=title.strip() or assignment_id,
        description=description.strip(),
        helper_sql=helper_sql.strip(),
        tasks=tasks,
    )
    _store().save(assignment)
    return RedirectResponse(f"/zadania/{assignment.id}", status_code=303)


@app.get("/zadania/{assignment_id}", response_class=HTMLResponse)
def show_assignment(request: Request, assignment_id: str) -> HTMLResponse:
    assignment = _store().load(assignment_id)
    root = _answers_root(assignment_id)
    students = discover_students(root)
    reports = _store().load_latest_run(assignment_id)
    return templates.TemplateResponse(
        request,
        "assignment.html",
        {
            "assignment": assignment,
            "students": students,
            "reports": reports or [],
            "answers_root": str(root),
            "error": None,
        },
    )


@app.post("/zadania/{assignment_id}/upload")
async def upload_answers(
    assignment_id: str,
    files: list[UploadFile] = File(default=[]),
) -> RedirectResponse:
    assignment = _store().load(assignment_id)
    root = _answers_root(assignment.id)
    if root.exists():
        shutil.rmtree(root)
    saved = 0
    for upload in files:
        relative = upload.filename or ""
        parts = Path(relative.replace("\\", "/")).parts
        if not parts:
            continue
        student = _safe_part(parts[0] if len(parts) > 1 else "uczen")
        filename = _safe_part(parts[-1])
        if filename in {"", "plik"}:
            continue
        target_dir = root / student
        target_dir.mkdir(parents=True, exist_ok=True)
        target = target_dir / filename
        content = await upload.read()
        if not content:
            continue
        target.write_bytes(content)
        saved += 1
    if saved:
        reports = check_answers_folder(assignment, root)
        _store().save_run(assignment.id, reports)
    return RedirectResponse(f"/zadania/{assignment.id}", status_code=303)


@app.post("/zadania/{assignment_id}/sprawdz")
def run_check(assignment_id: str) -> RedirectResponse:
    assignment = _store().load(assignment_id)
    root = _answers_root(assignment.id)
    reports = check_answers_folder(assignment, root)
    _store().save_run(assignment.id, reports)
    return RedirectResponse(f"/zadania/{assignment.id}", status_code=303)


def run() -> None:
    import uvicorn

    uvicorn.run("sprawdzarka.web:app", host="127.0.0.1", port=8000, reload=True)
