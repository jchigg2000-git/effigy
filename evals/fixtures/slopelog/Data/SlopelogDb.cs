using Microsoft.Data.Sqlite;

namespace Slopelog.Data;

/// <summary>
/// Owns the SQLite connection string, creates the schema on start-up and seeds the
/// terrain reference data (study plots, lifts, runs, control routes) on an empty database.
/// </summary>
public sealed class SlopelogDb
{
    /// <summary>SQLITE_CONSTRAINT: unique, foreign key or not-null violation.</summary>
    public const int SqliteConstraint = 19;
    public const string DateFormat = "yyyy-MM-dd", StampFormat = "yyyy-MM-dd'T'HH:mm:ss'Z'";

    private readonly string _connectionString;
    private readonly ILogger<SlopelogDb> _logger;

    public SlopelogDb(string connectionString, ILogger<SlopelogDb> logger)
    {
        _connectionString = connectionString;
        _logger = logger;
    }

    /// <summary>Opens a connection with foreign keys enforced (SQLite leaves them off by default).</summary>
    public async Task<SqliteConnection> OpenAsync(CancellationToken ct = default)
    {
        var conn = new SqliteConnection(_connectionString);
        await conn.OpenAsync(ct);
        await using var pragma = Command(conn, "PRAGMA foreign_keys = ON;");
        await pragma.ExecuteNonQueryAsync(ct);
        return conn;
    }

    /// <summary>Builds a command with named parameters; null values are bound as SQL NULL.</summary>
    public static SqliteCommand Command(SqliteConnection conn, string sql, params (string Name, object? Value)[] args)
    {
        var cmd = conn.CreateCommand();
        cmd.CommandText = sql;
        foreach (var (name, value) in args)
            cmd.Parameters.AddWithValue(name, value ?? DBNull.Value);
        return cmd;
    }

    /// <summary>Runs a query and maps every row with <paramref name="map"/>.</summary>
    public async Task<List<T>> QueryAsync<T>(string sql, Func<SqliteDataReader, T> map, CancellationToken ct, params (string Name, object? Value)[] args)
    {
        await using var conn = await OpenAsync(ct);
        await using var cmd = Command(conn, sql, args);
        var rows = new List<T>();
        await using var r = await cmd.ExecuteReaderAsync(ct);
        while (await r.ReadAsync(ct))
            rows.Add(map(r));
        return rows;
    }

    public async Task InitializeAsync(CancellationToken ct = default)
    {
        await using var conn = await OpenAsync(ct);
        await using (var schema = Command(conn, Schema))
            await schema.ExecuteNonQueryAsync(ct);

        await using var count = Command(conn, "SELECT COUNT(*) FROM study_plot;");
        if (Convert.ToInt32(await count.ExecuteScalarAsync(ct)) == 0)
        {
            await using var seed = Command(conn, SeedTerrain);
            await seed.ExecuteNonQueryAsync(ct);
            _logger.LogInformation("Seeded terrain reference data into an empty database");
        }
    }

    private const string Schema = """
        CREATE TABLE IF NOT EXISTS study_plot (id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE,
            band INTEGER NOT NULL, aspect INTEGER NOT NULL, elevation_m INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS observation (
            id INTEGER PRIMARY KEY AUTOINCREMENT, plot_id INTEGER NOT NULL REFERENCES study_plot(id),
            obs_date TEXT NOT NULL, new_snow_24_cm REAL NOT NULL, new_snow_72_cm REAL NOT NULL, hs_cm REAL NOT NULL,
            wind_loading INTEGER NOT NULL, wind_avg_kmh REAL NOT NULL, wind_from_deg INTEGER NOT NULL,
            air_temp_c REAL NOT NULL, surface_temp_c REAL NOT NULL, observer TEXT NOT NULL, notes TEXT,
            UNIQUE (plot_id, obs_date));
        CREATE TABLE IF NOT EXISTS stability_test (
            id INTEGER PRIMARY KEY AUTOINCREMENT, observation_id INTEGER NOT NULL REFERENCES observation(id) ON DELETE CASCADE,
            kind INTEGER NOT NULL, taps INTEGER NOT NULL, character INTEGER NOT NULL, depth_cm INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS station_reading (
            station_id TEXT NOT NULL, ts_utc TEXT NOT NULL, air_temp_c REAL NOT NULL, surface_temp_c REAL NOT NULL,
            rh_pct REAL NOT NULL, wind_avg_kmh REAL NOT NULL, wind_gust_kmh REAL NOT NULL, wind_from_deg INTEGER NOT NULL,
            new_snow_cm REAL NOT NULL, hs_cm REAL NOT NULL, PRIMARY KEY (station_id, ts_utc));
        CREATE TABLE IF NOT EXISTS lift (id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE);
        CREATE TABLE IF NOT EXISTS control_route (id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE);
        CREATE TABLE IF NOT EXISTS run (
            id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE, lift_id INTEGER NOT NULL REFERENCES lift(id),
            band INTEGER NOT NULL, aspect INTEGER NOT NULL, control_route_id INTEGER REFERENCES control_route(id));
        CREATE TABLE IF NOT EXISTS control_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT, route_id INTEGER NOT NULL REFERENCES control_route(id),
            log_date TEXT NOT NULL, method INTEGER NOT NULL, shots_fired INTEGER NOT NULL, slides_released INTEGER NOT NULL,
            misfires INTEGER NOT NULL, outcome INTEGER NOT NULL, crew_lead TEXT NOT NULL, notes TEXT);
        CREATE TABLE IF NOT EXISTS closure (
            id INTEGER PRIMARY KEY AUTOINCREMENT, run_id INTEGER NOT NULL REFERENCES run(id),
            reason INTEGER NOT NULL, closed_utc TEXT NOT NULL, reopened_utc TEXT, notes TEXT);
        CREATE INDEX IF NOT EXISTS ix_observation_date ON observation(obs_date);
        CREATE INDEX IF NOT EXISTS ix_control_log_date ON control_log(log_date);
        """;

    // Enum values: ElevationBand 0=BelowTreeline 1=Treeline 2=Alpine; Aspect 0=N 1=NE 2=E 3=SE 4=S 5=SW 6=W 7=NW.
    private const string SeedTerrain = """
        INSERT INTO study_plot (id, name, band, aspect, elevation_m) VALUES
            (1, 'Alder Flat', 0, 4, 2380), (2, 'Kettle Bench', 1, 0, 2710), (3, 'Ridge Notch', 2, 6, 3050),
            (4, 'Saddle Shelf', 2, 1, 3110), (5, 'Hollow Gate', 1, 2, 2760);
        INSERT INTO lift (id, name) VALUES (1, 'Greywether Express'), (2, 'Basin Triple'), (3, 'Ridgeline Quad');
        INSERT INTO control_route (id, name) VALUES (1, 'North Bowl Route'), (2, 'Lee Side Cornice Line'), (3, 'Kettle Chutes Route');
        INSERT INTO run (id, name, lift_id, band, aspect, control_route_id) VALUES
            (1, 'Alder Way', 1, 0, 4, NULL), (2, 'Kettle Chutes', 2, 1, 0, 3), (3, 'Hollow Run', 2, 1, 2, NULL),
            (4, 'North Bowl', 3, 2, 1, 1), (5, 'Notch Traverse', 3, 2, 6, 2), (6, 'Ridge Cut-off', 3, 2, 3, NULL);
        """;
}
