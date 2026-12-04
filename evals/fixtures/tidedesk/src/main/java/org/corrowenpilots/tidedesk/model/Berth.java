package org.corrowenpilots.tidedesk.model;

/**
 * Berths served from the Barhead boarding ground.
 */
public enum Berth {
    GANNET_QUAY("Gannet Quay", 55, 190.0, false),
    SALTMARSH_TERMINAL("Saltmarsh Terminal", 70, 255.0, false),
    HARROW_POINT_OIL("Harrow Point oil berth", 85, 300.0, true),
    WEIR_BASIN("Weir Basin", 40, 140.0, true);

    private final String displayName;
    private final int passageMinutes;
    private final double maxLoaMetres;
    private final boolean tightSwingingBasin;

    Berth(String displayName, int passageMinutes, double maxLoaMetres, boolean tightSwingingBasin) {
        this.displayName = displayName;
        this.passageMinutes = passageMinutes;
        this.maxLoaMetres = maxLoaMetres;
        this.tightSwingingBasin = tightSwingingBasin;
    }

    public String displayName() { return displayName; }

    /** Minutes from the boarding ground to the berth at normal passage speed. */
    public int passageMinutes() { return passageMinutes; }

    public double maxLoaMetres() { return maxLoaMetres; }

    /** True where the swinging basin is too small to turn without an extra tug. */
    public boolean hasTightSwingingBasin() { return tightSwingingBasin; }
}
