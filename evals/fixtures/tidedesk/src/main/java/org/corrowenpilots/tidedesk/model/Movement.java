package org.corrowenpilots.tidedesk.model;

import java.time.Duration;
import java.time.Instant;

/**
 * One ship movement requiring a pilot.
 *
 * <p>{@code eta} is the time the vessel reaches the Barhead boarding ground for an
 * inbound movement, and the time lines are let go for an outbound or shifting movement.
 *
 * <p>{@code id} is the desk reference, such as {@code MV-000042}; {@code pilotId} is
 * null until a pilot is assigned.
 */
public record Movement(String id, Kind kind, Vessel vessel, Berth berth, Instant eta,
                       int tugsRequired, String pilotId, Status status) {

    /** Pilot boat transit time from the pilot station to the boarding ground. */
    public static final Duration BOARDING_GROUND_TRANSIT = Duration.ofMinutes(35);

    /** Pilot's time at the berth before an outbound or shifting movement, and handover after any job. */
    private static final Duration BERTH_PREPARATION = Duration.ofMinutes(30);
    private static final Duration HANDOVER_ALLOWANCE = Duration.ofMinutes(30);
    private static final Duration SHIFT_DURATION = Duration.ofMinutes(45);

    public enum Kind { INBOUND, OUTBOUND, SHIFT }

    public enum Status { PLANNED, ASSIGNED, CANCELLED }

    /** Pilot start of duty: leaving the station for inbound jobs, boarding at the berth otherwise. */
    public Instant dutyStart() {
        return kind == Kind.INBOUND ? eta.minus(BOARDING_GROUND_TRANSIT) : eta.minus(BERTH_PREPARATION);
    }

    /** Pilot end of duty, including the boat run back to the station after an outbound job. */
    public Instant dutyEnd() {
        return switch (kind) {
            case INBOUND -> eta.plus(Duration.ofMinutes(berth.passageMinutes())).plus(HANDOVER_ALLOWANCE);
            case OUTBOUND -> eta.plus(Duration.ofMinutes(berth.passageMinutes()))
                    .plus(BOARDING_GROUND_TRANSIT).plus(HANDOVER_ALLOWANCE);
            case SHIFT -> eta.plus(SHIFT_DURATION).plus(HANDOVER_ALLOWANCE);
        };
    }

    public Duration dutyLength() { return Duration.between(dutyStart(), dutyEnd()); }

    public Movement withPilot(String newPilotId) {
        return new Movement(id, kind, vessel, berth, eta, tugsRequired, newPilotId, Status.ASSIGNED);
    }

    public Movement cancelled() {
        return new Movement(id, kind, vessel, berth, eta, tugsRequired, null, Status.CANCELLED);
    }
}
