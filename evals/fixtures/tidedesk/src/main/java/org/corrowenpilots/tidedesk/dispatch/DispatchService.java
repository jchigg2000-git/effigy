package org.corrowenpilots.tidedesk.dispatch;

import java.time.Clock;
import java.time.Duration;
import java.time.Instant;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.List;
import java.util.Locale;
import java.util.Optional;
import java.util.logging.Logger;

import org.corrowenpilots.tidedesk.model.Berth;
import org.corrowenpilots.tidedesk.model.LicenceClass;
import org.corrowenpilots.tidedesk.model.Movement;
import org.corrowenpilots.tidedesk.model.Pilot;
import org.corrowenpilots.tidedesk.model.Vessel;
import org.corrowenpilots.tidedesk.store.DispatchRepository;
import org.corrowenpilots.tidedesk.tide.TideTable;

/**
 * Planning and assignment rules of the dispatch desk: licence class, tidal window,
 * tugs and the pilots' rest-hour rules.
 */
public final class DispatchService {

    private static final Logger LOG = Logger.getLogger(DispatchService.class.getName());

    /** Charted depth over Barhead Bar, metres below chart datum. */
    public static final double CHANNEL_CHARTED_DEPTH_M = 11.8;
    /** Under-keel clearance held back as a fraction of static draught. */
    static final double UKC_FRACTION_OF_DRAUGHT = 0.10;
    /** Allowance for squat and heave at channel speed. */
    static final double SQUAT_ALLOWANCE_M = 0.35;
    /** Clearance never to be planned below, whatever the draught. */
    static final double MIN_UKC_M = 0.90;
    /** Time a vessel is exposed to the bar after crossing the boarding ground line. */
    static final Duration CHANNEL_TRANSIT = Duration.ofMinutes(50);
    static final Duration TIDE_SAMPLE_STEP = Duration.ofMinutes(5);

    /** Minimum break between two jobs: boat run back, handover and a meal. */
    static final Duration MIN_TURNAROUND = Duration.ofHours(2);
    /** A job at or above this length counts as a long duty and earns the longer rest. */
    static final Duration LONG_DUTY_THRESHOLD = Duration.ofHours(5);
    static final Duration REST_AFTER_LONG_DUTY = Duration.ofHours(10);

    /** LOA thresholds, metres, at which the first, second and third tug are ordered. */
    private static final int TUG_LOA_ONE = 110;
    private static final int TUG_LOA_TWO = 180;
    private static final int TUG_LOA_THREE = 260;
    private static final int MAX_TUGS = 4;

    /** Why a dispatch request was refused; the HTTP layer maps each to a status code. */
    public enum Reason { NOT_FOUND, INVALID, BERTH, LICENCE, TIDE, REST, STATE }

    public static final class DispatchException extends RuntimeException {
        private final Reason reason;

        public DispatchException(Reason reason, String message) {
            super(message);
            this.reason = reason;
        }

        public Reason reason() { return reason; }
    }

    /** Request to plan a movement. */
    public record MovementRequest(Movement.Kind kind, Vessel vessel, Berth berth, Instant eta) { }

    private final DispatchRepository repository;
    private final TideTable tides;
    private final Clock clock;

    public DispatchService(DispatchRepository repository, TideTable tides, Clock clock) {
        this.repository = repository;
        this.tides = tides;
        this.clock = clock;
    }

