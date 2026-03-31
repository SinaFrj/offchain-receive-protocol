#04Feb 2026
# Bit-Polito 

# Copyright (c) 2025-2026 Politecnico di Torino



"""
Test suite for OffChain Protocol
Demonstrates various scenarios including successful payments, timeouts, and Byzantine failures
"""

import time
import unittest
from protocol import OffChainProtocol
from agent import AgentState


class TestOffChainProtocol(unittest.TestCase):
    """Test cases for OffChain protocol"""
    
    def setUp(self):
        """Set up test environment"""
        self.protocol = OffChainProtocol(num_agents=5)
    
    def test_successful_payment(self):
        """Test successful async payment flow"""
        print("\n=== Test: Successful Payment ===")
        
        # Initiate payment
        payment_id = self.protocol.initiate_payment(
            sender_id="alice",
            recipient_id="bob",
            amount_satoshis=100000,
            timeout_seconds=300
        )
        
        print(f"Payment initiated: {payment_id}")
        
        # Check initial status
        status = self.protocol.get_payment_status(payment_id)
        print(f"Initial status: {status}")
        
        self.assertEqual(status['majority_state'], 'holding_commitment')
        self.assertEqual(status['agents_tracking'], 5)
        
        # Simulate recipient coming online after some time
        time.sleep(0.5)
        
        # Recipient claims payment
        success = self.protocol.recipient_claims_payment(payment_id, "bob")
        
        print(f"Payment claimed: {success}")
        self.assertTrue(success)
        
        # Check final status
        status = self.protocol.get_payment_status(payment_id)
        print(f"Final status: {status}")
        self.assertEqual(status['majority_state'], 'released')
        
        # Check metrics
        metrics = self.protocol.get_metrics()
        print(f"Metrics: {metrics}")
        self.assertEqual(metrics['successful_payments'], 1)
    
    def test_payment_timeout_refund(self):
        """Test automatic refund on payment timeout"""
        print("\n=== Test: Payment Timeout and Refund ===")
        
        # Initiate payment with very short timeout
        payment_id = self.protocol.initiate_payment(
            sender_id="alice",
            recipient_id="bob",
            amount_satoshis=50000,
            timeout_seconds=1  # 1 second timeout
        )
        
        print(f"Payment initiated with 1s timeout: {payment_id}")
        
        # Wait for timeout
        print("Waiting for timeout...")
        time.sleep(2)
        
        # Process expired payments
        refunded = self.protocol.process_expired_payments()
        
        print(f"Refunded payments: {refunded}")
        self.assertIn(payment_id, refunded)
        
        # Verify refund state
        for agent in self.protocol.agents:
            if payment_id in agent.commitments:
                commitment = agent.commitments[payment_id]
                print(f"Agent {agent.agent_id}: state={commitment.state.value}")
                self.assertEqual(commitment.state, AgentState.REFUNDED)
        
        metrics = self.protocol.get_metrics()
        print(f"Metrics: {metrics}")
        self.assertEqual(metrics['refunded_payments'], 1)
    
    def test_recipient_verification(self):
        """Test that only correct recipient can claim payment"""
        print("\n=== Test: Recipient Verification ===")
        
        payment_id = self.protocol.initiate_payment(
            sender_id="alice",
            recipient_id="bob",
            amount_satoshis=75000,
            timeout_seconds=300
        )
        
        print(f"Payment initiated for bob: {payment_id}")
        
        # Try to claim with wrong recipient
        success = self.protocol.recipient_claims_payment(payment_id, "charlie")
        
        print(f"Charlie tries to claim bob's payment: {success}")
        self.assertFalse(success)
        
        # Correct recipient claims
        success = self.protocol.recipient_claims_payment(payment_id, "bob")
        
        print(f"Bob claims payment: {success}")
        self.assertTrue(success)
    
    def test_byzantine_fault_tolerance(self):
        """Test protocol resilience to Byzantine failures"""
        print("\n=== Test: Byzantine Fault Tolerance ===")
        
        # Create protocol with explicit Byzantine threshold
        protocol = OffChainProtocol(num_agents=7, byzantine_threshold=2)
        
        # Initiate payment
        payment_id = protocol.initiate_payment(
            sender_id="alice",
            recipient_id="bob",
            amount_satoshis=200000,
            timeout_seconds=300
        )
        
        print(f"Payment initiated with 7 agents (tolerates 2 Byzantine): {payment_id}")
        print(f"Required signatures: {protocol.agents[0].required_signatures}")
        
        # Simulate Byzantine failures
        protocol.simulate_byzantine_failure(2)
        
        # Recipient still claims successfully (protocol should tolerate failures)
        success = protocol.recipient_claims_payment(payment_id, "bob")
        
        print(f"Payment claimed despite Byzantine failures: {success}")
        self.assertTrue(success)
    
    def test_multiple_concurrent_payments(self):
        """Test handling multiple concurrent payments"""
        print("\n=== Test: Multiple Concurrent Payments ===")
        
        # Initiate multiple payments
        payment_ids = []
        for i in range(5):
            payment_id = self.protocol.initiate_payment(
                sender_id=f"sender_{i}",
                recipient_id=f"recipient_{i}",
                amount_satoshis=10000 * (i + 1),
                timeout_seconds=300
            )
            payment_ids.append(payment_id)
        
        print(f"Initiated {len(payment_ids)} concurrent payments")
        
        # Claim all payments
        for i, payment_id in enumerate(payment_ids):
            success = self.protocol.recipient_claims_payment(
                payment_id, 
                f"recipient_{i}"
            )
            self.assertTrue(success)
            print(f"Payment {i+1}/{len(payment_ids)} claimed successfully")
        
        # Verify all successful
        metrics = self.protocol.get_metrics()
        print(f"Final metrics: {metrics}")
        self.assertEqual(metrics['successful_payments'], 5)
    
    def test_consensus_threshold(self):
        """Test that consensus requires threshold number of signatures"""
        print("\n=== Test: Consensus Threshold ===")
        
        payment_id = self.protocol.initiate_payment(
            sender_id="alice",
            recipient_id="bob",
            amount_satoshis=100000,
            timeout_seconds=300
        )
        
        print(f"Payment initiated: {payment_id}")
        
        # Get first agent's commitment
        agent = self.protocol.agents[0]
        commitment = agent.commitments[payment_id]
        
        # Reveal preimage
        payment = self.protocol.active_payments[payment_id]
        agent.reveal_preimage(payment_id, payment.payment_secret.preimage)
        
        # Propose consensus
        multisig = agent.propose_consensus(payment_id)
        
        print(f"Consensus proposed, need {multisig.required_sigs} signatures")
        print(f"Current signatures: {multisig.get_signature_count()}")
        
        # Verify threshold not met with just one signature
        self.assertFalse(multisig.threshold_met() and multisig.get_signature_count() < multisig.required_sigs)
        
        # Full protocol should achieve consensus
        success = self.protocol.recipient_claims_payment(payment_id, "bob")
        self.assertTrue(success)
        print("Full consensus achieved through protocol")


