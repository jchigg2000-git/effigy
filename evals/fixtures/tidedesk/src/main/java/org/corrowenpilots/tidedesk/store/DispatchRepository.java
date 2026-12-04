package org.corrowenpilots.tidedesk.store;

import java.util.List;
import java.util.Optional;

import org.corrowenpilots.tidedesk.model.Movement;
import org.corrowenpilots.tidedesk.model.Pilot;

/**
 * Persistence boundary for the dispatch desk. The service layer only sees this
 * interface, so the in-memory implementation can be replaced by a database one.
 */
public interface DispatchRepository {

    /** Allocates the next desk reference, such as {@code MV-000017}. */
    String nextMovementId();

    /** Inserts or replaces the movement with the same id. */
    Movement saveMovement(Movement movement);

    Optional<Movement> findMovement(String id);

    /** All movements, earliest ETA first. */
    List<Movement> listMovements();

    /** Movements assigned to the pilot, by start of duty. */
    List<Movement> assignedTo(String pilotId);

    Pilot savePilot(Pilot pilot);

    Optional<Pilot> findPilot(String id);

    /** The pilot roll, by roll number. */
    List<Pilot> listPilots();
}
