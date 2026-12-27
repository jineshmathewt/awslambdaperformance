[README.md](https://github.com/user-attachments/files/36879706/README.md)
# AWS Lambda Performance and Cost Optimization

**Jinesh Mathew** · Python · AWS Lambda · DynamoDB · CloudWatch · Step Functions

How much would you pay to cut nearly eight seconds off a request? In my log compression benchmark, increasing Lambda memory from **128 MB to 1,024 MB** cut average execution time from **9.2 seconds to 1.23 seconds**. The estimated difference was about **$1.40 per million invocations**.

This repository accompanies my three-part series on AWS Lambda performance and cost. I use a DynamoDB counter to isolate where a request spends time, then a CPU-intensive compression workload to test how much faster execution is worth.

[Cold starts](#1-reducing-cold-starts) · [Resource reuse](#2-global-scope-vs-handler) · [Memory and CPU](#3-right-sizing-memory-and-cpu) · [Run the experiments](#run-the-experiments)

## What I would change first

| Symptom | What I measured | Engineering decision |
|---|---|---|
| The first request is slow | Initialization accounted for 87.5% of one cold invocation’s billed duration. | Inspect startup work before paying to keep environments ready. |
| Every request repeats the same setup | Moving DynamoDB setup increased initialization by 78.60 ms in the sampled runs. | Reuse the resource when every request needs it. Measure warm invocations separately. |
| A CPU-intensive job takes too long | 1,536 MB was the smallest tested setting to average under one second. | Choose the lowest-cost setting that meets the workload’s latency target. |

## 1. Reducing cold starts

[Baseline function](./lambda_function_high_coldstart.py) → [Reduced initialization](./updated_lambda_function.py)

Both functions read a counter from DynamoDB, increment it and write it back. I added unused imports and a deliberate five-second delay to the baseline so the cost of startup work would be visible in CloudWatch. I then removed both while keeping DynamoDB setup inside the handler.

| On-demand invocation at 512 MB | Init Duration | Duration | Billed Duration |
|---|---:|---:|---:|
| Original cold start | 5,350.41 ms | 760.63 ms | 6,112 ms |
| Reduced initialization, cold start | 312.07 ms | 709.10 ms | 1,022 ms |

**What explains the 5,090 ms difference?** The simulated delay accounts for 5,000 ms. Subtracting that delay from the original initialization leaves 350.41 ms, only 38.34 ms above the revised result. A single pair of runs cannot establish how much of that gap came from the unused imports.

I also tested Provisioned Concurrency. A request to published version 2 recorded **58 ms billed**. The version number alone does not confirm that provisioned capacity served it. Check the CloudWatch `ProvisionedConcurrencyInvocations` metric. Provisioned Concurrency moves initialization ahead of requests and adds a capacity charge, even during idle periods. I would consider it when cold requests still miss a latency target after unnecessary startup work is removed.

## 2. Global scope vs. handler

[Setup inside the handler](./updated_lambda_function.py) → [Setup in global scope](./globalscoped_resource.py)

The next experiment moves just two lines above the handler so warm requests in the same execution environment can reuse the DynamoDB resource.

```python
dynamodb = boto3.resource("dynamodb")
table = dynamodb.Table(os.environ["TABLE_NAME"])
```

| DynamoDB setup at 512 MB | Cold Init Duration | Cold Duration | Cold Billed Duration | Warm Billed Duration |
|---|---:|---:|---:|---:|
| Inside the handler | 312.07 ms | 709.10 ms | 1,022 ms | — |
| Global scope | 390.67 ms | 61.81 ms | 453 ms | 57 ms |

**The INIT metric alone would have pointed me in the wrong direction.** Initialization took longer, yet total billed time fell in the sampled cold requests. DynamoDB calls and network latency also vary between runs, so the full difference cannot be attributed to code placement.

The earlier 82 ms warm measurement came from the original Part 1 baseline. I excluded it here because a matched warm sample for the revised handler is still needed to quantify recurring savings.

Keep request data inside the handler. For an expensive dependency used by only a few requests, consider initializing it on first use and reusing it within that environment.

## 3. Right-sizing memory and CPU

[Log compression function](./LambdaFunctionCpuIntensive.py) · [AWS Lambda Power Tuning](https://github.com/alexcasalboni/aws-lambda-power-tuning)

Lambda allocates CPU in proportion to configured memory. I used the same Python workload at eight memory settings, generating and compressing 100,000 log records per invocation. Keeping the work local removes DynamoDB and other network calls from the comparison.

![Power Tuning results showing execution time falling sharply while estimated cost rises beyond 1,536 MB](./assets/power-tuning.png)

| Memory | Average duration | Estimated compute cost per million invocations |
|---:|---:|---:|
| 128 MB | 9,200 ms | $19.30 |
| 256 MB | 4,650 ms | $19.55 |
| 512 MB | 2,330 ms | $19.60 |
| 1,024 MB | 1,230 ms | $20.70 |
| 1,536 MB | 880 ms | $22.20 |
| 1,769 MB | 820 ms | $23.90 |
| 2,048 MB | 810 ms | $27.20 |
| 3,008 MB | 750 ms | $37.10 |

*Approximate averages and costs read from the Power Tuning chart. The million-invocation figures extrapolate the chart’s per-invocation estimates. They exclude request charges, free-tier allowances and the cost of running the benchmark.*

**Where would I stop?** For a 1.5-second average target, I would start at **1,024 MB**. For a sub-second average, I would test **1,536 MB**. Going from 1,536 MB to 3,008 MB saved about 130 ms at an additional $14.90 per million invocations. For a deadline that applies to 95% of requests, I would verify p95 latency before deploying.

The lowest-cost setting was **128 MB**. More memory bought faster execution in this experiment, but it never beat the baseline on compute cost.

## Run the experiments

Use a test AWS account or isolated development environment. The functions make real AWS calls and the benchmark incurs charges.

### DynamoDB counter

1. Create a DynamoDB table with a string partition key named `id`. Give the Lambda execution role CloudWatch logging permissions and `dynamodb:GetItem` and `dynamodb:PutItem` on that table.
2. Deploy each counter script as a separate Python Lambda. If you keep the original filename, set the handler to the filename without `.py` followed by `.lambda_handler`. Use the same runtime, Region, architecture, 512 MB memory and a 30-second timeout for each. The original tests used Python 3.11, x86_64 and us-east-1.
3. Set `TABLE_NAME` to your table, `STUDENT_NAME` to a test identifier and `FUNCTION_TYPE` to a distinct label for each function. Invoke with `{}` one request at a time. The demo uses a read followed by a write, so concurrent requests can overwrite each other.
4. In CloudWatch, capture `Init Duration`, `Duration`, `Billed Duration` and `Max Memory Used` from each `REPORT` line. Group cold and warm samples separately. Collect repeated runs of each variant before comparing medians and p95.
5. For the optional Provisioned Concurrency comparison, publish a version, configure capacity on that version or its alias, wait for it to be ready and invoke the same qualifier. Remove provisioned capacity after the test.

### CPU and memory benchmark

Deploy the compression script as a separate Lambda with a 60-second timeout. Deploy [AWS Lambda Power Tuning](https://github.com/alexcasalboni/aws-lambda-power-tuning/blob/master/README-DEPLOY.md) and start its Step Functions state machine with the input below. Replace the example ARN with your test function’s unqualified ARN.

```json
{
  "lambdaARN": "arn:aws:lambda:us-east-1:123456789012:function:LambdaFunctionCpuIntensive",
  "powerValues": [128, 256, 512, 1024, 1536, 1769, 2048, 3008],
  "num": 20,
  "payload": {},
  "parallelInvocation": true,
  "autoOptimize": false,
  "strategy": "cost"
}
```

This requests 160 benchmark invocations. The tuner changes function settings during testing. With `autoOptimize` disabled, you choose whether to apply its recommendation. Open `stateMachine.visualization` in the execution output, compare the measured trade-offs and validate your chosen setting under representative traffic.

**IAM troubleshooting:** If the initializer or executor fails on `$LATEST` or a `RAM512` alias, check the Power Tuning role named in the error. Scope each role’s required actions to the test function and the qualified resources it uses. An exact unqualified ARN alone may leave those calls unauthorized.

### Estimate compute cost

```text
GB-seconds = (memory in MB / 1,024) × (billed duration in ms / 1,000)
Compute cost = total GB-seconds × applicable regional compute rate
```

For a monthly estimate, total cold and warm usage separately using their actual invocation counts. Add requests, provisioned capacity and dependent services when estimating the full application bill. Remove test functions, tables, log groups and the tuning stack when finished.

[Lambda execution lifecycle](https://docs.aws.amazon.com/lambda/latest/dg/lambda-runtime-environment.html) · [Memory and CPU allocation](https://docs.aws.amazon.com/lambda/latest/dg/configuration-memory.html) · [Lambda pricing](https://aws.amazon.com/lambda/pricing/)
