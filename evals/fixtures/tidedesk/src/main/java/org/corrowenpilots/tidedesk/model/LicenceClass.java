package org.corrowenpilots.tidedesk.model;

import java.util.Arrays;
import java.util.Optional;

/**
 * Licence classes held by the association's pilots, ordered from the most
 * restricted to the unrestricted master licence. Each class carries the largest
 * vessel its holder may take as sole pilot; a vessel must be inside every limit.
 */
public enum LicenceClass {
    //          LOA m  beam m  draught m  gross tonnage
    CLASS_C(120.0, 20.0, 7.5, 9_000),
    CLASS_B(185.0, 30.0, 10.0, 35_000),
    CLASS_A(260.0, 42.0, 12.5, 90_000),
    MASTER(340.0, 52.0, 15.0, 220_000);

    private final double maxLoaMetres;
    private final double maxBeamMetres;
    private final double maxDraughtMetres;
    private final int maxGrossTonnage;

    LicenceClass(double maxLoaMetres, double maxBeamMetres, double maxDraughtMetres, int maxGrossTonnage) {
        this.maxLoaMetres = maxLoaMetres;
        this.maxBeamMetres = maxBeamMetres;
        this.maxDraughtMetres = maxDraughtMetres;
        this.maxGrossTonnage = maxGrossTonnage;
    }

    /** True when the vessel is within every size limit of this class. */
    public boolean permits(Vessel vessel) {
        return vessel.loaMetres() <= maxLoaMetres
                && vessel.beamMetres() <= maxBeamMetres
                && vessel.draughtMetres() <= maxDraughtMetres
                && vessel.grossTonnage() <= maxGrossTonnage;
    }

    /** The most restricted class that may take the vessel; empty if it exceeds the master licence. */
    public static Optional<LicenceClass> minimumFor(Vessel vessel) {
        return Arrays.stream(values()).filter(c -> c.permits(vessel)).findFirst();
    }
}
