# Email delivery responsibility (within Gateway)

**There is no separate delivery microservice in the deployed Compose.** The delivery supervisor lives in [app/pipeline.py](../pipeline.py) inside the single Gateway process.

After a valid <code>document.ready</code>, Gateway updates the job state in PostgreSQL, reads <code>/workspace/renderer/&lt;job_id&gt;/result.md</code>, sends it by Gmail SMTP to the **registered account address**, and records <code>email_status</code>. It retries failures under configured limits and deletes the job's temporary workspace files only **after SENT is committed**.

SMTP <code>SENT</code> means mail-server acceptance, not guaranteed inbox delivery. A crash during an ambiguous SMTP send can cause a duplicate. For the complete flow see [runtime integration](../../../../docs/architecture/INTEGRATION.md) and [Gateway README](../../README.md).
