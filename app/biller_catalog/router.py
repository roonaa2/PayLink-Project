from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db

from .models import Biller, BillerField

router = APIRouter(prefix="/billers", tags=["Catalog"])

DB = Annotated[Session, Depends(get_db)]


class BillerData(BaseModel):
    name: str
    category: Literal["electricity", "water", "mobile", "internet"]
    min_amount: Decimal = Field(gt=0, decimal_places=2)
    max_amount: Decimal = Field(gt=0, decimal_places=2)
    fields: list[str] = Field(min_length=1)
    is_active: bool = True

    @model_validator(mode="after")
    def check_limits(self):
        if self.min_amount > self.max_amount:
            raise ValueError("min_amount is greater than max_amount")
        return self


class NewBiller(BillerData):
    code: str


def to_json(biller: Biller) -> dict:
    return {
        "code": biller.code,
        "name": biller.name,
        "category": biller.category,
        "min_amount": f"{biller.min_amount:.2f}",
        "max_amount": f"{biller.max_amount:.2f}",
        "fields": [field.name for field in biller.fields],
        "is_active": biller.is_active,
    }


def find(db: Session, code: str) -> Biller:
    biller = db.scalar(select(Biller).where(Biller.code == code))
    if biller is None:
        raise HTTPException(404, "biller not found")
    return biller


def apply(biller: Biller, data: BillerData) -> None:
    for key in ("name", "category", "min_amount", "max_amount", "is_active"):
        setattr(biller, key, getattr(data, key))
    biller.fields = [BillerField(name=name) for name in data.fields]


# TODO: the admin endpoints need the admin check from the Accounts module.
@router.post("", status_code=201)
def add_biller(data: NewBiller, db: DB):
    if db.scalar(select(Biller).where(Biller.code == data.code)):
        raise HTTPException(409, "biller code already exists")
    biller = Biller(code=data.code)
    apply(biller, data)
    db.add(biller)
    db.commit()
    return to_json(biller)


@router.put("/{code}")
def edit_biller(code: str, data: BillerData, db: DB):
    biller = find(db, code)
    apply(biller, data)
    db.commit()
    return to_json(biller)


@router.post("/{code}/disable")
def disable_biller(code: str, db: DB):
    biller = find(db, code)
    biller.is_active = False
    db.commit()
    return to_json(biller)


@router.get("")
def list_billers(db: DB):
    query = select(Biller).where(Biller.is_active).order_by(Biller.code)
    return [to_json(biller) for biller in db.scalars(query)]


@router.get("/{code}")
def get_biller(code: str, db: DB):
    return to_json(find(db, code))