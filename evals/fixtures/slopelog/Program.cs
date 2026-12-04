using System.Text.Json.Serialization;
using Microsoft.AspNetCore.Diagnostics;
using Slopelog.Data;
using Slopelog.Endpoints;

var builder = WebApplication.CreateBuilder(args);

var connectionString = builder.Configuration.GetConnectionString("Slopelog") ?? "Data Source=slopelog.db";

builder.Services.ConfigureHttpJsonOptions(o => o.SerializerOptions.Converters.Add(new JsonStringEnumConverter()));
builder.Services.AddSingleton(TimeProvider.System);
builder.Services.AddSingleton(sp => new SlopelogDb(connectionString, sp.GetRequiredService<ILogger<SlopelogDb>>()));
builder.Services.AddSingleton<ObservationStore>().AddSingleton<ControlStore>().AddSingleton<ReadingStore>();

var app = builder.Build();

// Anything that escapes a handler becomes a 500 problem response; details go to the log, not the client.
app.UseExceptionHandler(errorApp => errorApp.Run(async context =>
{
    var failure = context.Features.Get<IExceptionHandlerFeature>()?.Error;
    app.Logger.LogError(failure, "Unhandled error on {Method} {Path}", context.Request.Method, context.Request.Path);
    await Results.Problem(title: "The request could not be completed.", statusCode: StatusCodes.Status500InternalServerError)
        .ExecuteAsync(context);
}));

await app.Services.GetRequiredService<SlopelogDb>().InitializeAsync();

app.MapGet("/healthz", () => Results.Ok(new { status = "ok" }));
app.MapObservationEndpoints();
app.MapControlEndpoints();
app.MapSummaryEndpoints();

app.Logger.LogInformation("slopelog starting against {Database}", connectionString);
app.Run();

public partial class Program;
