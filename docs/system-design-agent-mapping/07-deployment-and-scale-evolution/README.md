# Decision 7 — Keep Logical Boundaries While Starting Small

## The intuition

Architecture and deployment topology are related but not identical. Studio, Super
Agent, workers and PostgreSQL can have clear ownership boundaries while initially
sharing one machine.

```mermaid
flowchart TB
    L["Lightsail + Docker Compose"] --> M["Separate managed database"]
    M --> C["Independent container services"]
    C --> K["Kubernetes when justified"]
```

## Current deployment principle

Package services independently, keep configuration external, use stable interfaces
and avoid provider product names in domain models. A low-cost Lightsail or
DigitalOcean deployment can then host the portfolio without changing evidence,
authorization or lifecycle semantics.

## Evolution triggers

| Signal | Likely next move |
|---|---|
| database competes with workers | move PostgreSQL to a managed service |
| evaluation queue delays user traffic | scale workers independently |
| deployments require zero downtime | add replicas and a load balancer |
| one-host failure is unacceptable | distribute across failure domains |
| team/service count creates orchestration pain | consider Kubernetes |
| process-local coordination is insufficient | introduce a shared coordination adapter |

## Failure avoided

Starting directly with Kubernetes can spend money and attention without proving a
need. Starting with one unstructured application creates the opposite problem: no
component can later move independently. The middle path is a modular monolith or
co-located services with explicit boundaries.

## Cloud mapping

| Need | Low-cost start | DigitalOcean | AWS |
|---|---|---|---|
| compute | Docker Compose | Droplet / App Platform | Lightsail / ECS |
| relational state | local PostgreSQL | Managed PostgreSQL | Lightsail DB / RDS |
| artifacts | local adapter | Spaces | Lightsail object storage / S3 |
| orchestration later | Compose | DOKS | EKS |

## Interview framing

Present the initial design, the measured trigger and the next design. Interviewers
care more about a credible evolution path than an architecture containing every
distributed-systems component on day one.
