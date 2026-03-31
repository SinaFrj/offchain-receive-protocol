#02 Feb 2026
#Bit-Polito winter season
 
# This file is part of the OffChain Protocol implementation.
#Copyright (c) 2025-2026 Politecnico di Torino


import secrets
import time
from typing import Optional, Dict, List, Set
from dataclasses import dataclass, field
from enum import Enum
import logging

from crypto_utils import (
    HTLC, PaymentSecret, TimeLock, MultiSigCommitment,
    create_commitment_hash, sign_message, verify_signature
)


logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class AgentState(Enum):
    """Agent states in the protocol"""
    IDLE = "idle"
    HOLDING_COMMITMENT = "holding_commitment"
    CONSENSUS_PENDING = "consensus_pending"
    READY_TO_RELEASE = "ready_to_release"
    RELEASED = "released"
    REFUNDED = "refunded"
    FAILED = "failed"


@dataclass
class PaymentCommitment:
    """Represents a payment commitment held by an agent"""
    payment_id: str
    htlc: HTLC
    state: AgentState
    created_at: float
    consensus_signatures: Dict[str, bytes] = field(default_factory=dict)
    preimage: Optional[bytes] = None
    
    def is_expired(self) -> bool:
        """Check if the commitment has expired"""
        return self.htlc.can_refund()
    
    def time_remaining(self) -> float:
        """Get time remaining until expiration"""
        return self.htlc.time_lock.time_remaining()


