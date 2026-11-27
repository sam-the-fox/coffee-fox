import math


def exp_to_level(exp: int) -> int:
    x = float(exp + 1)
    pow = math.cbrt(
        math.sqrt(3) * math.sqrt(3888.0 * math.pow(x, 2) + (291600.0 * x) - 207025.0)
        - 108.0 * x
        - 4050.0
    )

    res = (
        -pow / (2.0 * math.pow(3.0, 2.0 / 3.0) * math.pow(5.0, 1.0 / 3.0))
        - (61.0 * math.cbrt(5.0 / 3.0)) / (2.0 * pow)
        - (9.0 / 2.0)
    )

    return int(res)


def level_to_exp(level: int) -> int:
    x = float(level)
    return int(5.0 / 6.0 * x * (2 * math.pow(x, 2) + 27 * x + 91))
