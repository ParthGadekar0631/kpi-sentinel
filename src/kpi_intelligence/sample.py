import random
from datetime import date, timedelta

HEADER = "transaction_id,line_id,transaction_at,region,category,channel,quantity,unit_price,discount_amount,status"
START = date(2025, 1, 1)


def sample(i):
    rng = random.Random(712 + i)
    rows = [HEADER]
    for j in range(20):
        price = rng.randint(30, 70)
        if j < 10 and i in (31, 45, 58):
            price *= 4
        if j < 10 and i in (39, 52):
            price = 3
        rows.append(
            f"T{j},1,{START + timedelta(days=i)}T12:00:00,{'East' if j < 10 else 'West'},Home,Web,1,{price},0,{'returned' if j == 19 else 'completed'}"
        )
    return ("\n".join(rows) + "\n").encode()
