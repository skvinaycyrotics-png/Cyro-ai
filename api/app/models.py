from datetime import datetime,timezone
from sqlalchemy import String,Text,DateTime,ForeignKey,Integer,Float
from sqlalchemy.orm import Mapped,mapped_column
from .db import Base
def now(): return datetime.now(timezone.utc)
class User(Base):
    __tablename__="users"
    id:Mapped[int]=mapped_column(primary_key=True)
    username:Mapped[str]=mapped_column(String(80),unique=True,index=True)
    email:Mapped[str]=mapped_column(String(255),unique=True)
    password_hash:Mapped[str]=mapped_column(String(255))
    role:Mapped[str]=mapped_column(String(30),default="sales")
    active:Mapped[bool]=mapped_column(default=True)
class Lead(Base):
    __tablename__="leads"
    id:Mapped[int]=mapped_column(primary_key=True)
    company:Mapped[str]=mapped_column(String(255),index=True)
    contact_name:Mapped[str|None]=mapped_column(String(255),nullable=True)
    email:Mapped[str|None]=mapped_column(String(255),nullable=True)
    sector:Mapped[str]=mapped_column(String(100),default="Other")
    location:Mapped[str|None]=mapped_column(String(255),nullable=True)
    service_interest:Mapped[str]=mapped_column(Text,default="")
    source:Mapped[str]=mapped_column(String(100),default="Manual")
    stage:Mapped[str]=mapped_column(String(50),default="New")
    estimated_value_inr:Mapped[float|None]=mapped_column(Float,nullable=True)
    score:Mapped[int]=mapped_column(Integer,default=0)
    owner_id:Mapped[int|None]=mapped_column(ForeignKey("users.id"),nullable=True)
    notes:Mapped[str]=mapped_column(Text,default="")
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
class Project(Base):
    __tablename__="projects"
    id:Mapped[int]=mapped_column(primary_key=True)
    name:Mapped[str]=mapped_column(String(255))
    customer:Mapped[str]=mapped_column(String(255))
    sector:Mapped[str]=mapped_column(String(100),default="Other")
    location:Mapped[str|None]=mapped_column(String(255),nullable=True)
    scope:Mapped[str]=mapped_column(Text,default="")
    contract_value_inr:Mapped[float|None]=mapped_column(Float,nullable=True)
    status:Mapped[str]=mapped_column(String(50),default="Onboarding")
    owner_id:Mapped[int|None]=mapped_column(ForeignKey("users.id"),nullable=True)
    onboarding_json:Mapped[str]=mapped_column(Text,default="{}")
