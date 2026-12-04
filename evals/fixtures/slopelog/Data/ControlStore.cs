using System.Globalization;
using Microsoft.Data.Sqlite;
using Slopelog.Models;
using static Slopelog.Data.SlopelogDb;

namespace Slopelog.Data;

/// <summary>Persistence for control work logged each day, run closures, runs and lifts.</summary>
public sealed class ControlStore
{
    private readonly SlopelogDb _db;
    private readonly ILogger<ControlStore> _logger;

    public ControlStore(SlopelogDb db, ILogger<ControlStore> logger)
    {
        _db = db;
        _logger = logger;
    }

    /// <summary>Records a day's work on a control route. Returns null when the route id is unknown.</summary>
    public async Task<long?> AddLogEntryAsync(DateOnly date, ControlLogRequest req, CancellationToken ct)
    {
        await using var conn = await _db.OpenAsync(ct);
        try
        {
            await using var cmd = Command(conn, """
                INSERT INTO control_log (route_id, log_date, method, shots_fired, slides_released, misfires, outcome, crew_lead, notes)
                VALUES ($route, $date, $method, $shots, $slides, $misfires, $outcome, $lead, $notes)
                RETURNING id;
                """,
                ("$route", req.RouteId), ("$date", date.ToString(DateFormat)), ("$method", (int)req.Method),
                ("$shots", req.ShotsFired), ("$slides", req.SlidesReleased), ("$misfires", req.Misfires),
                ("$outcome", (int)req.Outcome), ("$lead", req.CrewLeadCode!.Trim().ToUpperInvariant()), ("$notes", req.Notes));
            var id = Convert.ToInt64(await cmd.ExecuteScalarAsync(ct));
            _logger.LogInformation("Control route {RouteId} logged for {Date}: {Shots} shots, {Slides} slides, {Misfires} misfires",
                req.RouteId, date, req.ShotsFired, req.SlidesReleased, req.Misfires);
            return id;
        }
        catch (SqliteException ex) when (ex.SqliteErrorCode == SqliteConstraint)
        {
            _logger.LogWarning("Control log rejected, route {RouteId} does not exist", req.RouteId);
            return null;
        }
    }

    public async Task<IReadOnlyList<ControlLogEntry>> GetLogAsync(DateOnly date, CancellationToken ct) =>
        await _db.QueryAsync("""
            SELECT id, route_id, log_date, method, shots_fired, slides_released, misfires, outcome, crew_lead, notes
            FROM control_log WHERE log_date = $date ORDER BY id;
            """,
            r => new ControlLogEntry(
                r.GetInt64(0), r.GetInt32(1), DateOnly.ParseExact(r.GetString(2), DateFormat), (ControlMethod)r.GetInt32(3),
                r.GetInt32(4), r.GetInt32(5), r.GetInt32(6), (RouteOutcome)r.GetInt32(7), r.GetString(8),
                r.IsDBNull(9) ? null : r.GetString(9)),
            ct, ("$date", date.ToString(DateFormat)));

    /// <summary>Opens a closure on a run. Returns null if the run does not exist or is already closed.</summary>
    public async Task<long?> CloseRunAsync(ClosureRequest req, DateTime nowUtc, CancellationToken ct)
    {
        await using var conn = await _db.OpenAsync(ct);
        try
        {
            // The NOT EXISTS guard keeps the one-active-closure-per-run rule atomic.
            await using var cmd = Command(conn, """
                INSERT INTO closure (run_id, reason, closed_utc, notes)
                SELECT $run, $reason, $ts, $notes
                WHERE NOT EXISTS (SELECT 1 FROM closure WHERE run_id = $run AND reopened_utc IS NULL)
                RETURNING id;
                """,
                ("$run", req.RunId), ("$reason", (int)req.Reason), ("$ts", nowUtc.ToString(StampFormat)), ("$notes", req.Notes));
            return await cmd.ExecuteScalarAsync(ct) is long id ? id : null;
        }
        catch (SqliteException ex) when (ex.SqliteErrorCode == SqliteConstraint)
        {
            _logger.LogWarning("Closure rejected, run {RunId} does not exist", req.RunId);
            return null;
        }
    }

    /// <summary>Marks an active closure as reopened. Returns false if it was not found or already reopened.</summary>
    public async Task<bool> ReopenAsync(long closureId, DateTime nowUtc, CancellationToken ct)
    {
        await using var conn = await _db.OpenAsync(ct);
        await using var cmd = Command(conn, "UPDATE closure SET reopened_utc = $ts WHERE id = $id AND reopened_utc IS NULL;",
            ("$id", closureId), ("$ts", nowUtc.ToString(StampFormat)));
        return await cmd.ExecuteNonQueryAsync(ct) == 1;
    }

    public async Task<IReadOnlyList<Closure>> GetActiveClosuresAsync(CancellationToken ct) =>
        await _db.QueryAsync(
            "SELECT id, run_id, reason, closed_utc, notes FROM closure WHERE reopened_utc IS NULL ORDER BY closed_utc;",
            r => new Closure(r.GetInt64(0), r.GetInt32(1), (ClosureReason)r.GetInt32(2),
                DateTime.ParseExact(r.GetString(3), StampFormat, CultureInfo.InvariantCulture,
                    DateTimeStyles.AssumeUniversal | DateTimeStyles.AdjustToUniversal),
                null, r.IsDBNull(4) ? null : r.GetString(4)),
            ct);

    public async Task<IReadOnlyList<Run>> GetRunsAsync(CancellationToken ct) =>
        await _db.QueryAsync("SELECT id, name, lift_id, band, aspect, control_route_id FROM run ORDER BY id;",
            r => new Run(r.GetInt32(0), r.GetString(1), r.GetInt32(2), (ElevationBand)r.GetInt32(3), (Aspect)r.GetInt32(4),
                r.IsDBNull(5) ? null : r.GetInt32(5)), ct);

    public async Task<IReadOnlyList<Lift>> GetLiftsAsync(CancellationToken ct) =>
        await _db.QueryAsync("SELECT id, name FROM lift ORDER BY id;", r => new Lift(r.GetInt32(0), r.GetString(1)), ct);
}
