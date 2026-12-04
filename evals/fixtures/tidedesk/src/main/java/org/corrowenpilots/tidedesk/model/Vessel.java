package org.corrowenpilots.tidedesk.model;

/**
 * Particulars of a ship as declared on the pilot request: length overall (LOA), extreme
 * breadth, deepest arrival or departure draught including trim, and certificated gross tonnage.
 */
public record Vessel(String name, double loaMetres, double beamMetres, double draughtMetres, int grossTonnage) {

    /** Longest ship the association has ever been asked to move; anything above is a keying error. */
    static final double SANITY_MAX_LOA_METRES = 400.0;

    public Vessel {
        if (name == null || name.isBlank() || name.length() > 60) {
            throw new IllegalArgumentException("vessel name is required (max 60 characters)");
        }
        name = name.strip();
        if (loaMetres < 10.0 || loaMetres > SANITY_MAX_LOA_METRES) {
            throw new IllegalArgumentException("LOA must be between 10 and 400 m: " + loaMetres);
        }
        if (beamMetres < 3.0 || beamMetres > loaMetres / 2.0) {
            throw new IllegalArgumentException("beam is implausible for LOA " + loaMetres + " m: " + beamMetres);
        }
        if (draughtMetres < 0.5 || draughtMetres > 25.0 || grossTonnage <= 0) {
            throw new IllegalArgumentException("draught (0.5-25 m) and gross tonnage (positive) are required");
        }
    }
}
