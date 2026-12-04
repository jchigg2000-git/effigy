using Slopelog.Import;
using Slopelog.Models;
using Slopelog.Rules;
using Xunit;

namespace Slopelog.Tests;

public class HazardRulesTests
{
    private static SnowpackObservation Obs(double new24, double wind, int windFrom, WindLoading loading, params StabilityTest[] tests) =>
        new(1, 4, new DateOnly(2026, 1, 14), new24, new24 * 2, 210, loading, wind, windFrom, -8, -10, "RK", null, tests);

    [Fact]
    public void LeeSlopeUnderHeavyLoadingIsHigh()
    {
        var rating = HazardRules.Rate(Aspect.NE, ElevationBand.Alpine, Obs(12, 40, 225, WindLoading.Heavy));
        Assert.Equal(HazardLevel.High, rating.Level);
        Assert.Contains(AvalancheProblem.WindSlab, rating.Problems);
    }

    [Fact]
    public void WindwardSlopeIgnoresWindSlab()
    {
        var rating = HazardRules.Rate(Aspect.SW, ElevationBand.Alpine, Obs(5, 40, 225, WindLoading.Heavy));
        Assert.Equal(HazardLevel.Low, rating.Level);
    }

    [Fact]
    public void BasalFailureAtEasyTapsFlagsPersistentSlab()
    {
        var test = new StabilityTest(StabilityTestKind.CompressionTest, 14, FractureCharacter.SuddenPlanar, 150);
        var rating = HazardRules.Rate(Aspect.N, ElevationBand.Treeline, Obs(0, 5, 0, WindLoading.None, test));
        Assert.Equal(HazardLevel.Considerable, rating.Level);
        Assert.Contains(AvalancheProblem.PersistentSlab, rating.Problems);
    }

    [Fact]
    public void ParserRejectsUnknownHeaderAndCollectsRowErrors()
    {
        Assert.Throws<FormatException>(() => StationExportParser.Parse(new StringReader("station,utc\n")));

        var text = StationExportParser.Header + "\nRDG1|202601140600|-9.5|-11.0|78|22|31|240|3|212\nRDG1|202601140700|-9999|-11|78|22|31|240|0|212\n";
        var result = StationExportParser.Parse(new StringReader(text));
        Assert.Single(result.Readings);
        Assert.Single(result.RowErrors);
    }
}
