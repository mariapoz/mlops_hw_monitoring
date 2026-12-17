"""Данные, доступные в момент обращения, и переносимый инференс."""
import json
import math
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, model_validator

ROOT = Path(__file__).resolve().parents[1]
MODEL = json.loads((ROOT / "model/risk.json").read_text()) if (ROOT / "model/risk.json").exists() else None


class Refund(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    amount: int = Field(ge=1, le=500000, description="Сумма возврата в рублях")
    orders: int = Field(ge=0, le=500, description="Заказы за предыдущие 90 дней")
    returns: int = Field(ge=0, le=500, description="Возвраты из этих заказов")
    age: int = Field(ge=0, le=10000, description="Возраст аккаунта в днях")
    delay: int = Field(ge=0, le=365, description="Дней с момента доставки")
    accounts: int = Field(ge=1, le=100, description="Профили на устройстве за 30 дней")
    changed: bool = Field(description="Изменены реквизиты для выплаты")

    @model_validator(mode="after")
    def check_counts(self):
        if self.returns > self.orders:
            raise ValueError("Возвратов больше, чем заказов")
        return self


NAMES = ["Сумма возврата", "Доля прошлых возвратов", "Возраст аккаунта",
         "Срок после доставки", "Профили на устройстве", "Смена реквизитов"]


def vector(item):
    return [math.log1p(item.amount), (item.returns + 1) / (item.orders + 5),
            math.log1p(item.age), math.log1p(item.delay), math.log(item.accounts), int(item.changed)]


def score(item, model=None):
    spec = model or MODEL
    if not spec or spec["features"] != NAMES:
        raise RuntimeError("Проверьте версию model/risk.json")
    terms = [weight * (value - mean) / std for weight, value, mean, std in
             zip(spec["coef"], vector(item), spec["mean"], spec["scale"], strict=True)]
    probability = 1 / (1 + math.exp(-spec["intercept"] - sum(terms)))
    factors = sorted(zip(NAMES, terms), key=lambda x: -x[1])
    return {"score": probability, "review": probability >= spec["threshold"],
            "factors": [name for name, effect in factors if effect > 0.1][:3],
            "version": spec["version"]}


def sample(rng):
    # Наблюдаемые характеристики и отдельная имитация исхода проверки.
    age = min(3000, int(rng.expovariate(1 / 280)))
    orders = min(90, int(rng.expovariate(1 / (min(age, 90) / 9 + 1))))
    propensity = rng.betavariate(1.3, 5)
    returns = sum(rng.random() < propensity for _ in range(orders))
    item = Refund(amount=min(100000, int(rng.lognormvariate(8, 0.94)) + 100),
                  orders=orders, returns=returns, age=age, delay=rng.randrange(31),
                  accounts=rng.choices([1, 2, 3, 5, 8], [72, 15, 7, 4, 2])[0],
                  changed=rng.random() < 0.095)
    risk = (-5.35 + 1.7 * item.changed + 1.55 * (age < 28) + 1.6 * (item.accounts >= 3)
            + 1.0 * (item.delay < 3) + 1.25 * (item.amount > 7500) + 3.2 * propensity
            + 0.8 * (returns >= 3) + 0.75 * item.changed * (item.accounts > 1))
    return item, int(rng.random() < 1 / (1 + math.exp(-risk)))
