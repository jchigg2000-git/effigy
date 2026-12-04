using Slopelog.Data;
using Slopelog.Models;
using Slopelog.Rules;

namespace Slopelog.Endpoints;

public static class ObservationEndpoints
{
    public static void MapObservationEndpoints(this IEndpointRouteBuilder app)
    {
        var api = app.MapGroup("/api");

        api.MapGet("/plots", async (ObservationStore store, CancellationToken ct) =>
            Results.Ok(await store.GetPlotsAsync(ct)));

        api.MapPost("/observations", async (ObservationRequest req, ObservationStore store, ILogger<ObservationStore> log, CancellationToken ct) =>
        {
            var errors = req.Validate(out var date);
            if (errors.Count > 0) return Results.ValidationProblem(errors);

            var id = await store.AddAsync(req.PlotId, date, req, ct);
            if (id is null)
                return Results.Conflict(new { error = "Plot unknown, or an observation already exists for this plot and date." });

            log.LogInformation("Observation {Id} recorded for plot {PlotId} on {Date} by {Observer}", id, req.PlotId, date, req.ObserverCode);
            return Results.Created($"/api/observations?date={date:yyyy-MM-dd}", new { id });
        });

        api.MapGet("/observations", async (string? date, ObservationStore store, TimeProvider clock, CancellationToken ct) =>
            TryResolveDate(date, clock, out var day)
                ? Results.Ok(await store.GetForDateAsync(day, ct))
                : Results.BadRequest(new { error = "date must be yyyy-MM-dd." }));

        api.MapGet("/hazard", async (string? date, ObservationStore store, TimeProvider clock, CancellationToken ct) =>
        {
            if (!TryResolveDate(date, clock, out var day))
                return Results.BadRequest(new { error = "date must be yyyy-MM-dd." });

            var ratings = OpeningPlanner.BuildRatings(await store.GetPlotsAsync(ct), await store.GetForDateAsync(day, ct));
            return ratings.Count == 0 ? Results.NotFound(new { error = "No observations recorded for that date." }) : Results.Ok(ratings);
        });
    }

    /// <summary>Parses an optional yyyy-MM-dd query value, defaulting to today's local date.</summary>
    internal static bool TryResolveDate(string? value, TimeProvider clock, out DateOnly date)
    {
        if (string.IsNullOrEmpty(value))
        {
            date = DateOnly.FromDateTime(clock.GetLocalNow().DateTime);
            return true;
        }
        return DateOnly.TryParseExact(value, "yyyy-MM-dd", out date);
    }
}
