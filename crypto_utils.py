#30 Jan 2026
#Bit-polito 

#Copyright (c) 2025-2026 Politecnico di Torino


"""
Cryptographic utilities for OffChain Protocol
Implements HTLC (Hash Time-Locked Contract) logic and cryptographic commitments
"""

import hashlib
import secrets
import time
from typing import Optional, Tuple
from dataclasses import dataclass
from datetime import datetime, timedelta


@dataclass
class PaymentSecret:
    """Represents a payment preimage and its hash"""
    preimage: bytes
    payment_hash: bytes
    
    @classmethod
    def generate(cls) -> 'PaymentSecret':
        """Generate a new random payment secret"""
        preimage = secrets.token_bytes(32)
        payment_hash = hashlib.sha256(preimage).digest()
        return cls(preimage=preimage, payment_hash=payment_hash)
    
    def verify(self, claimed_preimage: bytes) -> bool:
        """Verify that a claimed preimage matches this payment hash"""
        return hashlib.sha256(claimed_preimage).digest() == self.payment_hash


@dataclass
class TimeLock:
    """Represents a time-lock commitment"""
    expiry_timestamp: float
    absolute_time: bool = True  # True for absolute time, False for block height
    
    @classmethod
    def create_timeout(cls, timeout_seconds: int) -> 'TimeLock':
        """Create a time-lock that expires after the specified timeout"""
        expiry = time.time() + timeout_seconds
        return cls(expiry_timestamp=expiry, absolute_time=True)
    
    def is_expired(self) -> bool:
        """Check if the time-lock has expired"""
        if self.absolute_time:
            return time.time() >= self.expiry_timestamp
        return False
    
    def time_remaining(self) -> float:
        """Get remaining time in seconds"""
        if self.absolute_time:
            remaining = self.expiry_timestamp - time.time()
            return max(0, remaining)
        return float('inf')
    
    def __str__(self) -> str:
        if self.absolute_time:
            expiry_dt = datetime.fromtimestamp(self.expiry_timestamp)
            return f"TimeLock(expires={expiry_dt.isoformat()}, remaining={self.time_remaining():.1f}s)"
        return f"TimeLock(block_height={int(self.expiry_timestamp)})"


@dataclass
class HTLC:
    """
    Hash Time-Locked Contract
    Combines payment hash and time-lock for conditional payments
    """
    payment_hash: bytes
    time_lock: TimeLock
    amount_satoshis: int
    sender_pubkey: str
    recipient_pubkey: str
    
    def can_claim(self, preimage: bytes) -> bool:
        """Check if HTLC can be claimed with the given preimage"""
        if self.time_lock.is_expired():
            return False
        
        computed_hash = hashlib.sha256(preimage).digest()
        return computed_hash == self.payment_hash
    
    def can_refund(self) -> bool:
        """Check if HTLC can be refunded (time-lock expired)"""
        return self.time_lock.is_expired()
    
    def __str__(self) -> str:
        return (f"HTLC(amount={self.amount_satoshis} sats, "
                f"hash={self.payment_hash.hex()[:16]}..., "
                f"{self.time_lock})")


class MultiSigCommitment:
    """
    Represents a multi-signature commitment requiring m-of-n signatures
    Used for Byzantine fault-tolerant consensus among agents
    """
    
    def __init__(self, required_sigs: int, total_agents: int, commitment_hash: bytes):
        self.required_sigs = required_sigs
        self.total_agents = total_agents
        self.commitment_hash = commitment_hash
        self.signatures: dict[str, bytes] = {}
    
    def add_signature(self, agent_id: str, signature: bytes) -> bool:
        """Add a signature from an agent"""
        if agent_id in self.signatures:
            return False
        
        # In real implementation, verify signature cryptographically
        # For now, simplified validation
        self.signatures[agent_id] = signature
        return True
    
    def is_valid(self) -> bool:
        """Check if we have enough valid signatures"""
        return len(self.signatures) >= self.required_sigs
    
    def threshold_met(self) -> bool:
        """Check if signature threshold is met"""
        return self.is_valid()
    
    def get_signature_count(self) -> int:
        """Get current number of signatures"""
        return len(self.signatures)
    
    def __str__(self) -> str:
        return (f"MultiSigCommitment({self.get_signature_count()}/{self.required_sigs} "
                f"of {self.total_agents} required)")


def create_commitment_hash(data: dict) -> bytes:
    """Create a commitment hash from arbitrary data"""
    import json
    data_str = json.dumps(data, sort_keys=True)
    return hashlib.sha256(data_str.encode()).digest()


def verify_signature(pubkey: str, message: bytes, signature: bytes) -> bool:
    """
    Verify a cryptographic signature
    In production, this would use actual ECDSA/Schnorr verification
    """
    # Simplified for demonstration
    expected_sig = hashlib.sha256(pubkey.encode() + message).digest()
    return signature == expected_sig


def sign_message(privkey: str, message: bytes) -> bytes:
    """
    Sign a message
    In production, this would use actual ECDSA/Schnorr signing
    """
    # Simplified for demonstration
    return hashlib.sha256(privkey.encode() + message).digest()
