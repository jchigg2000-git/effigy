package org.corrowenpilots.tidedesk.tide;

import java.io.BufferedReader;
import java.io.IOException;
import java.io.Reader;
import java.time.Instant;
import java.time.LocalDateTime;
import java.time.format.DateTimeFormatter;
import java.time.format.DateTimeParseException;
import java.util.ArrayList;
import java.util.List;
import java.util.logging.Logger;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * Predicted high and low waters for the Barhead station, read from a CSTP
 * (Corrowen Sound tidal prediction) exchange file.
 *
 * <p>File layout: a header line, then fixed-width records, with {@code *} comment lines allowed.
 * <pre>
 * CSTP1 STATION=BARHEAD DATUM=CD ZONE=UTC UNITS=CM
 * 20261205 0412 HW    460
 * 20261205 1030 LW     70
 * </pre>
 * Columns (zero-based): date 0-7, time 9-12, kind 14-15, height in centimetres above chart datum 17-22.
 */
public final class TideTable {

    private static final Logger LOG = Logger.getLogger(TideTable.class.getName());

    private static final Pattern HEADER = Pattern.compile("CSTP1 STATION=([A-Z]{3,20}) DATUM=CD ZONE=UTC UNITS=CM\\s*");
    private static final int RECORD_LENGTH = 23;
    private static final DateTimeFormatter STAMP = DateTimeFormatter.ofPattern("yyyyMMdd HHmm");
    private static final int MIN_HEIGHT_CM = -100;
    private static final int MAX_HEIGHT_CM = 1_200;

    public enum Kind { HIGH_WATER, LOW_WATER }

    /** A predicted high or low water; height is metres above chart datum. */
    public record TideEvent(Instant time, Kind kind, double heightMetres) { }

    /** Raised when a CSTP file is malformed; carries the offending line number. */
    public static final class FormatException extends Exception {
        public FormatException(int lineNumber, String message) {
            super("line " + lineNumber + ": " + message);
        }
    }

    /** Raised when a height is requested outside the span covered by the loaded predictions. */
    public static final class OutOfRangeException extends RuntimeException {
        public OutOfRangeException(Instant at) {
            super("no tide prediction covers " + at);
        }
    }

    private final List<TideEvent> events;

    public TideTable(List<TideEvent> events) {
        if (events.size() < 2) {
            throw new IllegalArgumentException("a tide table needs at least two events");
        }
        this.events = List.copyOf(events);
    }

    /**
     * Height of tide at the given instant, interpolating between the bracketing high and
     * low waters with the standard cosine (half-cycle) curve.
     *
     * @throws OutOfRangeException if the instant is before the first or after the last event
     */
    public double heightAt(Instant at) {
        int lo = 0;
        int hi = events.size() - 1;
        if (at.isBefore(events.get(lo).time()) || at.isAfter(events.get(hi).time())) {
            throw new OutOfRangeException(at);
        }
        while (hi - lo > 1) {
            int mid = (lo + hi) >>> 1;
            if (events.get(mid).time().isAfter(at)) {
                hi = mid;
            } else {
                lo = mid;
            }
        }
        TideEvent a = events.get(lo);
        TideEvent b = events.get(hi);
        double span = b.time().toEpochMilli() - a.time().toEpochMilli();
        double fraction = (at.toEpochMilli() - a.time().toEpochMilli()) / span;
        return a.heightMetres() + (b.heightMetres() - a.heightMetres()) * (1.0 - Math.cos(Math.PI * fraction)) / 2.0;
    }

    /** Reads and validates a CSTP file. Events must be strictly ascending and alternate HW/LW. */
    public static TideTable parse(Reader source) throws IOException, FormatException {
        BufferedReader reader = new BufferedReader(source);
        String header = reader.readLine();
        if (header == null) {
            throw new FormatException(1, "empty file");
        }
        Matcher fields = HEADER.matcher(header);
        if (!fields.matches()) {
            throw new FormatException(1, "header must read CSTP1 STATION=<name> DATUM=CD ZONE=UTC UNITS=CM");
        }
        String station = fields.group(1);

        List<TideEvent> events = new ArrayList<>();
        String line;
        int lineNumber = 1;
        while ((line = reader.readLine()) != null) {
            lineNumber++;
            if (line.isBlank() || line.startsWith("*")) {
                continue;
            }
            TideEvent event = parseRecord(line, lineNumber);
            if (!events.isEmpty()) {
                TideEvent previous = events.get(events.size() - 1);
                if (!event.time().isAfter(previous.time()) || event.kind() == previous.kind()) {
                    throw new FormatException(lineNumber, "records must ascend in time and alternate HW/LW");
                }
            }
            events.add(event);
        }
        if (events.size() < 2) {
            throw new FormatException(lineNumber, "no usable tide records");
        }
        LOG.info(() -> "Loaded " + events.size() + " tide events for station " + station);
        return new TideTable(events);
    }

    private static TideEvent parseRecord(String line, int lineNumber) throws FormatException {
        if (line.length() < RECORD_LENGTH) {
            throw new FormatException(lineNumber, "record shorter than " + RECORD_LENGTH + " columns");
        }
        try {
            Instant time = LocalDateTime.parse(line.substring(0, 13), STAMP)
                    .toInstant(java.time.ZoneOffset.UTC);
            Kind kind = switch (line.substring(14, 16)) {
                case "HW" -> Kind.HIGH_WATER;
                case "LW" -> Kind.LOW_WATER;
                default -> throw new FormatException(lineNumber, "unknown tide kind '" + line.substring(14, 16) + "'");
            };
            int heightCm = Integer.parseInt(line.substring(17, 23).trim());
            if (heightCm < MIN_HEIGHT_CM || heightCm > MAX_HEIGHT_CM) {
                throw new FormatException(lineNumber, "height out of range: " + heightCm + " cm");
            }
            return new TideEvent(time, kind, heightCm / 100.0);
        } catch (DateTimeParseException | NumberFormatException e) {
            throw new FormatException(lineNumber, "unreadable field (" + e.getMessage() + ")");
        }
    }
}
