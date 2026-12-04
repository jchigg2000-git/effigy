//! Weekly tank report and the live alert sweep.

use chrono::{Duration, NaiveDate, NaiveDateTime};
use rusqlite::Connection;

use crate::db;
use crate::error::Result;
use crate::rules::{self, Alert};

const CO_OP_NAME: &str = "Hollowbeam Ridge Vintners Co-operative";

/// Readings used for alert evaluation reach back this far.
const ALERT_LOOKBACK_HOURS: i64 = 72;

fn fmt_opt(value: Option<f64>) -> String {
    value.map_or_else(|| "-".to_string(), |v| format!("{v:.1}"))
}

/// Evaluate every active lot against the alert rules as of `now`,
/// most severe first.
pub fn current_alerts(conn: &Connection, now: NaiveDateTime) -> Result<Vec<Alert>> {
    let mut all = Vec::new();
    for lot in db::active_lots(conn)? {
        let Some(tank) = lot.tank_code.as_deref() else { continue };
        let readings = db::readings_since(conn, tank, now - Duration::hours(ALERT_LOOKBACK_HOURS))?;
        all.extend(rules::evaluate(&lot, &readings, now));
    }
    all.sort_by(|a, b| b.severity.cmp(&a.severity).then_with(|| a.tank_code.cmp(&b.tank_code)));
    Ok(all)
}

/// Render the plain-text report for the seven days ending on `week_ending`.
pub fn weekly_report(conn: &Connection, week_ending: NaiveDate, now: NaiveDateTime) -> Result<String> {
    let end = week_ending.and_hms_opt(23, 59, 59).expect("valid time of day");
    let start = (week_ending - Duration::days(6)).and_hms_opt(0, 0, 0).expect("valid time of day");

    let mut out = format!("{CO_OP_NAME}\nWeekly tank report, week ending {week_ending}\n\n");
    out.push_str(&format!(
        "{:<6} {:<10} {:<16} {:>6} {:>6} {:>7} {:>11} {:>5}\n",
        "TANK", "LOT", "VARIETAL", "L", "BRIX", "CHANGE", "TEMP C", "RDGS"
    ));
    let lots = db::active_lots(conn)?;
    for lot in &lots {
        let tank = lot.tank_code.as_deref().unwrap_or("-");
        let mut readings = db::readings_since(conn, tank, start)?;
        readings.retain(|r| r.taken_at <= end);
        let (first, last) = (readings.first(), readings.last());
        let change = first.zip(last).map(|(a, b)| b.brix - a.brix);
        let temp = |pick: fn(f64, f64) -> f64, seed: f64| {
            (!readings.is_empty()).then(|| readings.iter().map(|r| r.temp_c).fold(seed, pick))
        };
        let temps = format!("{}-{}", fmt_opt(temp(f64::min, f64::MAX)), fmt_opt(temp(f64::max, f64::MIN)));
        out.push_str(&format!(
            "{:<6} {:<10} {:<16} {:>6.0} {:>6} {:>7} {:>11} {:>5}\n",
            tank, lot.code, lot.varietal, lot.volume_l, fmt_opt(last.map(|r| r.brix)), fmt_opt(change), temps, readings.len()
        ));
    }

    out.push_str("\nOpen alerts\n");
    let alerts = current_alerts(conn, now)?;
    if alerts.is_empty() {
        out.push_str("  none\n");
    }
    for a in &alerts {
        out.push_str(&format!("  {a}\n"));
    }
    Ok(out)
}
