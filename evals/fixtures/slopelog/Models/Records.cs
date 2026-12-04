namespace Slopelog.Models;

/// <summary>A fixed observation site where the same snow pit and weather observations are repeated daily.</summary>
public sealed record StudyPlot(int Id, string Name, ElevationBand Band, Aspect Aspect, int ElevationM);

/// <summary>A single stability test result from a snow pit.</summary>
/// <param name="Kind">Test protocol.</param>
/// <param name="Taps">Number of taps to fracture (compression and extended column tests).</param>
/// <param name="Character">Fracture character as coded in the field book.</param>
/// <param name="FractureDepthCm">Depth of the failure layer measured from the snow surface.</param>
public sealed record StabilityTest(StabilityTestKind Kind, int Taps, FractureCharacter Character, int FractureDepthCm);

/// <summary>One daily snowpack observation at a study plot.</summary>
public sealed record SnowpackObservation(
    long Id, int PlotId, DateOnly Date, double NewSnow24Cm, double NewSnow72Cm, double HeightOfSnowCm,
    WindLoading WindLoading, double WindAvgKmh, int WindFromDeg, double AirTempC, double SnowSurfaceTempC,
    string ObserverCode, string? Notes, IReadOnlyList<StabilityTest> Tests);

/// <summary>One day's record of work on a control route.</summary>
public sealed record ControlLogEntry(
    long Id, int RouteId, DateOnly Date, ControlMethod Method, int ShotsFired, int SlidesReleased,
    int Misfires, RouteOutcome Outcome, string CrewLeadCode, string? Notes);

/// <summary>A ski run. Terrain faces an aspect/band and may be covered by a control route.</summary>
public sealed record Run(int Id, string Name, int LiftId, ElevationBand Band, Aspect Aspect, int? ControlRouteId);

/// <summary>A lift that serves one or more runs.</summary>
public sealed record Lift(int Id, string Name);

/// <summary>A run closure. <see cref="ReopenedUtc"/> is null while the closure is active.</summary>
public sealed record Closure(long Id, int RunId, ClosureReason Reason, DateTime ClosedUtc, DateTime? ReopenedUtc, string? Notes);

/// <summary>One row of the automated weather-station export, normalised to metric units.</summary>
public sealed record StationReading(
    string StationId, DateTime TimestampUtc, double AirTempC, double SnowSurfaceTempC, double RelativeHumidityPct,
    double WindAvgKmh, double WindGustKmh, int WindFromDeg, double NewSnowCm, double HeightOfSnowCm);

/// <summary>The computed rating for one aspect and elevation band.</summary>
public sealed record HazardRating(
    Aspect Aspect, ElevationBand Band, HazardLevel Level, IReadOnlyList<AvalancheProblem> Problems, IReadOnlyList<string> Reasons);

/// <summary>Open or closed decision for one run, with the reason the planner gave.</summary>
public sealed record RunStatus(int RunId, string Name, bool CanOpen, string Reason);

/// <summary>Open or closed decision for one lift.</summary>
public sealed record LiftStatus(int LiftId, string Name, bool CanOpen, int RunsOpen, int RunsServed);

/// <summary>What the morning meeting sees.</summary>
public sealed record MorningSummary(
    DateOnly Date, IReadOnlyList<HazardRating> Ratings, IReadOnlyList<RunStatus> Runs, IReadOnlyList<LiftStatus> Lifts);
