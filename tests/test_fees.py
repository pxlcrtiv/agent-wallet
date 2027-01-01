"""Fee policy: one quote, one probe, one fee-math site (offline)."""

from __future__ import annotations

from web3 import Web3

from agent_wallet.config import MAX_PRIORITY_FEE_WEI
from agent_wallet.fees import FeeQuote, estimate_gas, quote_fees, worst_case_fee_wei
from agent_wallet.providers import FIXTURE_RECIPIENT, FIXTURE_USER, FixturesProvider
from agent_wallet.txbuilder import UnsignedTxBuilder
from agent_wallet.wallet import WalletService


def test_quote_reads_base_fee_and_capped_priority_from_the_chain(w3):
    quote = quote_fees(w3)
    assert quote.supports_1559 is True
    assert quote.base_fee_wei == 10**9  # 1 gwei from the fixture block
    assert quote.max_priority_fee_per_gas_wei == 10**9
    assert quote.max_fee_per_gas_wei == 2 * 10**9
    assert quote.max_fee_per_gas_gwei == 2.0


def test_quote_caps_the_priority_fee_at_the_config_constant():
    class GreedyTipProvider(FixturesProvider):
        def _rpc_eth_maxPriorityFeePerGas(self, params: list) -> str:
            return hex(10 * 10**9)  # node asks for 10 gwei

    quote = quote_fees(Web3(GreedyTipProvider()))
    assert quote.max_priority_fee_per_gas_wei == MAX_PRIORITY_FEE_WEI


def test_quote_on_a_legacy_chain_is_honest_about_1559(w3_legacy):
    quote = quote_fees(w3_legacy)
    assert quote.supports_1559 is False
    assert quote.max_priority_fee_per_gas_wei == 0
    # flat at the network gas price: fixture gas price = 2x base fee = 2 gwei
    assert quote.max_fee_per_gas_wei == 2 * 10**9


def test_suggest_fees_and_the_builder_read_the_same_quote(w3):
    # the plan-side dict and the built transaction must agree on the numbers
    fees = WalletService(w3).suggest_fees()
    tx = UnsignedTxBuilder(w3).build(
        from_address=FIXTURE_USER, to_address=FIXTURE_RECIPIENT, value_wei=10**16
    )
    assert fees["supports_1559"] is True
    assert tx["type"] == "0x2"
    assert tx["maxFeePerGas"] == fees["max_fee_per_gas_wei"]
    assert tx["maxPriorityFeePerGas"] == fees["max_priority_fee_per_gas_wei"]


def test_suggest_fees_dict_shape_is_stable(svc):
    fees = svc.suggest_fees()
    assert set(fees) == {
        "chain_id",
        "base_fee_wei",
        "max_priority_fee_per_gas_wei",
        "max_fee_per_gas_wei",
        "max_fee_per_gas_gwei",
        "supports_1559",
    }
    assert fees["chain_id"] == 11155111


def test_feequote_to_dict_round_trip():
    quote = FeeQuote(base_fee_wei=10**9, max_priority_fee_per_gas_wei=10**9, supports_1559=True)
    d = quote.to_dict()
    assert d["max_fee_per_gas_wei"] == 2 * 10**9
    assert d["supports_1559"] is True


def test_worst_case_fee_is_the_single_fee_math_site():
    assert worst_case_fee_wei(21_000, 2 * 10**9) == 42_000_000_000_000
    assert worst_case_fee_wei(0, 10**9) == 0


def test_estimate_gas_shared_by_plan_and_builder(w3):
    tx = {"from": FIXTURE_USER, "to": FIXTURE_RECIPIENT, "value": 10**16, "data": "0x"}
    assert estimate_gas(w3, tx) == 21_000
