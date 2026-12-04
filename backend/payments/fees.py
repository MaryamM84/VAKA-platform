"""Commission policy for new reservations; amounts are integer Rials."""

BASIS_POINTS = 10_000
DEFAULT_PLATFORM_FEE_RATE_BPS = 500  # worker share
EMPLOYER_FEE_RATE_BPS = 1_000


def get_platform_fee_rate_bps():
    """Worker fee for new reservations (5%); old snapshots are unchanged."""
    return DEFAULT_PLATFORM_FEE_RATE_BPS


def calculate_platform_fee_amount(labor_amount, rate_bps=None):
    """Calculate one party's labor-only commission, rounded half up to one Rial."""
    if isinstance(labor_amount, bool) or not isinstance(labor_amount, int) or labor_amount < 0:
        raise ValueError("labor_amount must be a nonnegative integer number of Rials.")
    rate = get_platform_fee_rate_bps() if rate_bps is None else rate_bps
    if isinstance(rate, bool) or not isinstance(rate, int) or not 0 <= rate <= BASIS_POINTS:
        raise ValueError("rate_bps must be an integer between 0 and 10000.")
    return (labor_amount * rate + BASIS_POINTS // 2) // BASIS_POINTS


def quote_bid_fees(labor_amount, expense_amount):
    if isinstance(expense_amount, bool) or not isinstance(expense_amount, int) or expense_amount < 0:
        raise ValueError("expense_amount must be a nonnegative integer number of Rials.")
    worker_rate = get_platform_fee_rate_bps()
    worker_fee = calculate_platform_fee_amount(labor_amount, worker_rate)
    employer_fee = calculate_platform_fee_amount(labor_amount, EMPLOYER_FEE_RATE_BPS)
    return {
        "platform_fee_rate_bps": worker_rate,
        "platform_fee_amount": worker_fee,
        "employer_fee_rate_bps": EMPLOYER_FEE_RATE_BPS,
        "employer_fee_amount": employer_fee,
        "reserved_amount": labor_amount + expense_amount + employer_fee,
        "net_worker_labor_amount": labor_amount - worker_fee,
        "total_platform_fee_amount": employer_fee + worker_fee,
    }
