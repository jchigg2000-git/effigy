package org.corrowenpilots.tidedesk;

import java.io.IOException;
import java.io.Reader;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Clock;
import java.util.logging.Logger;

import org.corrowenpilots.tidedesk.dispatch.DispatchService;
import org.corrowenpilots.tidedesk.http.DispatchApi;
import org.corrowenpilots.tidedesk.model.LicenceClass;
import org.corrowenpilots.tidedesk.model.Pilot;
import org.corrowenpilots.tidedesk.store.DispatchRepository;
import org.corrowenpilots.tidedesk.store.InMemoryDispatchRepository;
import org.corrowenpilots.tidedesk.tide.TideTable;

/**
 * Entry point. Configuration comes from the environment:
 * {@code TIDEDESK_TIDE_FILE} (required, path to the CSTP prediction file) and
 * {@code TIDEDESK_PORT} (optional, default 8480).
 */
public final class TidedeskApplication {

    private static final Logger LOG = Logger.getLogger(TidedeskApplication.class.getName());
    private static final int DEFAULT_PORT = 8480;

    public static void main(String[] args) {
        String tideFile = System.getenv("TIDEDESK_TIDE_FILE");
        if (tideFile == null || tideFile.isBlank()) {
            LOG.severe("TIDEDESK_TIDE_FILE is not set; refusing to start without a tide table");
            System.exit(2);
        }
        try (Reader reader = Files.newBufferedReader(Path.of(tideFile))) {
            TideTable tides = TideTable.parse(reader);
            DispatchRepository repository = new InMemoryDispatchRepository();
            seedRoll(repository);
            int port = Integer.parseInt(System.getenv().getOrDefault("TIDEDESK_PORT", String.valueOf(DEFAULT_PORT)));
            DispatchService service = new DispatchService(repository, tides, Clock.systemUTC());
            DispatchApi api = new DispatchApi(port, service, repository);
            Runtime.getRuntime().addShutdownHook(new Thread(api::stop));
            api.start();
        } catch (TideTable.FormatException e) {
            LOG.severe("Tide file " + tideFile + " rejected: " + e.getMessage());
            System.exit(3);
        } catch (IOException | NumberFormatException e) {
            LOG.severe("Start-up failed: " + e);
            System.exit(1);
        }
    }

    private static void seedRoll(DispatchRepository repository) {
        LicenceClass[] classes = {LicenceClass.MASTER, LicenceClass.CLASS_A, LicenceClass.CLASS_A,
                LicenceClass.CLASS_B, LicenceClass.CLASS_B, LicenceClass.CLASS_C, LicenceClass.CLASS_C};
        for (int i = 0; i < classes.length; i++) {
            // the last pilot on the roll is on long-term leave
            repository.savePilot(new Pilot("P-" + (101 + i), classes[i], i < classes.length - 1));
        }
    }
}
