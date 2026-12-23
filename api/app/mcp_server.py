import os
from mcp.server.fastmcp import FastMCP
from sqlalchemy import select
from .ai import ask
from .db import SessionLocal, init_db
from .models import Lead

mcp = FastMCP(
    "cyro-ai-business-tools",
    host=os.getenv("MCP_HOST", "127.0.0.1"),
    port=int(os.getenv("MCP_PORT", "8001")),
    stateless_http=True,
)


@mcp.tool()
def search_leads(query: str = "", stage: str = "") -> list[dict]:
    """Search existing CRM leads."""
    db = SessionLocal()
    try:
        q = select(Lead).order_by(Lead.created_at.desc())
        if stage:
            q = q.where(Lead.stage == stage)
        needle = query.lower()
        return [
            {
                "id": x.id,
                "company": x.company,
                "sector": x.sector,
                "stage": x.stage,
                "score": x.score,
                "location": x.location,
            }
            for x in db.scalars(q).all()
            if not needle
            or needle in f"{x.company} {x.sector} {x.service_interest} {x.location or ''}".lower()
        ]
    finally:
        db.close()


@mcp.tool()
def create_lead(
    company: str,
    sector: str,
    service_interest: str,
    location: str = "",
    contact_name: str = "",
    email: str = "",
    source: str = "AI research",
    notes: str = "",
) -> dict:
    """Create a lead from verified facts only."""
    db = SessionLocal()
    try:
        lead = Lead(
            company=company.strip(),
            sector=sector,
            service_interest=service_interest,
            location=location or None,
            contact_name=contact_name or None,
            email=email or None,
            source=source,
            notes=notes,
        )
        db.add(lead)
        db.commit()
        db.refresh(lead)
        return {"id": lead.id, "company": lead.company, "stage": lead.stage}
    finally:
        db.close()


@mcp.tool()
async def draft_outreach(
    company: str,
    sector: str,
    contact_name: str = "Procurement / IT Team",
    service_interest: str = "",
) -> str:
    """Draft only; no email is sent."""
    return await ask(
        f"Draft truthful introductory email from Cyrotics Technologies to {contact_name} "
        f"at {company}, sector {sector}, services {service_interest or '[TO VERIFY]'}. "
        "Do not invent references or credentials. Ask for a meeting."
    )


@mcp.tool()
async def project_onboarding_draft(
    project: str,
    customer: str,
    scope: str,
    location: str = "",
) -> str:
    """Generate onboarding checklist draft."""
    return await ask(
        f"Create project onboarding checklist for Cyrotics: {project}; customer {customer}; "
        f"scope {scope}; location {location or '[TO VERIFY]'}. "
        "Include kickoff, scope, survey, resources, procurement, risks, testing, handover, and billing."
    )


if __name__ == "__main__":
    init_db()
    # Requires mcp[cli]>=1.8.0 (pinned >=1.26.0,<2.0.0 in requirements-mcp.txt).
    mcp.run(transport="streamable-http")
