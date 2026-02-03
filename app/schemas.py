from pydantic import BaseModel
from datetime import datetime
from typing import Optional
from .models import TaskStatus


class TaskCreate(BaseModel):
    payload: str


class TaskRead(BaseModel):
    id: int
    payload: str
    status: TaskStatus
    result: Optional[str]
    created_at: datetime
    updated_at: datetime


    class Config:
        from_attributes = True