    /** Records a new movement after checking berth fit, licence ceiling and ETA sanity. */
    public Movement plan(MovementRequest request) {
        if (request == null || request.kind() == null || request.vessel() == null
                || request.berth() == null || request.eta() == null) {
            throw new DispatchException(Reason.INVALID, "kind, vessel, berth and eta are all required");
        }
        if (request.eta().isBefore(clock.instant())) {
            throw new DispatchException(Reason.INVALID, "ETA " + request.eta() + " is in the past");
        }
        Vessel vessel = request.vessel();
        Berth berth = request.berth();
        if (vessel.loaMetres() > berth.maxLoaMetres()) {
            throw new DispatchException(Reason.BERTH, String.format(Locale.ROOT,
                    "%s (LOA %.1f m) is too long for %s (max %.1f m)",
                    vessel.name(), vessel.loaMetres(), berth.displayName(), berth.maxLoaMetres()));
        }
        if (LicenceClass.minimumFor(vessel).isEmpty()) {
            throw new DispatchException(Reason.LICENCE, vessel.name() + " exceeds the limits of every licence class");
        }
        Movement movement = new Movement(repository.nextMovementId(), request.kind(), vessel, berth,
                request.eta(), tugsRequired(vessel, berth), null, Movement.Status.PLANNED);
        repository.saveMovement(movement);
        LOG.info(() -> "Planned " + movement.id() + " " + movement.kind() + " " + vessel.name()
                + " to " + berth.displayName() + " ETA " + movement.eta());
        return movement;
    }

    public Movement get(String movementId) {
        return repository.findMovement(movementId)
                .orElseThrow(() -> new DispatchException(Reason.NOT_FOUND, "no movement " + movementId));
    }

    /** Assigns the pilot if licence, tide and rest rules all pass; the first failing rule is reported. */
    public Movement assign(String movementId, String pilotId) {
        Movement movement = get(movementId);
        if (movement.status() != Movement.Status.PLANNED) {
            throw new DispatchException(Reason.STATE, movementId + " is " + movement.status() + ", not PLANNED");
        }
        Pilot pilot = repository.findPilot(pilotId)
                .orElseThrow(() -> new DispatchException(Reason.NOT_FOUND, "no pilot " + pilotId));
        checkEligible(pilot, movement);
        Movement assigned = repository.saveMovement(movement.withPilot(pilot.id()));
        LOG.info(() -> "Assigned " + pilot.id() + " to " + movementId);
        return assigned;
    }

    public Movement cancel(String movementId) {
        Movement movement = get(movementId);
        if (movement.status() == Movement.Status.CANCELLED) {
            return movement;
        }
        LOG.info(() -> "Cancelled " + movementId + " (was " + movement.status() + ")");
        return repository.saveMovement(movement.cancelled());
    }

    /**
     * Pilots who could take the movement now, in rotation order: the pilot who has been
     * ashore longest comes first. Fails with TIDE if the vessel cannot move at that time at all.
     */
    public List<Pilot> eligiblePilots(String movementId) {
        Movement movement = get(movementId);
        checkTidalWindow(movement);
        List<Pilot> eligible = new ArrayList<>();
        for (Pilot pilot : repository.listPilots()) {
            try {
                checkEligible(pilot, movement);
                eligible.add(pilot);
            } catch (DispatchException e) {
                LOG.fine(() -> "Skipping " + pilot.id() + " for " + movementId + ": " + e.getMessage());
            }
        }
        eligible.sort(Comparator.comparing((Pilot p) -> lastDutyEnd(p, movement)).thenComparing(Pilot::id));
        return eligible;
    }

    /** Required under-keel clearance for the vessel: 10% of draught plus squat, never under the floor. */
    public static double requiredUkcMetres(Vessel vessel) {
        return Math.max(MIN_UKC_M, vessel.draughtMetres() * UKC_FRACTION_OF_DRAUGHT + SQUAT_ALLOWANCE_M);
    }

    /** Tugs ordered: by length overall, plus one for berths with a tight swinging basin. */
    public static int tugsRequired(Vessel vessel, Berth berth) {
        int tugs = vessel.loaMetres() >= TUG_LOA_THREE ? 3
                : vessel.loaMetres() >= TUG_LOA_TWO ? 2
                : vessel.loaMetres() >= TUG_LOA_ONE ? 1 : 0;
        if (berth.hasTightSwingingBasin() && tugs > 0) {
            tugs++;
        }
        return Math.min(tugs, MAX_TUGS);
    }

