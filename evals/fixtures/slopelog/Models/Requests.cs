using System.Globalization;

namespace Slopelog.Models;

/// <summary>Body of POST /api/observations.</summary>
public sealed record ObservationRequest(
    int PlotId, string? Date, double NewSnow24Cm, double NewSnow72Cm, double HeightOfSnowCm,
    WindLoading WindLoading, double WindAvgKmh, int WindFromDeg, double AirTempC, double SnowSurfaceTempC,
    string? ObserverCode, string? Notes, List<StabilityTest>? Tests)
{
    /// <summary>Checks field ranges against what a plot instrument or field book can plausibly produce.</summary>
    public Dictionary<string, string[]> Validate(out DateOnly date)
    {
        var errors = new Dictionary<string, string[]>();
        if (!DateOnly.TryParseExact(Date, "yyyy-MM-dd", CultureInfo.InvariantCulture, DateTimeStyles.None, out date))
            errors[nameof(Date)] = ["Date must be formatted yyyy-MM-dd."];
        if (NewSnow24Cm is < 0 or > 150)
            errors[nameof(NewSnow24Cm)] = ["New snow (24 h) must be between 0 and 150 cm."];
        if (NewSnow72Cm < NewSnow24Cm || NewSnow72Cm > 400)
            errors[nameof(NewSnow72Cm)] = ["New snow (72 h) must be at least the 24 h total and no more than 400 cm."];
        if (HeightOfSnowCm is < 0 or > 1200)
            errors[nameof(HeightOfSnowCm)] = ["Height of snow must be between 0 and 1200 cm."];
        if (WindAvgKmh is < 0 or > 200)
            errors[nameof(WindAvgKmh)] = ["Average wind must be between 0 and 200 km/h."];
        if (WindFromDeg is < 0 or > 360)
            errors[nameof(WindFromDeg)] = ["Wind direction must be 0-360 degrees."];
        if (AirTempC is < -50 or > 30 || SnowSurfaceTempC is < -50 or > 0)
            errors[nameof(AirTempC)] = ["Air temperature must be -50 to 30 C and the snow surface -50 to 0 C."];
        if (string.IsNullOrWhiteSpace(ObserverCode) || ObserverCode.Length > 4)
            errors[nameof(ObserverCode)] = ["Observer code is required (up to 4 characters)."];
        if (Tests is not null && Tests.Any(t => t.Taps is < 0 or > 30 || t.FractureDepthCm < 0))
            errors[nameof(Tests)] = ["Test taps must be 0-30 and fracture depth cannot be negative."];
        return errors;
    }
}

/// <summary>Body of POST /api/control-log.</summary>
public sealed record ControlLogRequest(
    int RouteId, string? Date, ControlMethod Method, int ShotsFired, int SlidesReleased, int Misfires,
    RouteOutcome Outcome, string? CrewLeadCode, string? Notes)
{
    public Dictionary<string, string[]> Validate(out DateOnly date)
    {
        var errors = new Dictionary<string, string[]>();
        if (!DateOnly.TryParseExact(Date, "yyyy-MM-dd", CultureInfo.InvariantCulture, DateTimeStyles.None, out date))
            errors[nameof(Date)] = ["Date must be formatted yyyy-MM-dd."];
        if (ShotsFired is < 0 or > 60 || SlidesReleased < 0 || Misfires < 0 || SlidesReleased + Misfires > ShotsFired)
            errors[nameof(ShotsFired)] = ["Shots must be 0-60, and slides plus misfires cannot exceed shots fired."];
        if (string.IsNullOrWhiteSpace(CrewLeadCode) || CrewLeadCode.Length > 4)
            errors[nameof(CrewLeadCode)] = ["Crew lead code is required (up to 4 characters)."];
        return errors;
    }
}

/// <summary>Body of POST /api/closures.</summary>
public sealed record ClosureRequest(int RunId, ClosureReason Reason, string? Notes);
