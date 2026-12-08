# 0021. Temporary tunnel for the single 30B Django run

- Status: accepted
- Date: 2026-12-08 · Decided by: Ting-Feng Huang
- Affects: the single task authorized in decision 0020.

## Context
The old pilot authorization expired and its private key was removed. The operator's Insomnia session had no usable identity for the documented tunnel.

## Decision
Ting-Feng approved a fresh time-limited forwarding key for the Django run. Keep the private key on Insomnia, restrict the remote listener to VM loopback, verify the VM host key and revoke the authorization at teardown.

## Options considered
- Wait for a replacement connection arrangement.
- Establish a dedicated key using the tested two-host route.

## Accepted cost
Connection setup uses part of this single run's VM uptime. The full-grid spending decision remains separate.

## Revisit if
A different operator, allocation or experiment needs access.
