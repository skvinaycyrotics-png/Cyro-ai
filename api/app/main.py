import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session
from .ai import ask, extract_json_object, health as ai_health
from .db import SessionLocal, get_db, init_db
from .models import Lead, Project, User
from .security import current_user, hash_password, make_token, require_roles, verify_password

logger = logging.getLogger(__name__)
STATIC_DIR = Path(__file__).resolve().parent / "static"

ALLOWED_ROLES = ("admin", "manager", "sales", "project", "finance", "viewer")
SalesStage = Literal[
    "New",
    "Researching",
    "Qualified",
    "Contacted",
    "Meeting",
    "RFQ Received",
    "Proposal Submitted",
    "Negotiation",
    "Won",
    "Lost",
    "On Hold",
]


class UserCreate(BaseModel):
    username: str = Field(min_length=2, max_length=80)
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=12)
    role: Literal["admin", "manager", "sales", "project", "finance", "viewer"] = "sales"


class LeadCreate(BaseModel):
    company: str = Field(min_length=1, max_length=255)
    contact_name: str | None = Field(default=None, max_length=255)
    email: str | None = Field(default=None, max_length=255)
    sector: str = Field(default="Other", max_length=100)
    location: str | None = Field(default=None, max_length=255)
    service_interest: str = ""
    source: str = Field(default="Manual", max_length=100)
    estimated_value_inr: float | None = Field(default=None, ge=0)
    notes: str = ""


class LeadUpdate(BaseModel):
    contact_name: str | None = Field(default=None, max_length=255)
    email: str | None = Field(default=None, max_length=255)
    sector: str | None = Field(default=None, max_length=100)
    location: str | None = Field(default=None, max_length=255)
    service_interest: str | None = None
    stage: SalesStage | None = None
    estimated_value_inr: float | None = Field(default=None, ge=0)
    notes: str | None = None


class ProjectOnboardRequest(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    customer: str = Field(min_length=1, max_length=255)
    sector: str = Field(default="Other", max_length=100)
    location: str | None = Field(default=None, max_length=255)
    scope: str = ""
    contract_value_inr: float | None = Field(default=None, ge=0)


def _bootstrap_admin() -> None:
    if os.getenv("BOOTSTRAP_ADMIN", "false").lower() != "true":
        return
    admin_password = os.getenv("ADMIN_PASSWORD", "change-me-now")
    if admin_password in {"change-me-now", "change-this-admin-password"} or len(admin_password) < 12:
        logger.warning(
            "ADMIN_PASSWORD is using a default or short value (<12 chars). "
            "Set a strong ADMIN_PASSWORD before production use."
        )
    db = SessionLocal()
    try:
        username = os.getenv("ADMIN_USERNAME", "admin")
        if not db.scalar(select(User).where(User.username == username)):
            db.add(
                User(
                    username=username,
                    email=os.getenv("ADMIN_EMAIL", "admin@cyrotics.in"),
                    password_hash=hash_password(admin_password),
                    role="admin",
                )
            )
            db.commit()
    finally:
        db.close()


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    _bootstrap_admin()
    yield


app = FastAPI(title="CYRO-AI API", version="0.2.0", lifespan=lifespan)

cors_origins = [x.strip() for x in os.getenv("CORS_ORIGINS", "http://localhost:8000").split(",") if x.strip()]
allow_creds = "*" not in cors_origins
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=allow_creds,
    allow_methods=["*"],
    allow_headers=["*"],
)

if STATIC_DIR.is_dir():
    app.mount("/dashboard", StaticFiles(directory=str(STATIC_DIR), html=True), name="dashboard")


def lead_json(lead: Lead) -> dict:
    return {
        "id": lead.id,
        "company": lead.company,
        "contact_name": lead.contact_name,
        "email": lead.email,
        "sector": lead.sector,
        "location": lead.location,
        "service_interest": lead.service_interest,
        "source": lead.source,
        "stage": lead.stage,
        "estimated_value_inr": lead.estimated_value_inr,
        "score": lead.score,
        "notes": lead.notes,
        "created_at": lead.created_at.isoformat() if lead.created_at else None,
    }


