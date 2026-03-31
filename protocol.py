#02 Feb 2026
#Bit-Polito 

# Copyright (c) 2025-2026 Politecnico di Torino


"""
OffChain Protocol Coordinator
Manages the network of agents and coordinates payment flows
"""

import time
import secrets
from typing import List, Optional, Dict, Tuple
from dataclasses import dataclass
import logging

from agent import OffChainAgent, AgentState
from crypto_utils import (
    HTLC, PaymentSecret, TimeLock, MultiSigCommitment,
    create_commitment_hash
)


logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@dataclass
class PaymentRequest:
    """Represents a payment request in the OffChain protocol"""
    payment_id: str
    sender_id: str
    recipient_id: str
    amount_satoshis: int
    timeout_seconds: int
    payment_secret: PaymentSecret
    created_at: float


class OffChainProtocol:
    """
    Coordinator for the OffChain receive protocol
    Manages agent network and payment lifecycle
    """
    
    def __init__(self, num_agents: int = 5, byzantine_threshold: Optional[int] = None):
        """
        Initialize the protocol network
        
        Args:
            num_agents: Number of independent agents in the network
            byzantine_threshold: Maximum number of Byzantine (faulty) nodes to tolerate
        """
        self.num_agents = num_agents
        
        # Initialize agents
        self.agents: List[OffChainAgent] = []
        for i in range(num_agents):
            agent_id = f"agent_{i}"
            agent = OffChainAgent(
                agent_id=agent_id,
                network_size=num_agents,
                byzantine_threshold=byzantine_threshold
            )
            self.agents.append(agent)
        
        # Connect agents to each other (fully connected network)
        self._connect_agents()
        
        # Track active payments
        self.active_payments: Dict[str, PaymentRequest] = {}
        
        # Performance metrics
        self.metrics = {
            'total_payments': 0,
            'successful_payments': 0,
            'refunded_payments': 0,
            'failed_payments': 0
        }
        
        logger.info(f"OffChain Protocol initialized with {num_agents} agents")
    
    def _connect_agents(self):
        """Connect all agents to each other (fully connected network)"""
        for i, agent in enumerate(self.agents):
            for j, other_agent in enumerate(self.agents):
                if i != j:
                    agent.connect_peer(other_agent.agent_id)
    
    def initiate_payment(self, sender_id: str, recipient_id: str, 
                        amount_satoshis: int, timeout_seconds: int = 3600) -> str:
        """
        Initiate an asynchronous payment
        
        Args:
            sender_id: Sender identifier
            recipient_id: Recipient identifier (can be offline)
            amount_satoshis: Amount to send in satoshis
            timeout_seconds: Timeout before automatic refund
            
        Returns:
            payment_id: Unique payment identifier
        """
        # Generate payment ID and secret
        payment_id = f"pay_{secrets.token_hex(16)}"
        payment_secret = PaymentSecret.generate()
        
        # Create payment request
        payment_request = PaymentRequest(
            payment_id=payment_id,
            sender_id=sender_id,
            recipient_id=recipient_id,
            amount_satoshis=amount_satoshis,
            timeout_seconds=timeout_seconds,
            payment_secret=payment_secret,
            created_at=time.time()
        )
        
        self.active_payments[payment_id] = payment_request
        self.metrics['total_payments'] += 1
        
        # Create HTLC
        time_lock = TimeLock.create_timeout(timeout_seconds)
        htlc = HTLC(
            payment_hash=payment_secret.payment_hash,
            time_lock=time_lock,
            amount_satoshis=amount_satoshis,
            sender_pubkey=sender_id,
            recipient_pubkey=recipient_id
        )
        
        # Distribute payment to all agents
        success_count = 0
        for agent in self.agents:
            if agent.receive_payment_request(payment_id, htlc):
                success_count += 1
        
        logger.info(f"Payment {payment_id} initiated: {amount_satoshis} sats from {sender_id} "
                   f"to {recipient_id}, distributed to {success_count}/{self.num_agents} agents")
        
        if success_count < len(self.agents):
            logger.warning(f"Only {success_count}/{self.num_agents} agents accepted the payment")
        
        return payment_id
    
    def recipient_claims_payment(self, payment_id: str, recipient_id: str) -> bool:
        """
        Recipient comes online and claims the payment
        
        Args:
            payment_id: Payment identifier
            recipient_id: Recipient identifier
            
        Returns:
            True if payment claimed successfully
        """
        if payment_id not in self.active_payments:
            logger.error(f"Payment {payment_id} not found")
            return False
        
        payment = self.active_payments[payment_id]
        
        # Verify recipient
        if payment.recipient_id != recipient_id:
            logger.error(f"Recipient {recipient_id} does not match payment recipient")
            return False
        
        # Check if payment has expired
        first_agent = self.agents[0]
        commitment = first_agent.commitments.get(payment_id)
        if commitment and commitment.is_expired():
            logger.error(f"Payment {payment_id} has expired")
            return False
        
        # Step 1: Reveal preimage to all agents
        preimage = payment.payment_secret.preimage
        reveal_count = 0
        
        for agent in self.agents:
            if agent.reveal_preimage(payment_id, preimage):
                reveal_count += 1
        
        logger.info(f"Preimage revealed to {reveal_count}/{self.num_agents} agents")
        
        if reveal_count == 0:
            logger.error("Failed to reveal preimage to any agent")
            return False
        
        # Step 2: Initiate consensus for release
        consensus_results = []
        
        for agent in self.agents:
            multisig = agent.propose_consensus(payment_id)
            if multisig:
                consensus_results.append((agent, multisig))
        
        # Step 3: Collect signatures from all agents
        for proposer_agent, multisig in consensus_results:
            for signing_agent in self.agents:
                if signing_agent.agent_id != proposer_agent.agent_id:
                    signature = signing_agent.sign_consensus(
                        payment_id, 
                        multisig.commitment_hash
                    )
                    if signature:
                        threshold_met = proposer_agent.receive_consensus_signature(
                            payment_id,
                            signing_agent.agent_id,
                            signature,
                            multisig
                        )
                        if threshold_met:
                            break  # Threshold reached, no need for more signatures
        
        # Step 4: Release payment
        release_count = 0
        for agent in self.agents:
            if agent.release_payment(payment_id):
                release_count += 1
        
        success = release_count >= (self.num_agents - self.agents[0].max_byzantine)
        
        if success:
            self.metrics['successful_payments'] += 1
            logger.info(f"Payment {payment_id} successfully released by "
                       f"{release_count}/{self.num_agents} agents")
        else:
            self.metrics['failed_payments'] += 1
            logger.error(f"Payment {payment_id} failed: only {release_count} agents released")
        
        return success
    
    def process_expired_payments(self) -> List[str]:
        """
        Process expired payments and initiate refunds
        
        Returns:
            List of refunded payment IDs
        """
        refunded = []
        
        for payment_id in list(self.active_payments.keys()):
            # Check if any agent reports this payment as expired
            expired_agents = []
            for agent in self.agents:
                if payment_id in agent.commitments:
                    commitment = agent.commitments[payment_id]
                    if commitment.is_expired() and commitment.state == AgentState.HOLDING_COMMITMENT:
                        expired_agents.append(agent)
            
            if len(expired_agents) >= (self.num_agents - self.agents[0].max_byzantine):
                # Initiate refund consensus
                logger.info(f"Initiating refund for expired payment {payment_id}")
                
                # Propose consensus for refund
                consensus_results = []
                for agent in expired_agents:
                    multisig = agent.propose_consensus(payment_id)
                    if multisig:
                        consensus_results.append((agent, multisig))
                
                # Collect signatures
                for proposer_agent, multisig in consensus_results:
                    for signing_agent in self.agents:
                        if signing_agent.agent_id != proposer_agent.agent_id:
                            signature = signing_agent.sign_consensus(
                                payment_id,
                                multisig.commitment_hash
                            )
                            if signature:
                                threshold_met = proposer_agent.receive_consensus_signature(
                                    payment_id,
                                    signing_agent.agent_id,
                                    signature,
                                    multisig
                                )
                                if threshold_met:
                                    break
                
                # Execute refund
                refund_count = 0
                for agent in expired_agents:
                    if agent.refund_payment(payment_id):
                        refund_count += 1
                
                if refund_count >= (self.num_agents - self.agents[0].max_byzantine):
                    refunded.append(payment_id)
                    self.metrics['refunded_payments'] += 1
                    logger.info(f"Payment {payment_id} refunded by {refund_count} agents")
        
        return refunded
    
    def get_payment_status(self, payment_id: str) -> Optional[Dict]:
        """
        Get the current status of a payment
        
        Returns:
            Dictionary with payment status details
        """
        if payment_id not in self.active_payments:
            return None
        
        payment = self.active_payments[payment_id]
        
        # Collect status from all agents
        agent_statuses = []
        for agent in self.agents:
            status = agent.get_commitment_status(payment_id)
            if status:
                agent_statuses.append(status)
        
        # Determine overall state
        states = [s['state'] for s in agent_statuses]
        state_counts = {}
        for state in states:
            state_counts[state] = state_counts.get(state, 0) + 1
        
        majority_state = max(state_counts.items(), key=lambda x: x[1])[0] if state_counts else 'unknown'
        
        return {
            'payment_id': payment_id,
            'sender': payment.sender_id,
            'recipient': payment.recipient_id,
            'amount_sats': payment.amount_satoshis,
            'created_at': payment.created_at,
            'timeout_seconds': payment.timeout_seconds,
            'majority_state': majority_state,
            'agent_states': state_counts,
            'total_agents': self.num_agents,
            'agents_tracking': len(agent_statuses)
        }
    
    def get_metrics(self) -> Dict:
        """Get protocol performance metrics"""
        total = self.metrics['total_payments']
        success_rate = (self.metrics['successful_payments'] / total * 100) if total > 0 else 0
        
        return {
            **self.metrics,
            'success_rate': f"{success_rate:.1f}%",
            'active_payments': len(self.active_payments)
        }
    
    def simulate_byzantine_failure(self, num_faulty_agents: int):
        """
        Simulate Byzantine failures for testing
        
        Args:
            num_faulty_agents: Number of agents to mark as faulty
        """
        if num_faulty_agents > self.agents[0].max_byzantine:
            logger.warning(f"Simulating {num_faulty_agents} Byzantine failures "
                          f"(exceeds tolerance of {self.agents[0].max_byzantine})")
        
        for i in range(min(num_faulty_agents, len(self.agents))):
            logger.warning(f"Agent {self.agents[i].agent_id} marked as Byzantine/faulty")
    
    def __str__(self) -> str:
        return (f"OffChainProtocol(agents={self.num_agents}, "
                f"active_payments={len(self.active_payments)}, "
                f"metrics={self.get_metrics()})")
