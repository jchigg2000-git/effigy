package org.corrowenpilots.tidedesk.store;

import java.util.Comparator;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.atomic.AtomicLong;

import org.corrowenpilots.tidedesk.model.Movement;
import org.corrowenpilots.tidedesk.model.Pilot;

/** Thread-safe in-memory store; state is lost on restart and the roll is reloaded at start-up. */
public final class InMemoryDispatchRepository implements DispatchRepository {

    private final Map<String, Movement> movements = new ConcurrentHashMap<>();
    private final Map<String, Pilot> pilots = new ConcurrentHashMap<>();
    private final AtomicLong movementSequence = new AtomicLong();

    @Override
    public String nextMovementId() {
        return String.format("MV-%06d", movementSequence.incrementAndGet());
    }

    @Override
    public Movement saveMovement(Movement movement) {
        movements.put(movement.id(), movement);
        return movement;
    }

    @Override
    public Optional<Movement> findMovement(String id) { return Optional.ofNullable(movements.get(id)); }

    @Override
    public List<Movement> listMovements() {
        return movements.values().stream().sorted(Comparator.comparing(Movement::eta)).toList();
    }

    @Override
    public List<Movement> assignedTo(String pilotId) {
        return movements.values().stream()
                .filter(m -> m.status() == Movement.Status.ASSIGNED && pilotId.equals(m.pilotId()))
                .sorted(Comparator.comparing(Movement::dutyStart))
                .toList();
    }

    @Override
    public Pilot savePilot(Pilot pilot) {
        pilots.put(pilot.id(), pilot);
        return pilot;
    }

    @Override
    public Optional<Pilot> findPilot(String id) { return Optional.ofNullable(pilots.get(id)); }

    @Override
    public List<Pilot> listPilots() {
        return pilots.values().stream().sorted(Comparator.comparing(Pilot::id)).toList();
    }
}
