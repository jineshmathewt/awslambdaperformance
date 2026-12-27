import gzip
import time


def lambda_handler(event, context):

    start = time.perf_counter()

    # Generate the same 100,000 application log records
    # regardless of the allocated Lambda memory.
    records = 100_000

    logs = "".join(
        f"request={i} path=/orders/{i % 1000} latency_ms={i % 251}\n"
        for i in range(records)
    ).encode("utf-8")

    # Compress the application logs using maximum compression.
    # This is a CPU-intensive operation.
    compressed = gzip.compress(
        logs,
        compresslevel=9,
        mtime=0
    )

    elapsed_ms = (time.perf_counter() - start) * 1000

    return {
        "memory_mb": int(context.memory_limit_in_mb),
        "records": records,
        "input_bytes": len(logs),
        "compressed_bytes": len(compressed),
        "workload_ms": round(elapsed_ms, 2),
    }
