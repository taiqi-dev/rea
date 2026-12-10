"""Reproduce selected book examples from their published inputs."""

from decimal import ROUND_CEILING, ROUND_FLOOR, ROUND_HALF_UP, Decimal


def cash(value: Decimal, rounding: str, unit: int = 1) -> int:
    return unit * int((value / unit).to_integral_value(rounding=rounding))


def escort_quote(
    budget: Decimal, advance: Decimal, completion: Decimal, count: Decimal
) -> tuple[int, int, int]:
    return (
        cash(budget * advance * Decimal("0.75"), ROUND_HALF_UP, 10),
        cash(budget * completion, ROUND_HALF_UP, 10),
        cash(budget * count * Decimal("0.05"), ROUND_HALF_UP),
    )


def main() -> None:
    salt_value = Decimal(340)
    producer_buy = cash(salt_value * Decimal("1.04"), ROUND_CEILING)
    town_sell = cash(salt_value * Decimal("1.409") * Decimal("1.01"), ROUND_FLOOR)
    assert (producer_buy, town_sell, town_sell - producer_buy) == (354, 483, 129)

    # The farmer in the day 94 save is level 1, so the level surcharge is zero.
    equipment_value = Decimal(150 + 45 + 60)
    recruit = cash(Decimal(90) + Decimal("1.25") * equipment_value, ROUND_CEILING, 10)
    tryout = cash(Decimal(25) + Decimal("0.10") * recruit, ROUND_CEILING)
    assert (recruit, tryout) == (410, 66)

    early_quote = escort_quote(Decimal(273), Decimal("0.25"), Decimal("0.75"), Decimal(0))
    later_quote = escort_quote(Decimal(6229), Decimal(0), Decimal("0.75"), Decimal("0.25"))
    assert early_quote == (50, 200, 0)
    assert later_quote == (0, 4670, 78)

    partial_delivery = (710 + 3 * 12) // 2
    assert partial_delivery == 373
    print(f"Salt buy/sell/margin: {producer_buy}/{town_sell}/{town_sell - producer_buy}")
    print(f"Day 94 farmhand hire/tryout: {recruit}/{tryout}")
    print(f"Escort advance/completion/per kill: {early_quote} and {later_quote}")
    print(f"Escort after cargo loss: {partial_delivery}")


if __name__ == "__main__":
    main()
