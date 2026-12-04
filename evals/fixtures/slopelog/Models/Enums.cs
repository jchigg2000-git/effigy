namespace Slopelog.Models;

/// <summary>Compass aspect a slope faces (the direction the fall line points downhill).</summary>
public enum Aspect { N, NE, E, SE, S, SW, W, NW }

/// <summary>Elevation band used for hazard ratings, matching the terrain split used in the morning bulletin.</summary>
public enum ElevationBand { BelowTreeline, Treeline, Alpine }

/// <summary>Five-level avalanche hazard scale. Numeric values are persisted, do not renumber.</summary>
public enum HazardLevel { Low = 1, Moderate = 2, Considerable = 3, High = 4, Extreme = 5 }

/// <summary>Avalanche problem types that the rules can flag on a rating.</summary>
public enum AvalancheProblem { StormSlab, WindSlab, PersistentSlab, WetLoose, Cornice }

/// <summary>Observer's estimate of wind slab loading on lee slopes at the study plot.</summary>
public enum WindLoading { None, Light, Moderate, Heavy }

/// <summary>Snowpack stability test protocols recorded at study plots.</summary>
public enum StabilityTestKind { CompressionTest, ExtendedColumnTest, PropagationSawTest }

/// <summary>Fracture character as coded in the field book.</summary>
public enum FractureCharacter { NoFracture, SuddenPlanar, SuddenCollapse, ProgressiveCompression, ResistantPlanar, Break }

/// <summary>How a control route was worked.</summary>
public enum ControlMethod { HandCharge, CorniceCharge, SkiCut, BootPack }

/// <summary>Overall outcome of a control route for the day.</summary>
public enum RouteOutcome { Complete, Incomplete, Aborted }

/// <summary>Why a run was closed.</summary>
public enum ClosureReason { AvalancheHazard, ControlWork, CorniceFall, Other }
