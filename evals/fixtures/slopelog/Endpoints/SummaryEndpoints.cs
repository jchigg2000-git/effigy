using Slopelog.Data;
using Slopelog.Import;
using Slopelog.Rules;

namespace Slopelog.Endpoints;

public static class SummaryEndpoints
{
    /// <summary>Largest station export accepted in one request.</summary>
    private const long MaxExportBytes = 5 * 1024 * 1024;
    private const int MaxErrorsReturned = 20;

    public static void MapSummaryEndpoints(this IEndpointRouteBuilder app)
    {
        var api = app.MapGroup("/api");

        api.MapGet("/morning-summary", async (string? date, ObservationStore obs, ControlStore control, TimeProvider clock, CancellationToken ct) =>
        {
            if (!ObservationEndpoints.TryResolveDate(date, clock, out var day))
                return Results.BadRequest(new { error = "date must be yyyy-MM-dd." });

            var ratings = OpeningPlanner.BuildRatings(await obs.GetPlotsAsync(ct), await obs.GetForDateAsync(day, ct));
            var summary = OpeningPlanner.Plan(day, ratings, await control.GetRunsAsync(ct), await control.GetLiftsAsync(ct),
                await control.GetActiveClosuresAsync(ct), await control.GetLogAsync(day, ct));
            return Results.Ok(summary);
        });

        api.MapPost("/import/wxlog", async (HttpRequest request, ReadingStore store, ILoggerFactory loggers, CancellationToken ct) =>
        {
            var log = loggers.CreateLogger("Slopelog.Import");
            if (request.ContentLength is > MaxExportBytes)
                return Results.StatusCode(StatusCodes.Status413PayloadTooLarge);

            StationExportParser.Result parsed;
            try
            {
                // Kestrel disallows synchronous body reads, so buffer the (size-capped) export first.
                using var body = new StreamReader(request.Body);
                parsed = StationExportParser.Parse(new StringReader(await body.ReadToEndAsync(ct)));
            }
            catch (FormatException ex)
            {
                log.LogWarning("Rejected station export: {Message}", ex.Message);
                return Results.BadRequest(new { error = ex.Message });
            }

            if (parsed.Readings.Count == 0 && parsed.RowErrors.Count > 0)
                return Results.UnprocessableEntity(new { error = "No usable rows.", rowErrors = parsed.RowErrors.Take(MaxErrorsReturned) });

            var inserted = await store.InsertManyAsync(parsed.Readings, ct);
            if (parsed.RowErrors.Count > 0) log.LogWarning("Station export had {Rejected} rejected rows", parsed.RowErrors.Count);
            return Results.Ok(new
            {
                parsed = parsed.Readings.Count,
                inserted,
                rejected = parsed.RowErrors.Count,
                rowErrors = parsed.RowErrors.Take(MaxErrorsReturned),
            });
        });
    }
}
