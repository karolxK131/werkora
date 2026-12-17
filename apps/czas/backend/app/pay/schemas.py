from __future__ import annotations

from datetime import date
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, model_validator

AMOUNT_MAX = Decimal("9999999999")


class PayTermsIn(BaseModel):
    component: str = Field(default="base", pattern="^(base|fixed|additional)$")
    pay_kind: str = Field(pattern="^(hourly|monthly|daily|lump_sum)$")
    amount: Decimal = Field(ge=0, le=AMOUNT_MAX, decimal_places=4)
    currency: str = Field(min_length=3, max_length=3)
    cost_hourly_rate: Decimal | None = Field(default=None, ge=0, le=AMOUNT_MAX, decimal_places=4)
    employer_cost_factor: Decimal | None = Field(default=None, ge=1, le=5, decimal_places=4)
    valid_from: date
    valid_to: date | None = None
    label: str | None = Field(default=None, max_length=200)

    @model_validator(mode="after")
    def _rules(self):
        self.currency = self.currency.upper()
        if self.component == "base" and self.pay_kind == "lump_sum":
            raise ValueError("Podstawa wynagrodzenia: stawka godzinowa, dzienna lub miesięczna")
        if self.pay_kind == "hourly" and self.cost_hourly_rate is not None:
            raise ValueError("Przy stawce godzinowej koszt godziny = stawka (pole niepotrzebne)")
        if self.component == "base" and self.valid_to is not None:
            raise ValueError("Podstawa obowiązuje do kolejnej zmiany – nie podawaj daty końca")
        if self.valid_to is not None and self.valid_to < self.valid_from:
            raise ValueError("Data końca przed datą początku")
        # rozsądne limity (pomyłka o rząd wielkości, np. 305 zamiast 30,5 zł/h)
        limit = {"hourly": 5_000, "daily": 50_000, "monthly": 1_000_000}.get(self.pay_kind)
        if limit is not None and self.amount > limit:
            raise ValueError(f"Kwota jest nierealnie wysoka (maks. {limit:,} za tę jednostkę) – sprawdź przecinek"
                             .replace(",", " "))
        return self


class PayTermsOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    component: str
    pay_kind: str
    unit: str
    amount: Decimal
    currency: str
    cost_hourly_rate: Decimal | None
    employer_cost_factor: Decimal | None
    valid_from: date
    valid_to: date | None
    status: str
    label: str | None
