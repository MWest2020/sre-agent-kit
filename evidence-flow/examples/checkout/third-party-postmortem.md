# Postmortem: delayed orders on 14 March (example)

## Summary

Orders reached the warehouse up to 38 minutes late between 09:30 and 11:45 UTC. Fictional example.

## Timeline

| Time (UTC) | Who | What |
|---|---|---|
| 09:30 | System | Backlog on the orders queue starts to grow |
| 10:05 | On-call | Alert: oldest order over 10 minutes |
| 10:25 | On-call | Warehouse API checked: response times normal |
| 10:30 | On-call | Worker database pool found exhausted |
| 10:45 | On-call | Pool raised from 10 to 40 per replica |
| ~11:45 | System | Backlog gone |

## Impact

- About 30,000 orders shipped later than promised.

## Root cause

- The worker's database pool was too small for the morning peak.

## What went well

- The alert fired within 35 minutes.

## Ideas

- Look at pool metrics first.
