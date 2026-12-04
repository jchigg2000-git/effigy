using Microsoft.Data.Sqlite;
using Slopelog.Models;
using static Slopelog.Data.SlopelogDb;

namespace Slopelog.Data;

/// <summary>Persistence for study plots, daily snowpack observations and their stability tests.</summary>
public sealed class ObservationStore
{
    private readonly SlopelogDb _db;
    private readonly ILogger<ObservationStore> _logger;

    public ObservationStore(SlopelogDb db, ILogger<ObservationStore> logger)
    {
        _db = db;
        _logger = logger;
    }

    public async Task<IReadOnlyList<StudyPlot>> GetPlotsAsync(CancellationToken ct) =>
        await _db.QueryAsync("SELECT id, name, band, aspect, elevation_m FROM study_plot ORDER BY elevation_m DESC;",
            r => new StudyPlot(r.GetInt32(0), r.GetString(1), (ElevationBand)r.GetInt32(2), (Aspect)r.GetInt32(3), r.GetInt32(4)), ct);

    /// <summary>
    /// Inserts an observation and its stability tests in one transaction.
    /// Returns null when the plot already has an observation for that date or the plot does not exist.
    /// </summary>
    public async Task<long?> AddAsync(int plotId, DateOnly date, ObservationRequest req, CancellationToken ct)
    {
        await using var conn = await _db.OpenAsync(ct);
        await using var tx = (SqliteTransaction)await conn.BeginTransactionAsync(ct);
        try
        {
            await using var cmd = Command(conn, """
                INSERT INTO observation (plot_id, obs_date, new_snow_24_cm, new_snow_72_cm, hs_cm, wind_loading,
                    wind_avg_kmh, wind_from_deg, air_temp_c, surface_temp_c, observer, notes)
                VALUES ($plot, $date, $n24, $n72, $hs, $loading, $wind, $dir, $air, $surf, $obs, $notes)
                RETURNING id;
                """,
                ("$plot", plotId), ("$date", date.ToString(DateFormat)), ("$n24", req.NewSnow24Cm), ("$n72", req.NewSnow72Cm),
                ("$hs", req.HeightOfSnowCm), ("$loading", (int)req.WindLoading), ("$wind", req.WindAvgKmh),
                ("$dir", req.WindFromDeg), ("$air", req.AirTempC), ("$surf", req.SnowSurfaceTempC),
                ("$obs", req.ObserverCode!.Trim().ToUpperInvariant()), ("$notes", req.Notes));
            cmd.Transaction = tx;
            var id = Convert.ToInt64(await cmd.ExecuteScalarAsync(ct));

            foreach (var t in req.Tests ?? [])
            {
                await using var tc = Command(conn,
                    "INSERT INTO stability_test (observation_id, kind, taps, character, depth_cm) VALUES ($o, $k, $t, $c, $d);",
                    ("$o", id), ("$k", (int)t.Kind), ("$t", t.Taps), ("$c", (int)t.Character), ("$d", t.FractureDepthCm));
                tc.Transaction = tx;
                await tc.ExecuteNonQueryAsync(ct);
            }

            await tx.CommitAsync(ct);
            return id;
        }
        catch (SqliteException ex) when (ex.SqliteErrorCode == SqliteConstraint)
        {
            // Either the (plot, date) pair already exists or the plot id is unknown.
            _logger.LogWarning("Observation rejected for plot {PlotId} on {Date}: {Message}", plotId, date, ex.Message);
            return null;
        }
    }

    /// <summary>Loads every observation for a date, with stability tests attached.</summary>
    public async Task<IReadOnlyList<SnowpackObservation>> GetForDateAsync(DateOnly date, CancellationToken ct)
    {
        var rows = await _db.QueryAsync("""
            SELECT id, plot_id, obs_date, new_snow_24_cm, new_snow_72_cm, hs_cm, wind_loading, wind_avg_kmh,
                   wind_from_deg, air_temp_c, surface_temp_c, observer, notes
            FROM observation WHERE obs_date = $date ORDER BY plot_id;
            """,
            r => new SnowpackObservation(
                r.GetInt64(0), r.GetInt32(1), DateOnly.ParseExact(r.GetString(2), DateFormat),
                r.GetDouble(3), r.GetDouble(4), r.GetDouble(5), (WindLoading)r.GetInt32(6),
                r.GetDouble(7), r.GetInt32(8), r.GetDouble(9), r.GetDouble(10),
                r.GetString(11), r.IsDBNull(12) ? null : r.GetString(12), []),
            ct, ("$date", date.ToString(DateFormat)));

        for (var i = 0; i < rows.Count; i++)
            rows[i] = rows[i] with
            {
                Tests = await _db.QueryAsync(
                    "SELECT kind, taps, character, depth_cm FROM stability_test WHERE observation_id = $o ORDER BY id;",
                    r => new StabilityTest((StabilityTestKind)r.GetInt32(0), r.GetInt32(1), (FractureCharacter)r.GetInt32(2), r.GetInt32(3)),
                    ct, ("$o", rows[i].Id)),
            };
        return rows;
    }
}
