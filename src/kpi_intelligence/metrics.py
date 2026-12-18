from datetime import UTC, datetime
from decimal import Decimal as D
from typing import Annotated, Literal
from zoneinfo import ZoneInfo

from pydantic import BaseModel, Field, model_validator

TZ = ZoneInfo("America/New_York")
Money = Annotated[D, Field(ge=0, max_digits=10, decimal_places=2)]
Key = Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")]
REGIONS = ("Overall", "East", "West")
CATALOG = {
    "sales": ("Net sales", "USD", "sum", "completed net minus refunds"),
    "orders": ("Orders", "orders", "count", "distinct completed orders"),
    "aov": ("Average order value", "USD", "ratio", "completed net / orders"),
    "returns": ("Return rate", "%", "ratio", "100 * returned / eligible"),
    "units": ("Units sold", "units", "sum", "completed quantity"),
    "quality": ("Data quality", "%", "ratio", "100 * valid / read"),
}


class Line(BaseModel):
    transaction_id: Key
    line_id: Key
    transaction_at: datetime
    region: Literal["East", "West"]
    category: Literal["Home", "Apparel"]
    channel: Literal["Web", "Store"]
    quantity: int = Field(ge=0, le=10000)
    unit_price: Money
    discount_amount: Money
    status: Literal["completed", "returned", "cancelled"]

    @model_validator(mode="after")
    def check(self):
        t = self.transaction_at
        if t.tzinfo is None:
            t = t.replace(tzinfo=TZ)
            if t.utcoffset() != t.replace(fold=1).utcoffset():
                raise ValueError("DST")
        self.transaction_at = t.astimezone(UTC)
        if self.discount_amount > self.quantity * self.unit_price:
            raise ValueError("discount")
        return self


def aggregate(rows, read):
    completed = [x for x in rows if x.status == "completed"]
    returned = [x for x in rows if x.status == "returned"]

    def net(lines):
        return sum((x.quantity * x.unit_price - x.discount_amount for x in lines), D(0))

    n = len({x.transaction_id for x in completed})
    r = len({x.transaction_id for x in returned})
    sales = net(completed)
    return {
        "sales": sales - net(returned),
        "orders": n,
        "aov": sales / n if n else None,
        "returns": D(100) * r / (n + r) if n + r else None,
        "units": sum(x.quantity for x in completed),
        "quality": D(100) * len(rows) / read if read else None,
    }, {
        "completed": str(sales),
        "orders": n,
        "returned": r,
        "eligible": n + r,
        "valid": len(rows),
        "read": read,
    }
