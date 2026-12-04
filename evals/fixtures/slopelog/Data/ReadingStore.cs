using Microsoft.Data.Sqlite;
using Slopelog.Models;
using static Slopelog.Data.SlopelogDb;

namespace Slopelog.Data;

/// <summary>Persistence for automated weather-station readings.</summary>
public sealed class ReadingStore
{
    private readonly SlopelogDb _db;
    private readonly ILogger<ReadingStore> _logger;

    public ReadingStore(SlopelogDb db, ILogger<ReadingStore> logger)
    {
        _db = db;
        _logger = logger;
    }

    /// <summary>Stores readings in one transaction, skipping rows already present so overlapping exports re-import safely.</summary>
    /// <returns>The number of rows actually inserted.</returns>
    public async Task<int> InsertManyAsync(IEnumerable<StationReading> readings, CancellationToken ct)
    {
        await using var conn = await _db.OpenAsync(ct);
        await using var tx = (SqliteTransaction)await conn.BeginTransactionAsync(ct);
        var inserted = 0;

        foreach (var x in readings)
        {
            await using var cmd = Command(conn, """
                INSERT OR IGNORE INTO station_reading
                    (station_id, ts_utc, air_temp_c, surface_temp_c, rh_pct, wind_avg_kmh, wind_gust_kmh, wind_from_deg, new_snow_cm, hs_cm)
                VALUES ($st, $ts, $air, $surf, $rh, $avg, $gust, $dir, $hn, $hs);
                """,
                ("$st", x.StationId), ("$ts", x.TimestampUtc.ToString(StampFormat)), ("$air", x.AirTempC),
                ("$surf", x.SnowSurfaceTempC), ("$rh", x.RelativeHumidityPct), ("$avg", x.WindAvgKmh),
                ("$gust", x.WindGustKmh), ("$dir", x.WindFromDeg), ("$hn", x.NewSnowCm), ("$hs", x.HeightOfSnowCm));
            cmd.Transaction = tx;
            inserted += await cmd.ExecuteNonQueryAsync(ct);
        }

        await tx.CommitAsync(ct);
        _logger.LogInformation("Stored {Inserted} station readings", inserted);
        return inserted;
    }
}
