using Slopelog.Models;

namespace Slopelog.Rules;

/// <summary>
/// Rule-based daily hazard rating for one aspect and elevation band, driven by a study plot observation.
/// The thresholds are patrol working rules for this area, not a forecast: the forecaster can always override them.
/// </summary>
public static class HazardRules
{
    // Storm slab: new snow in 24 h (cm). Roughly the loading rate at which natural activity becomes likely.
    public const double StormModerateCm = 15, StormConsiderableCm = 30, StormHighCm = 50, StormExtremeCm = 80;

    // Slow loading: 72 h totals (cm) that raise the rating even when no single day was big.
    public const double ThreeDayConsiderableCm = 50, ThreeDayHighCm = 90;

    // Wind (km/h). Around 25 km/h is enough to move loose surface snow; 45+ strips and loads quickly.
    public const double WindTransportKmh = 25, WindStrongKmh = 45, CorniceGrowthKmh = 35;
    /// <summary>A slope counts as lee when the wind blows from within this angle of directly behind it.</summary>
    public const double LeewardHalfArcDeg = 67.5;

    // Temperature (C). Wet loose problems start when the surface sits at 0 C with warm air over it.
    public const double WetLooseAirTempC = 2.0, WetLooseSurfaceTempC = -1.0;

    // Stability tests: taps to fracture. 10 or fewer is a very easy result, 11-20 easy, 21-30 moderate.
    public const int TapsVeryEasy = 10, TapsEasy = 20, TapsModerate = 30;
    /// <summary>A failure at or below this fraction of the snowpack depth is treated as a basal weakness.</summary>
    public const double BasalFailureDepthFraction = 0.5;

    /// <summary>Rates one cell of the aspect / elevation band grid from a single plot observation.</summary>
    public static HazardRating Rate(Aspect aspect, ElevationBand band, SnowpackObservation obs)
    {
        var level = HazardLevel.Low;
        var problems = new List<AvalancheProblem>();
        var reasons = new List<string>();

        void Raise(HazardLevel candidate, AvalancheProblem problem, string reason)
        {
            if (candidate > level) level = candidate;
            if (!problems.Contains(problem)) problems.Add(problem);
            reasons.Add(reason);
        }

        var storm = StormLevel(obs.NewSnow24Cm, obs.NewSnow72Cm);
        if (storm > HazardLevel.Low)
            Raise(storm, AvalancheProblem.StormSlab, $"{obs.NewSnow24Cm:0} cm new snow in 24 h, {obs.NewSnow72Cm:0} cm in 72 h");

        var windSlab = HazardLevel.Low;
        if (obs.WindLoading != WindLoading.None && obs.WindAvgKmh >= WindTransportKmh && IsLeeward(aspect, obs.WindFromDeg))
        {
            windSlab = obs.WindLoading switch
            {
                WindLoading.Light => HazardLevel.Moderate,
                WindLoading.Moderate => HazardLevel.Considerable,
                _ => HazardLevel.High,
            };
            if (obs.WindAvgKmh >= WindStrongKmh && band == ElevationBand.Alpine && windSlab < HazardLevel.High)
                windSlab++;
            Raise(windSlab, AvalancheProblem.WindSlab, $"{obs.WindLoading} wind loading, {obs.WindAvgKmh:0} km/h from {obs.WindFromDeg} deg on a lee {aspect} slope");

            if (band == ElevationBand.Alpine && obs.WindAvgKmh >= CorniceGrowthKmh && obs.WindLoading >= WindLoading.Moderate)
                Raise(windSlab, AvalancheProblem.Cornice, "cornice growth on the ridge above");
        }

        foreach (var test in obs.Tests.Where(t => t.Character != FractureCharacter.NoFracture))
        {
            var sudden = test.Character is FractureCharacter.SuddenPlanar or FractureCharacter.SuddenCollapse;
            var fromTaps = test.Taps switch
            {
                <= TapsVeryEasy when sudden => HazardLevel.High,
                <= TapsEasy when sudden => HazardLevel.Considerable,
                <= TapsModerate => HazardLevel.Moderate,
                _ => HazardLevel.Low,
            };
            if (fromTaps == HazardLevel.Low) continue;

            var basal = obs.HeightOfSnowCm > 0 && test.FractureDepthCm >= obs.HeightOfSnowCm * BasalFailureDepthFraction;
            Raise(fromTaps, basal ? AvalancheProblem.PersistentSlab : AvalancheProblem.StormSlab, $"{test.Kind} {test.Character} at {test.Taps} taps, {test.FractureDepthCm} cm down");
        }

        if (obs.AirTempC >= WetLooseAirTempC && obs.SnowSurfaceTempC >= WetLooseSurfaceTempC)
            Raise(obs.AirTempC >= 5 ? HazardLevel.Considerable : HazardLevel.Moderate, AvalancheProblem.WetLoose,
                $"air {obs.AirTempC:0.0} C with the snow surface at {obs.SnowSurfaceTempC:0.0} C");

        // Storm snow landing on top of an active wind slab problem compounds, up to High. Extreme is reserved for storm totals.
        if (storm >= HazardLevel.Considerable && windSlab >= HazardLevel.Considerable && level < HazardLevel.High)
        {
            level++;
            reasons.Add("storm loading on top of active wind slab");
        }

        return new HazardRating(aspect, band, level, problems, reasons);
    }

    /// <summary>Hazard level implied by new snow totals alone.</summary>
    public static HazardLevel StormLevel(double newSnow24Cm, double newSnow72Cm) => (newSnow24Cm, newSnow72Cm) switch
    {
        ( >= StormExtremeCm, _) => HazardLevel.Extreme,
        ( >= StormHighCm, _) or (_, >= ThreeDayHighCm) => HazardLevel.High,
        ( >= StormConsiderableCm, _) or (_, >= ThreeDayConsiderableCm) => HazardLevel.Considerable,
        ( >= StormModerateCm, _) => HazardLevel.Moderate,
        _ => HazardLevel.Low,
    };

    /// <summary>
    /// True when the slope sits on the downwind side: the wind is blowing from the direction opposite
    /// the way the slope faces, within <see cref="LeewardHalfArcDeg"/>.
    /// </summary>
    public static bool IsLeeward(Aspect aspect, int windFromDeg)
    {
        var leewardBearing = ((int)aspect * 45 + 180) % 360;
        var diff = Math.Abs(((windFromDeg - leewardBearing) % 360 + 540) % 360 - 180);
        return diff <= LeewardHalfArcDeg;
    }
}
