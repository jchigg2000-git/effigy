using Slopelog.Models;

namespace Slopelog.Rules;

/// <summary>Turns the day's observations, control work and closures into the morning meeting summary.</summary>
public static class OpeningPlanner
{
    /// <summary>
    /// Rates every aspect in each elevation band that has at least one study plot observation.
    /// Where several plots share a band the worst rating for each aspect wins.
    /// </summary>
    public static IReadOnlyList<HazardRating> BuildRatings(IReadOnlyList<StudyPlot> plots, IReadOnlyList<SnowpackObservation> observations)
    {
        var ratings = new List<HazardRating>();
        foreach (var band in Enum.GetValues<ElevationBand>())
        {
            var bandObs = observations
                .Where(o => plots.Any(p => p.Id == o.PlotId && p.Band == band))
                .ToList();
            if (bandObs.Count == 0) continue;

            foreach (var aspect in Enum.GetValues<Aspect>())
                ratings.Add(bandObs.Select(o => HazardRules.Rate(aspect, band, o)).MaxBy(r => r.Level)!);
        }
        return ratings;
    }

    public static MorningSummary Plan(
        DateOnly date,
        IReadOnlyList<HazardRating> ratings,
        IReadOnlyList<Run> runs,
        IReadOnlyList<Lift> lifts,
        IReadOnlyList<Closure> activeClosures,
        IReadOnlyList<ControlLogEntry> controlLog)
    {
        var runStatuses = runs.Select(run => DecideRun(run, ratings, activeClosures, controlLog)).ToList();

        var liftStatuses = lifts.Select(lift =>
        {
            var served = runs.Where(r => r.LiftId == lift.Id).Select(r => r.Id).ToHashSet();
            var open = runStatuses.Count(s => served.Contains(s.RunId) && s.CanOpen);
            return new LiftStatus(lift.Id, lift.Name, open > 0, open, served.Count);
        }).ToList();

        return new MorningSummary(date, ratings, runStatuses, liftStatuses);
    }

    private static RunStatus DecideRun(Run run, IReadOnlyList<HazardRating> ratings, IReadOnlyList<Closure> closures, IReadOnlyList<ControlLogEntry> log)
    {
        var closure = closures.FirstOrDefault(c => c.RunId == run.Id);
        if (closure is not null)
            return new RunStatus(run.Id, run.Name, false, $"closed since {closure.ClosedUtc:HH:mm}Z ({closure.Reason})");

        var rating = ratings.FirstOrDefault(r => r.Band == run.Band && r.Aspect == run.Aspect);
        if (rating is null)
            return new RunStatus(run.Id, run.Name, false, $"no {run.Band} snowpack observation today");

        if (rating.Level >= HazardLevel.High)
            return new RunStatus(run.Id, run.Name, false, $"hazard {rating.Level} on {run.Aspect} {run.Band}");

        if (rating.Level == HazardLevel.Considerable)
        {
            if (run.ControlRouteId is null)
                return new RunStatus(run.Id, run.Name, false, "Considerable hazard and no control route covers this run");

            var done = log.Any(e => e.RouteId == run.ControlRouteId && e.Outcome == RouteOutcome.Complete);
            return new RunStatus(run.Id, run.Name, done, $"Considerable hazard, control route {(done ? "completed" : "not yet completed")}");
        }

        return new RunStatus(run.Id, run.Name, true, $"hazard {rating.Level}");
    }
}
