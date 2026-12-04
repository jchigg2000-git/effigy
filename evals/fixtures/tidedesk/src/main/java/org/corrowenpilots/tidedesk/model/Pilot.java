package org.corrowenpilots.tidedesk.model;

import java.util.regex.Pattern;

/**
 * A licensed marine pilot on the association's roll; {@code id} is the roll number,
 * such as {@code P-104}, and {@code onRoster} is false while on leave, sick or suspended.
 */
public record Pilot(String id, LicenceClass licenceClass, boolean onRoster) {

    private static final Pattern ROLL_NUMBER = Pattern.compile("P-\\d{3}");

    public Pilot {
        if (id == null || !ROLL_NUMBER.matcher(id).matches()) {
            throw new IllegalArgumentException("pilot roll number must look like P-104: " + id);
        }
        if (licenceClass == null) {
            throw new IllegalArgumentException("licence class is required for " + id);
        }
    }
}
