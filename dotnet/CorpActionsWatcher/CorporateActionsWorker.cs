// CorporateActionsWorker — consumes document/corporate-action events from Kafka, classifies
// with Semantic Kernel, and emits advance alerts to the shared `alerts` topic.
//
// CONCEPT: polyglot event-driven services + cross-language distributed tracing
// (see docs/concepts/dotnet-semantic-kernel.md). The key learning bits:
//   * It shares Kafka topics + schemas with the Python services (ADR-001, ARD §3).
//   * It RESTORES the W3C trace context from the Kafka message headers (`traceparent`) and
//     starts its Activity as a child, so a run started in Python continues as one trace
//     through Kafka into .NET (ADR-005 cross-language tracing).
//   * Semantic Kernel is used only for judgment (classify/summarize), mirroring the Python
//     side's "LLM does judgment, code does the rest" discipline (ADR-008 §6).
//
// This is a documented scaffold: build/run needs the .NET 8 SDK + a running Kafka/Redpanda.

using System.Diagnostics;
using Confluent.Kafka;

namespace CorpActionsWatcher;

public sealed class CorporateActionsWorker : BackgroundService
{
    public const string ActivitySourceName = "corp-actions-watcher";
    private static readonly ActivitySource Activity = new(ActivitySourceName);

    private readonly ILogger<CorporateActionsWorker> _logger;

    public CorporateActionsWorker(ILogger<CorporateActionsWorker> logger) => _logger = logger;

    protected override async Task ExecuteAsync(CancellationToken stoppingToken)
    {
        var config = new ConsumerConfig
        {
            BootstrapServers = Environment.GetEnvironmentVariable("KAFKA_BOOTSTRAP") ?? "localhost:9092",
            GroupId = "corp-actions-watcher",
            AutoOffsetReset = AutoOffsetReset.Earliest,
        };

        using var consumer = new ConsumerBuilder<string, string>(config).Build();
        consumer.Subscribe("documents.parsed");

        while (!stoppingToken.IsCancellationRequested)
        {
            var result = consumer.Consume(stoppingToken);
            if (result?.Message is null) continue;

            // Restore the trace context propagated by the Python producer via a Kafka header,
            // so this span joins the SAME distributed trace (cross-language propagation).
            var parentContext = ExtractTraceContext(result.Message.Headers);
            using var activity = Activity.StartActivity(
                "corp_actions.process", ActivityKind.Consumer, parentContext);
            activity?.SetTag("messaging.system", "kafka");
            activity?.SetTag("messaging.destination", result.Topic);

            try
            {
                // Judgment step: Semantic Kernel classifies/extracts corporate actions.
                // (Kernel setup + prompt omitted in this scaffold.)
                // var actions = await ClassifyWithSemanticKernel(result.Message.Value);
                // Deterministic validation + advance-alert scheduling would follow, then:
                // await ProduceAlert(...);  // to the shared `alerts` topic, idempotency-keyed
                _logger.LogInformation("processed corp-action event key={Key}", result.Message.Key);
            }
            catch (Exception ex)
            {
                activity?.SetStatus(ActivityStatusCode.Error, ex.Message);
                _logger.LogError(ex, "failed to process corp-action event");
            }
        }
    }

    // Reads the W3C `traceparent` header a Python producer set, returning the parent context.
    private static ActivityContext ExtractTraceContext(Headers headers)
    {
        var header = headers?.FirstOrDefault(h => h.Key == "traceparent");
        if (header is null) return default;
        var traceparent = System.Text.Encoding.UTF8.GetString(header.GetValueBytes());
        return ActivityContext.TryParse(traceparent, null, out var ctx) ? ctx : default;
    }
}