def project_json(project: Project, *, include_checklist: bool = False) -> dict:
    out = {
        "id": project.id,
        "name": project.name,
        "customer": project.customer,
        "sector": project.sector,
        "location": project.location,
        "scope": project.scope,
        "contract_value_inr": project.contract_value_inr,
        "status": project.status,
    }
    if include_checklist:
        out["onboarding_checklist"] = project.onboarding_json
    return out


@app.get("/")
def root():
    return {
        "name": "CYRO-AI",
        "status": "running",
        "docs": "/docs",
        "dashboard": "/dashboard/",
        "health": "/health",
    }


@app.get("/health")
async def health():
    return {"api": "ok", "ollama": await ai_health()}


@app.post("/auth/login")
async def login(request: Request, db: Session = Depends(get_db)):
    content_type = request.headers.get("content-type", "").lower()
    if "application/x-www-form-urlencoded" in content_type or "multipart/form-data" in content_type:
        form = await request.form()
        username = str(form.get("username", ""))
        password = str(form.get("password", ""))
    else:
        try:
            body = await request.json()
        except Exception:
            raise HTTPException(status_code=400, detail="Invalid login payload")
        if not isinstance(body, dict):
            raise HTTPException(status_code=400, detail="Invalid login payload")
        username = str(body.get("username", ""))
        password = str(body.get("password", ""))

    user = db.scalar(select(User).where(User.username == username))
    if not user or not user.active or not verify_password(password, user.password_hash):
        raise HTTPException(status_code=401, detail="Incorrect credentials")
    return {
        "access_token": make_token(user),
        "token_type": "bearer",
        "user": {"id": user.id, "username": user.username, "email": user.email, "role": user.role},
    }


@app.get("/auth/me")
def me(user: User = Depends(current_user)):
    return {"id": user.id, "username": user.username, "email": user.email, "role": user.role}


@app.post("/users")
def add_user(payload: UserCreate, db: Session = Depends(get_db), u: User = Depends(require_roles("admin"))):
    if payload.role not in ALLOWED_ROLES:
        raise HTTPException(status_code=400, detail="Invalid role")
    exists = db.scalar(
        select(User).where((User.username == payload.username) | (User.email == payload.email))
    )
    if exists:
        raise HTTPException(status_code=409, detail="User exists")
    user = User(
        username=payload.username.strip(),
        email=payload.email.strip(),
        password_hash=hash_password(payload.password),
        role=payload.role,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return {"id": user.id, "username": user.username, "role": user.role}


@app.post("/leads")
def add_lead(payload: LeadCreate, db: Session = Depends(get_db), u: User = Depends(current_user)):
    lead = Lead(
        company=payload.company.strip(),
        contact_name=payload.contact_name,
        email=payload.email,
        sector=payload.sector,
        location=payload.location,
        service_interest=payload.service_interest,
        source=payload.source,
        estimated_value_inr=payload.estimated_value_inr,
        notes=payload.notes,
        owner_id=u.id,
    )
    db.add(lead)
    db.commit()
    db.refresh(lead)
    return lead_json(lead)


@app.get("/leads")
def list_leads(stage: str | None = None, db: Session = Depends(get_db), u: User = Depends(current_user)):
    query = select(Lead).order_by(Lead.created_at.desc())
    if stage:
        query = query.where(Lead.stage == stage)
    return [lead_json(x) for x in db.scalars(query).all()]


@app.patch("/leads/{lead_id}")
def update_lead(
    lead_id: int,
    payload: LeadUpdate,
    db: Session = Depends(get_db),
    u: User = Depends(current_user),
):
    lead = db.get(Lead, lead_id)
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found")
    updates = payload.model_dump(exclude_unset=True)
    for field, value in updates.items():
        setattr(lead, field, value)
    db.commit()
    db.refresh(lead)
    return lead_json(lead)


@app.post("/leads/{lead_id}/score")
async def score_lead(lead_id: int, db: Session = Depends(get_db), u: User = Depends(current_user)):
    lead = db.get(Lead, lead_id)
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found")
    prompt = (
        "Score this Cyrotics prospect from 0 to 100 using this weighted rubric: "
        "service fit 25%, sector fit 20%, project maturity 20%, buyer access 15%, "
        "commercial viability 10%, timing 10%. "
        "Return ONLY a JSON object with keys: score (integer 0-100), breakdown (object), "
        "evidence (array of strings), uncertainty (array of strings), risks (array of strings), "
        "next_action (string). Mark missing facts [TO VERIFY]; never invent facts. "
        f"Company={lead.company}; sector={lead.sector}; location={lead.location or '[TO VERIFY]'}; "
        f"services={lead.service_interest or '[TO VERIFY]'}; "
        f"stage={lead.stage}; value_inr={lead.estimated_value_inr if lead.estimated_value_inr is not None else '[TO VERIFY]'}; "
        f"contact={lead.contact_name or '[TO VERIFY]'}; email={lead.email or '[TO VERIFY]'}; "
        f"notes={lead.notes or '[TO VERIFY]'}."
    )
    try:
        result = await ask(prompt, json_mode=True)
        data = extract_json_object(result)
        lead.score = max(0, min(100, int(round(float(data.get("score", 0))))))
        data["score"] = lead.score
        db.commit()
        db.refresh(lead)
        return {"lead": lead_json(lead), "analysis": data}
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"AI scoring failed: {exc}")