class OffChainAgent:
    """
    Independent agent in the OffChain network
    Holds payment commitments and participates in consensus
    """
    
    def __init__(self, agent_id: str, network_size: int, byzantine_threshold: int = None):
        self.agent_id = agent_id
        self.network_size = network_size
        
        # Byzantine fault tolerance: need 2f+1 honest nodes where f is max faulty nodes
        # For consensus, we need ⌈(n+f+1)/2⌉ = ⌈(2f+1+f+1)/2⌉ = ⌈(3f+2)/2⌉ signatures
        if byzantine_threshold is None:
            # Default: tolerate up to ⌊(n-1)/3⌋ Byzantine nodes
            self.max_byzantine = (network_size - 1) // 3
            self.required_signatures = network_size - self.max_byzantine
        else:
            self.max_byzantine = byzantine_threshold
            self.required_signatures = network_size - byzantine_threshold
        
        # State management
        self.commitments: Dict[str, PaymentCommitment] = {}
        self.private_key = f"privkey_{agent_id}_{secrets.token_hex(16)}"
        self.public_key = f"pubkey_{agent_id}"
        
        # Peer connections (simplified)
        self.peers: Set[str] = set()
        
        logger.info(f"Agent {agent_id} initialized: network_size={network_size}, "
                   f"required_sigs={self.required_signatures}, max_byzantine={self.max_byzantine}")
    
    def connect_peer(self, peer_id: str):
        """Connect to another agent in the network"""
        self.peers.add(peer_id)
        logger.debug(f"Agent {self.agent_id} connected to peer {peer_id}")
    
    def receive_payment_request(self, payment_id: str, htlc: HTLC) -> bool:
        """
        Receive a payment request and hold the commitment
        
        Args:
            payment_id: Unique payment identifier
            htlc: Hash Time-Locked Contract
            
        Returns:
            True if commitment accepted, False otherwise
        """
        if payment_id in self.commitments:
            logger.warning(f"Agent {self.agent_id}: Payment {payment_id} already exists")
            return False
        
        if htlc.time_lock.is_expired():
            logger.warning(f"Agent {self.agent_id}: HTLC already expired for {payment_id}")
            return False
        
        # Create and store commitment
        commitment = PaymentCommitment(
            payment_id=payment_id,
            htlc=htlc,
            state=AgentState.HOLDING_COMMITMENT,
            created_at=time.time()
        )
        
        self.commitments[payment_id] = commitment
        logger.info(f"Agent {self.agent_id}: Accepted payment commitment {payment_id} "
                   f"for {htlc.amount_satoshis} sats")
        
        return True
    
    def propose_consensus(self, payment_id: str) -> Optional[MultiSigCommitment]:
        """
        Propose consensus to release or refund a payment
        
        Returns:
            MultiSigCommitment object or None if payment not found
        """
        if payment_id not in self.commitments:
            return None
        
        commitment = self.commitments[payment_id]
        
        # Create commitment data for consensus
        consensus_data = {
            'payment_id': payment_id,
            'agent_id': self.agent_id,
            'action': 'release' if commitment.preimage else 'refund',
            'timestamp': time.time()
        }
        
        commitment_hash = create_commitment_hash(consensus_data)
        
        # Create multi-sig commitment
        multisig = MultiSigCommitment(
            required_sigs=self.required_signatures,
            total_agents=self.network_size,
            commitment_hash=commitment_hash
        )
        
        # Sign with own key
        signature = sign_message(self.private_key, commitment_hash)
        multisig.add_signature(self.agent_id, signature)
        
        commitment.state = AgentState.CONSENSUS_PENDING
        
        logger.info(f"Agent {self.agent_id}: Proposed consensus for {payment_id}")
        
        return multisig
    
    def sign_consensus(self, payment_id: str, consensus_hash: bytes) -> Optional[bytes]:
        """
        Sign a consensus proposal from another agent
        
        Args:
            payment_id: Payment identifier
            consensus_hash: Hash of the consensus data
            
        Returns:
            Signature or None if cannot sign
        """
        if payment_id not in self.commitments:
            logger.warning(f"Agent {self.agent_id}: Cannot sign unknown payment {payment_id}")
            return None
        
        commitment = self.commitments[payment_id]
        
        # Verify we should participate in this consensus
        if commitment.state in [AgentState.RELEASED, AgentState.REFUNDED, AgentState.FAILED]:
            logger.warning(f"Agent {self.agent_id}: Payment {payment_id} already finalized")
            return None
        
        # Sign the consensus hash
        signature = sign_message(self.private_key, consensus_hash)
        
        logger.info(f"Agent {self.agent_id}: Signed consensus for {payment_id}")
        
        return signature
    
    def receive_consensus_signature(self, payment_id: str, agent_id: str, 
                                   signature: bytes, multisig: MultiSigCommitment) -> bool:
        """
        Receive a consensus signature from another agent
        
        Returns:
            True if threshold reached, False otherwise
        """
        if payment_id not in self.commitments:
            return False
        
        commitment = self.commitments[payment_id]
        
        # Add signature to commitment tracking
        commitment.consensus_signatures[agent_id] = signature
        
        # Add to multisig
        multisig.add_signature(agent_id, signature)
        
        # Check if threshold is met
        if multisig.threshold_met():
            commitment.state = AgentState.READY_TO_RELEASE
            logger.info(f"Agent {self.agent_id}: Consensus threshold reached for {payment_id} "
                       f"({multisig.get_signature_count()}/{multisig.required_sigs})")
            return True
        
        logger.debug(f"Agent {self.agent_id}: Received signature for {payment_id} "
                    f"({multisig.get_signature_count()}/{multisig.required_sigs})")
        
        return False
    
    def reveal_preimage(self, payment_id: str, preimage: bytes) -> bool:
        """
        Recipient reveals the payment preimage to claim funds
        
        Args:
            payment_id: Payment identifier
            preimage: Payment secret preimage
            
        Returns:
            True if preimage is valid
        """
        if payment_id not in self.commitments:
            return False
        
        commitment = self.commitments[payment_id]
        
        # Verify preimage matches HTLC
        if not commitment.htlc.can_claim(preimage):
            logger.warning(f"Agent {self.agent_id}: Invalid preimage for {payment_id}")
            return False
        
        # Store preimage
        commitment.preimage = preimage
        
        logger.info(f"Agent {self.agent_id}: Valid preimage received for {payment_id}")
        
        return True
    
    def release_payment(self, payment_id: str) -> bool:
        """
        Release payment to recipient (after consensus)
        
        Returns:
            True if payment released successfully
        """
        if payment_id not in self.commitments:
            return False
        
        commitment = self.commitments[payment_id]
        
        # Verify we have consensus
        if commitment.state != AgentState.READY_TO_RELEASE:
            logger.warning(f"Agent {self.agent_id}: Cannot release {payment_id} - no consensus")
            return False
        
        # Verify we have valid preimage
        if not commitment.preimage:
            logger.warning(f"Agent {self.agent_id}: Cannot release {payment_id} - no preimage")
            return False
        
        # Release the payment (in real implementation, this would interact with Lightning)
        commitment.state = AgentState.RELEASED
        
        logger.info(f"Agent {self.agent_id}: Released payment {payment_id} "
                   f"for {commitment.htlc.amount_satoshis} sats")
        
        return True
    
    def refund_payment(self, payment_id: str) -> bool:
        """
        Refund payment to sender (after timeout)
        
        Returns:
            True if payment refunded successfully
        """
        if payment_id not in self.commitments:
            return False
        
        commitment = self.commitments[payment_id]
        
        # Verify time-lock has expired
        if not commitment.htlc.can_refund():
            logger.warning(f"Agent {self.agent_id}: Cannot refund {payment_id} - not expired")
            return False
        
        # Verify we have consensus (for refund)
        if commitment.state != AgentState.READY_TO_RELEASE:
            logger.warning(f"Agent {self.agent_id}: Cannot refund {payment_id} - no consensus")
            return False
        
        # Refund the payment
        commitment.state = AgentState.REFUNDED
        
        logger.info(f"Agent {self.agent_id}: Refunded payment {payment_id} "
                   f"for {commitment.htlc.amount_satoshis} sats")
        
        return True
    
    def check_expired_commitments(self) -> List[str]:
        """
        Check for expired commitments that need refunding
        
        Returns:
            List of expired payment IDs
        """
        expired = []
        for payment_id, commitment in self.commitments.items():
            if (commitment.state == AgentState.HOLDING_COMMITMENT and 
                commitment.is_expired()):
                expired.append(payment_id)
                logger.warning(f"Agent {self.agent_id}: Payment {payment_id} expired")
        
        return expired
    
    def get_commitment_status(self, payment_id: str) -> Optional[Dict]:
        """Get detailed status of a payment commitment"""
        if payment_id not in self.commitments:
            return None
        
        commitment = self.commitments[payment_id]
        
        return {
            'payment_id': payment_id,
            'state': commitment.state.value,
            'amount_sats': commitment.htlc.amount_satoshis,
            'time_remaining': commitment.time_remaining(),
            'is_expired': commitment.is_expired(),
            'has_preimage': commitment.preimage is not None,
            'consensus_signatures': len(commitment.consensus_signatures),
            'required_signatures': self.required_signatures
        }
    
    def __str__(self) -> str:
        return (f"OffChainAgent(id={self.agent_id}, "
                f"commitments={len(self.commitments)}, "
                f"peers={len(self.peers)})")
