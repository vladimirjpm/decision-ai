# Architecture — DecisionAI

## Style

> _e.g. Modular monolith / microservices / serverless / event-driven_

## System Context (C4 Level 1)

```
┌─────────────────────────────────────────────────────┐
│                    DecisionAI                       │
│                                                     │
│  ┌──────────┐    ┌──────────┐    ┌──────────────┐  │
│  │  Client  │───▶│   API    │───▶│  AI Engine   │  │
│  │  (Web /  │    │ (FastAPI │    │  (Claude /   │  │
│  │  Mobile) │    │  / etc.) │    │   LangChain) │  │
│  └──────────┘    └──────────┘    └──────────────┘  │
│                       │                             │
│                  ┌────▼─────┐                       │
│                  │   DB /   │                       │
│                  │  Store   │                       │
│                  └──────────┘                       │
└─────────────────────────────────────────────────────┘
```

_Replace the diagram above with the real topology._

## Components

| Component | Responsibility | Tech | Owner |
|-----------|---------------|------|-------|
| Client | — | — | — |
| API Gateway | — | — | — |
| AI Engine | — | — | — |
| Data Store | — | — | — |

## Data Flow

1. User submits a decision request.
2. API validates and normalises input.
3. AI Engine retrieves context, runs reasoning chain.
4. Result is persisted and returned to client.

## Key Design Decisions

> Short rationale for the most consequential choices. Full discussion goes in ADRs.md.

- **LLM provider**: — (see ADR-001)
- **Storage**: — (see ADR-002)
- **Auth**: —

## Deployment

| Environment | Host | CI/CD | Notes |
|-------------|------|-------|-------|
| dev | — | — | — |
| staging | — | — | — |
| prod | — | — | — |

## Performance & Scaling Targets

| Concern | Target |
|---------|--------|
| p50 latency | — |
| p99 latency | — |
| Concurrent users | — |
| Data retention | — |

## Security Considerations

- Auth: —
- Data at rest: —
- Data in transit: —
- PII handling: —

## Known Trade-offs & Risks

| Risk | Likelihood | Impact | Mitigation |
|------|-----------|--------|------------|
| — | — | — | — |
