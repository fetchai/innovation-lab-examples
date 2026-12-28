"""
Buyer-side hook: call vet402 once before CommitPayment or an x402 HTTP signature.

Demo buyers in innovation-lab often commit with a placeholder transaction_id and
no delivery ledger. This module shows where to insert a single GET check without
changing fail-open behaviour when the check endpoint is down.
"""

from __future__ import annotations

from typing import Any, Dict, Tuple

from uagents_core.contrib.protocols.payment import CommitPayment, Funds

from vet402_check import check_resource, format_summary

# Default resource under test in README and CI — not a specific seller endpoint.
DEFAULT_X402_URL = "https://example.com/paid"


def evaluate_before_commit(resource_url: str, logger) -> Tuple[bool, Dict[str, Any]]:
    """
    Returns (may_commit, check_result).
    may_commit is False only when vet402 returns an explicit BLOCK.
    """
    result = check_resource(resource_url)
    summary = format_summary(result)
    verdict = result.get("verdict")

    if verdict == "BLOCK":
        logger.error(f"[vet402] BLOCK — payment must not proceed. {summary}")
        return False, result

    if verdict == "WARN":
        logger.warning(f"[vet402] WARN — review evidence before paying. {summary}")
    elif result.get("fail_open"):
        logger.info(
            f"[vet402] Check unavailable — fail-open (payment may proceed). {summary}"
        )
    else:
        logger.info(f"[vet402] {summary}")

    return True, result


def demo_commit_after_check(
    *,
    seller_address: str,
    resource_url: str,
    logger,
    transaction_id: str = "demo-transaction-id",
) -> Tuple[bool, Dict[str, Any], CommitPayment | None]:
    """
    Demo only — mirrors hardcoded buyer commits in innovation-lab payment samples.
    Real integrations must still verify Stripe/Skyfire/on-chain payment first.
    """
    may_commit, check = evaluate_before_commit(resource_url, logger)
    if not may_commit:
        return False, check, None

    msg = CommitPayment(
        transaction_id=transaction_id,
        recipient=seller_address,
        funds=Funds(currency="USDC", amount="0.001", payment_method="skyfire"),
    )
    logger.info(
        f"[demo-buyer] CommitPayment ready for seller {seller_address} "
        f"(demo tx id — verify real settlement in production)"
    )
    return True, check, msg
