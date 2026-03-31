# OffChain Receive Protocol

**A Multi-Agent Protocol for Asynchronous Lightning Network Payments**

![Python](https://img.shields.io/badge/Python-3.8+-blue)
![License](https://img.shields.io/badge/License-MIT-green)
![Tests](https://img.shields.io/badge/Tests-6%20passed-brightgreen)

> Developed as part of the **Bit-Polito** team at Politecnico di Torino.

---

## Overview

The OffChain Receive Protocol enables Lightning Network payments to recipients who are temporarily offline. Instead of requiring both parties to be online simultaneously, the protocol uses a distributed network of independent agents to hold payment commitments using Hash Time-Locked Contracts (HTLCs) and Byzantine-style consensus.

**Key problem solved:** In the standard Lightning Network, the recipient must be online to receive a payment. This protocol removes that constraint.

---

## Architecture

### Core Components

| Component | Role |
|-----------|------|
| `OffChainAgent` | Independent node that holds payment commitments and participates in consensus |
| `OffChainProtocol` | Coordinator managing the agent network and payment lifecycle |
| `HTLC` | Hash Time-Locked Contract — cryptographic mechanism ensuring atomic payments |
| `MultiSigCommitment` | Byzantine fault-tolerant multi-signature consensus |

### Payment Flow

```
  Alice (Sender)                    Agent Network                    Bob (Offline)
       │                                 │                                │
       │  1. initiate_payment()          │                                │
       │────────────────────────────────>│                                │
       │                                 │                                │
       │  2. Distribute HTLC to         │                                │
       │     all agents                  │                                │
       │                                 │  ┌─────────────────────────┐   │
       │                                 │  │ Agent 0: HOLDING        │   │
       │                                 │  │ Agent 1: HOLDING        │   │
       │                                 │  │ Agent 2: HOLDING        │   │
       │                                 │  │ Agent 3: HOLDING        │   │
       │                                 │  │ Agent 4: HOLDING        │   │
       │                                 │  └─────────────────────────┘   │
       │                                 │                                │
       │                                 │    ← Time passes, Bob is      │
       │                                 │      offline →                 │
       │                                 │                                │
       │                                 │  3. Bob comes online           │
       │                                 │<───────────────────────────────│
       │                                 │                                │
       │                                 │  4. reveal_preimage()          │
       │                                 │<───────────────────────────────│
       │                                 │                                │
       │                                 │  5. Consensus round            │
       │                                 │  ┌─────────────────────────┐   │
       │                                 │  │ propose_consensus()     │   │
       │                                 │  │ sign_consensus() × n    │   │
       │                                 │  │ threshold met ✓         │   │
       │                                 │  └─────────────────────────┘   │
       │                                 │                                │
       │                                 │  6. release_payment()          │
       │                                 │────────────────────────────────>│
       │                                 │                                │
       │                                 │         Payment Complete ✓     │
```

### Timeout & Refund Flow

```
  Alice (Sender)                    Agent Network                    Bob (Never Online)
       │                                 │                                │
       │  1. initiate_payment()          │                                │
       │────────────────────────────────>│                                │
       │                                 │                                │
       │                                 │  ┌─────────────────────────┐   │
       │                                 │  │ Agents: HOLDING         │   │
       │                                 │  │ Time-lock counting...   │   │
       │                                 │  └─────────────────────────┘   │
       │                                 │                                │
       │                                 │    ← timeout_seconds pass →   │
       │                                 │    ← Bob never appears →      │
       │                                 │                                │
       │                                 │  2. Time-lock expires          │
       │                                 │  ┌─────────────────────────┐   │
       │                                 │  │ process_expired()       │   │
       │                                 │  │ Refund consensus round  │   │
       │                                 │  │ threshold met ✓         │   │
       │                                 │  └─────────────────────────┘   │
       │                                 │                                │
       │  3. refund_payment()            │                                │
       │<────────────────────────────────│                                │
       │                                 │                                │
       │       Funds Returned ✓          │                                │
```

---

## Key Features

### 1. Asynchronous Payments
- Recipients can be offline when payment is sent
- Payments held securely by the agent network
- No requirement for recipient to be online during sending

### 2. Byzantine Fault Tolerance
- Tolerates up to ⌊(n-1)/3⌋ Byzantine (faulty/malicious) agents
- Requires n-f signatures for consensus (where f = max faulty nodes)

| Agents | Byzantine Tolerance | Required Signatures |
|--------|-------------------|-------------------|
| 5 | 1 | 4 |
| 7 | 2 | 5 |
| 10 | 3 | 7 |

### 3. Cryptographic Security
- **HTLC**: Hash Time-Locked Contracts ensure atomic payments
- **Time-locks**: Automatic refunds if recipient doesn't claim
- **Multi-sig consensus**: No single agent can act maliciously

### 4. Automatic Refunds
- If time-lock expires, funds automatically refund to sender
- Consensus-based refund mechanism ensures no funds are stuck

---

## Payment States

```
  ┌──────┐     receive_payment     ┌───────────────────┐
  │ IDLE │ ──────────────────────> │ HOLDING_COMMITMENT │
  └──────┘                         └─────────┬─────────┘
                                             │
                              propose_consensus()
                                             │
                                             ▼
                                   ┌───────────────────┐
                                   │ CONSENSUS_PENDING  │
                                   └─────────┬─────────┘
                                             │
                               threshold_met()
                                             │
                                             ▼
                                   ┌───────────────────┐
                            ┌──────│  READY_TO_RELEASE  │──────┐
                            │      └───────────────────┘       │
                     has preimage                         time-lock expired
                            │                                  │
                            ▼                                  ▼
                      ┌──────────┐                       ┌──────────┐
                      │ RELEASED │                       │ REFUNDED │
                      └──────────┘                       └──────────┘
```

---

## Installation & Usage

### Requirements

```
Python 3.8+
No external dependencies (uses standard library only)
```

### Running Tests

```bash
# Run comprehensive demonstration + unit tests
python test_protocol.py

# Run specific test
python -m unittest test_protocol.TestOffChainProtocol.test_successful_payment
```

### Example Usage

```python
from protocol import OffChainProtocol

# Initialize protocol with 5 agents
protocol = OffChainProtocol(num_agents=5)

# Initiate asynchronous payment
payment_id = protocol.initiate_payment(
    sender_id="alice",
    recipient_id="bob",
    amount_satoshis=100000,  # 0.001 BTC
    timeout_seconds=3600     # 1 hour timeout
)

# ... Bob is offline ...

# Bob comes online and claims payment
success = protocol.recipient_claims_payment(payment_id, "bob")

# Check payment status
status = protocol.get_payment_status(payment_id)
print(status)

# Get protocol metrics
metrics = protocol.get_metrics()
print(metrics)
```

---

## Project Structure

```
offchain-receive-protocol/
├── README.md
├── LICENSE
├── .gitignore
├── crypto_utils.py      # HTLC, TimeLock, MultiSig, cryptographic primitives
├── agent.py             # OffChainAgent — independent node logic
├── protocol.py          # OffChainProtocol — coordinator and payment lifecycle
└── test_protocol.py     # Unit tests + interactive demonstration
```

---

## Security Considerations

### Threat Model

The protocol is designed to resist:

| Threat | Mitigation |
|--------|-----------|
| **Double-spending** | HTLC preimage verification |
| **Censorship** | No single agent can block payments (consensus required) |
| **Theft** | Cannot claim funds without valid preimage |
| **Griefing** | Time-locks ensure automatic refunds |
| **Replay attacks** | Unique payment IDs per transaction |
| **Byzantine agents** | Tolerates up to ⌊(n-1)/3⌋ faulty nodes |

---

## Future Enhancements

- Lightning Network integration with actual LN nodes
- Watchtower agents for dedicated monitoring
- Dynamic timeouts adaptive to payment amount
- Agent reputation system tracking reliability over time
- Multi-path routing across agent subsets
- Liquidity management for agent capital allocation

---

## Research & References

This implementation is inspired by:

- Lightning Network Protocol (BOLT specifications)
- Byzantine Fault Tolerance (PBFT, Tendermint)
- Hash Time-Locked Contracts (HTLC design)
- Asynchronous Payment Protocols

---

## License

MIT License — Copyright (c) 2025-2026 Politecnico di Torino

## Author

**Sina Farajnia** — Bit-Polito Team
[LinkedIn](https://linkedin.com/in/sina-farajnia) · [GitHub](https://github.com/SinaFrj)
