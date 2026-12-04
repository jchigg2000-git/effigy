using System.Globalization;
using Slopelog.Models;

namespace Slopelog.Import;

/// <summary>
/// Parser for the WXLOG7 station export: a pipe-delimited text file written by the ridge-top telemetry
/// logger. The first line must be the header, comment lines start with '#', and -9999 marks a missing value.
/// </summary>
public static class StationExportParser
{
    public const string Header = "#WXLOG7|station|utc|air_c|snow_surf_c|rh_pct|wind_avg_kmh|wind_gust_kmh|wind_dir_deg|hn_cm|hs_cm";
    private const string TimestampFormat = "yyyyMMddHHmm";
    private const double Missing = -9999;

    /// <summary>Rows that parsed, plus a message for every row that did not.</summary>
    public sealed record Result(IReadOnlyList<StationReading> Readings, IReadOnlyList<string> RowErrors);

    /// <exception cref="FormatException">The header line is absent or is not the WXLOG7 header.</exception>
    public static Result Parse(TextReader reader)
    {
        var first = reader.ReadLine();
        if (first is null || !string.Equals(first.Trim(), Header, StringComparison.Ordinal))
            throw new FormatException($"Expected header '{Header}'.");

        List<StationReading> readings = [];
        List<string> errors = [];
        var lineNo = 1;

        while (reader.ReadLine() is { } line)
        {
            lineNo++;
            if (string.IsNullOrWhiteSpace(line) || line.StartsWith('#')) continue;

            var reading = TryParseRow(line, out var error);
            if (reading is null) errors.Add($"line {lineNo}: {error}");
            else readings.Add(reading);
        }
        return new Result(readings, errors);
    }

    private static StationReading? TryParseRow(string line, out string error)
    {
        error = string.Empty;
        var f = line.Split('|');
        if (f.Length != 10) { error = $"expected 10 fields, found {f.Length}"; return null; }

        if (!DateTime.TryParseExact(f[1], TimestampFormat, CultureInfo.InvariantCulture,
                DateTimeStyles.AssumeUniversal | DateTimeStyles.AdjustToUniversal, out var ts))
        { error = $"bad timestamp '{f[1]}'"; return null; }

        var v = new double[8];
        for (var i = 0; i < v.Length; i++)
        {
            if (!double.TryParse(f[i + 2], NumberStyles.Float, CultureInfo.InvariantCulture, out v[i]) || v[i] == Missing)
            { error = $"missing or invalid value in field {i + 3}"; return null; }
        }

        var (air, surf, rh, avg, gust, dir, hn, hs) = (v[0], v[1], v[2], v[3], v[4], v[5], v[6], v[7]);
        if (air is < -60 or > 40 || surf > 0.5 || rh is < 0 or > 100 || avg < 0 || gust < avg || dir is < 0 or > 360 || hn < 0 || hs < 0)
        { error = "value outside the plausible sensor range"; return null; }

        return new StationReading(f[0].Trim(), ts, air, Math.Min(surf, 0), rh, avg, gust, (int)dir, hn, hs);
    }
}
