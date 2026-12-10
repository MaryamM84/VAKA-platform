# VAKA Escrow Settlement — Strategy Pattern

## Scope

This document describes the settlement implementation added for the M4/M5/M6 delivery and dispute workflow. The wallet is VAKA's internal ledger/wallet; this code does not initiate a bank payout or payment-gateway transfer.

## Design

`payments.settlement.resolve_dispute` is the settlement context. It owns the transaction boundary, row locking, idempotency, wallet movements, escrow transition, task transition and audit records. It delegates the allocation policy to a `SettlementStrategy`.

Concrete strategies live in `payments/strategies.py`:

| Strategy | Released to executor | Refunded to employer |
|---|---:|---:|
| `FullReleaseStrategy` | All remaining held escrow | 0 |
| `FullRefundStrategy` | 0 | All remaining held escrow |
| `PartialSettlementStrategy` | Referee-supplied amount | Remaining held escrow |

For partial settlement, both amounts must be positive and their sum must equal the server-calculated held amount. The server never trusts a client-provided total.

## Amount calculation

The reservation originally contains labor, the purchase-expense cap and the employer fee. Any already-approved `ExpenseClaim` has already been reimbursed through its own ledger entries. Therefore:

`remaining_held = reservation.amount - sum(approved expense claims)`

That remaining amount is the input to the arbitration strategy. Purchase receipt reimbursements remain separate from the service-wage and arbitration-award fields.

**Arbitration policy in this implementation:** the referee's release amount is a direct net credit to the executor; no additional platform fee is deducted from the arbitrated remainder. The UI presents a two-party split (executor release / employer refund), and the strategy enforces that split exactly. Standard employer approval continues to apply the snapshotted labor commissions and returns unused purchase budget separately.

## State transitions

Task, escrow and dispute are separate state machines:

- Opening a dispute: Task `SUBMITTED → DISPUTED`; Escrow `HELD → DISPUTED`; Dispute `→ OPEN`.
- Starting review: Dispute `OPEN → UNDER_REVIEW`; Task and Escrow remain unchanged.
- Full release: Escrow `DISPUTED → RELEASED`; Task `DISPUTED → COMPLETED`.
- Full refund: Escrow `DISPUTED → REFUNDED`; Task `DISPUTED → CANCELLED`.
- Partial settlement: Escrow `DISPUTED → PARTIALLY_SETTLED`; Task `DISPUTED → COMPLETED`.
- Closing the case: Dispute `DECIDED → CLOSED`; Task and Escrow remain unchanged.

A normal employer-approval endpoint only accepts a `HELD` escrow. Once escrow is `DISPUTED`, that path fails closed. The supplied backend has no automatic escrow timeout-release job; any future scheduler must explicitly exclude `DISPUTED` reservations.

## Idempotency and ledger integrity

Money-moving endpoints require `Idempotency-Key`. `IdempotencyRecord` stores a canonical request fingerprint and the completed response. Reusing the same key with a different payload returns a conflict.

Wallet ledger entries are append-only. Arbitration uses separate transaction types:

- `ARBITRATION_RELEASE`: debit the employer's reserved escrow.
- `ARBITRATION_AWARD`: credit the executor's available wallet.
- `ARBITRATION_REFUND`: return the remainder from reserved escrow to the employer's available wallet.

`EscrowSettlement` is a one-to-one immutable settlement record per reservation. Database constraints enforce:

`released_amount + refunded_amount = held_amount`

and

`released_amount = worker_credit_amount + platform_fee_amount`

The normal employer-approval strategy records platform fees as a separate part of the release. Arbitration records a zero additional platform fee and records the referee's release as the executor credit.

## Lock order

Financial services lock rows in a consistent order:

1. Task
2. Dispute (when applicable)
3. Accepted Bid
4. EscrowReservation
5. Wallet rows ordered by wallet ID

Wallet and ledger writes, settlement record creation, state transitions and idempotency response completion occur in one database transaction. Any failure rolls the entire operation back.