@app.post("/leads/{lead_id}/draft-outreach")
async def draft_outreach(lead_id: int, db: Session = Depends(get_db), u: User = Depends(current_user)):
    lead = db.get(Lead, lead_id)
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found")
    prompt = (
        f"Draft a truthful first-contact email from Cyrotics Technologies to "
        f"{lead.contact_name or '[Contact name]'} at {lead.company}, sector {lead.sector}, "
        f"location {lead.location or '[TO VERIFY]'}, possible interest {lead.service_interest or '[TO VERIFY]'}. "
        "Mention relevant services only. No invented relationship, references, pricing, or credentials. "
        "Ask for a short meeting. Return subject and body."
    )
    try:
        draft_text = await ask(prompt)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"AI drafting failed: {exc}")
    return {"lead_id": lead.id, "draft": draft_text, "approval_required": True}


@app.post("/projects/onboard")
async def onboard_project(
    payload: ProjectOnboardRequest,
    db: Session = Depends(get_db),
    u: User = Depends(require_roles("admin", "manager", "project")),
):
    prompt = (
        "Create a project onboarding checklist JSON with tasks, owner_role, dependency, evidence, and risk. "
        "Include contract/PO review, scope baseline, stakeholders, kickoff, site survey, drawings, BOQ freeze, "
        "customer dependencies, permits/safety, resources, procurement, schedule, change control, QA, SAT/UAT, "
        "documentation, handover, warranty, invoicing, and payment milestones. Use INR and Asia/Kolkata time. "
        "Mark unknowns [TO VERIFY]. "
        f"Project={payload.name}; customer={payload.customer}; sector={payload.sector}; "
        f"location={payload.location or '[TO VERIFY]'}; scope={payload.scope or '[TO VERIFY]'}; "
        f"contract_value_inr={payload.contract_value_inr if payload.contract_value_inr is not None else '[TO VERIFY]'}."
    )
    try:
        checklist = await ask(prompt, json_mode=True)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"AI onboarding generation failed: {exc}")

    project = Project(
        name=payload.name.strip(),
        customer=payload.customer.strip(),
        sector=payload.sector,
        location=payload.location,
        scope=payload.scope,
        contract_value_inr=payload.contract_value_inr,
        owner_id=u.id,
        onboarding_json=checklist,
    )
    db.add(project)
    db.commit()
    db.refresh(project)
    return {
        "project_id": project.id,
        "status": project.status,
        "onboarding_checklist": checklist,
    }


@app.get("/projects")
def list_projects(db: Session = Depends(get_db), u: User = Depends(current_user)):
    return [project_json(p) for p in db.scalars(select(Project).order_by(Project.id.desc())).all()]


@app.get("/projects/{project_id}")
def get_project(project_id: int, db: Session = Depends(get_db), u: User = Depends(current_user)):
    project = db.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    return project_json(project, include_checklist=True)
