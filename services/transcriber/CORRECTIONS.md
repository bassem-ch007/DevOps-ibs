> **Historical correction log.** For how the Transcriber is deployed now, read the [current worker README](transcript_service/README.md), [event contract](../../devops/deployment/EVENT_CONTRACT.md) and [operations guide](../../docs/operations/RELEASES.md). Corrections below record team review decisions rather than the result of a new live test.

# Transcriber — correction and integration guide
**Review:** merged main code, 2026-12-02; changes below NOT yet implemented. Detailed target: [SERVICE_SPEC.md](SERVICE_SPEC.md).
| ID | Code/doc evidence | Action / expected | Test |
|---|---|---|---|
| TR-01 P0 | `transcript_service/app/config.py` defaults `MAX_FILE_MB=25`; existing Gateway permits eight audio formats/25MiB | Enforce agreed 24,000,000 decimal bytes at Gateway and align Transcriber limit/size units; expect only four formats passed to worker | 24,000,000/24,000,001 boundary; worker defense |
| TR-02 P1 | `transcript_service/app/worker.py` uses `transcript_exists(job_id)` alone to skip Groq | Ensure completed transcript is validated (nonempty, readable, correct job scope) before reuse; avoid partial-file/crash artifacts | Corrupt/empty file + crash replay tests |
| TR-03 P1 | `transcript_service/app/consumer.py` retry with `event.model_copy(update={"attempt":...})` preserves event_id | Preserve v1 wire compatibility; define logical event vs physical retry identity and ensure Gateway stages/attempts are not misinterpreted | Retry and reordering tests |
| TR-04 P1 | `worker.py` publishes `transcript.ready` then `job.status SUCCEEDED` | Verify Gateway handles status/document reordering (do not move email logic into worker); confirm/retry publish correctly | Out-of-order event tests |
| TR-05 P1 | `transcript_service/README.md` currently tells Gateway to accept 8 formats/25MB and change its user to uid1000 | Treat this as **obsolete guidance**: four formats, 24,000,000 B, **preserve existing container users** unless permission issue | Readme/spec review + volume test |
| TR-06 P1 | Queue declarations share `x-delivery-limit=MAX_ATTEMPTS-1`; broker retry semantics vary | Preserve agreed quorum topology with x-delivery-limit=2; test cross-service declaration and crash redelivery | Real broker startup and DLQ |
| TR-07 P1 | Existing error paths publish safe FAILED before DLQ on known job | Retain and test permanent, transient and unidentifiable-invalid cases; no plaintext transcript in logs | RabbitMQ integration |
| TR-08 P1 | Late redelivery may happen after Gateway SMTP cleanup | Ensure system-wide terminal replay does not recreate output or falsely mark failed; coordinate with Gateway and Renderer | Post-SENT replay simulation |
| TR-09 accepted | Worker schema ignores extra Gateway event keys | Do not require removal of file_path, language, input_type, output_type per approved decision | v1 extra-key input test |
## Scope
Keep existing Groq Whisper implementation, English `TRANSCRIPTION_LANGUAGE=en`, status events and no DB credentials. Do not refactor service architecture, add HTTP/gRPC, or invent more event fields.
