"""Fee and gas policy: one quote for what a transaction will cost.

Everything that answers "what will this cost" lives here: the base fee,
the capped priority fee, whether the chain speaks EIP-1559, the gas
estimate, and the worst-case fee multiplication.  The tx builder, the
risk notes and the CLI all consume this one quote, so the numbers can
never disagree — and ``supports_1559`` is read from the chain's latest
block, the same fact the builder uses, never assumed.

The module never builds a transaction and never touches a private key;
it only prices one.
"""

from __future__ import annotations

from dataclasses import dataclass

from web3 import Web3

from .config import MAX_PRIORITY_FEE_WEI


@dataclass(frozen=True)
class FeeQuote:
    """What one gas unit will cost on this chain, and whether 1559 applies.

    ``max_fee_per_gas_wei`` is derived: the base fee plus the (capped)
    priority fee.  On a legacy chain there is no tip and the base fee
    *is* the network gas price, so the same derivation holds.
    """

    base_fee_wei: int
    max_priority_fee_per_gas_wei: int
    supports_1559: bool

    @property
    def max_fee_per_gas_wei(self) -> int:
        return self.base_fee_wei + self.max_priority_fee_per_gas_wei

    @property
    def max_fee_per_gas_gwei(self) -> float:
        return self.max_fee_per_gas_wei / 1e9

    def to_dict(self) -> dict:
        return {
            "base_fee_wei": self.base_fee_wei,
            "max_priority_fee_per_gas_wei": self.max_priority_fee_per_gas_wei,
            "max_fee_per_gas_wei": self.max_fee_per_gas_wei,
            "max_fee_per_gas_gwei": self.max_fee_per_gas_gwei,
            "supports_1559": self.supports_1559,
        }


def quote_fees(w3: Web3) -> FeeQuote:
    """The one chain probe behind every fee number.

    The latest block is the single authority for 1559 support: a block
    carrying a base fee means EIP-1559, and the quote is that base fee
    plus a priority fee capped at ``MAX_PRIORITY_FEE_WEI``.  A block
    without one means a legacy chain, priced flat at the network gas
    price with no tip.  If the tip cannot be priced on a 1559 chain the
    quote falls back to the gas-price split; a chain that answers
    nothing raises — an unpriceable chain must not be planned against.
    """
    base_fee = None
    try:
        latest = w3.eth.get_block("latest")
        if latest is not None and "baseFeePerGas" in latest and latest["baseFeePerGas"] is not None:
            base_fee = int(latest["baseFeePerGas"])
    except Exception:
        base_fee = None
    if base_fee is not None:
        try:
            priority = min(int(w3.eth.max_priority_fee), MAX_PRIORITY_FEE_WEI)
            return FeeQuote(base_fee, priority, True)
        except Exception:
            gas = int(w3.eth.gas_price)
            return FeeQuote(gas // 2, min(gas // 10, MAX_PRIORITY_FEE_WEI), True)
    return FeeQuote(int(w3.eth.gas_price), 0, False)


def estimate_gas(w3: Web3, tx: dict) -> int:
    """Gas units for ``tx`` — the one estimate, shared by plan and builder."""
    return int(w3.eth.estimate_gas(tx))


def worst_case_fee_wei(gas: int, max_fee_per_gas_wei: int) -> int:
    """The most this transaction can cost: every gas unit at the max fee."""
    return gas * max_fee_per_gas_wei
