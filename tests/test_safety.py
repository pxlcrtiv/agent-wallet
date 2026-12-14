"""Safety guards: the no-mainnet, testnet-only wall."""

from __future__ import annotations

import pytest

from agent_wallet.config import (
    ALLOWED_CHAIN_IDS,
    ANVIL_CHAIN_ID,
    CHAIN_NAMES,
    SEPOLIA_CHAIN_ID,
    network_for,
    network_name,
)
from agent_wallet.risk import risk_notes
from agent_wallet.safety import (
    AGENT_SYSTEM_PROMPT,
    SafetyError,
    chain_is_allowed,
    ensure_testnet,
    sign_confirmation_prompt,
)


def test_chain_is_allowed_sepolia_and_anvil():
    assert chain_is_allowed(SEPOLIA_CHAIN_ID)
    assert chain_is_allowed(ANVIL_CHAIN_ID)


def test_chain_is_allowed_rejects_mainnet_and_unknown():
    assert not chain_is_allowed(1)
    assert not chain_is_allowed(10)  # Optimism
    assert not chain_is_allowed(8453)  # Base


def test_ensure_testnet_accepts_allowed_chains():
    ensure_testnet(SEPOLIA_CHAIN_ID)  # must not raise
    ensure_testnet(ANVIL_CHAIN_ID)


def test_ensure_testnet_blocks_mainnet_with_loud_message():
    with pytest.raises(SafetyError) as exc:
        ensure_testnet(1)
    assert "MAINNET LOCKED" in str(exc.value)
    assert "testnet" in str(exc.value).lower()


def test_ensure_testnet_blocks_unknown_chain():
    with pytest.raises(SafetyError):
        ensure_testnet(9999)


def test_system_prompt_forbids_mainnet_and_requires_explanation():
    assert "never propose" in AGENT_SYSTEM_PROMPT.lower()
    assert "mainnet" in AGENT_SYSTEM_PROMPT.lower()
    assert "unsigned" in AGENT_SYSTEM_PROMPT.lower()
    assert "risk" in AGENT_SYSTEM_PROMPT.lower()
    assert "dry-run" in AGENT_SYSTEM_PROMPT.lower()


def test_chain_registry_agrees_everywhere():
    # One registry row per chain: the guard, the allow-set and the name
    # table are all derived from it, so they cannot disagree.
    for cid in (1, SEPOLIA_CHAIN_ID, ANVIL_CHAIN_ID, 9999):
        network = network_for(cid)
        allowed = network is not None and network.allowed
        assert chain_is_allowed(cid) == allowed
        assert (cid in ALLOWED_CHAIN_IDS) == allowed
        if network is not None:
            assert CHAIN_NAMES[cid] == network.name
            assert network_name(cid) == network.name
        if allowed:
            ensure_testnet(cid)  # must not raise
        else:
            with pytest.raises(SafetyError):
                ensure_testnet(cid)


def _first_risk_note(chain_id):
    return risk_notes(
        chain_id=chain_id,
        from_address="0x1111111111111111111111111111111111111111",
        to_address="0x2222222222222222222222222222222222222222",
        value_wei=0,
        gas=21_000,
        max_fee_per_gas=10**9,
        dry_run={"ok": True, "reverted": False, "reason": None},
        recipient_is_contract=False,
        balance_wei=10**18,
        token_decimals=18,
    )[0]


def test_risk_note_chain_line_matches_registry():
    assert _first_risk_note(1).startswith("MAINNET LOCK")
    assert _first_risk_note(9999).startswith("Unknown chain id 9999")
    assert "Ethereum Sepolia (testnet)" in _first_risk_note(SEPOLIA_CHAIN_ID)
    assert "anvil local chain (testnet)" in _first_risk_note(ANVIL_CHAIN_ID)


def test_sign_prompt_shows_plan_facts_and_requires_word():
    prompt = sign_confirmation_prompt(
        {"network": "Sepolia", "from": "0xabc", "to": "0xdef",
         "value_human": "0.01 ETH", "fee_human": "0.0001 ETH", "chain_id": 11155111}
    )
    assert "sign" in prompt  # the exact confirmation word
    assert "0xabc" in prompt and "0xdef" in prompt
    assert "TESTNET" in prompt