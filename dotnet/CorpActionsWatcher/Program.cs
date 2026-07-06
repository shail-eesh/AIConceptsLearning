// Corporate-actions watcher — entry point.
//
// Wires OpenTelemetry (exporting to the SAME OTLP collector as the Python services, so one
// trace spans Python -> Kafka -> .NET) and starts the background worker. The service name
// makes .NET spans distinguishable in Jaeger/Tempo while sharing the trace id.

using CorpActionsWatcher;
using OpenTelemetry.Resources;
using OpenTelemetry.Trace;

var builder = Host.CreateApplicationBuilder(args);

// ActivitySource name used by the worker to create spans.
const string serviceName = "corp-actions-watcher";

builder.Services.AddOpenTelemetry()
    .ConfigureResource(r => r.AddService(serviceName))
    .WithTracing(tracing => tracing
        .AddSource(CorporateActionsWorker.ActivitySourceName)
        .AddOtlpExporter()); // reads OTEL_EXPORTER_OTLP_ENDPOINT, same as the Python side

builder.Services.AddHostedService<CorporateActionsWorker>();

var host = builder.Build();
await host.RunAsync();
