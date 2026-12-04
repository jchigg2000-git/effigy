using Slopelog.Data;
using Slopelog.Models;

namespace Slopelog.Endpoints;

public static class ControlEndpoints
{
    public static void MapControlEndpoints(this IEndpointRouteBuilder app)
    {
        var api = app.MapGroup("/api");

        api.MapPost("/control-log", async (ControlLogRequest req, ControlStore store, CancellationToken ct) =>
        {
            var errors = req.Validate(out var date);
            if (errors.Count > 0) return Results.ValidationProblem(errors);

            var id = await store.AddLogEntryAsync(date, req, ct);
            return id is null
                ? Results.NotFound(new { error = $"Control route {req.RouteId} does not exist." })
                : Results.Created($"/api/control-log?date={date:yyyy-MM-dd}", new { id });
        });

        api.MapGet("/control-log", async (string? date, ControlStore store, TimeProvider clock, CancellationToken ct) =>
            ObservationEndpoints.TryResolveDate(date, clock, out var day)
                ? Results.Ok(await store.GetLogAsync(day, ct))
                : Results.BadRequest(new { error = "date must be yyyy-MM-dd." }));

        api.MapPost("/closures", async (ClosureRequest req, ControlStore store, TimeProvider clock, ILogger<ControlStore> log, CancellationToken ct) =>
        {
            var id = await store.CloseRunAsync(req, clock.GetUtcNow().UtcDateTime, ct);
            if (id is null)
                return Results.Conflict(new { error = "Run is unknown or already closed." });

            log.LogWarning("Run {RunId} closed ({Reason}), closure {ClosureId}", req.RunId, req.Reason, id);
            return Results.Created($"/api/closures", new { id });
        });

        api.MapPost("/closures/{id:long}/reopen", async (long id, ControlStore store, TimeProvider clock, ILogger<ControlStore> log, CancellationToken ct) =>
        {
            if (!await store.ReopenAsync(id, clock.GetUtcNow().UtcDateTime, ct))
                return Results.NotFound(new { error = "No active closure with that id." });

            log.LogInformation("Closure {ClosureId} reopened", id);
            return Results.NoContent();
        });
    }
}
