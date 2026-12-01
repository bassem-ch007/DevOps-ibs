# Renderer — corrections against approved requirements
**Code audit:** merged main, 2026-12-02; tasks below NOT yet applied. [SERVICE_SPEC.md](SERVICE_SPEC.md) defines target.
| ID | Current observation | Required correction/validation | Acceptance |
|---|---|---|---|
| RN-01 P1 | `app/worker.py` skips Groq whenever `document_exists(job_id)` is true | Validate reused Markdown beyond existence; reject corrupt/empty partial artifacts; no duplicate Groq on valid replay | Truncated/empty/correct file cases |
| RN-02 P1 | `app/consumer.py` republishes retry copies with unchanged `event_id` and incremented `attempt` | Preserve v1 contract but test processing-vs-transport attempt semantics with Gateway's corrected monotonic state | Retry and late STATUS tests |
| RN-03 P1 | Renderer publishes `document.ready` and then `job.status SUCCEEDED` | Gateway must handle delivery event arriving ahead of status without premature/lost completion; do not reverse protocol casually | Forced reordering tests |
| RN-04 P1 | `app/rabbitmq.py` queue declaration shares q.render and q.status arguments with other services | Pin x-delivery-limit=2 and verify other service declarations; no new queues | Real RabbitMQ declaration test |
| RN-05 P1 | Existing README describes Gateway emailing immediately in q.delivery consumer and requiring uid 1000 | **Outdated**: Gateway persists COMPLETED then internal supervisor emails; preserve current Gateway runtime user unless permissions fail | Spec/README conflict audit + volume test |
| RN-06 P1 | Existing course/discussion policies, agent retry/error logic appear present | Preserve behavior; add unit/regression evidence for schema, output, safe codes and unsupported render types | Test suites pass |
| RN-07 P1 | Post-SENT cleanup means a delayed retry may find transcript/result missing | Coordinate Gateway terminal replay protection; don't recreate successful already-sent job output | Post-cleanup redelivery test |
| RN-08 accepted | Model defaults `openai/gpt-oss-120b`, English renderer | Keep model configurable, no changes mandated unless actual runtime proves issue | Manual Groq E2E |
## No feature creep
No SQL or SMTP from Renderer; keep one worker, existing identity and shared volume; no new user-exposed output types.