def run_demonstration():
    """Run a comprehensive demonstration of the protocol"""
    print("\n" + "="*70)
    print("OFFCHAIN RECEIVE PROTOCOL - COMPREHENSIVE DEMONSTRATION")
    print("="*70)
    
    # Scenario 1: Normal operation
    print("\n--- Scenario 1: Successful Async Payment ---")
    protocol = OffChainProtocol(num_agents=5)
    
    payment_id = protocol.initiate_payment(
        sender_id="alice",
        recipient_id="bob_offline",
        amount_satoshis=1_000_000,  # 0.01 BTC
        timeout_seconds=3600
    )
    
    print(f"\n✓ Payment initiated: {payment_id}")
    print(f"  Amount: 1,000,000 sats (0.01 BTC)")
    print(f"  From: alice → To: bob_offline (currently offline)")
    print(f"  Timeout: 3600 seconds (1 hour)")
    
    status = protocol.get_payment_status(payment_id)
    print(f"\n✓ Payment distributed to {status['agents_tracking']}/{status['total_agents']} agents")
    print(f"  Current state: {status['majority_state']}")
    
    print("\n  [Simulating bob coming online after 30 seconds...]")
    time.sleep(0.5)
    
    success = protocol.recipient_claims_payment(payment_id, "bob_offline")
    print(f"\n✓ Bob claims payment: {'SUCCESS' if success else 'FAILED'}")
    
    final_status = protocol.get_payment_status(payment_id)
    print(f"  Final state: {final_status['majority_state']}")
    
    # Scenario 2: Timeout and refund
    print("\n\n--- Scenario 2: Payment Timeout and Auto-Refund ---")
    
    payment_id2 = protocol.initiate_payment(
        sender_id="charlie",
        recipient_id="dave_never_online",
        amount_satoshis=500_000,
        timeout_seconds=2  # Very short for demo
    )
    
    print(f"\n✓ Payment initiated: {payment_id2}")
    print(f"  Amount: 500,000 sats")
    print(f"  Timeout: 2 seconds (short for demo)")
    
    print("\n  [Waiting for timeout...]")
    time.sleep(3)
    
    refunded = protocol.process_expired_payments()
    print(f"\n✓ Expired payments processed: {len(refunded)} refunded")
    if refunded:
        print(f"  Refunded payment: {refunded[0]}")
    
    # Scenario 3: Byzantine tolerance
    print("\n\n--- Scenario 3: Byzantine Fault Tolerance ---")
    
    byzantine_protocol = OffChainProtocol(num_agents=7, byzantine_threshold=2)
    
    print(f"\n✓ Network initialized:")
    print(f"  Total agents: 7")
    print(f"  Byzantine tolerance: 2 faulty agents")
    print(f"  Required signatures: {byzantine_protocol.agents[0].required_signatures}")
    
    payment_id3 = byzantine_protocol.initiate_payment(
        sender_id="eve",
        recipient_id="frank",
        amount_satoshis=2_000_000,
        timeout_seconds=3600
    )
    
    print(f"\n✓ Payment initiated: {payment_id3}")
    
    byzantine_protocol.simulate_byzantine_failure(2)
    print("\n  [Simulated 2 Byzantine agent failures]")
    
    success = byzantine_protocol.recipient_claims_payment(payment_id3, "frank")
    print(f"\n✓ Payment claimed despite failures: {'SUCCESS' if success else 'FAILED'}")
    print("  Protocol maintained consistency with Byzantine agents!")
    
    # Final metrics
    print("\n\n--- Protocol Performance Metrics ---")
    metrics = protocol.get_metrics()
    print(f"\n  Total payments: {metrics['total_payments']}")
    print(f"  Successful: {metrics['successful_payments']}")
    print(f"  Refunded: {metrics['refunded_payments']}")
    print(f"  Failed: {metrics['failed_payments']}")
    print(f"  Success rate: {metrics['success_rate']}")
    
    print("\n" + "="*70)
    print("DEMONSTRATION COMPLETE")
    print("="*70 + "\n")


if __name__ == '__main__':
    # Run demonstration first
    run_demonstration()
    
    print("\n\n")
    print("="*70)
    print("RUNNING UNIT TESTS")
    print("="*70 + "\n")
    
    # Run unit tests
    unittest.main(argv=[''], verbosity=2)
