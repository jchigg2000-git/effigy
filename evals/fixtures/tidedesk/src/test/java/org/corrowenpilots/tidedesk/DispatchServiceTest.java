package org.corrowenpilots.tidedesk;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;

import java.io.StringReader;
import java.time.Clock;
import java.time.Instant;
import java.time.ZoneOffset;

import org.corrowenpilots.tidedesk.dispatch.DispatchService;
import org.corrowenpilots.tidedesk.dispatch.DispatchService.DispatchException;
import org.corrowenpilots.tidedesk.dispatch.DispatchService.MovementRequest;
import org.corrowenpilots.tidedesk.dispatch.DispatchService.Reason;
import org.corrowenpilots.tidedesk.model.Berth;
import org.corrowenpilots.tidedesk.model.LicenceClass;
import org.corrowenpilots.tidedesk.model.Movement;
import org.corrowenpilots.tidedesk.model.Pilot;
import org.corrowenpilots.tidedesk.model.Vessel;
import org.corrowenpilots.tidedesk.store.InMemoryDispatchRepository;
import org.corrowenpilots.tidedesk.tide.TideTable;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;

class DispatchServiceTest {

    private static final String TIDES = String.join("\n",
            "CSTP1 STATION=BARHEAD DATUM=CD ZONE=UTC UNITS=CM",
            "* predictions for the first week of December",
            "20261205 0412 HW    460",
            "20261205 1030 LW     70",
            "20261205 1642 HW    470",
            "20261205 2255 LW     60",
            "20261206 0510 HW    455");

    private DispatchService service;

    @BeforeEach
    void setUp() throws Exception {
        var repository = new InMemoryDispatchRepository();
        repository.savePilot(new Pilot("P-102", LicenceClass.CLASS_A, true));
        repository.savePilot(new Pilot("P-104", LicenceClass.CLASS_B, true));
        repository.savePilot(new Pilot("P-106", LicenceClass.CLASS_C, true));
        Clock clock = Clock.fixed(Instant.parse("2026-12-04T12:00:00Z"), ZoneOffset.UTC);
        service = new DispatchService(repository, TideTable.parse(new StringReader(TIDES)), clock);
    }

    private Movement inbound(Vessel vessel, String eta) {
        return service.plan(new MovementRequest(Movement.Kind.INBOUND, vessel, Berth.GANNET_QUAY, Instant.parse(eta)));
    }

    @Test
    void heightIsInterpolatedBetweenHighAndLowWater() throws Exception {
        TideTable table = TideTable.parse(new StringReader(TIDES));
        assertEquals(2.65, table.heightAt(Instant.parse("2026-12-05T07:21:00Z")), 0.01);
        assertThrows(TideTable.OutOfRangeException.class, () -> table.heightAt(Instant.parse("2026-12-07T00:00:00Z")));
    }

    @Test
    void tideFileWithoutHeaderIsRejected() {
        assertThrows(TideTable.FormatException.class,
                () -> TideTable.parse(new StringReader("20261205 0412 HW    460\n")));
    }

    @Test
    void deepDraughtShipIsRefusedAtLowWaterButAcceptedAtHighWater() {
        Vessel laden = new Vessel("Marlow Trader", 180.0, 28.0, 11.5, 30_000);
        Movement lowWater = inbound(laden, "2026-12-05T10:30:00Z");
        DispatchException refused = assertThrows(DispatchException.class, () -> service.assign(lowWater.id(), "P-102"));
        assertEquals(Reason.TIDE, refused.reason());
        Movement highWater = inbound(laden, "2026-12-05T16:00:00Z");
        assertEquals("P-102", service.assign(highWater.id(), "P-102").pilotId());
    }

    @Test
    void pilotBelowRequiredLicenceClassIsRefused() {
        Movement big = inbound(new Vessel("Tern Lantern", 170.0, 27.0, 8.0, 28_000), "2026-12-05T04:12:00Z");
        assertEquals(Reason.LICENCE, assertThrows(DispatchException.class, () -> service.assign(big.id(), "P-106")).reason());
        assertEquals(1, DispatchService.tugsRequired(big.vessel(), big.berth()));
    }

    @Test
    void pilotCannotTakeOverlappingJobs() {
        Vessel coaster = new Vessel("Skerry Light", 90.0, 15.0, 5.0, 3_200);
        service.assign(inbound(coaster, "2026-12-05T04:12:00Z").id(), "P-104");
        Movement second = inbound(coaster, "2026-12-05T06:00:00Z");
        assertEquals(Reason.REST, assertThrows(DispatchException.class, () -> service.assign(second.id(), "P-104")).reason());
    }
}