    private void checkEligible(Pilot pilot, Movement movement) {
        if (!pilot.onRoster()) {
            throw new DispatchException(Reason.REST, pilot.id() + " is not on the roster");
        }
        if (!pilot.licenceClass().permits(movement.vessel())) {
            throw new DispatchException(Reason.LICENCE, pilot.id() + " holds " + pilot.licenceClass()
                    + ", which does not cover " + movement.vessel().name());
        }
        checkTidalWindow(movement);
        checkRest(pilot, movement);
    }

    /** Refuses the movement if under-keel clearance falls short at any sample of the channel transit. */
    private void checkTidalWindow(Movement movement) {
        channelEntry(movement).flatMap(entry -> clearanceShortfall(movement.vessel(), entry)).ifPresent(message -> {
            throw new DispatchException(Reason.TIDE, message);
        });
    }

    /** First shortfall found while sampling a transit that starts at {@code entry}, described for the dispatcher. */
    private Optional<String> clearanceShortfall(Vessel vessel, Instant entry) {
        double required = requiredUkcMetres(vessel);
        try {
            for (Instant t = entry; !t.isAfter(entry.plus(CHANNEL_TRANSIT)); t = t.plus(TIDE_SAMPLE_STEP)) {
                double ukc = CHANNEL_CHARTED_DEPTH_M + tides.heightAt(t) - vessel.draughtMetres();
                if (ukc < required) {
                    return Optional.of(String.format(Locale.ROOT,
                            "under-keel clearance %.2f m at %s is below the required %.2f m for %s (draught %.1f m)",
                            ukc, t, required, vessel.name(), vessel.draughtMetres()));
                }
            }
            return Optional.empty();
        } catch (TideTable.OutOfRangeException e) {
            return Optional.of(e.getMessage());
        }
    }

    /**
     * When the vessel enters the channel. Inbound ships cross the bar on arrival at the boarding
     * ground; outbound ships reach it after the passage from the berth. Shifts stay inside the harbour.
     */
    private Optional<Instant> channelEntry(Movement movement) {
        return switch (movement.kind()) {
            case INBOUND -> Optional.of(movement.eta());
            case OUTBOUND -> Optional.of(movement.eta().plus(Duration.ofMinutes(movement.berth().passageMinutes()))
                    .minus(CHANNEL_TRANSIT));
            case SHIFT -> Optional.empty();
        };
    }

    /**
     * Rest rules against every other job the pilot holds: no overlap, and at least the
     * turnaround (or, after a long duty, the full rest period) between consecutive jobs.
     */
    private void checkRest(Pilot pilot, Movement movement) {
        for (Movement other : repository.assignedTo(pilot.id())) {
            if (other.id().equals(movement.id())) {
                continue;
            }
            if (!other.dutyEnd().isAfter(movement.dutyStart())) {
                requireGap(pilot, other, movement);
            } else if (!movement.dutyEnd().isAfter(other.dutyStart())) {
                requireGap(pilot, movement, other);
            } else {
                throw new DispatchException(Reason.REST, pilot.id() + " is already on duty for " + other.id());
            }
        }
    }

    private static void requireGap(Pilot pilot, Movement first, Movement second) {
        Duration needed = first.dutyLength().compareTo(LONG_DUTY_THRESHOLD) >= 0 ? REST_AFTER_LONG_DUTY : MIN_TURNAROUND;
        Duration actual = Duration.between(first.dutyEnd(), second.dutyStart());
        if (actual.compareTo(needed) < 0) {
            throw new DispatchException(Reason.REST, String.format(Locale.ROOT,
                    "%s has only %d minutes between %s and %s; %d required",
                    pilot.id(), actual.toMinutes(), first.id(), second.id(), needed.toMinutes()));
        }
    }

    /** End of the pilot's latest job finishing before this movement starts; the epoch if none. */
    private Instant lastDutyEnd(Pilot pilot, Movement movement) {
        return repository.assignedTo(pilot.id()).stream()
                .map(Movement::dutyEnd)
                .filter(end -> !end.isAfter(movement.dutyStart()))
                .max(Comparator.naturalOrder())
                .orElse(Instant.EPOCH);
    }
}
