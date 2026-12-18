# 0019. Temporary tunnel access for the December 8 pilot

- Status: accepted
- Date: 2026-12-08 · Decided by: Ting-Feng Huang
- Affects: the H6 disconnect check and G3 pilot authorized by decision 0018.

## Context
Byeolah had verified the two-host route in H3. The December 8 allocation ran under Ting-Feng's Insomnia account. Its login session had no identity at the documented tunnel key path or in its SSH agent.

## Decision
Ting-Feng approved a temporary key for this pilot in the December 8 session. Generate the key on Insomnia, verify the VM host key through the operator's existing GCP login, and authorize the public key on the existing tunnel account for this run. Limit the reverse listener to VM loopback port 8001, restrict access to forwarding and expire the authorization by the end of the allocation. Revoke it during teardown.

## Options considered
- Reuse an existing credential for this operator. The checks found no usable credential in the documented location or agent.
- Use a dedicated temporary key. This allows the operator to use their own allocation and revoke only this pilot's access.

## Accepted cost
Setup and teardown use part of the time and US$2 budget approved in decision 0018.

## Revisit if
A later allocation needs a new operator or a different access period.
